"""Pruebas de internacionalización (EN/ES), selección obligatoria de idioma y PDF en inglés."""

from __future__ import annotations

import re
import string
import unittest
import zlib
from datetime import datetime, timezone

from fakes import ADMIN, STRANGER, USER_A, BotHarness, make_med, mx
from src.i18n import CHOOSE_LANG_TEXT, STRINGS
from src.models import EmergencyContact, UserProfile
from src.reminders import run_reminders
from src.reports import run_weekly_reports


def _format_fields(template: str) -> set[str]:
    formatter = string.Formatter()
    return {field_name for _, field_name, _, _ in formatter.parse(template) if field_name}


def _extract_pdf_text(pdf_bytes: bytes) -> str:
    chunks: list[bytes] = []
    for match in re.finditer(rb"stream\r?\n(.*?)\r?\nendstream", pdf_bytes, re.S):
        try:
            chunks.append(zlib.decompress(match.group(1)))
        except zlib.error:
            chunks.append(match.group(1))
    return b"\n".join(chunks).decode("latin-1", errors="ignore")


class TestI18nParity(unittest.TestCase):
    def test_translation_keys_and_placeholders_match(self) -> None:
        es_keys = set(STRINGS["es"].keys())
        en_keys = set(STRINGS["en"].keys())
        self.assertEqual(es_keys, en_keys)
        for key in es_keys:
            self.assertEqual(
                _format_fields(STRINGS["es"][key]),
                _format_fields(STRINGS["en"][key]),
                f"Placeholders mismatch for key: {key}",
            )


