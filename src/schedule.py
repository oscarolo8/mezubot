"""Cálculo de horarios de tomas, ventanas de confirmación y recordatorios."""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from src.models import Medication, dose_key

# Margen para absorber que el timer se dispare unos segundos antes de la hora exacta.
TIMER_TOLERANCE = timedelta(seconds=60)


@dataclass(frozen=True)
class DoseSlot:
    """Una toma programada con su ventana de confirmación (horas locales naive)."""

    med_id: str
    programada: datetime
    ventana_inicio: datetime
    ventana_fin: datetime

    @property
    def key(self) -> str:
        return dose_key(self.med_id, self.programada)

    def contains(self, local_now: datetime) -> bool:
        return self.ventana_inicio <= local_now < self.ventana_fin


def to_local_naive(moment: datetime, timezone_name: str) -> datetime:
    """Convierte un instante a hora local de reloj de pared sin zona."""
    aware = moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)
    return aware.astimezone(ZoneInfo(timezone_name)).replace(tzinfo=None)


def local_naive_to_utc(local: datetime, timezone_name: str) -> datetime:
    return local.replace(tzinfo=ZoneInfo(timezone_name)).astimezone(timezone.utc)


def _lead(intervalo: timedelta) -> timedelta:
    """La ventana abre un tercio del intervalo antes de la hora programada."""
    return intervalo / 3


def _slot_from_k(med: Medication, k: int) -> DoseSlot | None:
    intervalo = timedelta(hours=med.intervalo_horas)
    programada = med.ancla + k * intervalo
    if med.fecha_inicio and programada.date() < med.fecha_inicio:
        return None
    if med.fecha_fin and programada.date() > med.fecha_fin:
        return None
    lead = _lead(intervalo)
    return DoseSlot(
        med_id=med.med_id,
        programada=programada,
        ventana_inicio=programada - lead,
        ventana_fin=programada + intervalo - lead,
    )


def _k_for(med: Medication, local_now: datetime) -> int:
    intervalo = timedelta(hours=med.intervalo_horas)
    return math.floor((local_now - med.ancla + _lead(intervalo)) / intervalo)


def current_slot(med: Medication, local_now: datetime) -> DoseSlot | None:
    """Toma cuya ventana contiene `local_now`, o `None` si está fuera del tratamiento."""
    return _slot_from_k(med, _k_for(med, local_now))


def next_slot(med: Medication, local_now: datetime) -> DoseSlot | None:
    """Siguiente toma programada estrictamente después de `local_now`."""
    k = _k_for(med, local_now)
    for candidate in (k, k + 1, k + 2):
        slot = _slot_from_k(med, candidate)
        if slot and slot.programada > local_now:
            return slot
    return None


def slot_at(med: Medication, programada: datetime) -> DoseSlot | None:
    """Reconstruye la toma de una hora programada concreta (por ejemplo, desde un botón)."""
    slot = current_slot(med, programada)
    if slot and slot.programada == programada:
        return slot
    return None


def due_reminder_index(
    slot: DoseSlot,
    local_now: datetime,
    recordatorio_min: int,
    max_avisos: int,
    avisos_enviados: int,
) -> int | None:
    """Devuelve el índice (0 = primer aviso) del recordatorio que toca enviar, o `None`."""
    now = local_now + TIMER_TOLERANCE
    if now < slot.programada or local_now >= slot.ventana_fin:
        return None
    j = int((now - slot.programada) // timedelta(minutes=recordatorio_min))
    if j >= max_avisos or avisos_enviados > j:
        return None
    return j


def reminders_already_due(slot: DoseSlot, local_now: datetime, recordatorio_min: int) -> int:
    """Cantidad de recordatorios cuyo horario ya pasó (para no reenviar tras `/deshacer`)."""
    now = local_now + TIMER_TOLERANCE
    if now < slot.programada:
        return 0
    return int((now - slot.programada) // timedelta(minutes=recordatorio_min)) + 1


def anchor_for(local_now: datetime, hour: int, minute: int) -> datetime:
    """Ancla del horario: la fecha de hoy con la hora de la primera toma."""
    return local_now.replace(hour=hour, minute=minute, second=0, microsecond=0)
