"""Webhook de Telegram: autenticación, autorización, idioma, comandos, contactos y botones."""

from __future__ import annotations

import hmac
import json
import logging
from datetime import datetime, timedelta
from typing import Any, Callable, Mapping

from src import reports, views, wizard
from src.config import AppConfig
from src.i18n import (
    CHOOSE_LANG_TEXT,
    SUPPORTED_LANGS,
    UNAUTHORIZED_START_TEXT,
    detect_lang,
    normalize_lang,
    t,
)
from src.models import (
    MAX_CONTACTS_PER_USER,
    ContactInvite,
    EmergencyContact,
    UserProfile,
    is_valid_invite_code,
    is_valid_med_id,
    new_invite_code,
    new_med_id,
    parse_slot_code,
)
from src.schedule import next_slot
from src.services import (
    Context,
    confirm_dose,
    current_doses,
    ensure_user,
    local_now,
    undo_dose,
)
from src.storage import Repository
from src.telegram import TelegramMessenger

logger = logging.getLogger(__name__)

INVITE_PREFIX = "inv_"
INVITE_TTL = timedelta(hours=24)
LANG_COMMANDS = {"/idioma", "/lang"}


def handle_webhook(
    headers: Mapping[str, str],
    body_bytes: bytes,
    now_utc: datetime,
    config: AppConfig,
    repo: Repository,
    tg: TelegramMessenger,
) -> tuple[int, str]:
    """Valida y procesa una actualización enviada por Telegram."""
    provided = _get_header_ci(headers, "X-Telegram-Bot-Api-Secret-Token")
    if not provided or not hmac.compare_digest(provided, config.telegram_webhook_secret):
        logger.warning("Webhook rechazado por token secreto inválido o ausente.")
        return 401, "Unauthorized"

    try:
        update = json.loads(body_bytes.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return 400, "Bad Request"
    if not isinstance(update, dict):
        return 400, "Bad Request"

    ctx = Context(config=config, repo=repo, tg=tg, now_utc=now_utc)
    try:
        if isinstance(update.get("callback_query"), dict):
            _handle_callback(ctx, update["callback_query"])
        elif isinstance(update.get("message"), dict):
            _handle_message(ctx, update["message"])
    except Exception:  # noqa: BLE001 - nunca devolver 5xx: Telegram reintentaría sin fin.
        logger.exception("Error procesando la actualización %s", update.get("update_id"))

    return 200, "OK"


# -------------------------------------------------------------------- mensajes


def _handle_message(ctx: Context, message: dict[str, Any]) -> None:
    chat_id = (message.get("chat") or {}).get("id")
    sender = message.get("from") or {}
    text = str(message.get("text") or "").strip()

    # Invitación de contacto de emergencia vía enlace profundo `/start inv_<código>`.
    if isinstance(chat_id, int) and text:
        tokens = text.split()
        cmd = tokens[0].split("@")[0].lower()
        if cmd == "/start" and len(tokens) >= 2 and tokens[1].startswith(INVITE_PREFIX):
            _handle_invite_redemption(ctx, chat_id, sender, tokens[1][len(INVITE_PREFIX) :])
            return

    if not ctx.config.is_allowed(chat_id):
        if isinstance(chat_id, int) and text.split(" ")[0].split("@")[0].lower() == "/start":
            _handle_access_request(ctx, chat_id, sender)
        else:
            logger.info("Mensaje ignorado de chat no autorizado.")
        return

    if not text:
        return

    user = ensure_user(ctx, chat_id, str(sender.get("first_name") or ""))

    if text.startswith("/"):
        command = text.split()[0].split("@")[0].lower()
        ctx.repo.clear_session(chat_id)
        if not user.idioma and command not in LANG_COMMANDS:
            next_cmd = command if command in COMMANDS else ""
            ctx.send(chat_id, CHOOSE_LANG_TEXT, views.language_keyboard(next_cmd=next_cmd))
            return
        handler = COMMANDS.get(command)
        if handler is None:
            lang = user.idioma or "es"
            ctx.send(chat_id, t(lang, "unknown_command", help=views.help_text(lang)))
        else:
            handler(ctx, user)
        return

    if not user.idioma:
        ctx.send(chat_id, CHOOSE_LANG_TEXT, views.language_keyboard())
        return

    session = wizard.active_session(ctx, chat_id)
    if session is not None:
        wizard.handle_input(ctx, user, session, text)
    else:
        lang = user.idioma or "es"
        ctx.send(chat_id, t(lang, "unknown_message", help=views.help_text(lang)))


def _handle_access_request(ctx: Context, chat_id: int, sender: dict[str, Any]) -> None:
    if ctx.repo.has_access_request(chat_id):
        logger.info("Solicitud /start repetida ignorada.")
        return
    ctx.repo.record_access_request(chat_id, ctx.now_utc)
    ctx.send(chat_id, UNAUTHORIZED_START_TEXT.format(chat_id=chat_id))
    admin = ctx.config.admin_chat_id
    if admin is not None:
        username = f" (@{sender['username']})" if sender.get("username") else ""
        first_name = " ".join(str(sender.get("first_name") or "").split())[:50] or "Sin nombre"
        ctx.send(
            admin,
            f"Solicitud de acceso: {first_name}{username}\n"
            f"chat_id: {chat_id}\n"
            "Para autorizarlo, agrégalo a TELEGRAM_ALLOWED_CHAT_IDS en Azure.",
        )


def _handle_invite_redemption(
    ctx: Context, contact_chat_id: int, sender: dict[str, Any], code: str
) -> None:
    is_allowed = ctx.config.is_allowed(contact_chat_id)
    contact_lang = detect_lang(sender.get("language_code"))
    if not is_valid_invite_code(code):
        if is_allowed:
            ctx.send(contact_chat_id, t(contact_lang, "invite_invalid"))
        else:
            logger.info("Intento de invitación con formato inválido ignorado.")
        return

    invite = ctx.repo.get_invite(code)
    if invite is None:
        if is_allowed:
            ctx.send(contact_chat_id, t(contact_lang, "invite_used"))
        else:
            logger.info("Intento de invitación inexistente ignorado.")
        return

    # Código de un solo uso: se elimina en cuanto se consume.
    ctx.repo.delete_invite(code)

    if ctx.now_utc > invite.expira_en:
        ctx.send(contact_chat_id, t(contact_lang, "invite_expired"))
        return

    if contact_chat_id == invite.patient_chat_id:
        ctx.send(contact_chat_id, t(contact_lang, "invite_self"))
        return

    existing = ctx.repo.list_contacts(invite.patient_chat_id)
    if any(c.contact_chat_id == contact_chat_id for c in existing):
        ctx.send(contact_chat_id, t(contact_lang, "invite_dup"))
        return
    if len(existing) >= MAX_CONTACTS_PER_USER:
        ctx.send(contact_chat_id, t(contact_lang, "invite_full"))
        return

    nombre = " ".join(str(sender.get("first_name") or "").split())[:50] or f"Contacto {contact_chat_id}"
    username = f" (@{sender['username']})" if sender.get("username") else ""
    contact = EmergencyContact(
        patient_chat_id=invite.patient_chat_id,
        contact_id=new_med_id(),
        contact_chat_id=contact_chat_id,
        nombre=nombre,
        notificar_retrasos=True,
        notificar_reportes=True,
        activo=False,
        idioma=contact_lang,
        creado_en=ctx.now_utc,
    )
    ctx.repo.save_contact(contact)

    patient_user = ctx.repo.get_user(invite.patient_chat_id)
    patient_lang = normalize_lang(patient_user.idioma if patient_user else None)
    patient_label = invite.patient_nombre or t(contact_lang, "patient_fallback")
    ctx.send(contact_chat_id, t(contact_lang, "invite_sent_contact", patient=patient_label))
    ctx.send(
        invite.patient_chat_id,
        t(patient_lang, "invite_req_patient", name=nombre, username=username),
        views.contact_approval_keyboard(contact, patient_lang),
    )


# -------------------------------------------------------------------- comandos


def cmd_start(ctx: Context, user: UserProfile) -> None:
    if user.saludo_enviado:
        return
    lang = user.idioma or "es"
    ctx.repo.save_user(user.with_changes(saludo_enviado=True))
    key = "start_greeting_named" if user.nombre else "start_greeting_anon"
    ctx.send(user.chat_id, t(lang, key, name=user.nombre, help=views.help_text(lang)))


def cmd_ayuda(ctx: Context, user: UserProfile) -> None:
    ctx.send(user.chat_id, views.help_text(user.idioma or "es"))


def cmd_idioma(ctx: Context, user: UserProfile) -> None:
    prompt = t(user.idioma, "lang_picker_prompt") if user.idioma else CHOOSE_LANG_TEXT
    ctx.send(user.chat_id, prompt, views.language_keyboard())


def cmd_nuevo(ctx: Context, user: UserProfile) -> None:
    wizard.start_new(ctx, user)


def cmd_cancelar(ctx: Context, user: UserProfile) -> None:
    ctx.send(user.chat_id, t(user.idioma or "es", "cancelled"))


def cmd_medicamentos(ctx: Context, user: UserProfile, message_id: int | None = None) -> None:
    lang = user.idioma or "es"
    meds = ctx.repo.list_medications(user.chat_id)
    if not meds:
        ctx.edit_or_send(
            user.chat_id,
            message_id,
            t(lang, "meds_empty"),
            views.keyboard([views.button(t(lang, "btn_add_med"), "nuevo")]),
        )
        return
    ctx.edit_or_send(
        user.chat_id,
        message_id,
        t(lang, "meds_list_title"),
        views.med_list_keyboard(meds, lang),
    )


def cmd_contactos(ctx: Context, user: UserProfile, message_id: int | None = None) -> None:
    lang = user.idioma or "es"
    contacts = ctx.repo.list_contacts(user.chat_id)
    can_add = len(contacts) < MAX_CONTACTS_PER_USER
    if not contacts:
        ctx.edit_or_send(
            user.chat_id,
            message_id,
            t(lang, "contacts_empty", max=MAX_CONTACTS_PER_USER),
            views.contact_list_keyboard([], can_add=True, lang=lang),
        )
        return
    ctx.edit_or_send(
        user.chat_id,
        message_id,
        t(lang, "contacts_title", count=len(contacts), max=MAX_CONTACTS_PER_USER),
        views.contact_list_keyboard(contacts, can_add=can_add, lang=lang),
    )


def cmd_reporte(ctx: Context, user: UserProfile) -> None:
    reports.send_weekly_report_to_user_and_contacts(
        user.chat_id, ctx.now_utc, ctx.config, ctx.repo, ctx.tg, include_contacts=False
    )


def cmd_tome(ctx: Context, user: UserProfile) -> None:
    lang = user.idioma or "es"
    pending = [(m, s) for m, s, rec in current_doses(ctx, user) if not (rec and rec.confirmada)]
    if not pending:
        ctx.send(user.chat_id, t(lang, "tome_none"))
        return
    if len(pending) == 1:
        med, slot = pending[0]
        confirm_dose(ctx, user, med.med_id, med.nombre, slot.programada)
        ctx.send(
            user.chat_id,
            t(lang, "tome_one_ok", title=views.med_title(med), slot=views.fmt_slot(slot.programada)),
        )
        return
    rows = [
        [views.button(f"💊 {views.med_title(m)} ({s.programada:%H:%M})", f"tk:{m.med_id}:{s.programada:%Y%m%d%H%M}")]
        for m, s in pending
    ]
    rows.append([views.button(t(lang, "btn_confirm_all"), "tkall")])
    ctx.send(user.chat_id, t(lang, "tome_choose"), views.keyboard(*rows))


def cmd_estado(ctx: Context, user: UserProfile) -> None:
    lang = user.idioma or "es"
    meds = ctx.repo.list_medications(user.chat_id)
    if not meds:
        ctx.send(user.chat_id, t(lang, "estado_empty"))
        return
    current = {m.med_id: (s, rec) for m, s, rec in current_doses(ctx, user)}
    now_local = local_now(ctx, user)
    lines = []
    for med in meds:
        if not med.activo:
            lines.append(t(lang, "estado_paused", title=views.med_title(med)))
            continue
        parts = [f"- {views.med_title(med)}"]
        if med.med_id in current:
            slot, rec = current[med.med_id]
            if rec and rec.confirmada:
                estado = t(lang, "estado_confirmed")
            elif now_local < slot.programada:
                estado = t(lang, "estado_not_yet")
            else:
                estado = t(lang, "estado_pending")
            parts.append(t(lang, "estado_dose_line", slot=views.fmt_slot(slot.programada), state=estado))
        nxt = next_slot(med, now_local)
        if nxt:
            parts.append(t(lang, "estado_next_line", slot=views.fmt_slot(nxt.programada)))
        lines.append("\n".join(parts))
    ctx.send(user.chat_id, t(lang, "estado_title", body="\n".join(lines)))


def cmd_deshacer(ctx: Context, user: UserProfile) -> None:
    lang = user.idioma or "es"
    confirmed = [(m, s) for m, s, rec in current_doses(ctx, user) if rec and rec.confirmada]
    if not confirmed:
        ctx.send(user.chat_id, t(lang, "undo_none"))
        return
    if len(confirmed) == 1:
        med, slot = confirmed[0]
        undo_dose(ctx, user, med, slot.programada, med.med_id)
        ctx.send(
            user.chat_id,
            t(lang, "undo_one_ok", title=views.med_title(med), slot=views.fmt_slot(slot.programada)),
        )
        return
    rows = [
        [views.button(f"{views.med_title(m)} ({s.programada:%H:%M})", f"un:{m.med_id}:{s.programada:%Y%m%d%H%M}")]
        for m, s in confirmed
    ]
    ctx.send(user.chat_id, t(lang, "undo_choose"), views.keyboard(*rows))


COMMANDS: dict[str, Callable[[Context, UserProfile], None]] = {
    "/start": cmd_start,
    "/ayuda": cmd_ayuda,
    "/help": cmd_ayuda,
    "/nuevo": cmd_nuevo,
    "/new": cmd_nuevo,
    "/medicamentos": cmd_medicamentos,
    "/meds": cmd_medicamentos,
    "/contactos": cmd_contactos,
    "/contacts": cmd_contactos,
    "/reporte": cmd_reporte,
    "/report": cmd_reporte,
    "/tome": cmd_tome,
    "/taken": cmd_tome,
    "/estado": cmd_estado,
    "/status": cmd_estado,
    "/deshacer": cmd_deshacer,
    "/undo": cmd_deshacer,
    "/cancelar": cmd_cancelar,
    "/cancel": cmd_cancelar,
    "/idioma": cmd_idioma,
    "/lang": cmd_idioma,
}


# --------------------------------------------------------------------- botones


def _handle_callback(ctx: Context, cq: dict[str, Any]) -> None:
    message = cq.get("message") or {}
    chat_id = (message.get("chat") or {}).get("id")
    if not ctx.config.is_allowed(chat_id):
        logger.info("Botón ignorado de chat no autorizado.")
        return

    cq_id = str(cq.get("id", ""))
    data = str(cq.get("data", ""))
    user = ensure_user(ctx, chat_id, str((cq.get("from") or {}).get("first_name") or ""))

    feedback = _dispatch_callback(ctx, user, data, message)
    if cq_id:
        try:
            ctx.tg.answer_callback_query(cq_id, feedback)
        except RuntimeError:
            logger.debug("No se pudo responder el callback (posiblemente caducado).")


def _remaining_tk_keyboard(
    message: dict[str, Any], consumed_data: str, lang: str
) -> dict[str, Any] | None:
    """Conserva botones `tk:` pendientes en mensajes agrupados tras confirmar un medicamento."""
    markup = message.get("reply_markup") or {}
    rows = markup.get("inline_keyboard") or []
    remaining_tk: list[list[dict[str, str]]] = []
    for row in rows:
        kept = [
            btn
            for btn in row
            if isinstance(btn, dict)
            and str(btn.get("callback_data", "")).startswith("tk:")
            and btn.get("callback_data") != consumed_data
        ]
        if kept:
            remaining_tk.append(kept)
    if not remaining_tk:
        return None
    if sum(len(r) for r in remaining_tk) >= 2:
        remaining_tk.append([views.button(t(lang, "btn_confirm_all"), "tkall")])
    return {"inline_keyboard": remaining_tk}


def _dispatch_callback(
    ctx: Context, user: UserProfile, data: str, message: dict[str, Any]
) -> str | None:
    """Ejecuta la acción del botón y devuelve un texto breve para la notificación emergente."""
    lang = user.idioma or "es"
    parts = data.split(":")
    action = parts[0]
    chat_id = user.chat_id
    message_id = message.get("message_id")

    if action == "lg":
        lg_parts = data.split(":", 2)
        if len(lg_parts) < 2 or lg_parts[1] not in SUPPORTED_LANGS:
            return t(lang, "cb_invalid_btn")
        chosen = lg_parts[1]
        user = user.with_changes(idioma=chosen)
        ctx.repo.save_user(user)
        saved_msg = t(chosen, "lang_saved")
        ctx.edit_or_send(chat_id, message_id, saved_msg, views.EMPTY_KEYBOARD)
        if len(lg_parts) == 3 and lg_parts[2] in COMMANDS:
            COMMANDS[lg_parts[2]](ctx, user)
        return saved_msg

    if action in {"tk", "un"} and len(parts) == 3:
        med_id, programada = parts[1], parse_slot_code(parts[2])
        if not is_valid_med_id(med_id) or programada is None:
            return t(lang, "cb_invalid_btn")
        med = ctx.repo.get_medication(chat_id, med_id)
        if action == "tk":
            nombre = med.nombre if med else ""
            already, _ = confirm_dose(ctx, user, med_id, nombre, programada)
            title = views.med_title(med) if med else t(lang, "med_fallback")
            remaining_kb = _remaining_tk_keyboard(message, data, lang)
            if remaining_kb is not None:
                original = str(message.get("text") or "").strip()
                part_line = t(lang, "tome_cb_part", title=title)
                updated = f"{original}\n{part_line}" if original else part_line
                ctx.edit_or_send(chat_id, message_id, updated, remaining_kb)
            else:
                text = t(lang, "tome_cb_confirmed", title=title, slot=views.fmt_slot(programada))
                ctx.edit_or_send(chat_id, message_id, text, views.EMPTY_KEYBOARD)
            return t(lang, "tome_cb_already") if already else t(lang, "tome_cb_ok")
        if undo_dose(ctx, user, med, programada, med_id):
            ctx.edit_or_send(chat_id, message_id, t(lang, "undo_cb_ok_msg"), views.EMPTY_KEYBOARD)
            return t(lang, "undo_cb_ok")
        return t(lang, "undo_cb_none")

    if action == "tkall":
        count = 0
        for med, slot, rec in current_doses(ctx, user):
            if not (rec and rec.confirmada):
                confirm_dose(ctx, user, med.med_id, med.nombre, slot.programada)
                count += 1
        ctx.edit_or_send(chat_id, message_id, t(lang, "tome_all_ok", count=count), views.EMPTY_KEYBOARD)
        return t(lang, "tome_all_cb")

    if action == "nuevo":
        wizard.start_new(ctx, user)
        return None

    if action == "ml":
        cmd_medicamentos(ctx, user, message_id)
        return None

    if action == "cl":
        cmd_contactos(ctx, user, message_id)
        return None

    if action == "cnew":
        return _create_contact_invite(ctx, user)

    if action == "w" and len(parts) == 3:
        session = wizard.active_session(ctx, chat_id)
        if session is None or session.paso != parts[1]:
            return t(lang, "cb_stale")
        wizard.handle_input(ctx, user, session, parts[2])
        return None

    # Acciones sobre un contacto de emergencia.
    if action in {"c", "ca", "cr", "ctd", "ctr", "cd", "cdy"} and len(parts) == 2:
        return _handle_contact_action(ctx, user, action, parts[1], message_id)

    # Acciones sobre un medicamento concreto.
    if len(parts) < 2 or not is_valid_med_id(parts[1]):
        return t(lang, "cb_unknown")
    med = ctx.repo.get_medication(chat_id, parts[1])
    if med is None:
        ctx.edit_or_send(chat_id, message_id, t(lang, "med_not_found"), views.EMPTY_KEYBOARD)
        return None

    if action == "m":
        ctx.edit_or_send(chat_id, message_id, views.med_summary(med, lang), views.med_detail_keyboard(med, lang))
        return None
    if action == "e" and len(parts) == 3 and parts[2] in views.EDITABLE_FIELD_KEYS:
        wizard.start_edit(ctx, user, med, parts[2])
        return None
    if action == "tu":
        med = med.with_changes(urgente=not med.urgente)
        ctx.repo.save_medication(med)
        ctx.edit_or_send(chat_id, message_id, views.med_summary(med, lang), views.med_detail_keyboard(med, lang))
        return t(lang, "cb_urgent_updated")
    if action == "ta":
        med = med.with_changes(activo=not med.activo)
        ctx.repo.save_medication(med)
        ctx.edit_or_send(chat_id, message_id, views.med_summary(med, lang), views.med_detail_keyboard(med, lang))
        return t(lang, "cb_resumed" if med.activo else "cb_paused")
    if action == "d":
        ctx.edit_or_send(
            chat_id,
            message_id,
            t(lang, "med_delete_confirm", title=views.med_title(med)),
            views.delete_confirm_keyboard(med, lang),
        )
        return None
    if action == "dy":
        ctx.repo.delete_medication(chat_id, med.med_id)
        ctx.edit_or_send(
            chat_id,
            message_id,
            t(lang, "med_deleted", title=views.med_title(med)),
            views.EMPTY_KEYBOARD,
        )
        return t(lang, "cb_deleted")
    return t(lang, "cb_unknown")


def _create_contact_invite(ctx: Context, user: UserProfile) -> str | None:
    lang = user.idioma or "es"
    if len(ctx.repo.list_contacts(user.chat_id)) >= MAX_CONTACTS_PER_USER:
        ctx.send(user.chat_id, t(lang, "contact_limit", max=MAX_CONTACTS_PER_USER))
        return t(lang, "cb_limit")

    code = new_invite_code()
    invite = ContactInvite(
        code=code,
        patient_chat_id=user.chat_id,
        patient_nombre=user.nombre or "Paciente",
        expira_en=ctx.now_utc + INVITE_TTL,
        creado_en=ctx.now_utc,
    )
    ctx.repo.save_invite(invite)

    username = ctx.tg.get_bot_username()
    if username:
        link = f"https://t.me/{username}?start={INVITE_PREFIX}{code}"
        text = t(lang, "invite_link_msg", link=link)
    else:
        text = t(lang, "invite_cmd_msg", prefix=INVITE_PREFIX, code=code)
    ctx.send(user.chat_id, text)
    return t(lang, "cb_link_created")


def _handle_contact_action(
    ctx: Context, user: UserProfile, action: str, contact_id: str, message_id: int | None
) -> str | None:
    lang = user.idioma or "es"
    if not is_valid_med_id(contact_id):
        return t(lang, "contact_invalid")
    contact = ctx.repo.get_contact(user.chat_id, contact_id)
    if contact is None:
        ctx.edit_or_send(chat_id=user.chat_id, message_id=message_id, text=t(lang, "contact_not_found"), reply_markup=views.EMPTY_KEYBOARD)
        return None

    if action == "c":
        ctx.edit_or_send(user.chat_id, message_id, views.contact_summary(contact, lang), views.contact_detail_keyboard(contact, lang))
        return None
    if action == "ca":
        contact = contact.with_changes(activo=True)
        ctx.repo.save_contact(contact)
        ctx.edit_or_send(
            user.chat_id,
            message_id,
            t(lang, "contact_approved_patient", summary=views.contact_summary(contact, lang)),
            views.contact_detail_keyboard(contact, lang),
        )
        c_lang = normalize_lang(contact.idioma)
        try:
            ctx.send(
                contact.contact_chat_id,
                t(c_lang, "contact_approved_contact", patient=user.nombre or t(c_lang, "patient_fallback")),
            )
        except Exception:  # noqa: BLE001
            logger.warning("No se pudo notificar aprobación al contacto %s.", contact.contact_id)
        return t(lang, "cb_approved")
    if action == "cr":
        ctx.repo.delete_contact(user.chat_id, contact.contact_id)
        ctx.edit_or_send(user.chat_id, message_id, t(lang, "contact_rejected", name=contact.nombre), views.EMPTY_KEYBOARD)
        return t(lang, "cb_rejected")
    if action == "ctd":
        contact = contact.with_changes(notificar_retrasos=not contact.notificar_retrasos)
        ctx.repo.save_contact(contact)
        ctx.edit_or_send(user.chat_id, message_id, views.contact_summary(contact, lang), views.contact_detail_keyboard(contact, lang))
        return t(lang, "cb_delays_updated")
    if action == "ctr":
        contact = contact.with_changes(notificar_reportes=not contact.notificar_reportes)
        ctx.repo.save_contact(contact)
        ctx.edit_or_send(user.chat_id, message_id, views.contact_summary(contact, lang), views.contact_detail_keyboard(contact, lang))
        return t(lang, "cb_reports_updated")
    if action == "cd":
        ctx.edit_or_send(
            user.chat_id,
            message_id,
            t(lang, "contact_del_confirm", name=contact.nombre),
            views.contact_delete_confirm_keyboard(contact, lang),
        )
        return None
    if action == "cdy":
        ctx.repo.delete_contact(user.chat_id, contact.contact_id)
        ctx.edit_or_send(user.chat_id, message_id, t(lang, "contact_deleted", name=contact.nombre), views.EMPTY_KEYBOARD)
        return t(lang, "cb_contact_deleted")
    return t(lang, "cb_unknown")


def _get_header_ci(headers: Mapping[str, str], target: str) -> str:
    target_lower = target.lower()
    for key, value in headers.items():
        if key.lower() == target_lower:
            return value
    return ""
