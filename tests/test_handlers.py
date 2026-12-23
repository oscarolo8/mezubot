"""Pruebas del webhook: acceso, asistentes, edición y confirmaciones multiusuario."""

from __future__ import annotations

import unittest

from fakes import ADMIN, STRANGER, USER_A, USER_B, BotHarness, make_med, mx
from src.config import AppConfig


class TestAccess(unittest.TestCase):
    def setUp(self) -> None:
        self.bot = BotHarness()
        self.now = mx(2026, 12, 15, 10)

    def test_invalid_secret_returns_401(self) -> None:
        self.assertEqual(self.bot.text(USER_A, "/start", self.now, secret="malo"), 401)
        self.assertEqual(self.bot.tg.sent, [])

    def test_stranger_start_gets_chat_id_and_admin_is_notified_only_once(self) -> None:
        self.assertEqual(self.bot.text(STRANGER, "/start", self.now), 200)
        expected = (
            "Thanks for messaging mezubot, this bot's access is not open to the public, "
            "contact with the developer and share your chat_id with him.\n"
            "Gracias por contactar con mezubot, el acceso a este bot aun no está abierto "
            "al público, contacta con el desarrollador y comparte tu chat_id con el.\n"
            f"chat id: {STRANGER}"
        )
        self.assertEqual(self.bot.tg.last_text(STRANGER), expected)
        self.assertIn(str(STRANGER), self.bot.tg.last_text(ADMIN))
        self.assertNotIn(STRANGER, self.bot.repo.users)
        sent_after_first = len(self.bot.tg.sent)

        # Un segundo /start del mismo chat no autorizado se ignora para evitar spam.
        self.assertEqual(self.bot.text(STRANGER, "/start", self.now), 200)
        self.assertEqual(len(self.bot.tg.sent), sent_after_first)

    def test_authorized_start_responds_only_once(self) -> None:
        self.assertEqual(self.bot.text(USER_A, "/start", self.now), 200)
        self.assertIn("Comandos disponibles", self.bot.tg.last_text(USER_A))
        sent_after_first = len(self.bot.tg.sent)

        # Un segundo /start no vuelve a responder; /ayuda sigue disponible.
        self.assertEqual(self.bot.text(USER_A, "/start", self.now), 200)
        self.assertEqual(len(self.bot.tg.sent), sent_after_first)
        self.assertEqual(self.bot.text(USER_A, "/ayuda", self.now), 200)
        self.assertEqual(len(self.bot.tg.sent), sent_after_first + 1)

    def test_stranger_other_messages_are_ignored(self) -> None:
        self.assertEqual(self.bot.text(STRANGER, "/nuevo", self.now), 200)
        self.assertEqual(self.bot.press(STRANGER, "tkall", self.now), 200)
        self.assertEqual(self.bot.tg.sent, [])
        self.assertEqual(self.bot.tg.answers, [])

    def test_admin_is_always_allowed(self) -> None:
        bot = BotHarness(seed_lang=None)
        bot.text(ADMIN, "/start", self.now)
        self.assertIn(ADMIN, bot.repo.users)
        bot.press(ADMIN, "lg:es:/start", self.now)
        self.assertIn("Comandos disponibles", bot.tg.last_text(ADMIN))

    def test_internal_errors_still_return_200(self) -> None:
        def boom(*_args, **_kwargs):
            raise RuntimeError("fallo de red")

        self.bot.tg.send_message = boom  # type: ignore[method-assign]
        self.assertEqual(self.bot.text(USER_A, "/start", self.now), 200)


