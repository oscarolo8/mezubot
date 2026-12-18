"""Función del timer: decide qué recordatorios enviar a cada usuario autorizado."""

from __future__ import annotations

import logging
from datetime import datetime

from src import views
from src.config import AppConfig
from src.models import DoseRecord, Medication
from src.schedule import (
    TIMER_TOLERANCE,
    current_slot,
    due_reminder_index,
    local_naive_to_utc,
    to_local_naive,
)
from src.storage import Repository
from src.telegram import TelegramMessenger

logger = logging.getLogger(__name__)


def run_reminders(now_utc: datetime, config: AppConfig, repo: Repository, tg: TelegramMessenger) -> int:
    """Revisa a todos los usuarios autorizados y devuelve cuántos avisos se enviaron."""
    sent = 0
    for chat_id in config.all_user_ids:
        try:
            sent += _process_user(chat_id, now_utc, config, repo, tg)
        except Exception:  # noqa: BLE001 - un usuario con error no debe bloquear a los demás.
            logger.exception("Error al procesar recordatorios de un usuario.")
    return sent


def _process_user(chat_id: int, now_utc: datetime, config: AppConfig, repo: Repository, tg: TelegramMessenger) -> int:
    user = repo.get_user(chat_id)
    tz = user.zona_horaria if user else config.default_timezone
    local_now = to_local_naive(now_utc, tz)
    sent = 0
    for med in repo.list_medications(chat_id):
        if med.activo and _process_medication(chat_id, tz, med, local_now, now_utc, repo, tg):
            sent += 1
    return sent


def _process_medication(
    chat_id: int,
    tz: str,
    med: Medication,
    local_now: datetime,
    now_utc: datetime,
    repo: Repository,
    tg: TelegramMessenger,
) -> bool:
    slot = current_slot(med, local_now)
    if slot is None or local_now + TIMER_TOLERANCE < slot.programada:
        return False  # Aún no es hora: no hace falta leer la tabla de tomas.

    record = repo.get_dose(chat_id, slot.key)
    if record and record.confirmada:
        return False

    j = due_reminder_index(
        slot, local_now, med.recordatorio_min, med.max_avisos, record.avisos_enviados if record else 0
    )
    if j is None:
        return False

    tg.send_message(
        chat_id=chat_id,
        text=views.reminder_text(med, slot, j + 1),
        reply_markup=views.confirm_dose_keyboard(med.med_id, slot),
    )
    base = record or DoseRecord(
        chat_id=chat_id,
        med_id=med.med_id,
        med_nombre=med.nombre,
        programada_local=slot.programada,
        programada_utc=local_naive_to_utc(slot.programada, tz),
    )
    repo.save_dose(base.with_changes(avisos_enviados=j + 1, ultimo_aviso_en=now_utc))
    logger.info("Aviso %s/%s enviado (toma %s).", j + 1, med.max_avisos, slot.key)

    # Punto de extensión (contactos de emergencia): si med.urgente y j + 1 == med.max_avisos,
    # aquí se notificará a los contactos con `notificar_retrasos`.
    return True
