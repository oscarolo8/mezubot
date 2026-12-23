"""Asistentes de conversación: alta de medicamentos y edición de campos."""

from __future__ import annotations

from datetime import timedelta
from typing import Any, Callable

from src import views
from src.i18n import t
from src.models import (
    MAX_MEDICATIONS_PER_USER,
    MAX_REMINDERS_PER_DOSE,
    Medication,
    Session,
    UserProfile,
    ValidationError,
    new_med_id,
    parse_bool,
    parse_cantidad,
    parse_gramaje,
    parse_hora,
    parse_intervalo_horas,
    parse_max_avisos,
    parse_nombre,
    parse_recordatorio_min,
)
from src.schedule import anchor_for, next_slot
from src.services import Context, local_now

SESSION_TTL = timedelta(minutes=30)

FLOW_NEW = "nuevo"
FLOW_EDIT = "editar"

# Pasos del alta: (clave, clave de texto i18n, fábrica opcional de teclado).
NEW_STEPS: list[tuple[str, str, Callable[[str], dict] | None]] = [
    ("nombre", "wiz_s1", None),
    ("gramaje", "wiz_s2", None),
    ("cantidad", "wiz_s3", None),
    ("intervalo", "wiz_s4", lambda _lang: views.interval_keyboard()),
    ("hora", "wiz_s5", None),
    ("urgente", "wiz_s6", views.urgent_keyboard),
    ("recordatorio", "wiz_s7", lambda _lang: views.reminder_keyboard()),
    ("avisos", "wiz_s8", lambda _lang: views.max_avisos_keyboard()),
]
_STEP_KEYS = [key for key, _, _ in NEW_STEPS]

# Conversión de texto a valor almacenable en la sesión (JSON).
PARSERS: dict[str, Callable[[str, str], Any]] = {
    "nombre": parse_nombre,
    "gramaje": parse_gramaje,
    "cantidad": parse_cantidad,
    "intervalo": parse_intervalo_horas,
    "hora": lambda v, lang="es": "%02d:%02d" % parse_hora(v, lang),
    "urgente": parse_bool,
    "recordatorio": parse_recordatorio_min,
    "avisos": parse_max_avisos,
}


def active_session(ctx: Context, chat_id: int) -> Session | None:
    session = ctx.repo.get_session(chat_id)
    if session is None:
        return None
    if session.actualizado_en and ctx.now_utc - session.actualizado_en > SESSION_TTL:
        ctx.repo.clear_session(chat_id)
        return None
    return session


def _save(ctx: Context, chat_id: int, flujo: str, paso: str, datos: dict[str, Any]) -> None:
    ctx.repo.save_session(Session(chat_id=chat_id, flujo=flujo, paso=paso, datos=datos, actualizado_en=ctx.now_utc))


def _prompt(ctx: Context, chat_id: int, step: str, lang: str, error: str | None = None) -> None:
    _, msg_key, kb = NEW_STEPS[_STEP_KEYS.index(step)]
    question = t(lang, msg_key, max=MAX_REMINDERS_PER_DOSE)
    text = f"{error}\n\n{question}" if error else question
    ctx.send(chat_id, text, kb(lang) if kb else None)


# ----------------------------------------------------------------------- alta


def start_new(ctx: Context, user: UserProfile) -> None:
    lang = user.idioma or "es"
    if len(ctx.repo.list_medications(user.chat_id)) >= MAX_MEDICATIONS_PER_USER:
        ctx.send(user.chat_id, t(lang, "wiz_limit", max=MAX_MEDICATIONS_PER_USER))
        return
    _save(ctx, user.chat_id, FLOW_NEW, _STEP_KEYS[0], {})
    ctx.send(user.chat_id, t(lang, "wiz_intro"))
    _prompt(ctx, user.chat_id, _STEP_KEYS[0], lang)


