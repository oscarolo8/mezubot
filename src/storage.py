"""Persistencia en Azure Table Storage (usuarios, medicamentos, tomas y sesiones)."""

from __future__ import annotations

import json
from datetime import date, datetime, timezone
from typing import Any, Protocol

from src.config import AppConfig
from src.models import (
    ContactInvite,
    DoseRecord,
    EmergencyContact,
    Medication,
    Session,
    UserProfile,
)

USERS_PARTITION = "usuarios"
ACCESS_REQUESTS_PARTITION = "solicitudes"
INVITES_PARTITION = "invitaciones"
SESSION_ROW = "actual"


class Repository(Protocol):
    """Contrato de acceso a datos; las pruebas usan una implementación en memoria."""

    def get_user(self, chat_id: int) -> UserProfile | None: ...
    def save_user(self, user: UserProfile) -> None: ...
    def has_access_request(self, chat_id: int) -> bool: ...
    def record_access_request(self, chat_id: int, requested_at_utc: datetime) -> None: ...

    def list_medications(self, chat_id: int) -> list[Medication]: ...
    def get_medication(self, chat_id: int, med_id: str) -> Medication | None: ...
    def save_medication(self, med: Medication) -> None: ...
    def delete_medication(self, chat_id: int, med_id: str) -> None: ...

    def get_dose(self, chat_id: int, key: str) -> DoseRecord | None: ...
    def save_dose(self, dose: DoseRecord) -> None: ...
    def list_doses(self, chat_id: int, desde_utc: datetime, hasta_utc: datetime) -> list[DoseRecord]: ...

    def get_session(self, chat_id: int) -> Session | None: ...
    def save_session(self, session: Session) -> None: ...
    def clear_session(self, chat_id: int) -> None: ...

    def list_contacts(self, patient_chat_id: int) -> list[EmergencyContact]: ...
    def get_contact(self, patient_chat_id: int, contact_id: str) -> EmergencyContact | None: ...
    def save_contact(self, contact: EmergencyContact) -> None: ...
    def delete_contact(self, patient_chat_id: int, contact_id: str) -> None: ...

    def get_invite(self, code: str) -> ContactInvite | None: ...
    def save_invite(self, invite: ContactInvite) -> None: ...
    def delete_invite(self, code: str) -> None: ...


# ------------------------------------------------------------- formato de fechas


def format_utc(dt: datetime | None) -> str:
    if dt is None:
        return ""
    utc_dt = dt.astimezone(timezone.utc) if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    return utc_dt.replace(microsecond=0).isoformat().replace("+00:00", "Z")


