"""Reglas de negocio para ventanas de tomas y horarios de recordatorios."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from typing import Literal
from zoneinfo import ZoneInfo

Period = Literal["am", "pm"]

SHIFT_HOURS = 3
AM_SHIFTED_START_HOUR = 4   # 07:00 local - 3h = 04:00
PM_SHIFTED_START_HOUR = 16  # 19:00 local - 3h = 16:00
REMINDER_INTERVAL_MINUTES = 90
MAX_REMINDER_MINUTES = 450  # 6 avisos: 0, 90, 180, 270, 360, 450

_ROW_KEY_PATTERN = re.compile(r"^(\d{4}-\d{2}-\d{2})_(am|pm)$")


@dataclass(frozen=True)
class DoseId:
    """Identificador único de una toma diaria (`YYYY-MM-DD_am` o `YYYY-MM-DD_pm`)."""

    date_str: str
    period: Period

    @property
    def row_key(self) -> str:
        """Devuelve la llave de fila usada en Azure Table Storage."""
        return f"{self.date_str}_{self.period}"

    @property
    def label_es(self) -> str:
        """Descripción legible en español para mensajes de Telegram."""
        if self.period == "am":
            return f"mañana ({self.date_str}, 7:00 a.m.)"
        return f"noche ({self.date_str}, 7:00 p.m.)"

    @classmethod
    def parse(cls, row_key: str) -> DoseId | None:
        """Valida y convierte un `RowKey` en `DoseId`, o devuelve `None` si es inválido."""
        match = _ROW_KEY_PATTERN.match(row_key.strip())
        if not match:
            return None
        date_part, period = match.group(1), match.group(2)
        try:
            date.fromisoformat(date_part)
        except ValueError:
            return None
        return cls(date_str=date_part, period=period)  # type: ignore[arg-type]


def to_local(dt: datetime, timezone_name: str) -> datetime:
    """Convierte un `datetime` a la zona horaria indicada (asume UTC si es naive)."""
    aware = dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)
    return aware.astimezone(ZoneInfo(timezone_name))


def _shifted_wall_clock(local_dt: datetime) -> datetime:
    """Resta 3 horas a la hora local como reloj de pared para unificar el cruce de medianoche."""
    return local_dt.replace(tzinfo=None) - timedelta(hours=SHIFT_HOURS)


def identify_dose(local_dt: datetime) -> DoseId:
    """Determina a qué toma (`am` o `pm` y fecha) pertenece una hora local."""
    shifted = _shifted_wall_clock(local_dt)
    period: Period = "am" if shifted.hour < 12 else "pm"
    return DoseId(date_str=shifted.date().isoformat(), period=period)


def minutes_since_reminder_start(local_dt: datetime) -> int:
    """Calcula minutos desde el inicio de avisos (7:00 o 19:00), redondeando a 30 min."""
    shifted = _shifted_wall_clock(local_dt)
    start_hour = AM_SHIFTED_START_HOUR if shifted.hour < 12 else PM_SHIFTED_START_HOUR
    start_dt = shifted.replace(hour=start_hour, minute=0, second=0, microsecond=0)
    elapsed_seconds = (shifted - start_dt).total_seconds()
    return int(round(elapsed_seconds / 1800) * 30)


def reminder_slot_number(local_dt: datetime) -> int | None:
    """Devuelve el número de aviso (1..6) si corresponde enviar recordatorio; si no, `None`."""
    mins = minutes_since_reminder_start(local_dt)
    if 0 <= mins <= MAX_REMINDER_MINUTES and mins % REMINDER_INTERVAL_MINUTES == 0:
        return (mins // REMINDER_INTERVAL_MINUTES) + 1
    return None


def should_send_reminder(local_dt: datetime) -> bool:
    """Indica si en esta hora local corresponde disparar un aviso de recordatorio."""
    return reminder_slot_number(local_dt) is not None
