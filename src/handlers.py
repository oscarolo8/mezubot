"""Orquestación de recordatorios y procesamiento del webhook de Telegram."""

from __future__ import annotations

import hmac
import json
import logging
from datetime import datetime
from typing import Any, Mapping

from src.config import AppConfig
from src.domain import DoseId, identify_dose, reminder_slot_number, to_local
from src.storage import DoseRepository
from src.telegram import TelegramMessenger

logger = logging.getLogger(__name__)

CALLBACK_CONFIRM_PREFIX = "confirm:"
MAX_REMINDERS = 6


def build_confirm_keyboard(dose: DoseId) -> dict[str, Any]:
    """Construye el teclado en línea con el botón ligado a una toma específica."""
    return {
        "inline_keyboard": [
            [
                {
                    "text": "Ya la tomé",
                    "callback_data": f"{CALLBACK_CONFIRM_PREFIX}{dose.row_key}",
                }
            ]
        ]
    }


def run_reminder_check(
    now_utc: datetime,
    config: AppConfig,
    repo: DoseRepository,
    tg: TelegramMessenger,
) -> bool:
    """Evalúa si toca enviar un recordatorio y lo envía si la toma sigue pendiente."""
    local_dt = to_local(now_utc, config.timezone_name)
    slot = reminder_slot_number(local_dt)
    if slot is None:
        return False

    dose = identify_dose(local_dt)
    if repo.get_dose(dose) is not None:
        logger.info("Toma %s ya confirmada; no se envía aviso.", dose.row_key)
        return False

    text = (
        f"Recordatorio ({slot}/{MAX_REMINDERS}): "
        f"es hora de tu medicamento de la {dose.label_es}."
    )
    tg.send_message(
        chat_id=config.allowed_chat_id,
        text=text,
        reply_markup=build_confirm_keyboard(dose),
    )
    logger.info("Aviso %s/%s enviado para toma %s.", slot, MAX_REMINDERS, dose.row_key)
    return True


