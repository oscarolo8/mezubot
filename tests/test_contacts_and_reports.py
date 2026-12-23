"""Pruebas de contactos de emergencia (Propuesta 1), botones agrupados y reportes PDF."""

from __future__ import annotations

import re
import unittest
from datetime import datetime, timedelta, timezone

from fakes import STRANGER, USER_A, USER_B, BotHarness, make_med, mx
from src.models import ContactInvite, EmergencyContact, UserProfile
from src.reminders import run_reminders
from src.reports import run_weekly_reports
from src.storage import (
    contact_from_entity,
    contact_to_entity,
    invite_from_entity,
    invite_to_entity,
)


class TestEmergencyContactsFlow(unittest.TestCase):
    def setUp(self) -> None:
        self.bot = BotHarness()
        self.now = mx(2026, 12, 21, 10, 0)
        self.bot.repo.save_user(
            UserProfile(chat_id=USER_A, nombre="Oscar", zona_horaria="America/Mexico_City", creado_en=self.now)
        )

    def _create_invite_code(self) -> str:
        self.bot.press(USER_A, "cnew", self.now)
        msg = self.bot.tg.last_text(USER_A)
        match = re.search(r"start=inv_([a-f0-9]{12})", msg)
        self.assertIsNotNone(match, msg)
        return match.group(1)

    def test_invite_approval_role_isolation_and_preferences(self) -> None:
        b, n = self.bot, self.now
        code = self._create_invite_code()

        # Un extraño (familiar) abre el enlace profundo `/start inv_<código>`.
        b.text(STRANGER, f"/start inv_{code}", n)
        contacts = b.repo.list_contacts(USER_A)
        self.assertEqual(len(contacts), 1)
        contact = contacts[0]
        self.assertFalse(contact.activo)
        self.assertEqual(contact.contact_chat_id, STRANGER)

        # El código es de un solo uso: reutilizarlo falla.
        b.text(USER_B, f"/start inv_{code}", n)
        self.assertIn("ya fue usado", b.tg.last_text(USER_B))
        self.assertEqual(len(b.repo.list_contacts(USER_A)), 1)

        # El paciente aprueba al contacto desde el botón de confirmación.
        b.press(USER_A, f"ca:{contact.contact_id}", n)
        approved = b.repo.get_contact(USER_A, contact.contact_id)
        self.assertTrue(approved.activo)
        self.assertIn("aprobada", b.tg.last_text(STRANGER))

        # Aislamiento de rol: el contacto NO adquiere permisos de paciente.
        sent_before = len(b.tg.sent)
        b.text(STRANGER, "/nuevo", n)
        self.assertEqual(len(b.tg.sent), sent_before)

        # El paciente puede alternar preferencias y eliminar al contacto.
        b.press(USER_A, f"ctd:{contact.contact_id}", n)
        self.assertFalse(b.repo.get_contact(USER_A, contact.contact_id).notificar_retrasos)
        b.press(USER_A, f"ctr:{contact.contact_id}", n)
        self.assertFalse(b.repo.get_contact(USER_A, contact.contact_id).notificar_reportes)
        b.press(USER_A, f"cdy:{contact.contact_id}", n)
        self.assertEqual(b.repo.list_contacts(USER_A), [])

    def test_expired_and_self_invite_are_rejected(self) -> None:
        b, n = self.bot, self.now
        code = self._create_invite_code()
        b.text(USER_A, f"/start inv_{code}", n)
        self.assertIn("ti mismo", b.tg.last_text(USER_A))
        self.assertEqual(b.repo.list_contacts(USER_A), [])

        code2 = self._create_invite_code()
        b.text(STRANGER, f"/start inv_{code2}", n + timedelta(hours=25))
        self.assertIn("caducó", b.tg.last_text(STRANGER))
        self.assertEqual(b.repo.list_contacts(USER_A), [])

    def test_stranger_invalid_or_unknown_invite_is_silently_ignored(self) -> None:
        b, n = self.bot, self.now
        sent_before = len(b.tg.sent)
        self.assertEqual(b.text(STRANGER, "/start inv_nohex!", n), 200)
        self.assertEqual(b.text(STRANGER, "/start inv_000000000000", n), 200)
        self.assertEqual(len(b.tg.sent), sent_before)

    def test_emergency_alert_fires_once_after_grace_and_survives_blocked_contact(self) -> None:
        b = self.bot
        b.repo.save_medication(make_med(urgente=True, max_avisos=2, recordatorio_min=60))
        b.repo.save_contact(
            EmergencyContact(
                patient_chat_id=USER_A,
                contact_id="c11111",
                contact_chat_id=7001,
                nombre="Bloqueado",
                activo=True,
            )
        )
        b.repo.save_contact(
            EmergencyContact(
                patient_chat_id=USER_A,
                contact_id="c22222",
                contact_chat_id=7002,
                nombre="Mamá",
                activo=True,
            )
        )

        # Aviso 1 (07:00) y Aviso 2 (08:00)
        self.assertEqual(run_reminders(mx(2026, 12, 16, 7, 0), b.config, b.repo, b.tg), 1)
        self.assertEqual(run_reminders(mx(2026, 12, 16, 8, 0), b.config, b.repo, b.tg), 1)
        # 15 min después (08:15): aún dentro del margen de gracia de 30 min -> sin alerta.
        run_reminders(mx(2026, 12, 16, 8, 15), b.config, b.repo, b.tg)
        self.assertEqual(b.tg.last_text(7002), "")

        # Simula que el contacto 7001 bloqueó el bot (HTTP 403); 7002 sí debe recibir alerta.
        orig_send = b.tg.send_message

        def flaky(chat_id, text, reply_markup=None):
            if chat_id == 7001:
                raise RuntimeError("Telegram API sendMessage devolvió HTTP 403")
            orig_send(chat_id, text, reply_markup)

        b.tg.send_message = flaky  # type: ignore[method-assign]

        run_reminders(mx(2026, 12, 16, 8, 35), b.config, b.repo, b.tg)
        self.assertIn("Alerta de emergencia", b.tg.last_text(7002))
        self.assertIn("Oscar", b.tg.last_text(7002))
        self.assertTrue(b.repo.get_dose(USER_A, "aaaaaa_202612160700").alerta_emergencia_enviada)

        # Siguiente tick (08:40): no vuelve a enviar alerta duplicada.
        sent_count = len(b.tg.sent)
        run_reminders(mx(2026, 12, 16, 8, 40), b.config, b.repo, b.tg)
        self.assertEqual(len(b.tg.sent), sent_count)