class TestNewMedicationWizard(unittest.TestCase):
    def setUp(self) -> None:
        self.bot = BotHarness()
        self.now = mx(2026, 12, 15, 18, 45)

    def test_full_wizard_with_buttons_and_validation(self) -> None:
        b, n = self.bot, self.now
        b.text(USER_A, "/nuevo", n)
        b.text(USER_A, "Metformina", n)
        b.text(USER_A, "500 mg", n)
        b.text(USER_A, "1 tableta", n)
        b.text(USER_A, "100", n)  # inválido
        self.assertIn("entre 1 y 72", b.tg.last_text(USER_A))
        b.press(USER_A, "w:intervalo:12", n)
        b.text(USER_A, "25:00", n)  # inválido
        self.assertIn("Hora inválida", b.tg.last_text(USER_A))
        b.text(USER_A, "7:00", n)
        b.press(USER_A, "w:urgente:si", n)
        b.text(USER_A, "47", n)  # no es múltiplo de 5
        self.assertIn("múltiplo de 5", b.tg.last_text(USER_A))
        b.press(USER_A, "w:recordatorio:60", n)
        b.text(USER_A, "6", n)  # supera el máximo de 5
        self.assertIn("entre 1 y 5", b.tg.last_text(USER_A))
        b.press(USER_A, "w:avisos:4", n)

        meds = b.repo.list_medications(USER_A)
        self.assertEqual(len(meds), 1)
        med = meds[0]
        self.assertEqual((med.nombre, med.gramaje, med.cantidad), ("Metformina", "500 mg", "1 tableta"))
        self.assertEqual(
            (med.intervalo_horas, med.hora_inicio, med.urgente, med.recordatorio_min, med.max_avisos),
            (12, "07:00", True, 60, 4),
        )
        self.assertEqual(med.ancla.date().isoformat(), "2026-12-15")
        self.assertIn("Próxima toma: 15/12 19:00", b.tg.last_text(USER_A))
        self.assertNotIn(USER_A, b.repo.sessions)

    def test_cancel_and_stale_button(self) -> None:
        b, n = self.bot, self.now
        b.text(USER_A, "/nuevo", n)
        b.text(USER_A, "/cancelar", n)
        self.assertNotIn(USER_A, b.repo.sessions)
        b.press(USER_A, "w:urgente:si", n)
        self.assertEqual(b.tg.answers[-1]["text"], "Esta opción ya no está disponible.")

    def test_session_expires(self) -> None:
        b = self.bot
        b.text(USER_A, "/nuevo", self.now)
        b.text(USER_A, "Metformina", mx(2026, 12, 15, 19, 30))
        self.assertIn("No entendí", b.tg.last_text(USER_A))


class TestEditing(unittest.TestCase):
    def setUp(self) -> None:
        self.bot = BotHarness()
        self.now = mx(2026, 12, 16, 10)
        self.bot.repo.save_medication(make_med())

    def test_edit_field_via_buttons(self) -> None:
        b, n = self.bot, self.now
        b.text(USER_A, "/medicamentos", n)
        self.assertIn(("Metformina 500 mg", "m:aaaaaa"), b.tg.buttons())
        b.press(USER_A, "m:aaaaaa", n)
        b.press(USER_A, "e:aaaaaa:gramaje", n)
        b.text(USER_A, "850 mg", n)
        self.assertEqual(b.repo.get_medication(USER_A, "aaaaaa").gramaje, "850 mg")

    def test_edit_hour_and_interval_reset_anchor(self) -> None:
        b, n = self.bot, self.now
        b.press(USER_A, "e:aaaaaa:hora", n)
        b.text(USER_A, "08:30", n)
        med = b.repo.get_medication(USER_A, "aaaaaa")
        self.assertEqual(med.hora_inicio, "08:30")
        self.assertEqual(med.ancla.date().isoformat(), "2026-12-16")
        b.press(USER_A, "e:aaaaaa:intervalo", n)
        b.text(USER_A, "8 horas", n)
        self.assertEqual(b.repo.get_medication(USER_A, "aaaaaa").intervalo_horas, 8)

    def test_toggle_pause_urgent_and_delete(self) -> None:
        b, n = self.bot, self.now
        b.press(USER_A, "tu:aaaaaa", n)
        b.press(USER_A, "ta:aaaaaa", n)
        med = b.repo.get_medication(USER_A, "aaaaaa")
        self.assertTrue(med.urgente)
        self.assertFalse(med.activo)
        b.press(USER_A, "d:aaaaaa", n)
        self.assertIsNotNone(b.repo.get_medication(USER_A, "aaaaaa"))
        b.press(USER_A, "dy:aaaaaa", n)
        self.assertIsNone(b.repo.get_medication(USER_A, "aaaaaa"))

    def test_users_cannot_touch_other_users_medications(self) -> None:
        b, n = self.bot, self.now
        b.press(USER_B, "dy:aaaaaa", n)
        b.press(USER_B, "e:aaaaaa:nombre", n)
        self.assertIsNotNone(b.repo.get_medication(USER_A, "aaaaaa"))
        self.assertNotIn(USER_B, b.repo.sessions)
        b.text(USER_B, "/medicamentos", n)
        self.assertIn("Aún no tienes", b.tg.last_text(USER_B))


