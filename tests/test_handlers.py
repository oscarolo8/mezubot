"""Pruebas unitarias para los casos de uso de recordatorios, comandos y webhook."""

from __future__ import annotations

import json
import unittest
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any
from zoneinfo import ZoneInfo

from src.config import AppConfig
from src.domain import DoseId
from src.handlers import handle_webhook, run_reminder_check
from src.storage import DoseRecord

MX_TZ = ZoneInfo("America/Mexico_City")
SECRET = "secreto-super-seguro"
ALLOWED_CHAT = 123456789


def make_config() -> AppConfig:
    return AppConfig(
        telegram_bot_token="123:ABC",
        telegram_webhook_secret=SECRET,
        allowed_chat_id=ALLOWED_CHAT,
        timezone_name="America/Mexico_City",
        table_name="tomas",
        partition_key="usuario1",
        storage_connection_string="UseDevelopmentStorage=true",
        storage_table_uri=None,
    )


def utc_from_mx(year: int, month: int, day: int, hour: int, minute: int = 0) -> datetime:
    return datetime(year, month, day, hour, minute, tzinfo=MX_TZ).astimezone(timezone.utc)


class InMemoryDoseRepository:
    def __init__(self) -> None:
        self.records: dict[str, DoseRecord] = {}

    def get_dose(self, dose: DoseId) -> DoseRecord | None:
        return self.records.get(dose.row_key)

    def confirm_dose(self, dose: DoseId, confirmed_at_utc: datetime) -> None:
        self.records[dose.row_key] = DoseRecord(
            partition_key="usuario1",
            row_key=dose.row_key,
            confirmed_at_utc=confirmed_at_utc,
        )

    def unconfirm_dose(self, dose: DoseId) -> bool:
        return self.records.pop(dose.row_key, None) is not None


@dataclass
class FakeTelegramMessenger:
    sent_messages: list[dict[str, Any]] = field(default_factory=list)
    callback_answers: list[dict[str, Any]] = field(default_factory=list)
    edited_messages: list[dict[str, Any]] = field(default_factory=list)

    def send_message(
        self,
        chat_id: int,
        text: str,
        reply_markup: dict[str, Any] | None = None,
    ) -> None:
        self.sent_messages.append(
            {"chat_id": chat_id, "text": text, "reply_markup": reply_markup}
        )

    def answer_callback_query(
        self,
        callback_query_id: str,
        text: str | None = None,
    ) -> None:
        self.callback_answers.append({"id": callback_query_id, "text": text})

    def edit_message_text(
        self,
        chat_id: int,
        message_id: int,
        text: str,
        reply_markup: dict[str, Any] | None = None,
    ) -> None:
        self.edited_messages.append(
            {
                "chat_id": chat_id,
                "message_id": message_id,
                "text": text,
                "reply_markup": reply_markup,
            }
        )


