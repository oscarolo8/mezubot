"""Función del timer: recordatorios agrupados y alertas a contactos de emergencia."""

from __future__ import annotations

import logging
from datetime import datetime, timedelta

from src import views
from src.config import AppConfig
from src.models import DoseRecord, Medication
from src.schedule import (
    TIMER_TOLERANCE,
    DoseSlot,
    current_slot,
    due_reminder_index,
    local_naive_to_utc,
    to_local_naive,
)
from src.storage import Repository
from src.telegram import TelegramMessenger

logger = logging.getLogger(__name__)

# Margen tras el último recordatorio de una toma urgente antes de avisar a contactos.
EMERGENCY_GRACE = timedelta(minutes=30)


def run_reminders(now_utc: datetime, config: AppConfig, repo: Repository, tg: TelegramMessenger) -> int:
    """Revisa a todos los usuarios autorizados y devuelve cuántos mensajes de aviso se enviaron."""
    sent = 0
    for chat_id in config.all_user_ids:
        try:
            sent += _process_user(chat_id, now_utc, config, repo, tg)
        except Exception:  # noqa: BLE001 - un usuario con error no debe bloquear a los demás.
            logger.exception("Error al procesar recordatorios de un usuario.")
    return sent


def _process_user(
    chat_id: int,
    now_utc: datetime,
    config: AppConfig,
    repo: Repository,
    tg: TelegramMessenger,
) -> int:
    user = repo.get_user(chat_id)
    tz = user.zona_horaria if user else config.default_timezone
    user_lang = (user.idioma if user else "") or "es"
    patient_name = user.nombre if user else ""
    local_now = to_local_naive(now_utc, tz)

    due_items: list[tuple[Medication, DoseSlot, int, DoseRecord | None]] = []

    for med in repo.list_medications(chat_id):
        if not med.activo:
            continue
        slot = current_slot(med, local_now)
        if slot is None or local_now + TIMER_TOLERANCE < slot.programada:
            continue

        record = repo.get_dose(chat_id, slot.key)
        if record and record.confirmada:
            continue

        j = due_reminder_index(
            slot,
            local_now,
            med.recordatorio_min,
            med.max_avisos,
            record.avisos_enviados if record else 0,
        )
        if j is not None:
            due_items.append((med, slot, j, record))
        elif med.urgente and record is not None:
            _maybe_notify_emergency(chat_id, patient_name, med, slot, record, now_utc, repo, tg)

    if not due_items:
        return 0

    if len(due_items) == 1:
        med, slot, j, _ = due_items[0]
        tg.send_message(
            chat_id=chat_id,
            text=views.reminder_text(med, slot, j + 1, user_lang),
            reply_markup=views.confirm_dose_keyboard(med.med_id, slot, user_lang),
        )
    else:
        view_items = [(med, slot, j + 1) for med, slot, j, _ in due_items]
        tg.send_message(
            chat_id=chat_id,
            text=views.grouped_reminder_text(view_items, user_lang),
            reply_markup=views.grouped_reminder_keyboard(view_items, user_lang),
        )

    for med, slot, j, record in due_items:
        base = record or DoseRecord(
            chat_id=chat_id,
            med_id=med.med_id,
            med_nombre=med.nombre,
            programada_local=slot.programada,
            programada_utc=local_naive_to_utc(slot.programada, tz),
        )
        repo.save_dose(base.with_changes(avisos_enviados=j + 1, ultimo_aviso_en=now_utc))
        logger.info("Aviso %s/%s enviado (toma %s).", j + 1, med.max_avisos, slot.key)

    return 1


def _maybe_notify_emergency(
    patient_chat_id: int,
    patient_name: str,
    med: Medication,
    slot: DoseSlot,
    record: DoseRecord,
    now_utc: datetime,
    repo: Repository,
    tg: TelegramMessenger,
) -> None:
    """Envía alerta de omisión a contactos activos tras agotarse los recordatorios y el margen."""
    if record.alerta_emergencia_enviada or record.avisos_enviados < med.max_avisos:
        return
    if record.ultimo_aviso_en is None or now_utc - record.ultimo_aviso_en < EMERGENCY_GRACE:
        return

    contacts = [
        c for c in repo.list_contacts(patient_chat_id) if c.activo and c.notificar_retrasos
    ]
    if not contacts:
        return

    sent_any = False
    for contact in contacts:
        alert_text = views.emergency_alert_text(patient_name, med, slot, contact.idioma)
        try:
            tg.send_message(chat_id=contact.contact_chat_id, text=alert_text)
            sent_any = True
        except Exception:  # noqa: BLE001 - un contacto que bloqueó el bot no detiene a los demás.
            logger.warning("No se pudo enviar alerta de emergencia al contacto %s.", contact.contact_id)

    if sent_any:
        repo.save_dose(record.with_changes(alerta_emergencia_enviada=True))
