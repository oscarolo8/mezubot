"""Asistentes de conversación: alta de medicamentos y edición de campos."""

from __future__ import annotations

from datetime import timedelta
from typing import Any, Callable

from src import views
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

# Pasos del alta: (clave, texto de la pregunta, teclado opcional).
NEW_STEPS: list[tuple[str, str, Callable[[], dict] | None]] = [
    ("nombre", "Paso 1/8. ¿Cómo se llama el medicamento?", None),
    ("gramaje", "Paso 2/8. ¿Cuál es el gramaje? (por ejemplo, 500 mg)", None),
    ("cantidad", "Paso 3/8. ¿Cuánto tomas en cada toma? (por ejemplo, 1 tableta)", None),
    ("intervalo", "Paso 4/8. ¿Cada cuántas horas? Elige una opción o escribe un número de 1 a 72.", views.interval_keyboard),
    ("hora", "Paso 5/8. ¿A qué hora es la primera toma del día? Formato de 24 horas, por ejemplo 07:00.", None),
    ("urgente", "Paso 6/8. ¿Es un medicamento urgente? (no debe omitirse)", views.urgent_keyboard),
    ("recordatorio", "Paso 7/8. Si no confirmas, ¿cada cuántos minutos te lo recuerdo? Elige o escribe un múltiplo de 5 entre 15 y 240.", views.reminder_keyboard),
    ("avisos", f"Paso 8/8. ¿Cuántos recordatorios como máximo te mando por toma? Elige o escribe un número de 1 a {MAX_REMINDERS_PER_DOSE}.", views.max_avisos_keyboard),
]
_STEP_KEYS = [key for key, _, _ in NEW_STEPS]

# Conversión de texto a valor almacenable en la sesión (JSON).
PARSERS: dict[str, Callable[[str], Any]] = {
    "nombre": parse_nombre,
    "gramaje": parse_gramaje,
    "cantidad": parse_cantidad,
    "intervalo": parse_intervalo_horas,
    "hora": lambda v: "%02d:%02d" % parse_hora(v),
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


def _prompt(ctx: Context, chat_id: int, step: str, error: str | None = None) -> None:
    _, question, kb = NEW_STEPS[_STEP_KEYS.index(step)]
    text = f"{error}\n\n{question}" if error else question
    ctx.send(chat_id, text, kb() if kb else None)


# ----------------------------------------------------------------------- alta


def start_new(ctx: Context, user: UserProfile) -> None:
    if len(ctx.repo.list_medications(user.chat_id)) >= MAX_MEDICATIONS_PER_USER:
        ctx.send(user.chat_id, f"Llegaste al límite de {MAX_MEDICATIONS_PER_USER} medicamentos. Elimina alguno con /medicamentos.")
        return
    _save(ctx, user.chat_id, FLOW_NEW, _STEP_KEYS[0], {})
    ctx.send(user.chat_id, "Vamos a registrar un medicamento. Puedes escribir /cancelar en cualquier momento.")
    _prompt(ctx, user.chat_id, _STEP_KEYS[0])


def _advance_new(ctx: Context, user: UserProfile, session: Session, raw: str) -> None:
    step = session.paso
    try:
        value = PARSERS[step](raw)
    except ValidationError as exc:
        _prompt(ctx, user.chat_id, step, str(exc))
        return

    datos = {**session.datos, step: value}
    idx = _STEP_KEYS.index(step)
    if idx + 1 < len(_STEP_KEYS):
        next_step = _STEP_KEYS[idx + 1]
        _save(ctx, user.chat_id, FLOW_NEW, next_step, datos)
        _prompt(ctx, user.chat_id, next_step)
        return

    hour, minute = parse_hora(datos["hora"])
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
        "Medicamento registrado:\n\n" + views.med_summary(med) + _next_dose_line(ctx, user, med),
        views.med_detail_keyboard(med),
    )


# --------------------------------------------------------------------- edición


def start_edit(ctx: Context, user: UserProfile, med: Medication, field: str) -> None:
    label, question = views.EDITABLE_FIELDS[field]
    _save(ctx, user.chat_id, FLOW_EDIT, field, {"med_id": med.med_id})
    kb = views.max_avisos_keyboard() if field == "avisos" else None
    ctx.send(
        user.chat_id,
        f"{med.nombre} - {label}\nValor actual: {_current_value(med, field)}\n\n{question}\n(/cancelar para salir)",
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
    now_local = local_now(ctx, user)
    if field == "hora":
        hour, minute = parse_hora(value)
        return med.with_changes(ancla=anchor_for(now_local, hour, minute))
    if field == "intervalo":
        return med.with_changes(
            intervalo_horas=int(value), ancla=anchor_for(now_local, med.ancla.hour, med.ancla.minute)
        )
    attr = {"recordatorio": "recordatorio_min", "avisos": "max_avisos"}.get(field, field)
    return med.with_changes(**{attr: value})


def _advance_edit(ctx: Context, user: UserProfile, session: Session, raw: str) -> None:
    field = session.paso
    med = ctx.repo.get_medication(user.chat_id, str(session.datos.get("med_id", "")))
    if med is None:
        ctx.repo.clear_session(user.chat_id)
        ctx.send(user.chat_id, "Ese medicamento ya no existe.")
        return
    try:
        value = PARSERS[field](raw)
    except ValidationError as exc:
        ctx.send(user.chat_id, f"{exc}\n\n{views.EDITABLE_FIELDS[field][1]}")
        return
    updated = apply_field(ctx, user, med, field, value)
    ctx.repo.save_medication(updated)
    ctx.repo.clear_session(user.chat_id)
    ctx.send(
        user.chat_id,
        "Cambios guardados:\n\n" + views.med_summary(updated) + _next_dose_line(ctx, user, updated),
        views.med_detail_keyboard(updated),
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


def _next_dose_line(ctx: Context, user: UserProfile, med: Medication) -> str:
    if not med.activo:
        return ""
    slot = next_slot(med, local_now(ctx, user))
    return f"\n\nPróxima toma: {views.fmt_slot(slot.programada)}" if slot else ""
