"""Entidades del dominio y validación de los datos capturados en el bot."""

from __future__ import annotations

import re
import secrets
from dataclasses import dataclass, field, replace
from datetime import date, datetime
from typing import Any

from src.i18n import t

MAX_MEDICATIONS_PER_USER = 20
MAX_REMINDERS_PER_DOSE = 5
MAX_CONTACTS_PER_USER = 3

ESTADO_PENDIENTE = "pendiente"
ESTADO_CONFIRMADA = "confirmada"


@dataclass(frozen=True)
class UserProfile:
    """Usuario autorizado del bot."""

    chat_id: int
    nombre: str
    zona_horaria: str
    creado_en: datetime
    saludo_enviado: bool = False
    idioma: str = ""  # "" = aún no elegido; "es" o "en" tras seleccionarlo.

    def with_changes(self, **changes: Any) -> UserProfile:
        return replace(self, **changes)


@dataclass(frozen=True)
class Medication:
    """Medicamento registrado por un usuario."""

    chat_id: int
    med_id: str
    nombre: str
    gramaje: str
    cantidad: str
    intervalo_horas: int
    ancla: datetime  # Fecha y hora local (naive) de referencia del horario.
    urgente: bool = False
    recordatorio_min: int = 90
    max_avisos: int = MAX_REMINDERS_PER_DOSE
    activo: bool = True
    fecha_inicio: date | None = None  # Tomas temporales (futuro).
    fecha_fin: date | None = None
    creado_en: datetime | None = None

    @property
    def hora_inicio(self) -> str:
        return self.ancla.strftime("%H:%M")

    def with_changes(self, **changes: Any) -> Medication:
        return replace(self, **changes)


@dataclass(frozen=True)
class DoseRecord:
    """Actividad registrada para una toma concreta (avisos o confirmación)."""

    chat_id: int
    med_id: str
    med_nombre: str
    programada_local: datetime  # naive, hora local del usuario
    programada_utc: datetime
    estado: str = ESTADO_PENDIENTE
    avisos_enviados: int = 0
    ultimo_aviso_en: datetime | None = None
    confirmada_en: datetime | None = None
    alerta_emergencia_enviada: bool = False

    @property
    def key(self) -> str:
        return dose_key(self.med_id, self.programada_local)

    @property
    def confirmada(self) -> bool:
        return self.estado == ESTADO_CONFIRMADA

    def with_changes(self, **changes: Any) -> DoseRecord:
        return replace(self, **changes)


@dataclass(frozen=True)
class Session:
    """Estado de un asistente de conversación en curso."""

    chat_id: int
    flujo: str
    paso: str
    datos: dict[str, Any] = field(default_factory=dict)
    actualizado_en: datetime | None = None


@dataclass(frozen=True)
class EmergencyContact:
    """Contacto de emergencia vinculado a un paciente."""

    patient_chat_id: int
    contact_id: str
    contact_chat_id: int
    nombre: str
    notificar_retrasos: bool = True
    notificar_reportes: bool = True
    activo: bool = False  # Queda activo cuando el paciente aprueba la vinculación.
    idioma: str = "es"
    creado_en: datetime | None = None

    def with_changes(self, **changes: Any) -> EmergencyContact:
        return replace(self, **changes)


@dataclass(frozen=True)
class ContactInvite:
    """Invitación temporal de un solo uso para vincular un contacto de emergencia."""

    code: str
    patient_chat_id: int
    patient_nombre: str
    expira_en: datetime
    creado_en: datetime | None = None


# --------------------------------------------------------------------------- llaves

_DOSE_KEY_RE = re.compile(r"^([a-f0-9]{6})_(\d{12})$")
_MED_ID_RE = re.compile(r"^[a-f0-9]{6}$")
_INVITE_CODE_RE = re.compile(r"^[a-f0-9]{12}$")


def new_med_id() -> str:
    return secrets.token_hex(3)


def new_invite_code() -> str:
    return secrets.token_hex(6)


def is_valid_invite_code(value: str) -> bool:
    return bool(_INVITE_CODE_RE.match(value))


