"""Webhook de Telegram: autenticación, autorización, comandos, contactos y botones."""

from __future__ import annotations

import hmac
import json
import logging
from datetime import datetime, timedelta
from typing import Any, Callable, Mapping

from src import reports, views, wizard
from src.config import AppConfig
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
        handler = COMMANDS.get(command)
        if handler is None:
            ctx.send(chat_id, "No conozco ese comando.\n\n" + views.HELP_TEXT)
        else:
            handler(ctx, user)
        return

    session = wizard.active_session(ctx, chat_id)
    if session is not None:
        wizard.handle_input(ctx, user, session, text)
    else:
        ctx.send(chat_id, "No entendí el mensaje.\n\n" + views.HELP_TEXT)


def _handle_access_request(ctx: Context, chat_id: int, sender: dict[str, Any]) -> None:
    if ctx.repo.has_access_request(chat_id):
        logger.info("Solicitud /start repetida ignorada.")
        return
    ctx.repo.record_access_request(chat_id, ctx.now_utc)
    ctx.send(
        chat_id,
        "Hola. Este bot es de acceso restringido.\n"
        f"Comparte este identificador con el administrador para solicitar acceso: {chat_id}",
    )
    admin = ctx.config.admin_chat_id
    if admin is not None:
        username = f" (@{sender['username']})" if sender.get("username") else ""
        ctx.send(
            admin,
            f"Solicitud de acceso: {sender.get('first_name', 'Sin nombre')}{username}\n"
            f"chat_id: {chat_id}\n"
            "Para autorizarlo, agrégalo a TELEGRAM_ALLOWED_CHAT_IDS en Azure.",
        )


def _handle_invite_redemption(
    ctx: Context, contact_chat_id: int, sender: dict[str, Any], code: str
) -> None:
    is_allowed = ctx.config.is_allowed(contact_chat_id)
    if not is_valid_invite_code(code):
        if is_allowed:
            ctx.send(contact_chat_id, "Este enlace de invitación no es válido.")
        else:
            logger.info("Intento de invitación con formato inválido ignorado.")
        return

    invite = ctx.repo.get_invite(code)
    if invite is None:
        if is_allowed:
            ctx.send(contact_chat_id, "Este enlace de invitación ya fue usado o no es válido.")
        else:
            logger.info("Intento de invitación inexistente ignorado.")
        return

    # Código de un solo uso: se elimina en cuanto se consume.
    ctx.repo.delete_invite(code)

    if ctx.now_utc > invite.expira_en:
        ctx.send(contact_chat_id, "Este enlace de invitación caducó. Pide uno nuevo al paciente.")
        return

    if contact_chat_id == invite.patient_chat_id:
        ctx.send(contact_chat_id, "No puedes agregarte a ti mismo como contacto de emergencia.")
        return

    existing = ctx.repo.list_contacts(invite.patient_chat_id)
    if any(c.contact_chat_id == contact_chat_id for c in existing):
        ctx.send(contact_chat_id, "Ya estás registrado como contacto de emergencia de este paciente.")
        return
    if len(existing) >= MAX_CONTACTS_PER_USER:
        ctx.send(contact_chat_id, "El paciente ya alcanzó el límite de contactos de emergencia.")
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
        creado_en=ctx.now_utc,
    )
    ctx.repo.save_contact(contact)

    patient_label = invite.patient_nombre or "el paciente"
    ctx.send(
        contact_chat_id,
        f"Solicitud enviada a {patient_label}. Recibirás alertas y reportes en cuanto apruebe tu vinculación.",
    )
    ctx.send(
        invite.patient_chat_id,
        f"Solicitud de contacto de emergencia:\n{nombre}{username} abrió tu enlace de invitación.\n\n"
        "¿Confirmas agregarlo como contacto de emergencia?",
        views.contact_approval_keyboard(contact),
    )


# -------------------------------------------------------------------- comandos


def cmd_start(ctx: Context, user: UserProfile) -> None:
    if user.saludo_enviado:
        return
    ctx.repo.save_user(user.with_changes(saludo_enviado=True))
    saludo = f"Hola, {user.nombre}." if user.nombre else "Hola."
    ctx.send(user.chat_id, f"{saludo} Te ayudaré a recordar tus medicamentos.\n\n{views.HELP_TEXT}")


def cmd_ayuda(ctx: Context, user: UserProfile) -> None:
    ctx.send(user.chat_id, views.HELP_TEXT)


def cmd_nuevo(ctx: Context, user: UserProfile) -> None:
    wizard.start_new(ctx, user)


def cmd_cancelar(ctx: Context, user: UserProfile) -> None:
    ctx.send(user.chat_id, "Listo, no hay ningún asistente en curso.")