def handle_webhook(
    headers: Mapping[str, str],
    body_bytes: bytes,
    now_utc: datetime,
    config: AppConfig,
    repo: DoseRepository,
    tg: TelegramMessenger,
) -> tuple[int, str]:
    """Valida y procesa una actualización enviada por el webhook de Telegram."""
    provided_secret = _get_header_ci(headers, "X-Telegram-Bot-Api-Secret-Token")
    if not provided_secret or not hmac.compare_digest(
        provided_secret, config.telegram_webhook_secret
    ):
        logger.warning("Webhook rechazado por token secreto inválido o ausente.")
        return 401, "Unauthorized"

    try:
        update = json.loads(body_bytes.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return 400, "Bad Request"

    if not isinstance(update, dict):
        return 400, "Bad Request"

    if "callback_query" in update:
        _handle_callback_query(update["callback_query"], now_utc, config, repo, tg)
    elif "message" in update:
        _handle_message(update["message"], now_utc, config, repo, tg)

    # Siempre respondemos 200 tras validar el secreto para evitar reintentos infinitos de Telegram.
    return 200, "OK"


def _handle_callback_query(
    callback_query: Any,
    now_utc: datetime,
    config: AppConfig,
    repo: DoseRepository,
    tg: TelegramMessenger,
) -> None:
    if not isinstance(callback_query, dict):
        return

    cq_id = str(callback_query.get("id", ""))
    message = callback_query.get("message") or {}
    chat = message.get("chat") or {}
    chat_id = chat.get("id")

    if chat_id != config.allowed_chat_id:
        logger.warning("Callback ignorado de chat no autorizado: %s", chat_id)
        return

    data = str(callback_query.get("data", ""))
    if not data.startswith(CALLBACK_CONFIRM_PREFIX):
        if cq_id:
            tg.answer_callback_query(cq_id, "Acción no reconocida.")
        return

    row_key = data[len(CALLBACK_CONFIRM_PREFIX) :]
    dose = DoseId.parse(row_key)
    if dose is None:
        if cq_id:
            tg.answer_callback_query(cq_id, "Identificador de toma inválido.")
        return

    existing = repo.get_dose(dose)
    if existing is None:
        repo.confirm_dose(dose, now_utc)
        confirmed_local = to_local(now_utc, config.timezone_name)
        feedback = f"Confirmada la toma de la {dose.label_es}."
    else:
        confirmed_local = to_local(existing.confirmed_at_utc, config.timezone_name)
        feedback = f"La toma de la {dose.label_es} ya estaba confirmada."

    if cq_id:
        tg.answer_callback_query(cq_id, feedback)

    message_id = message.get("message_id")
    if isinstance(message_id, int):
        time_str = confirmed_local.strftime("%H:%M")
        updated_text = (
            f"Toma confirmada: {dose.label_es}\n"
            f"Registrada a las {time_str} ({config.timezone_name})."
        )
        try:
            tg.edit_message_text(
                chat_id=config.allowed_chat_id,
                message_id=message_id,
                text=updated_text,
                reply_markup={"inline_keyboard": []},
            )
        except RuntimeError:
            # Si el mensaje ya fue editado o es demasiado antiguo, no fallamos el webhook.
            logger.debug("No se pudo editar el mensaje %s tras confirmar.", message_id)


def _handle_message(
    message: Any,
    now_utc: datetime,
    config: AppConfig,
    repo: DoseRepository,
    tg: TelegramMessenger,
) -> None:
    if not isinstance(message, dict):
        return

    chat = message.get("chat") or {}
    chat_id = chat.get("id")
    if chat_id != config.allowed_chat_id:
        logger.warning("Mensaje ignorado de chat no autorizado: %s", chat_id)
        return

    text = str(message.get("text") or "").strip()
    if not text:
        return

    command = text.split()[0].split("@")[0].lower()
    local_dt = to_local(now_utc, config.timezone_name)
    dose = identify_dose(local_dt)

    if command == "/tome":
        existing = repo.get_dose(dose)
        if existing is not None:
            confirmed_local = to_local(existing.confirmed_at_utc, config.timezone_name)
            reply = (
                f"La toma de la {dose.label_es} ya estaba confirmada "
                f"(desde las {confirmed_local.strftime('%H:%M')})."
            )
        else:
            repo.confirm_dose(dose, now_utc)
            reply = (
                f"Listo, confirmada la toma de la {dose.label_es} "
                f"a las {local_dt.strftime('%H:%M')}."
            )
    elif command == "/estado":
        existing = repo.get_dose(dose)
        if existing is not None:
            confirmed_local = to_local(existing.confirmed_at_utc, config.timezone_name)
            reply = (
                f"Toma actual ({dose.label_es}): CONFIRMADA "
                f"a las {confirmed_local.strftime('%H:%M')}."
            )
        else:
            reply = f"Toma actual ({dose.label_es}): PENDIENTE."
    elif command == "/deshacer":
        removed = repo.unconfirm_dose(dose)
        if removed:
            reply = (
                f"Se anuló la confirmación de la {dose.label_es}. "
                "Si aún hay avisos pendientes en esta ventana, volverán en el siguiente horario."
            )
        else:
            reply = f"La toma de la {dose.label_es} no tenía confirmación registrada."
    elif command in {"/start", "/help"}:
        reply = (
            "Bot de recordatorio de medicamento.\n"
            "Comandos disponibles:\n"
            "/tome - Confirma la toma de la ventana actual\n"
            "/estado - Consulta si la toma actual está confirmada\n"
            "/deshacer - Anula la confirmación de la toma actual"
        )
    else:
        reply = "Usa /tome, /estado o /deshacer."

    tg.send_message(chat_id=config.allowed_chat_id, text=reply)


def _get_header_ci(headers: Mapping[str, str], target: str) -> str:
    target_lower = target.lower()
    for key, value in headers.items():
        if key.lower() == target_lower:
            return value
    return ""