class TestHandlers(unittest.TestCase):
    def setUp(self) -> None:
        self.config = make_config()
        self.repo = InMemoryDoseRepository()
        self.tg = FakeTelegramMessenger()

    def _post_update(self, payload: dict[str, Any], now_utc: datetime, secret: str = SECRET) -> tuple[int, str]:
        return handle_webhook(
            headers={"X-Telegram-Bot-Api-Secret-Token": secret},
            body_bytes=json.dumps(payload).encode("utf-8"),
            now_utc=now_utc,
            config=self.config,
            repo=self.repo,
            tg=self.tg,
        )

    def test_tome_at_6_50_prevents_morning_reminders(self) -> None:
        status, _ = self._post_update(
            {"message": {"chat": {"id": ALLOWED_CHAT}, "text": "/tome"}},
            utc_from_mx(2026, 12, 15, 6, 50),
        )
        self.assertEqual(status, 200)
        self.assertIn("2026-12-15_am", self.repo.records)

        # A las 7:00 y 8:30 ya no debe enviar avisos
        self.assertFalse(
            run_reminder_check(utc_from_mx(2026, 12, 15, 7, 0), self.config, self.repo, self.tg)
        )
        self.assertFalse(
            run_reminder_check(utc_from_mx(2026, 12, 15, 8, 30), self.config, self.repo, self.tg)
        )
        # Solo el mensaje de respuesta al comando /tome
        self.assertEqual(len(self.tg.sent_messages), 1)

    def test_unconfirmed_sends_second_reminder_at_8_30(self) -> None:
        sent_1 = run_reminder_check(utc_from_mx(2026, 12, 15, 7, 0), self.config, self.repo, self.tg)
        sent_2 = run_reminder_check(utc_from_mx(2026, 12, 15, 8, 30), self.config, self.repo, self.tg)
        self.assertTrue(sent_1)
        self.assertTrue(sent_2)
        self.assertEqual(len(self.tg.sent_messages), 2)
        self.assertIn("Recordatorio (2/6)", self.tg.sent_messages[1]["text"])
        cb_data = self.tg.sent_messages[1]["reply_markup"]["inline_keyboard"][0][0]["callback_data"]
        self.assertEqual(cb_data, "confirm:2026-12-15_am")

    def test_confirm_at_9_00_stops_further_morning_reminders(self) -> None:
        self._post_update(
            {"message": {"chat": {"id": ALLOWED_CHAT}, "text": "/tome"}},
            utc_from_mx(2026, 12, 15, 9, 0),
        )
        self.assertFalse(
            run_reminder_check(utc_from_mx(2026, 12, 15, 10, 0), self.config, self.repo, self.tg)
        )

    def test_confirm_at_1_00_am_records_previous_day_pm(self) -> None:
        self._post_update(
            {"message": {"chat": {"id": ALLOWED_CHAT}, "text": "/tome"}},
            utc_from_mx(2026, 12, 16, 1, 0),
        )
        self.assertIn("2026-12-15_pm", self.repo.records)
        self.assertNotIn("2026-12-16_am", self.repo.records)

    def test_old_button_confirms_its_own_dose_not_current(self) -> None:
        # Botón de la toma pm del día 15 pulsado durante la ventana am del día 16 (a las 08:00)
        status, _ = self._post_update(
            {
                "callback_query": {
                    "id": "cb-1",
                    "data": "confirm:2026-12-15_pm",
                    "message": {"message_id": 42, "chat": {"id": ALLOWED_CHAT}},
                }
            },
            utc_from_mx(2026, 12, 16, 8, 0),
        )
        self.assertEqual(status, 200)
        self.assertIn("2026-12-15_pm", self.repo.records)
        self.assertNotIn("2026-12-16_am", self.repo.records)
        self.assertEqual(len(self.tg.callback_answers), 1)
        self.assertEqual(len(self.tg.edited_messages), 1)

    def test_deshacer_resumes_reminders_on_next_slot(self) -> None:
        self._post_update(
            {"message": {"chat": {"id": ALLOWED_CHAT}, "text": "/tome"}},
            utc_from_mx(2026, 12, 15, 7, 15),
        )
        self.assertIn("2026-12-15_am", self.repo.records)

        self._post_update(
            {"message": {"chat": {"id": ALLOWED_CHAT}, "text": "/deshacer"}},
            utc_from_mx(2026, 12, 15, 7, 45),
        )
        self.assertNotIn("2026-12-15_am", self.repo.records)

        self.assertTrue(
            run_reminder_check(utc_from_mx(2026, 12, 15, 8, 30), self.config, self.repo, self.tg)
        )

    def test_estado_and_idempotent_double_confirm(self) -> None:
        self._post_update(
            {"message": {"chat": {"id": ALLOWED_CHAT}, "text": "/estado"}},
            utc_from_mx(2026, 12, 15, 7, 10),
        )
        self.assertIn("PENDIENTE", self.tg.sent_messages[-1]["text"])

        self._post_update(
            {"message": {"chat": {"id": ALLOWED_CHAT}, "text": "/tome"}},
            utc_from_mx(2026, 12, 15, 7, 20),
        )
        self._post_update(
            {"message": {"chat": {"id": ALLOWED_CHAT}, "text": "/tome"}},
            utc_from_mx(2026, 12, 15, 7, 25),
        )
        self.assertEqual(len(self.repo.records), 1)
        self.assertIn("ya estaba confirmada", self.tg.sent_messages[-1]["text"])

        self._post_update(
            {"message": {"chat": {"id": ALLOWED_CHAT}, "text": "/estado"}},
            utc_from_mx(2026, 12, 15, 7, 30),
        )
        self.assertIn("CONFIRMADA", self.tg.sent_messages[-1]["text"])

    def test_unauthorized_chat_id_is_ignored_with_200(self) -> None:
        status, _ = self._post_update(
            {"message": {"chat": {"id": 999999999}, "text": "/tome"}},
            utc_from_mx(2026, 12, 15, 7, 15),
        )
        self.assertEqual(status, 200)
        self.assertEqual(len(self.repo.records), 0)
        self.assertEqual(len(self.tg.sent_messages), 0)

    def test_invalid_secret_header_returns_401(self) -> None:
        status, _ = self._post_update(
            {"message": {"chat": {"id": ALLOWED_CHAT}, "text": "/tome"}},
            utc_from_mx(2026, 12, 15, 7, 15),
            secret="wrong-secret",
        )
        self.assertEqual(status, 401)
        self.assertEqual(len(self.repo.records), 0)

    def test_config_supports_managed_identity_env(self) -> None:
        cfg = AppConfig.from_env(
            {
                "TELEGRAM_BOT_TOKEN": "tok",
                "TELEGRAM_WEBHOOK_SECRET": "sec",
                "TELEGRAM_ALLOWED_CHAT_ID": "12345",
                "AzureWebJobsStorage__accountName": "stmedbot",
            }
        )
        self.assertIsNone(cfg.storage_connection_string)
        self.assertEqual(cfg.storage_table_uri, "https://stmedbot.table.core.windows.net")


if __name__ == "__main__":
    unittest.main()
