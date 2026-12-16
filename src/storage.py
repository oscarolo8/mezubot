"""Persistencia de confirmaciones de tomas sobre Azure Table Storage."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Protocol

from src.config import AppConfig
from src.domain import DoseId


@dataclass(frozen=True)
class DoseRecord:
    """Registro almacenado de una toma confirmada."""

    partition_key: str
    row_key: str
    confirmed_at_utc: datetime


class DoseRepository(Protocol):
    """Contrato de acceso a datos para facilitar pruebas sin infraestructura externa."""

    def get_dose(self, dose: DoseId) -> DoseRecord | None:
        """Obtiene el registro de la toma si existe; si está pendiente devuelve `None`."""

    def confirm_dose(self, dose: DoseId, confirmed_at_utc: datetime) -> None:
        """Guarda o actualiza la confirmación de la toma de forma idempotente."""

    def unconfirm_dose(self, dose: DoseId) -> bool:
        """Elimina la confirmación si existía; devuelve `True` si se borró un registro."""


def format_utc_iso(dt: datetime) -> str:
    """Formatea un datetime en UTC ISO-8601 con sufijo `Z`."""
    utc_dt = dt.astimezone(timezone.utc) if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    return utc_dt.replace(microsecond=0).isoformat().replace("+00:00", "Z")


def parse_utc_iso(value: str | datetime) -> datetime:
    """Convierte el campo `confirmada_en` a `datetime` consciente en UTC."""
    if isinstance(value, datetime):
        return value.astimezone(timezone.utc) if value.tzinfo else value.replace(tzinfo=timezone.utc)
    normalized = value.strip()
    if normalized.endswith("Z"):
        normalized = normalized[:-1] + "+00:00"
    parsed = datetime.fromisoformat(normalized)
    return parsed.astimezone(timezone.utc) if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


class TableDoseRepository:
    """Repositorio de confirmaciones respaldado por Azure Table Storage."""

    def __init__(self, config: AppConfig) -> None:
        from azure.data.tables import TableServiceClient

        self._table_name = config.table_name
        self._partition_key = config.partition_key
        self._table_ready = False

        if config.storage_connection_string:
            self._service_client = TableServiceClient.from_connection_string(
                config.storage_connection_string
            )
        else:
            from azure.identity import DefaultAzureCredential

            credential = (
                DefaultAzureCredential(managed_identity_client_id=config.storage_client_id)
                if config.storage_client_id
                else DefaultAzureCredential()
            )
            assert config.storage_table_uri is not None
            self._service_client = TableServiceClient(
                endpoint=config.storage_table_uri,
                credential=credential,
            )

        self._table_client = self._service_client.get_table_client(self._table_name)

    def _ensure_table(self) -> None:
        if not self._table_ready:
            self._service_client.create_table_if_not_exists(self._table_name)
            self._table_ready = True

    def get_dose(self, dose: DoseId) -> DoseRecord | None:
        from azure.core.exceptions import ResourceNotFoundError

        self._ensure_table()
        try:
            entity = self._table_client.get_entity(
                partition_key=self._partition_key,
                row_key=dose.row_key,
            )
        except ResourceNotFoundError:
            return None

        return DoseRecord(
            partition_key=entity["PartitionKey"],
            row_key=entity["RowKey"],
            confirmed_at_utc=parse_utc_iso(entity["confirmada_en"]),
        )

    def confirm_dose(self, dose: DoseId, confirmed_at_utc: datetime) -> None:
        self._ensure_table()
        entity = {
            "PartitionKey": self._partition_key,
            "RowKey": dose.row_key,
            "confirmada_en": format_utc_iso(confirmed_at_utc),
        }
        self._table_client.upsert_entity(entity=entity)

    def unconfirm_dose(self, dose: DoseId) -> bool:
        from azure.core.exceptions import ResourceNotFoundError

        self._ensure_table()
        try:
            self._table_client.delete_entity(
                partition_key=self._partition_key,
                row_key=dose.row_key,
            )
            return True
        except ResourceNotFoundError:
            return False