class TestLanguageOnboardingAndFlows(unittest.TestCase):
    def test_new_authorized_user_command_prompts_language_then_continues(self) -> None:
        b = BotHarness(seed_lang=None)
        n = mx(2026, 12, 21, 10, 0)

        # Enviar /new antes de elegir idioma muestra el selector bilingüe con /new pendiente.
        self.assertEqual(b.text(USER_A, "/new", n), 200)
        self.assertEqual(b.tg.last_text(USER_A), CHOOSE_LANG_TEXT)
        self.assertEqual(
            b.tg.buttons(),
            [("🇲🇽 Español", "lg:es:/new"), ("🇺🇸 English", "lg:en:/new")],
        )

        # Al pulsar English, guarda idioma="en" y arranca inmediatamente el Paso 1/8 en inglés.
        b.press(USER_A, "lg:en:/new", n)
        self.assertEqual(b.repo.get_user(USER_A).idioma, "en")
        self.assertIn("Step 1/8", b.tg.last_text(USER_A))

        # Completar el asistente usando unidades y respuestas en inglés.
        b.text(USER_A, "Ibuprofen", n)
        b.text(USER_A, "400 mg", n)
        b.text(USER_A, "1 tablet", n)
        b.text(USER_A, "8 hours", n)
        b.text(USER_A, "07:00", n)
        b.text(USER_A, "yes", n)
        b.text(USER_A, "30 min", n)
        b.text(USER_A, "3 reminders", n)

        meds = b.repo.list_medications(USER_A)
        self.assertEqual(len(meds), 1)
        med = meds[0]
        self.assertEqual((med.nombre, med.intervalo_horas, med.urgente, med.recordatorio_min, med.max_avisos), ("Ibuprofen", 8, True, 30, 3))
        self.assertIn("Medication registered", b.tg.last_text(USER_A))

    def test_new_authorized_user_lang_command_directly(self) -> None:
        b = BotHarness(seed_lang=None)
        n = mx(2026, 12, 21, 10, 0)

        b.text(USER_A, "/lang", n)
        self.assertEqual(b.tg.buttons(), [("🇲🇽 Español", "lg:es"), ("🇺🇸 English", "lg:en")])
        b.press(USER_A, "lg:en", n)
        self.assertEqual(b.repo.get_user(USER_A).idioma, "en")
        self.assertIn("English", b.tg.edits[-1]["text"])

        # Primer /start saluda en inglés; el segundo se ignora.
        b.text(USER_A, "/start", n)
        self.assertIn("Available commands:", b.tg.last_text(USER_A))
        count_after = len(b.tg.sent)
        b.text(USER_A, "/start", n)
        self.assertEqual(len(b.tg.sent), count_after)

    def test_new_authorized_user_plain_text_prompts_language(self) -> None:
        b = BotHarness(seed_lang=None)
        n = mx(2026, 12, 21, 10, 0)
        b.text(USER_A, "hello", n)
        self.assertEqual(b.tg.last_text(USER_A), CHOOSE_LANG_TEXT)
        self.assertEqual(b.tg.buttons(), [("🇲🇽 Español", "lg:es"), ("🇺🇸 English", "lg:en")])

    def test_english_reminder_contact_alert_and_pdf_report(self) -> None:
        b = BotHarness(seed_lang="en")
        b.repo.save_user(
            UserProfile(
                chat_id=USER_A,
                nombre="Oscar",
                zona_horaria="America/Mexico_City",
                creado_en=mx(2026, 12, 1, 8),
                idioma="es",
            )
        )
        b.repo.save_medication(
            make_med(chat_id=USER_A, nombre="Metformin", urgente=True, max_avisos=2, recordatorio_min=60)
        )

        # Invitación aceptada por contacto cuyo Telegram está en inglés.
        b.press(USER_A, "cnew", mx(2026, 12, 15, 10))
        code = re.search(r"start=inv_([a-f0-9]{12})", b.tg.last_text(USER_A)).group(1)
        b.text(STRANGER, f"/start inv_{code}", mx(2026, 12, 15, 10), language_code="en-US")
        self.assertIn("Request sent to Oscar", b.tg.last_text(STRANGER))
        contact = b.repo.list_contacts(USER_A)[0]
        self.assertEqual(contact.idioma, "en")
        b.press(USER_A, f"ca:{contact.contact_id}", mx(2026, 12, 15, 10))
        self.assertIn("was approved", b.tg.last_text(STRANGER))

        # Recordatorio al paciente (ES) y alerta de emergencia al contacto (EN).
        run_reminders(mx(2026, 12, 16, 7, 0), b.config, b.repo, b.tg)
        self.assertIn("💊 URGENTE - Recordatorio 1/2", b.tg.last_text(USER_A))
        run_reminders(mx(2026, 12, 16, 8, 0), b.config, b.repo, b.tg)
        run_reminders(mx(2026, 12, 16, 8, 35), b.config, b.repo, b.tg)
        self.assertIn("Emergency alert", b.tg.last_text(STRANGER))

        # Reporte semanal: PDF en español para paciente y en inglés para contacto.
        b.tg.documents.clear()
        self.assertEqual(run_weekly_reports(mx(2026, 12, 21, 9, 0), b.config, b.repo, b.tg), 2)
        docs = {d["chat_id"]: d for d in b.tg.documents}
        self.assertIn("Adherencia global", _extract_pdf_text(docs[USER_A]["content"]))
        self.assertTrue(docs[USER_A]["filename"].startswith("reporte_semanal_"))
        self.assertIn("Overall adherence", _extract_pdf_text(docs[STRANGER]["content"]))
        self.assertTrue(docs[STRANGER]["filename"].startswith("weekly_report_"))

    def test_english_user_receives_english_reminder(self) -> None:
        b = BotHarness(seed_lang="en")
        b.repo.save_medication(make_med(chat_id=USER_A, nombre="Vitamin D"))
        run_reminders(mx(2026, 12, 16, 7, 0), b.config, b.repo, b.tg)
        self.assertIn("💊 Reminder 1/5", b.tg.last_text(USER_A))
        self.assertEqual(b.tg.buttons()[0][0], "💊 Taken")

    def test_admin_fresh_user_onboarding(self) -> None:
        b = BotHarness(seed_lang=None)
        n = mx(2026, 12, 21, 10, 0)
        b.text(ADMIN, "/start", n)
        self.assertIn(ADMIN, b.repo.users)
        self.assertEqual(b.tg.last_text(ADMIN), CHOOSE_LANG_TEXT)
        b.press(ADMIN, "lg:en:/start", n)
        self.assertIn("Available commands:", b.tg.last_text(ADMIN))


if __name__ == "__main__":
    unittest.main()