def is_valid_med_id(value: str) -> bool:
    return bool(_MED_ID_RE.match(value))


def slot_code(programada_local: datetime) -> str:
    return programada_local.strftime("%Y%m%d%H%M")


def dose_key(med_id: str, programada_local: datetime) -> str:
    return f"{med_id}_{slot_code(programada_local)}"


def parse_slot_code(code: str) -> datetime | None:
    try:
        return datetime.strptime(code, "%Y%m%d%H%M")
    except ValueError:
        return None


def parse_dose_key(key: str) -> tuple[str, datetime] | None:
    match = _DOSE_KEY_RE.match(key)
    if not match:
        return None
    programada = parse_slot_code(match.group(2))
    if programada is None:
        return None
    return match.group(1), programada


# ---------------------------------------------------------------------- validación


class ValidationError(ValueError):
    """Dato capturado inválido; el mensaje se muestra tal cual al usuario."""


def parse_text_field(value: str, label_key: str, max_len: int, lang: str = "es") -> str:
    text = " ".join(value.split())
    label = t(lang, label_key)
    if not text:
        raise ValidationError(t(lang, "val_empty", label=label))
    if len(text) > max_len:
        raise ValidationError(t(lang, "val_maxlen", label=label, max_len=max_len))
    return text


def parse_nombre(value: str, lang: str = "es") -> str:
    return parse_text_field(value, "lbl_nombre", 40, lang)


def parse_gramaje(value: str, lang: str = "es") -> str:
    return parse_text_field(value, "lbl_gramaje", 30, lang)


def parse_cantidad(value: str, lang: str = "es") -> str:
    return parse_text_field(value, "lbl_cantidad", 30, lang)


def _parse_int(
    value: str,
    label_key: str,
    minimum: int,
    maximum: int,
    suffixes: tuple[str, ...],
    lang: str = "es",
) -> int:
    text = value.strip().lower()
    for suffix in suffixes:
        if text.endswith(suffix):
            text = text[: -len(suffix)].strip()
            break
    label = t(lang, label_key)
    if not text.isdigit():
        raise ValidationError(t(lang, "val_int_range", label=label, min=minimum, max=maximum))
    number = int(text)
    if not minimum <= number <= maximum:
        raise ValidationError(t(lang, "val_between", label=label, min=minimum, max=maximum))
    return number


def parse_intervalo_horas(value: str, lang: str = "es") -> int:
    return _parse_int(
        value,
        "lbl_intervalo",
        1,
        72,
        ("horas", "hora", "hours", "hour", "hrs", "hr", "h"),
        lang,
    )


def parse_recordatorio_min(value: str, lang: str = "es") -> int:
    minutes = _parse_int(
        value,
        "lbl_recordatorio",
        15,
        240,
        ("minutos", "minuto", "minutes", "minute", "mins", "min", "m"),
        lang,
    )
    if minutes % 5:
        raise ValidationError(t(lang, "val_rem_mult5"))
    return minutes


def parse_max_avisos(value: str, lang: str = "es") -> int:
    return _parse_int(
        value,
        "lbl_avisos",
        1,
        MAX_REMINDERS_PER_DOSE,
        ("recordatorios", "recordatorio", "reminders", "reminder", "avisos", "aviso"),
        lang,
    )


_HORA_RE = re.compile(r"^(\d{1,2})(?:[:.](\d{2}))?\s*(?:h|hrs)?$")


def parse_hora(value: str, lang: str = "es") -> tuple[int, int]:
    match = _HORA_RE.match(value.strip().lower())
    if not match:
        raise ValidationError(t(lang, "val_hour_fmt"))
    hour = int(match.group(1))
    minute = int(match.group(2) or 0)
    if hour > 23 or minute > 59:
        raise ValidationError(t(lang, "val_hour_invalid"))
    return hour, minute


def parse_bool(value: str, lang: str = "es") -> bool:
    text = value.strip().lower()
    if text in {"si", "sí", "s", "yes", "y", "1", "true"}:
        return True
    if text in {"no", "n", "0", "false"}:
        return False
    raise ValidationError(t(lang, "val_bool"))