def cmd_medicamentos(ctx: Context, user: UserProfile, message_id: int | None = None) -> None:
    meds = ctx.repo.list_medications(user.chat_id)
    if not meds:
        ctx.edit_or_send(
            user.chat_id,
            message_id,
            "Aún no tienes medicamentos registrados.",
            views.keyboard([views.button("+ Agregar medicamento", "nuevo")]),
        )
        return
    ctx.edit_or_send(
        user.chat_id,
        message_id,
        "Tus medicamentos. Elige uno para ver o editar:",
        views.med_list_keyboard(meds),
    )


def cmd_contactos(ctx: Context, user: UserProfile, message_id: int | None = None) -> None:
    contacts = ctx.repo.list_contacts(user.chat_id)
    can_add = len(contacts) < MAX_CONTACTS_PER_USER
    if not contacts:
        ctx.edit_or_send(
            user.chat_id,
            message_id,
            f"Aún no tienes contactos de emergencia (máximo {MAX_CONTACTS_PER_USER}).\n"
            "Invita a un familiar para que reciba alertas de tomas urgentes y tu reporte semanal.",
            views.contact_list_keyboard([], can_add=True),
        )
        return
    ctx.edit_or_send(
        user.chat_id,
        message_id,
        f"Tus contactos de emergencia ({len(contacts)}/{MAX_CONTACTS_PER_USER}). Elige uno para configurar:",
        views.contact_list_keyboard(contacts, can_add=can_add),
    )


def cmd_reporte(ctx: Context, user: UserProfile) -> None:
    reports.send_weekly_report_to_user_and_contacts(
        user.chat_id, ctx.now_utc, ctx.config, ctx.repo, ctx.tg, include_contacts=False
    )


def cmd_tome(ctx: Context, user: UserProfile) -> None:
    pending = [(m, s) for m, s, rec in current_doses(ctx, user) if not (rec and rec.confirmada)]
    if not pending:
        ctx.send(user.chat_id, "No tienes tomas pendientes en este momento.")
        return
    if len(pending) == 1:
        med, slot = pending[0]
        confirm_dose(ctx, user, med.med_id, med.nombre, slot.programada)
        ctx.send(
            user.chat_id,
            f"Confirmada: {views.med_title(med)}, toma de las {views.fmt_slot(slot.programada)}.",
        )
        return
    rows = [
        [views.button(f"💊 {views.med_title(m)} ({s.programada:%H:%M})", f"tk:{m.med_id}:{s.programada:%Y%m%d%H%M}")]
        for m, s in pending
    ]
    rows.append([views.button("✅ Confirmar todas", "tkall")])
    ctx.send(user.chat_id, "Tienes varias tomas pendientes. ¿Cuál tomaste?", views.keyboard(*rows))


def cmd_estado(ctx: Context, user: UserProfile) -> None:
    meds = ctx.repo.list_medications(user.chat_id)
    if not meds:
        ctx.send(user.chat_id, "Aún no tienes medicamentos. Usa /nuevo para registrar uno.")
        return
    current = {m.med_id: (s, rec) for m, s, rec in current_doses(ctx, user)}
    now_local = local_now(ctx, user)
    lines = []
    for med in meds:
        if not med.activo:
            lines.append(f"- {views.med_title(med)}: pausado")
            continue
        parts = [f"- {views.med_title(med)}"]
        if med.med_id in current:
            slot, rec = current[med.med_id]
            if rec and rec.confirmada:
                estado = "CONFIRMADA"
            elif now_local < slot.programada:
                estado = "aún no es hora"
            else:
                estado = "PENDIENTE"
            parts.append(f"  Toma de las {views.fmt_slot(slot.programada)}: {estado}")
        nxt = next_slot(med, now_local)
        if nxt:
            parts.append(f"  Próxima: {views.fmt_slot(nxt.programada)}")
        lines.append("\n".join(parts))
    ctx.send(user.chat_id, "Estado de tus tomas:\n\n" + "\n".join(lines))


def cmd_deshacer(ctx: Context, user: UserProfile) -> None:
    confirmed = [(m, s) for m, s, rec in current_doses(ctx, user) if rec and rec.confirmada]
    if not confirmed:
        ctx.send(user.chat_id, "No hay confirmaciones que deshacer en este momento.")
        return
    if len(confirmed) == 1:
        med, slot = confirmed[0]
        undo_dose(ctx, user, med, slot.programada, med.med_id)
        ctx.send(
            user.chat_id,
            f"Anulada la confirmación de {views.med_title(med)} ({views.fmt_slot(slot.programada)}). "
            "Los avisos se reanudan en el siguiente horario.",
        )
        return
    rows = [
        [views.button(f"{views.med_title(m)} ({s.programada:%H:%M})", f"un:{m.med_id}:{s.programada:%Y%m%d%H%M}")]
        for m, s in confirmed
    ]
    ctx.send(user.chat_id, "¿Qué confirmación quieres anular?", views.keyboard(*rows))


