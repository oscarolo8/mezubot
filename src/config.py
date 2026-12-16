"""Carga y validación de configuración desde variables de entorno."""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Mapping
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from src.env_loader import load_env_file


@dataclass(frozen=True)
class AppConfig:
    """Parámetros de ejecución de la Function App."""

    telegram_bot_token: str
    telegram_webhook_secret: str
    allowed_chat_id: int
    timezone_name: str
    table_name: str
    partition_key: str
    storage_connection_string: str | None
    storage_table_uri: str | None
    storage_client_id: str | None = None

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
        chat_id_raw = _require_non_empty(source, "TELEGRAM_ALLOWED_CHAT_ID")
        try:
            allowed_chat_id = int(chat_id_raw)
        except ValueError as exc:
            raise ValueError(
                "TELEGRAM_ALLOWED_CHAT_ID debe ser un entero numérico válido."
            ) from exc

        timezone_name = source.get("APP_TIMEZONE", "").strip() or "America/Mexico_City"
        try:
            ZoneInfo(timezone_name)
        except ZoneInfoNotFoundError as exc:
            raise ValueError(f"Zona horaria inválida en APP_TIMEZONE: {timezone_name}") from exc
        table_name = source.get("TABLE_NAME", "").strip() or "tomas"
        partition_key = source.get("USER_PARTITION_KEY", "").strip() or "usuario1"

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

        if not conn_str and not table_uri:
            raise ValueError(
                "Falta configuración de almacenamiento: define AzureWebJobsStorage "
                "(o STORAGE_CONNECTION_STRING) o AzureWebJobsStorage__tableServiceUri / "
                "AzureWebJobsStorage__accountName."
            )

        return cls(
            telegram_bot_token=token,
            telegram_webhook_secret=secret,
            allowed_chat_id=allowed_chat_id,
            timezone_name=timezone_name,
            table_name=table_name,
            partition_key=partition_key,
            storage_connection_string=conn_str,
            storage_table_uri=table_uri,
            storage_client_id=client_id,
        )


_PLACEHOLDERS = {
    "tu-token-de-botfather",
    "tu-secreto-aleatorio-de-webhook",
    "tu-chat-id-numerico",
}


def _require_non_empty(source: Mapping[str, str], key: str) -> str:
    value = source.get(key, "").strip()
    if not value or value in _PLACEHOLDERS or (value.startswith("<") and value.endswith(">")):
        raise ValueError(f"Falta configurar la variable de entorno obligatoria: {key}")
    return value