def parse_utc(value: Any) -> datetime | None:
    if value in (None, ""):
        return None
    if isinstance(value, datetime):
        return value.astimezone(timezone.utc) if value.tzinfo else value.replace(tzinfo=timezone.utc)
    text = str(value).strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    parsed = datetime.fromisoformat(text)
    return parsed.astimezone(timezone.utc) if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def format_local(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%dT%H:%M")


def parse_local(value: str) -> datetime:
    return datetime.strptime(value, "%Y-%m-%dT%H:%M")


def _parse_date(value: Any) -> date | None:
    if value in (None, ""):
        return None
    return date.fromisoformat(str(value))


# ------------------------------------------------------------ mapeo de entidades


def user_to_entity(user: UserProfile) -> dict[str, Any]:
    return {
        "PartitionKey": USERS_PARTITION,
        "RowKey": str(user.chat_id),
        "nombre": user.nombre,
        "zona_horaria": user.zona_horaria,
        "creado_en": format_utc(user.creado_en),
        "saludo_enviado": user.saludo_enviado,
        "idioma": user.idioma,
    }


def user_from_entity(entity: dict[str, Any]) -> UserProfile:
    return UserProfile(
        chat_id=int(entity["RowKey"]),
        nombre=entity.get("nombre", ""),
        zona_horaria=entity.get("zona_horaria", "America/Mexico_City"),
        creado_en=parse_utc(entity.get("creado_en")) or datetime.now(timezone.utc),
        saludo_enviado=bool(entity.get("saludo_enviado", False)),
        idioma=str(entity.get("idioma", "")),
    )


def medication_to_entity(med: Medication) -> dict[str, Any]:
    return {
        "PartitionKey": str(med.chat_id),
        "RowKey": med.med_id,
        "nombre": med.nombre,
        "gramaje": med.gramaje,
        "cantidad": med.cantidad,
        "intervalo_horas": med.intervalo_horas,
        "ancla": format_local(med.ancla),
        "urgente": med.urgente,
        "recordatorio_min": med.recordatorio_min,
        "max_avisos": med.max_avisos,
        "activo": med.activo,
        "fecha_inicio": med.fecha_inicio.isoformat() if med.fecha_inicio else "",
        "fecha_fin": med.fecha_fin.isoformat() if med.fecha_fin else "",
        "creado_en": format_utc(med.creado_en),
    }


def medication_from_entity(entity: dict[str, Any]) -> Medication:
    return Medication(
        chat_id=int(entity["PartitionKey"]),
        med_id=entity["RowKey"],
        nombre=entity["nombre"],
        gramaje=entity.get("gramaje", ""),
        cantidad=entity.get("cantidad", ""),
        intervalo_horas=int(entity["intervalo_horas"]),
        ancla=parse_local(entity["ancla"]),
        urgente=bool(entity.get("urgente", False)),
        recordatorio_min=int(entity.get("recordatorio_min", 90)),
        max_avisos=int(entity.get("max_avisos", 6)),
        activo=bool(entity.get("activo", True)),
        fecha_inicio=_parse_date(entity.get("fecha_inicio")),
        fecha_fin=_parse_date(entity.get("fecha_fin")),
        creado_en=parse_utc(entity.get("creado_en")),
    )


def dose_to_entity(dose: DoseRecord) -> dict[str, Any]:
    return {
        "PartitionKey": str(dose.chat_id),
        "RowKey": dose.key,
        "med_id": dose.med_id,
        "med_nombre": dose.med_nombre,
        "programada_local": format_local(dose.programada_local),
        "programada_utc": format_utc(dose.programada_utc),
        "estado": dose.estado,
        "avisos_enviados": dose.avisos_enviados,
        "ultimo_aviso_en": format_utc(dose.ultimo_aviso_en),
        "confirmada_en": format_utc(dose.confirmada_en),
        "alerta_emergencia_enviada": dose.alerta_emergencia_enviada,
    }


def dose_from_entity(entity: dict[str, Any]) -> DoseRecord:
    return DoseRecord(
        chat_id=int(entity["PartitionKey"]),
        med_id=entity["med_id"],
        med_nombre=entity.get("med_nombre", ""),
        programada_local=parse_local(entity["programada_local"]),
        programada_utc=parse_utc(entity["programada_utc"]) or datetime.now(timezone.utc),
        estado=entity.get("estado", "pendiente"),
        avisos_enviados=int(entity.get("avisos_enviados", 0)),
        ultimo_aviso_en=parse_utc(entity.get("ultimo_aviso_en")),
        confirmada_en=parse_utc(entity.get("confirmada_en")),
        alerta_emergencia_enviada=bool(entity.get("alerta_emergencia_enviada", False)),
    )


def session_to_entity(session: Session) -> dict[str, Any]:
    return {
        "PartitionKey": str(session.chat_id),
        "RowKey": SESSION_ROW,
        "flujo": session.flujo,
        "paso": session.paso,
        "datos": json.dumps(session.datos, ensure_ascii=False),
        "actualizado_en": format_utc(session.actualizado_en),
    }


def session_from_entity(entity: dict[str, Any]) -> Session:
    return Session(
        chat_id=int(entity["PartitionKey"]),
        flujo=entity["flujo"],
        paso=entity["paso"],
        datos=json.loads(entity.get("datos") or "{}"),
        actualizado_en=parse_utc(entity.get("actualizado_en")),
    )


def contact_to_entity(contact: EmergencyContact) -> dict[str, Any]:
    return {
        "PartitionKey": str(contact.patient_chat_id),
        "RowKey": contact.contact_id,
        "contact_chat_id": str(contact.contact_chat_id),
        "nombre": contact.nombre,
        "notificar_retrasos": contact.notificar_retrasos,
        "notificar_reportes": contact.notificar_reportes,
        "activo": contact.activo,
        "idioma": contact.idioma,
        "creado_en": format_utc(contact.creado_en),
    }


def contact_from_entity(entity: dict[str, Any]) -> EmergencyContact:
    return EmergencyContact(
        patient_chat_id=int(entity["PartitionKey"]),
        contact_id=entity["RowKey"],
        contact_chat_id=int(entity["contact_chat_id"]),
        nombre=entity.get("nombre", ""),
        notificar_retrasos=bool(entity.get("notificar_retrasos", True)),
        notificar_reportes=bool(entity.get("notificar_reportes", True)),
        activo=bool(entity.get("activo", False)),
        idioma=str(entity.get("idioma", "es")) or "es",
        creado_en=parse_utc(entity.get("creado_en")),
    )


def invite_to_entity(invite: ContactInvite) -> dict[str, Any]:
    return {
        "PartitionKey": INVITES_PARTITION,
        "RowKey": invite.code,
        "patient_chat_id": str(invite.patient_chat_id),
        "patient_nombre": invite.patient_nombre,
        "expira_en": format_utc(invite.expira_en),
        "creado_en": format_utc(invite.creado_en),
    }


def invite_from_entity(entity: dict[str, Any]) -> ContactInvite:
    return ContactInvite(
        code=entity["RowKey"],
        patient_chat_id=int(entity["patient_chat_id"]),
        patient_nombre=entity.get("patient_nombre", ""),
        expira_en=parse_utc(entity.get("expira_en")) or datetime.now(timezone.utc),
        creado_en=parse_utc(entity.get("creado_en")),
    )


# --------------------------------------------------------- implementación Azure


class TableRepository:
    """Repositorio respaldado por Azure Table Storage (connection string o identidad)."""

    def __init__(self, config: AppConfig) -> None:
        from azure.data.tables import TableServiceClient

        if config.storage_connection_string:
            self._service = TableServiceClient.from_connection_string(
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
            self._service = TableServiceClient(
                endpoint=config.storage_table_uri, credential=credential
            )

        prefix = config.table_prefix
        self._names = {
            "usuarios": f"{prefix}usuarios",
            "medicamentos": f"{prefix}medicamentos",
            "tomas": f"{prefix}tomas",
            "sesiones": f"{prefix}sesiones",
            "contactos": f"{prefix}contactos",
        }
        self._clients: dict[str, Any] = {}

    def _table(self, logical_name: str) -> Any:
        client = self._clients.get(logical_name)
        if client is None:
            name = self._names[logical_name]
            self._service.create_table_if_not_exists(name)
            client = self._service.get_table_client(name)
            self._clients[logical_name] = client
        return client

    def _get(self, table: str, pk: str, rk: str) -> dict[str, Any] | None:
        from azure.core.exceptions import ResourceNotFoundError

        try:
            return dict(self._table(table).get_entity(partition_key=pk, row_key=rk))
        except ResourceNotFoundError:
            return None

    def _delete(self, table: str, pk: str, rk: str) -> None:
        from azure.core.exceptions import ResourceNotFoundError

        try:
            self._table(table).delete_entity(partition_key=pk, row_key=rk)
        except ResourceNotFoundError:
            pass

    def _upsert(self, table: str, entity: dict[str, Any]) -> None:
        from azure.data.tables import UpdateMode

        self._table(table).upsert_entity(entity=entity, mode=UpdateMode.REPLACE)

    # usuarios
    def get_user(self, chat_id: int) -> UserProfile | None:
        entity = self._get("usuarios", USERS_PARTITION, str(chat_id))
        return user_from_entity(entity) if entity else None

    def save_user(self, user: UserProfile) -> None:
        self._upsert("usuarios", user_to_entity(user))

    def has_access_request(self, chat_id: int) -> bool:
        return self._get("usuarios", ACCESS_REQUESTS_PARTITION, str(chat_id)) is not None

    def record_access_request(self, chat_id: int, requested_at_utc: datetime) -> None:
        self._upsert(
            "usuarios",
            {
                "PartitionKey": ACCESS_REQUESTS_PARTITION,
                "RowKey": str(chat_id),
                "solicitado_en": format_utc(requested_at_utc),
            },
        )

    # medicamentos
    def list_medications(self, chat_id: int) -> list[Medication]:
        entities = self._table("medicamentos").query_entities(
            "PartitionKey eq @pk", parameters={"pk": str(chat_id)}
        )
        meds = [medication_from_entity(dict(e)) for e in entities]
        return sorted(meds, key=lambda m: (m.creado_en or datetime.min.replace(tzinfo=timezone.utc), m.med_id))

    def get_medication(self, chat_id: int, med_id: str) -> Medication | None:
        entity = self._get("medicamentos", str(chat_id), med_id)
        return medication_from_entity(entity) if entity else None

    def save_medication(self, med: Medication) -> None:
        self._upsert("medicamentos", medication_to_entity(med))

    def delete_medication(self, chat_id: int, med_id: str) -> None:
        self._delete("medicamentos", str(chat_id), med_id)

    # tomas
    def get_dose(self, chat_id: int, key: str) -> DoseRecord | None:
        entity = self._get("tomas", str(chat_id), key)
        return dose_from_entity(entity) if entity else None

    def save_dose(self, dose: DoseRecord) -> None:
        self._upsert("tomas", dose_to_entity(dose))

    def list_doses(self, chat_id: int, desde_utc: datetime, hasta_utc: datetime) -> list[DoseRecord]:
        entities = self._table("tomas").query_entities(
            "PartitionKey eq @pk and programada_utc ge @desde and programada_utc lt @hasta",
            parameters={
                "pk": str(chat_id),
                "desde": format_utc(desde_utc),
                "hasta": format_utc(hasta_utc),
            },
        )
        return sorted((dose_from_entity(dict(e)) for e in entities), key=lambda d: d.programada_utc)

    # sesiones
    def get_session(self, chat_id: int) -> Session | None:
        entity = self._get("sesiones", str(chat_id), SESSION_ROW)
        return session_from_entity(entity) if entity else None

    def save_session(self, session: Session) -> None:
        self._upsert("sesiones", session_to_entity(session))

    def clear_session(self, chat_id: int) -> None:
        self._delete("sesiones", str(chat_id), SESSION_ROW)

    # contactos e invitaciones
    def list_contacts(self, patient_chat_id: int) -> list[EmergencyContact]:
        entities = self._table("contactos").query_entities(
            "PartitionKey eq @pk", parameters={"pk": str(patient_chat_id)}
        )
        contacts = [contact_from_entity(dict(e)) for e in entities]
        return sorted(
            contacts,
            key=lambda c: (c.creado_en or datetime.min.replace(tzinfo=timezone.utc), c.contact_id),
        )

    def get_contact(self, patient_chat_id: int, contact_id: str) -> EmergencyContact | None:
        entity = self._get("contactos", str(patient_chat_id), contact_id)
        return contact_from_entity(entity) if entity else None

    def save_contact(self, contact: EmergencyContact) -> None:
        self._upsert("contactos", contact_to_entity(contact))

    def delete_contact(self, patient_chat_id: int, contact_id: str) -> None:
        self._delete("contactos", str(patient_chat_id), contact_id)

    def get_invite(self, code: str) -> ContactInvite | None:
        entity = self._get("contactos", INVITES_PARTITION, code)
        return invite_from_entity(entity) if entity else None

    def save_invite(self, invite: ContactInvite) -> None:
        self._upsert("contactos", invite_to_entity(invite))

    def delete_invite(self, code: str) -> None:
        self._delete("contactos", INVITES_PARTITION, code)