class TestConfirmations(unittest.TestCase):
    def setUp(self) -> None:
        self.bot = BotHarness()
        self.bot.repo.save_medication(make_med())

    def test_tome_before_first_reminder(self) -> None:
        self.bot.text(USER_A, "/tome", mx(2026, 12, 16, 6, 50))
        self.assertEqual(self.bot.repo.confirmed_keys(USER_A), {"aaaaaa_202612160700"})

    def test_tome_at_1am_counts_for_previous_evening(self) -> None:
        self.bot.text(USER_A, "/tome", mx(2026, 12, 16, 1, 0))
        self.assertEqual(self.bot.repo.confirmed_keys(USER_A), {"aaaaaa_202612151900"})

    def test_tome_twice_is_idempotent(self) -> None:
        self.bot.text(USER_A, "/tome", mx(2026, 12, 16, 7, 10))
        self.bot.text(USER_A, "/tome", mx(2026, 12, 16, 7, 20))
        self.assertEqual(len(self.bot.repo.doses), 1)
        self.assertIn("No tienes tomas pendientes", self.bot.tg.last_text(USER_A))

    def test_multiple_pending_asks_which_one(self) -> None:
        b = self.bot
        b.repo.save_medication(make_med(med_id="bbbbbb", nombre="Losartán", gramaje="50 mg", intervalo_horas=24))
        n = mx(2026, 12, 16, 8)
        b.text(USER_A, "/tome", n)
        data = [d for _, d in b.tg.buttons()]
        self.assertIn("tkall", data)
        b.press(USER_A, "tk:bbbbbb:202612160700", n)
        self.assertEqual(b.repo.confirmed_keys(USER_A), {"bbbbbb_202612160700"})
        b.press(USER_A, "tkall", n)
        self.assertEqual(len(b.repo.confirmed_keys(USER_A)), 2)

    def test_old_button_confirms_its_own_dose(self) -> None:
        self.bot.press(USER_A, "tk:aaaaaa:202612151900", mx(2026, 12, 16, 8))
        self.assertEqual(self.bot.repo.confirmed_keys(USER_A), {"aaaaaa_202612151900"})

    def test_estado_and_deshacer(self) -> None:
        b = self.bot
        b.text(USER_A, "/estado", mx(2026, 12, 16, 7, 10))
        self.assertIn("PENDIENTE", b.tg.last_text(USER_A))
        b.text(USER_A, "/tome", mx(2026, 12, 16, 7, 15))
        b.text(USER_A, "/estado", mx(2026, 12, 16, 7, 20))
        self.assertIn("CONFIRMADA", b.tg.last_text(USER_A))
        self.assertIn("Próxima: 16/12 19:00", b.tg.last_text(USER_A))
        b.text(USER_A, "/deshacer", mx(2026, 12, 16, 7, 45))
        self.assertEqual(b.repo.confirmed_keys(USER_A), set())

    def test_users_are_isolated(self) -> None:
        b = self.bot
        b.repo.save_medication(make_med(chat_id=USER_B))
        b.text(USER_B, "/tome", mx(2026, 12, 16, 7, 10))
        self.assertEqual(b.repo.confirmed_keys(USER_A), set())
        self.assertEqual(b.repo.confirmed_keys(USER_B), {"aaaaaa_202612160700"})


class TestConfig(unittest.TestCase):
    base = {
        "TELEGRAM_BOT_TOKEN": "tok",
        "TELEGRAM_WEBHOOK_SECRET": "sec",
        "AzureWebJobsStorage": "UseDevelopmentStorage=true",
    }

    def test_allowed_list_and_admin(self) -> None:
        cfg = AppConfig.from_env({**self.base, "TELEGRAM_ALLOWED_CHAT_IDS": "111, 222;333", "TELEGRAM_ADMIN_CHAT_ID": "999"})
        self.assertEqual(cfg.allowed_chat_ids, frozenset({111, 222, 333}))
        self.assertTrue(cfg.is_allowed(999))
        self.assertFalse(cfg.is_allowed(444))
        self.assertEqual(cfg.all_user_ids, [111, 222, 333, 999])

    def test_legacy_single_chat_id(self) -> None:
        cfg = AppConfig.from_env({**self.base, "TELEGRAM_ALLOWED_CHAT_ID": "12345"})
        self.assertEqual(cfg.allowed_chat_ids, frozenset({12345}))

    def test_invalid_values(self) -> None:
        with self.assertRaises(ValueError):
            AppConfig.from_env({**self.base, "TELEGRAM_ALLOWED_CHAT_IDS": "111,abc"})
        with self.assertRaises(ValueError):
            AppConfig.from_env(dict(self.base))
        with self.assertRaises(ValueError):
            AppConfig.from_env({**self.base, "TELEGRAM_ALLOWED_CHAT_IDS": "1", "APP_TIMEZONE": "Marte/Base"})

    def test_managed_identity(self) -> None:
        env = {k: v for k, v in self.base.items() if k != "AzureWebJobsStorage"}
        cfg = AppConfig.from_env({**env, "TELEGRAM_ALLOWED_CHAT_IDS": "1", "AzureWebJobsStorage__accountName": "stmed"})
        self.assertIsNone(cfg.storage_connection_string)
        self.assertEqual(cfg.storage_table_uri, "https://stmed.table.core.windows.net")


if __name__ == "__main__":
    unittest.main()