COMMANDS: dict[str, Callable[[Context, UserProfile], None]] = {
    "/start": cmd_start,
    "/ayuda": cmd_ayuda,
    "/help": cmd_ayuda,
    "/nuevo": cmd_nuevo,
    "/medicamentos": cmd_medicamentos,
    "/contactos": cmd_contactos,
    "/reporte": cmd_reporte,
    "/tome": cmd_tome,
    "/estado": cmd_estado,
    "/deshacer": cmd_deshacer,
    "/cancelar": cmd_cancelar,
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


def _remaining_tk_keyboard(message: dict[str, Any], consumed_data: str) -> dict[str, Any] | None:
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
        remaining_tk.append([views.button("✅ Confirmar todas", "tkall")])
    return {"inline_keyboard": remaining_tk}


def _dispatch_callback(
    ctx: Context, user: UserProfile, data: str, message: dict[str, Any]
) -> str | None:
    """Ejecuta la acción del botón y devuelve un texto breve para la notificación emergente."""
    parts = data.split(":")
    action = parts[0]
    chat_id = user.chat_id
    message_id = message.get("message_id")

    if action in {"tk", "un"} and len(parts) == 3:
        med_id, programada = parts[1], parse_slot_code(parts[2])
        if not is_valid_med_id(med_id) or programada is None:
            return "Botón inválido."
        med = ctx.repo.get_medication(chat_id, med_id)
        if action == "tk":
            nombre = med.nombre if med else ""
            already, _ = confirm_dose(ctx, user, med_id, nombre, programada)
            title = views.med_title(med) if med else "Medicamento"
            remaining_kb = _remaining_tk_keyboard(message, data)
            if remaining_kb is not None:
                original = str(message.get("text") or "").strip()
                updated = f"{original}\n✅ {title} confirmada." if original else f"✅ {title} confirmada."
                ctx.edit_or_send(chat_id, message_id, updated, remaining_kb)
            else:
                text = f"✅ {title}: toma de las {views.fmt_slot(programada)} confirmada."
                ctx.edit_or_send(chat_id, message_id, text, views.EMPTY_KEYBOARD)
            return "Ya estaba confirmada." if already else "Toma confirmada."
        if undo_dose(ctx, user, med, programada, med_id):
            ctx.edit_or_send(
                chat_id,
                message_id,
                "Confirmación anulada. Los avisos se reanudan en el siguiente horario.",
                views.EMPTY_KEYBOARD,
            )
            return "Confirmación anulada."
        return "No había confirmación que anular."

    if action == "tkall":
        count = 0
        for med, slot, rec in current_doses(ctx, user):
            if not (rec and rec.confirmada):
                confirm_dose(ctx, user, med.med_id, med.nombre, slot.programada)
                count += 1
        ctx.edit_or_send(chat_id, message_id, f"✅ Confirmadas {count} tomas.", views.EMPTY_KEYBOARD)
        return "Tomas confirmadas."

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
            return "Esta opción ya no está disponible."
        wizard.handle_input(ctx, user, session, parts[2])
        return None

    # Acciones sobre un contacto de emergencia.
    if action in {"c", "ca", "cr", "ctd", "ctr", "cd", "cdy"} and len(parts) == 2:
        return _handle_contact_action(ctx, user, action, parts[1], message_id)

    # Acciones sobre un medicamento concreto.
    if len(parts) < 2 or not is_valid_med_id(parts[1]):
        return "Acción no reconocida."
    med = ctx.repo.get_medication(chat_id, parts[1])
    if med is None:
        ctx.edit_or_send(chat_id, message_id, "Ese medicamento ya no existe.", views.EMPTY_KEYBOARD)
        return None

    if action == "m":
        ctx.edit_or_send(chat_id, message_id, views.med_summary(med), views.med_detail_keyboard(med))
        return None
    if action == "e" and len(parts) == 3 and parts[2] in views.EDITABLE_FIELDS:
        wizard.start_edit(ctx, user, med, parts[2])
        return None
    if action == "tu":
        med = med.with_changes(urgente=not med.urgente)
        ctx.repo.save_medication(med)
        ctx.edit_or_send(chat_id, message_id, views.med_summary(med), views.med_detail_keyboard(med))
        return "Urgencia actualizada."
    if action == "ta":
        med = med.with_changes(activo=not med.activo)
        ctx.repo.save_medication(med)
        ctx.edit_or_send(chat_id, message_id, views.med_summary(med), views.med_detail_keyboard(med))
        return "Medicamento reactivado." if med.activo else "Medicamento pausado."
    if action == "d":
        ctx.edit_or_send(
            chat_id,
            message_id,
            f"¿Eliminar {views.med_title(med)}? El historial de tomas se conserva.",
            views.delete_confirm_keyboard(med),
        )
        return None
    if action == "dy":
        ctx.repo.delete_medication(chat_id, med.med_id)
        ctx.edit_or_send(chat_id, message_id, f"{views.med_title(med)} eliminado.", views.EMPTY_KEYBOARD)
        return "Eliminado."
    return "Acción no reconocida."


def _create_contact_invite(ctx: Context, user: UserProfile) -> str | None:
    if len(ctx.repo.list_contacts(user.chat_id)) >= MAX_CONTACTS_PER_USER:
        ctx.send(user.chat_id, f"Ya tienes el máximo de {MAX_CONTACTS_PER_USER} contactos de emergencia.")
        return "Límite alcanzado."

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
        text = (
            "Comparte este enlace de un solo uso (válido por 24 horas) con tu contacto de emergencia:\n\n"
            f"{link}\n\n"
            "Cuando abra el enlace y pulse Iniciar, te pediré tu confirmación antes de activarlo."
        )
    else:
        text = (
            "Pide a tu contacto de emergencia que envíe este mensaje al bot (válido por 24 horas):\n\n"
            f"/start {INVITE_PREFIX}{code}"
        )
    ctx.send(user.chat_id, text)
    return "Enlace generado."


def _handle_contact_action(
    ctx: Context, user: UserProfile, action: str, contact_id: str, message_id: int | None
) -> str | None:
    if not is_valid_med_id(contact_id):
        return "Contacto inválido."
    contact = ctx.repo.get_contact(user.chat_id, contact_id)
    if contact is None:
        ctx.edit_or_send(user.chat_id, message_id, "Ese contacto ya no existe.", views.EMPTY_KEYBOARD)
        return None

    if action == "c":
        ctx.edit_or_send(user.chat_id, message_id, views.contact_summary(contact), views.contact_detail_keyboard(contact))
        return None
    if action == "ca":
        contact = contact.with_changes(activo=True)
        ctx.repo.save_contact(contact)
        ctx.edit_or_send(
            user.chat_id,
            message_id,
            "Contacto aprobado:\n\n" + views.contact_summary(contact),
            views.contact_detail_keyboard(contact),
        )
        try:
            ctx.send(
                contact.contact_chat_id,
                f"Tu vinculación como contacto de emergencia de {user.nombre or 'tu paciente'} fue aprobada.",
            )
        except Exception:  # noqa: BLE001
            logger.warning("No se pudo notificar aprobación al contacto %s.", contact.contact_id)
        return "Contacto aprobado."
    if action == "cr":
        ctx.repo.delete_contact(user.chat_id, contact.contact_id)
        ctx.edit_or_send(user.chat_id, message_id, f"Solicitud de {contact.nombre} rechazada.", views.EMPTY_KEYBOARD)
        return "Solicitud rechazada."
    if action == "ctd":
        contact = contact.with_changes(notificar_retrasos=not contact.notificar_retrasos)
        ctx.repo.save_contact(contact)
        ctx.edit_or_send(user.chat_id, message_id, views.contact_summary(contact), views.contact_detail_keyboard(contact))
        return "Preferencia de retrasos actualizada."
    if action == "ctr":
        contact = contact.with_changes(notificar_reportes=not contact.notificar_reportes)
        ctx.repo.save_contact(contact)
        ctx.edit_or_send(user.chat_id, message_id, views.contact_summary(contact), views.contact_detail_keyboard(contact))
        return "Preferencia de reportes actualizada."
    if action == "cd":
        ctx.edit_or_send(
            user.chat_id,
            message_id,
            f"¿Eliminar a {contact.nombre} de tus contactos de emergencia?",
            views.contact_delete_confirm_keyboard(contact),
        )
        return None
    if action == "cdy":
        ctx.repo.delete_contact(user.chat_id, contact.contact_id)
        ctx.edit_or_send(user.chat_id, message_id, f"{contact.nombre} eliminado de tus contactos.", views.EMPTY_KEYBOARD)
        return "Contacto eliminado."
    return "Acción no reconocida."


def _get_header_ci(headers: Mapping[str, str], target: str) -> str:
    target_lower = target.lower()
    for key, value in headers.items():
        if key.lower() == target_lower:
            return value
    return ""
