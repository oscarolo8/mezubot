"""Dobles de prueba: repositorio en memoria, Telegram simulado y utilidades."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any
from zoneinfo import ZoneInfo

from src.config import AppConfig
from src.handlers import handle_webhook
from src.models import ContactInvite, DoseRecord, EmergencyContact, Medication, Session, UserProfile

MX_TZ = ZoneInfo("America/Mexico_City")
SECRET = "secreto-super-seguro"
USER_A = 111111111
USER_B = 222222222
ADMIN = 999000999
STRANGER = 555555555


def make_config(**overrides: Any) -> AppConfig:
    values: dict[str, Any] = dict(
        telegram_bot_token="123:ABC",
        telegram_webhook_secret=SECRET,
        allowed_chat_ids=frozenset({USER_A, USER_B}),
        admin_chat_id=ADMIN,
        default_timezone="America/Mexico_City",
        table_prefix="",
        storage_connection_string="UseDevelopmentStorage=true",
        storage_table_uri=None,
    )
    values.update(overrides)
    return AppConfig(**values)


def mx(year: int, month: int, day: int, hour: int, minute: int = 0) -> datetime:
    """Instante UTC equivalente a una hora local de Ciudad de México."""
    return datetime(year, month, day, hour, minute, tzinfo=MX_TZ).astimezone(timezone.utc)


def make_med(chat_id: int = USER_A, med_id: str = "aaaaaa", **overrides: Any) -> Medication:
    values: dict[str, Any] = dict(
        chat_id=chat_id,
        med_id=med_id,
        nombre="Metformina",
        gramaje="500 mg",
        cantidad="1 tableta",
        intervalo_horas=12,
        ancla=datetime(2026, 12, 15, 7, 0),
        urgente=False,
        recordatorio_min=90,
        max_avisos=5,
        creado_en=datetime(2026, 12, 15, tzinfo=timezone.utc),
    )
    values.update(overrides)
    return Medication(**values)


class InMemoryRepository:
    def __init__(self) -> None:
        self.users: dict[int, UserProfile] = {}
        self.access_requests: set[int] = set()
        self.meds: dict[tuple[int, str], Medication] = {}
        self.doses: dict[tuple[int, str], DoseRecord] = {}
        self.sessions: dict[int, Session] = {}
        self.contacts: dict[tuple[int, str], EmergencyContact] = {}
        self.invites: dict[str, ContactInvite] = {}

    def get_user(self, chat_id: int) -> UserProfile | None:
        return self.users.get(chat_id)

    def save_user(self, user: UserProfile) -> None:
        self.users[user.chat_id] = user

    def has_access_request(self, chat_id: int) -> bool:
        return chat_id in self.access_requests

    def record_access_request(self, chat_id: int, requested_at_utc: datetime) -> None:
        del requested_at_utc
        self.access_requests.add(chat_id)

    def list_medications(self, chat_id: int) -> list[Medication]:
        return [m for (c, _), m in self.meds.items() if c == chat_id]

    def get_medication(self, chat_id: int, med_id: str) -> Medication | None:
        return self.meds.get((chat_id, med_id))

    def save_medication(self, med: Medication) -> None:
        self.meds[(med.chat_id, med.med_id)] = med

    def delete_medication(self, chat_id: int, med_id: str) -> None:
        self.meds.pop((chat_id, med_id), None)

    def get_dose(self, chat_id: int, key: str) -> DoseRecord | None:
        return self.doses.get((chat_id, key))

    def save_dose(self, dose: DoseRecord) -> None:
        self.doses[(dose.chat_id, dose.key)] = dose

    def list_doses(self, chat_id: int, desde_utc: datetime, hasta_utc: datetime) -> list[DoseRecord]:
        return sorted(
            (d for (c, _), d in self.doses.items() if c == chat_id and desde_utc <= d.programada_utc < hasta_utc),
            key=lambda d: d.programada_utc,
        )

    def get_session(self, chat_id: int) -> Session | None:
        return self.sessions.get(chat_id)

    def save_session(self, session: Session) -> None:
        self.sessions[session.chat_id] = session

    def clear_session(self, chat_id: int) -> None:
        self.sessions.pop(chat_id, None)

    def list_contacts(self, patient_chat_id: int) -> list[EmergencyContact]:
        return [c for (p, _), c in self.contacts.items() if p == patient_chat_id]

    def get_contact(self, patient_chat_id: int, contact_id: str) -> EmergencyContact | None:
        return self.contacts.get((patient_chat_id, contact_id))

    def save_contact(self, contact: EmergencyContact) -> None:
        self.contacts[(contact.patient_chat_id, contact.contact_id)] = contact

    def delete_contact(self, patient_chat_id: int, contact_id: str) -> None:
        self.contacts.pop((patient_chat_id, contact_id), None)

    def get_invite(self, code: str) -> ContactInvite | None:
        return self.invites.get(code)

    def save_invite(self, invite: ContactInvite) -> None:
        self.invites[invite.code] = invite

    def delete_invite(self, code: str) -> None:
        self.invites.pop(code, None)

    def confirmed_keys(self, chat_id: int) -> set[str]:
        return {k for (c, k), d in self.doses.items() if c == chat_id and d.confirmada}


@dataclass
class FakeTelegram:
    sent: list[dict[str, Any]] = field(default_factory=list)
    documents: list[dict[str, Any]] = field(default_factory=list)
    answers: list[dict[str, Any]] = field(default_factory=list)
    edits: list[dict[str, Any]] = field(default_factory=list)
    bot_username: str = "mezubot_test"

    def send_message(self, chat_id: int, text: str, reply_markup: dict[str, Any] | None = None) -> None:
        self.sent.append({"chat_id": chat_id, "text": text, "reply_markup": reply_markup})

    def send_document(
        self, chat_id: int, filename: str, content: bytes, caption: str | None = None
    ) -> None:
        self.documents.append(
            {"chat_id": chat_id, "filename": filename, "content": content, "caption": caption}
        )

    def answer_callback_query(self, callback_query_id: str, text: str | None = None) -> None:
        self.answers.append({"id": callback_query_id, "text": text})

    def edit_message_text(self, chat_id: int, message_id: int, text: str, reply_markup: dict[str, Any] | None = None) -> None:
        self.edits.append({"chat_id": chat_id, "message_id": message_id, "text": text, "reply_markup": reply_markup})

    def get_bot_username(self) -> str | None:
        return self.bot_username

    def last_text(self, chat_id: int | None = None) -> str:
        items = [m for m in self.sent if chat_id is None or m["chat_id"] == chat_id]
        return items[-1]["text"] if items else ""

    def buttons(self, index: int = -1) -> list[tuple[str, str]]:
        markup = self.sent[index]["reply_markup"] or {"inline_keyboard": []}
        return [(b["text"], b["callback_data"]) for row in markup["inline_keyboard"] for b in row]


class BotHarness:
    """Envía actualizaciones simuladas al webhook."""

    def __init__(self, config: AppConfig | None = None, *, seed_lang: str | None = "es") -> None:
        self.config = config or make_config()
        self.repo = InMemoryRepository()
        self.tg = FakeTelegram()
        self._update_id = 0
        if seed_lang is not None:
            seeded_at = datetime(2026, 12, 1, tzinfo=timezone.utc)
            for uid in (USER_A, USER_B, ADMIN):
                self.repo.save_user(
                    UserProfile(
                        chat_id=uid,
                        nombre="Ana",
                        zona_horaria=self.config.default_timezone,
                        creado_en=seeded_at,
                        idioma=seed_lang,
                    )
                )

    def _post(self, payload: dict[str, Any], now_utc: datetime, secret: str = SECRET) -> int:
        self._update_id += 1
        status, _ = handle_webhook(
            headers={"X-Telegram-Bot-Api-Secret-Token": secret},
            body_bytes=json.dumps({"update_id": self._update_id, **payload}).encode(),
            now_utc=now_utc,
            config=self.config,
            repo=self.repo,
            tg=self.tg,
        )
        return status

    def text(
        self,
        chat_id: int,
        text: str,
        now_utc: datetime,
        secret: str = SECRET,
        language_code: str | None = None,
    ) -> int:
        sender: dict[str, Any] = {"id": chat_id, "first_name": "Ana"}
        if language_code is not None:
            sender["language_code"] = language_code
        return self._post(
            {"message": {"message_id": 1, "chat": {"id": chat_id}, "from": sender, "text": text}},
            now_utc,
            secret,
        )

    def press(
        self,
        chat_id: int,
        data: str,
        now_utc: datetime,
        message_id: int = 42,
        reply_markup: dict[str, Any] | None = None,
        text: str = "",
    ) -> int:
        msg: dict[str, Any] = {"message_id": message_id, "chat": {"id": chat_id}}
        if reply_markup is not None:
            msg["reply_markup"] = reply_markup
        if text:
            msg["text"] = text
        return self._post(
            {
                "callback_query": {
                    "id": f"cb-{self._update_id}",
                    "from": {"id": chat_id, "first_name": "Ana"},
                    "data": data,
                    "message": msg,
                }
            },
            now_utc,
        )