def _advance_new(ctx: Context, user: UserProfile, session: Session, raw: str) -> None:
    lang = user.idioma or "es"
    step = session.paso
    try:
        value = PARSERS[step](raw, lang)
    except ValidationError as exc:
        _prompt(ctx, user.chat_id, step, lang, str(exc))
        return

    datos = {**session.datos, step: value}
    idx = _STEP_KEYS.index(step)
    if idx + 1 < len(_STEP_KEYS):
        next_step = _STEP_KEYS[idx + 1]
        _save(ctx, user.chat_id, FLOW_NEW, next_step, datos)
        _prompt(ctx, user.chat_id, next_step, lang)
        return

    hour, minute = parse_hora(datos["hora"], lang)
    med = Medication(
        chat_id=user.chat_id,
        med_id=new_med_id(),
        nombre=datos["nombre"],
        gramaje=datos["gramaje"],
        cantidad=datos["cantidad"],
        intervalo_horas=int(datos["intervalo"]),
        ancla=anchor_for(local_now(ctx, user), hour, minute),
        urgente=bool(datos["urgente"]),
        recordatorio_min=int(datos["recordatorio"]),
        max_avisos=int(datos["avisos"]),
        creado_en=ctx.now_utc,
    )
    ctx.repo.save_medication(med)
    ctx.repo.clear_session(user.chat_id)
    ctx.send(
        user.chat_id,
        t(lang, "wiz_saved", summary=views.med_summary(med, lang), next_line=_next_dose_line(ctx, user, med, lang)),
        views.med_detail_keyboard(med, lang),
    )


# --------------------------------------------------------------------- edición


def start_edit(ctx: Context, user: UserProfile, med: Medication, field: str) -> None:
    lang = user.idioma or "es"
    label, question = views.editable_field(field, lang)
    _save(ctx, user.chat_id, FLOW_EDIT, field, {"med_id": med.med_id})
    kb = views.max_avisos_keyboard() if field == "avisos" else None
    ctx.send(
        user.chat_id,
        t(lang, "edit_prompt", name=med.nombre, label=label, current=_current_value(med, field), question=question),
        kb,
    )


def _current_value(med: Medication, field: str) -> str:
    return {
        "nombre": med.nombre,
        "gramaje": med.gramaje,
        "cantidad": med.cantidad,
        "intervalo": f"{med.intervalo_horas} h",
        "hora": med.hora_inicio,
        "recordatorio": f"{med.recordatorio_min} min",
        "avisos": str(med.max_avisos),
    }[field]


def apply_field(ctx: Context, user: UserProfile, med: Medication, field: str, value: Any) -> Medication:
    """Aplica un valor ya validado. Cambiar hora o intervalo reinicia el ancla a hoy."""
    lang = user.idioma or "es"
    now_local = local_now(ctx, user)
    if field == "hora":
        hour, minute = parse_hora(value, lang)
        return med.with_changes(ancla=anchor_for(now_local, hour, minute))
    if field == "intervalo":
        return med.with_changes(
            intervalo_horas=int(value), ancla=anchor_for(now_local, med.ancla.hour, med.ancla.minute)
        )
    attr = {"recordatorio": "recordatorio_min", "avisos": "max_avisos"}.get(field, field)
    return med.with_changes(**{attr: value})


def _advance_edit(ctx: Context, user: UserProfile, session: Session, raw: str) -> None:
    lang = user.idioma or "es"
    field = session.paso
    med = ctx.repo.get_medication(user.chat_id, str(session.datos.get("med_id", "")))
    if med is None:
        ctx.repo.clear_session(user.chat_id)
        ctx.send(user.chat_id, t(lang, "med_not_found"))
        return
    try:
        value = PARSERS[field](raw, lang)
    except ValidationError as exc:
        _, question = views.editable_field(field, lang)
        ctx.send(user.chat_id, f"{exc}\n\n{question}")
        return
    updated = apply_field(ctx, user, med, field, value)
    ctx.repo.save_medication(updated)
    ctx.repo.clear_session(user.chat_id)
    ctx.send(
        user.chat_id,
        t(lang, "edit_saved", summary=views.med_summary(updated, lang), next_line=_next_dose_line(ctx, user, updated, lang)),
        views.med_detail_keyboard(updated, lang),
    )


# --------------------------------------------------------------------- entrada


def handle_input(ctx: Context, user: UserProfile, session: Session, raw: str) -> None:
    """Procesa texto escrito o una opción rápida (`w:<paso>:<valor>`) del asistente activo."""
    if session.flujo == FLOW_NEW:
        _advance_new(ctx, user, session, raw)
    elif session.flujo == FLOW_EDIT:
        _advance_edit(ctx, user, session, raw)
    else:
        ctx.repo.clear_session(user.chat_id)


def _next_dose_line(ctx: Context, user: UserProfile, med: Medication, lang: str) -> str:
    if not med.activo:
        return ""
    slot = next_slot(med, local_now(ctx, user))
    return t(lang, "wiz_next_dose", slot=views.fmt_slot(slot.programada)) if slot else ""
