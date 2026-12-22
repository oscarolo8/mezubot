"""Pruebas de la función del timer (envío de recordatorios)."""

from __future__ import annotations

import unittest

from fakes import USER_A, USER_B, BotHarness, make_med, mx
from src.reminders import run_reminders


class TestReminders(unittest.TestCase):
    def setUp(self) -> None:
        self.bot = BotHarness()
        self.bot.repo.save_medication(make_med())

    def tick(self, *hm: int, day: int = 16) -> int:
        return run_reminders(mx(2026, 12, day, *hm), self.bot.config, self.bot.repo, self.bot.tg)

    def test_reminders_every_90_minutes_until_confirmed(self) -> None:
        self.assertEqual(self.tick(6, 55), 0)
        self.assertEqual(self.tick(7, 0), 1)
        self.assertIn("💊 Recordatorio 1/5", self.bot.tg.last_text(USER_A))
        self.assertEqual(self.bot.tg.buttons(), [("💊 Ya la tomé", "tk:aaaaaa:202612160700")])
        self.assertEqual(self.tick(7, 5), 0)
        self.assertEqual(self.tick(8, 30), 1)
        self.assertIn("Recordatorio 2/5", self.bot.tg.last_text(USER_A))
        self.bot.press(USER_A, "tk:aaaaaa:202612160700", mx(2026, 12, 16, 9))
        self.assertEqual(self.tick(10, 0), 0)

    def test_confirmed_early_sends_nothing(self) -> None:
        self.bot.text(USER_A, "/tome", mx(2026, 12, 16, 6, 50))
        sent_before = len(self.bot.tg.sent)
        for hour in range(7, 15):
            self.tick(hour, 0)
        self.assertEqual(len(self.bot.tg.sent), sent_before)

    def test_stops_after_max_and_at_window_end(self) -> None:
        self.bot.repo.save_medication(make_med(max_avisos=2))
        total = sum(self.tick(h, m) for h in range(7, 15) for m in (0, 30))
        self.assertEqual(total, 2)

    def test_missed_timer_does_not_burst(self) -> None:
        self.assertEqual(self.tick(8, 40), 1)
        self.assertIn("Recordatorio 2/5", self.bot.tg.last_text(USER_A))
        self.assertEqual(self.tick(8, 45), 0)

    def test_deshacer_resumes_on_next_slot_not_immediately(self) -> None:
        self.tick(7, 0)
        self.bot.text(USER_A, "/tome", mx(2026, 12, 16, 7, 10))
        self.bot.text(USER_A, "/deshacer", mx(2026, 12, 16, 7, 45))
        self.assertEqual(self.tick(7, 50), 0)
        self.assertEqual(self.tick(8, 30), 1)

    def test_paused_medication_is_skipped(self) -> None:
        self.bot.repo.save_medication(make_med(activo=False))
        self.assertEqual(self.tick(7, 0), 0)

    def test_multiple_users_and_urgent_label(self) -> None:
        self.bot.repo.save_medication(make_med(chat_id=USER_B, med_id="bbbbbb", urgente=True, intervalo_horas=8))
        self.assertEqual(self.tick(7, 0), 2)
        self.assertTrue(self.bot.tg.last_text(USER_B).startswith("💊 URGENTE"))
        self.assertEqual(self.bot.repo.get_dose(USER_B, "bbbbbb_202612160700").avisos_enviados, 1)

    def test_two_meds_same_time_send_single_grouped_message(self) -> None:
        self.bot.repo.save_medication(
            make_med(chat_id=USER_A, med_id="bbbbbb", nombre="Losartán", gramaje="50 mg", urgente=True)
        )
        self.assertEqual(self.tick(7, 0), 1)
        self.assertEqual(len(self.bot.tg.sent), 1)
        text = self.bot.tg.last_text(USER_A)
        self.assertIn("💊 URGENTE", text)
        self.assertIn("Metformina", text)
        self.assertIn("Losartán", text)
        cb_datas = [d for _, d in self.bot.tg.buttons()]
        self.assertEqual(
            cb_datas,
            ["tk:aaaaaa:202612160700", "tk:bbbbbb:202612160700", "tkall"],
        )
        # Ambos medicamentos quedan registrados con 1 aviso enviado.
        self.assertEqual(self.bot.repo.get_dose(USER_A, "aaaaaa_202612160700").avisos_enviados, 1)
        self.assertEqual(self.bot.repo.get_dose(USER_A, "bbbbbb_202612160700").avisos_enviados, 1)

    def test_one_user_failure_does_not_block_others(self) -> None:
        self.bot.repo.save_medication(make_med(chat_id=USER_B, med_id="bbbbbb"))
        original = self.bot.tg.send_message

        def flaky(chat_id, text, reply_markup=None):
            if chat_id == USER_A:
                raise RuntimeError("Telegram 403")
            original(chat_id, text, reply_markup)

        self.bot.tg.send_message = flaky  # type: ignore[method-assign]
        self.assertEqual(self.tick(7, 0), 1)
        self.assertIsNone(self.bot.repo.get_dose(USER_A, "aaaaaa_202612160700"))

    def test_records_support_weekly_reports(self) -> None:
        self.tick(7, 0)
        self.bot.text(USER_A, "/tome", mx(2026, 12, 16, 19, 30))
        doses = self.bot.repo.list_doses(USER_A, mx(2026, 12, 14, 0), mx(2026, 12, 21, 0))
        self.assertEqual([(d.programada_local.hour, d.estado) for d in doses], [(7, "pendiente"), (19, "confirmada")])


if __name__ == "__main__":
    unittest.main()