class TestGroupedButtonsAndReports(unittest.TestCase):
    def test_pressing_one_button_in_grouped_reminder_keeps_other_button(self) -> None:
        b = BotHarness()
        b.repo.save_medication(make_med(chat_id=USER_A, med_id="aaaaaa", nombre="Metformina"))
        b.repo.save_medication(make_med(chat_id=USER_A, med_id="bbbbbb", nombre="Losartán"))
        run_reminders(mx(2026, 12, 16, 7, 0), b.config, b.repo, b.tg)

        grouped_msg = b.tg.sent[-1]
        b.press(
            USER_A,
            "tk:aaaaaa:202612160700",
            mx(2026, 12, 16, 7, 5),
            reply_markup=grouped_msg["reply_markup"],
            text=grouped_msg["text"],
        )
        # El botón de Losartán sigue disponible en el mensaje editado.
        edit_1 = b.tg.edits[-1]
        remaining_btns = [btn["callback_data"] for row in edit_1["reply_markup"]["inline_keyboard"] for btn in row]
        self.assertEqual(remaining_btns, ["tk:bbbbbb:202612160700"])

        # Al pulsar el segundo botón, se limpia el teclado.
        b.press(
            USER_A,
            "tk:bbbbbb:202612160700",
            mx(2026, 12, 16, 7, 6),
            reply_markup=edit_1["reply_markup"],
            text=edit_1["text"],
        )
        self.assertEqual(b.tg.edits[-1]["reply_markup"]["inline_keyboard"], [])

    def test_weekly_report_pdf_command_and_scheduled_distribution(self) -> None:
        b = BotHarness()
        b.repo.save_user(
            UserProfile(
                chat_id=USER_A,
                nombre="Oscar",
                zona_horaria="America/Mexico_City",
                creado_en=mx(2026, 12, 1, 8),
                idioma="es",
            )
        )
        b.repo.save_medication(make_med(chat_id=USER_A, med_id="aaaaaa", nombre="Metformina", urgente=True))
        b.repo.save_contact(
            EmergencyContact(
                patient_chat_id=USER_A,
                contact_id="c11111",
                contact_chat_id=8001,
                nombre="Hermana",
                notificar_reportes=True,
                activo=True,
            )
        )
        b.repo.save_contact(
            EmergencyContact(
                patient_chat_id=USER_A,
                contact_id="c22222",
                contact_chat_id=8002,
                nombre="Sin reportes",
                notificar_reportes=False,
                activo=True,
            )
        )
        b.text(USER_A, "/tome", mx(2026, 12, 16, 7, 12))

        # /reporte manual solo envía al paciente.
        b.text(USER_A, "/reporte", mx(2026, 12, 21, 9, 0))
        self.assertEqual(len(b.tg.documents), 1)
        self.assertEqual(b.tg.documents[0]["chat_id"], USER_A)
        self.assertTrue(b.tg.documents[0]["content"].startswith(b"%PDF-1.4"))

        # Timer semanal envía al paciente y al contacto con notificar_reportes=True (no a 8002).
        b.tg.documents.clear()
        sent = run_weekly_reports(mx(2026, 12, 21, 9, 0), b.config, b.repo, b.tg)
        self.assertEqual(sent, 2)
        recipients = {d["chat_id"] for d in b.tg.documents}
        self.assertEqual(recipients, {USER_A, 8001})

    def test_contact_and_invite_entity_round_trip(self) -> None:
        now = datetime(2026, 12, 21, 15, 0, tzinfo=timezone.utc)
        c = EmergencyContact(
            patient_chat_id=USER_A,
            contact_id="abc123",
            contact_chat_id=9001,
            nombre="María",
            notificar_retrasos=True,
            notificar_reportes=False,
            activo=True,
            creado_en=now,
        )
        self.assertEqual(contact_from_entity(contact_to_entity(c)), c)

        inv = ContactInvite(
            code="0123456789ab",
            patient_chat_id=USER_A,
            patient_nombre="Oscar",
            expira_en=now + timedelta(hours=24),
            creado_en=now,
        )
        self.assertEqual(invite_from_entity(invite_to_entity(inv)), inv)


if __name__ == "__main__":
    unittest.main()
