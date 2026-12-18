"""Contexto compartido y operaciones sobre tomas usadas por el webhook y el timer."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime

from src.config import AppConfig
from src.models import ESTADO_CONFIRMADA, ESTADO_PENDIENTE, DoseRecord, Medication, UserProfile, dose_key
from src.schedule import (
    DoseSlot,
    current_slot,
    local_naive_to_utc,
    reminders_already_due,
    slot_at,
    to_local_naive,
)
from src.storage import Repository
from src.telegram import TelegramMessenger

logger = logging.getLogger(__name__)


@dataclass
class Context:
    """Dependencias y reloj de una invocación."""

    config: AppConfig
    repo: Repository
    tg: TelegramMessenger
    now_utc: datetime

    def send(self, chat_id: int, text: str, reply_markup: dict | None = None) -> None:
        self.tg.send_message(chat_id=chat_id, text=text, reply_markup=reply_markup)

    def edit_or_send(self, chat_id: int, message_id: int | None, text: str, reply_markup: dict | None = None) -> None:
        """Edita el mensaje del botón pulsado; si no se puede, envía uno nuevo."""
        if isinstance(message_id, int):
            try:
                self.tg.edit_message_text(chat_id=chat_id, message_id=message_id, text=text, reply_markup=reply_markup)
                return
            except RuntimeError:
                logger.debug("No se pudo editar el mensaje; se envía uno nuevo.")
        self.send(chat_id, text, reply_markup)


def timezone_of(ctx: Context, chat_id: int) -> str:
    user = ctx.repo.get_user(chat_id)
    return user.zona_horaria if user else ctx.config.default_timezone


def ensure_user(ctx: Context, chat_id: int, nombre: str) -> UserProfile:
    """Devuelve el perfil del usuario y lo crea en su primera interacción."""
    user = ctx.repo.get_user(chat_id)
    if user is None:
        user = UserProfile(
            chat_id=chat_id,
            nombre=nombre[:60],
            zona_horaria=ctx.config.default_timezone,
            creado_en=ctx.now_utc,
        )
        ctx.repo.save_user(user)
    return user


def local_now(ctx: Context, user: UserProfile) -> datetime:
    return to_local_naive(ctx.now_utc, user.zona_horaria)


def current_doses(ctx: Context, user: UserProfile) -> list[tuple[Medication, DoseSlot, DoseRecord | None]]:
    """Toma de la ventana actual de cada medicamento activo, con su registro si existe."""
    now_local = local_now(ctx, user)
    result = []
    for med in ctx.repo.list_medications(user.chat_id):
        if not med.activo:
            continue
        slot = current_slot(med, now_local)
        if slot is None:
            continue
        result.append((med, slot, ctx.repo.get_dose(user.chat_id, slot.key)))
    return result


def confirm_dose(
    ctx: Context, user: UserProfile, med_id: str, med_nombre: str, programada: datetime
) -> tuple[bool, DoseRecord]:
    """Confirma una toma de forma idempotente. Devuelve `(ya_estaba_confirmada, registro)`."""
    existing = ctx.repo.get_dose(user.chat_id, dose_key(med_id, programada))
    if existing and existing.confirmada:
        return True, existing
    base = existing or DoseRecord(
        chat_id=user.chat_id,
        med_id=med_id,
        med_nombre=med_nombre,
        programada_local=programada,
        programada_utc=local_naive_to_utc(programada, user.zona_horaria),
    )
    record = base.with_changes(estado=ESTADO_CONFIRMADA, confirmada_en=ctx.now_utc)
    ctx.repo.save_dose(record)
    return False, record


def undo_dose(ctx: Context, user: UserProfile, med: Medication | None, programada: datetime, med_id: str) -> bool:
    """Anula una confirmación. Los avisos se reanudan en el siguiente horario, no de inmediato."""
    existing = ctx.repo.get_dose(user.chat_id, dose_key(med_id, programada))
    if not existing or not existing.confirmada:
        return False
    avisos = existing.avisos_enviados
    if med is not None:
        slot = slot_at(med, programada)
        if slot is not None:
            avisos = max(avisos, reminders_already_due(slot, local_now(ctx, user), med.recordatorio_min))
    ctx.repo.save_dose(
        existing.with_changes(estado=ESTADO_PENDIENTE, confirmada_en=None, avisos_enviados=avisos)
    )
    return True
