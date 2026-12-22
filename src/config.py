"""Carga y validación de configuración desde `.env` y variables de entorno."""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Mapping
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from src.env_loader import load_env_file

_PLACEHOLDERS = {
    "tu-token-de-botfather",
    "tu-secreto-aleatorio-de-webhook",
    "tu-chat-id-numerico",
}


@dataclass(frozen=True)
class AppConfig:
    """Parámetros de ejecución de la Function App."""

    telegram_bot_token: str
    telegram_webhook_secret: str
    allowed_chat_ids: frozenset[int]
    admin_chat_id: int | None
    default_timezone: str
    table_prefix: str
    storage_connection_string: str | None
    storage_table_uri: str | None
    storage_client_id: str | None = None
    bot_username: str | None = None

    def is_allowed(self, chat_id: object) -> bool:
        """Indica si un `chat_id` tiene acceso al bot (el administrador siempre lo tiene)."""
        if not isinstance(chat_id, int) or isinstance(chat_id, bool):
            return False
        return chat_id in self.allowed_chat_ids or chat_id == self.admin_chat_id

    @property
    def all_user_ids(self) -> list[int]:
        """Usuarios a los que el timer revisa recordatorios, en orden estable."""
        ids = set(self.allowed_chat_ids)
        if self.admin_chat_id is not None:
            ids.add(self.admin_chat_id)
        return sorted(ids)

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> AppConfig:
        """Construye la configuración desde `.env` (en local) y variables de entorno."""
        if env is None:
            load_env_file()
            source: Mapping[str, str] = os.environ
        else:
            source = env

        token = _require_non_empty(source, "TELEGRAM_BOT_TOKEN")
        secret = _require_non_empty(source, "TELEGRAM_WEBHOOK_SECRET")

        raw_ids = source.get("TELEGRAM_ALLOWED_CHAT_IDS", "").strip()
        if not raw_ids:
            # Compatibilidad con la versión 1 (un solo usuario).
            raw_ids = source.get("TELEGRAM_ALLOWED_CHAT_ID", "").strip()
        allowed_chat_ids = parse_chat_id_list(raw_ids)

        admin_raw = source.get("TELEGRAM_ADMIN_CHAT_ID", "").strip()
        admin_chat_id = (
            _parse_chat_id(admin_raw, "TELEGRAM_ADMIN_CHAT_ID")
            if admin_raw and admin_raw not in _PLACEHOLDERS
            else None
        )

        if not allowed_chat_ids and admin_chat_id is None:
            raise ValueError(
                "Define al menos un usuario en TELEGRAM_ALLOWED_CHAT_IDS o TELEGRAM_ADMIN_CHAT_ID."
            )

        timezone_name = source.get("APP_TIMEZONE", "").strip() or "America/Mexico_City"
        validate_timezone(timezone_name)

        table_prefix = source.get("TABLE_PREFIX", "").strip()
        if table_prefix and not table_prefix.isalnum():
            raise ValueError("TABLE_PREFIX solo puede contener letras y números.")

        conn_str = (
            source.get("STORAGE_CONNECTION_STRING", "").strip()
            or source.get("AzureWebJobsStorage", "").strip()
            or None
        )

        table_uri = source.get("AzureWebJobsStorage__tableServiceUri", "").strip() or None
        if not table_uri:
            account_name = source.get("AzureWebJobsStorage__accountName", "").strip()
            if account_name:
                table_uri = f"https://{account_name}.table.core.windows.net"

        client_id = source.get("AzureWebJobsStorage__clientId", "").strip() or None
        bot_username = source.get("TELEGRAM_BOT_USERNAME", "").strip().lstrip("@") or None

        if not conn_str and not table_uri:
            raise ValueError(
                "Falta configuración de almacenamiento: define AzureWebJobsStorage "
                "(o STORAGE_CONNECTION_STRING) o AzureWebJobsStorage__tableServiceUri / "
                "AzureWebJobsStorage__accountName."
            )

        return cls(
            telegram_bot_token=token,
            telegram_webhook_secret=secret,
            allowed_chat_ids=allowed_chat_ids,
            admin_chat_id=admin_chat_id,
            default_timezone=timezone_name,
            table_prefix=table_prefix,
            storage_connection_string=conn_str,
            storage_table_uri=table_uri,
            storage_client_id=client_id,
            bot_username=bot_username,
        )


def parse_chat_id_list(raw: str) -> frozenset[int]:
    """Convierte `"111, 222;333"` en un conjunto de enteros, validando cada elemento."""
    ids: set[int] = set()
    for part in raw.replace(";", ",").split(","):
        item = part.strip()
        if not item or item in _PLACEHOLDERS:
            continue
        ids.add(_parse_chat_id(item, "TELEGRAM_ALLOWED_CHAT_IDS"))
    return frozenset(ids)


def validate_timezone(name: str) -> None:
    """Lanza `ValueError` si la zona horaria no existe."""
    try:
        ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError) as exc:
        raise ValueError(f"Zona horaria inválida: {name}") from exc


def _parse_chat_id(value: str, key: str) -> int:
    try:
        return int(value)
    except ValueError as exc:
        raise ValueError(f"{key} contiene un chat_id no numérico: {value!r}") from exc


def _require_non_empty(source: Mapping[str, str], key: str) -> str:
    value = source.get(key, "").strip()
    if not value or value in _PLACEHOLDERS or (value.startswith("<") and value.endswith(">")):
        raise ValueError(f"Falta configurar la variable de entorno obligatoria: {key}")
    return value
