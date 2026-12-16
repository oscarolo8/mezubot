"""Pruebas unitarias para reglas de ventanas de tomas y horarios de avisos."""

from __future__ import annotations

import unittest
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from src.domain import (
    DoseId,
    identify_dose,
    minutes_since_reminder_start,
    reminder_slot_number,
    should_send_reminder,
    to_local,
)

MX_TZ = ZoneInfo("America/Mexico_City")


def mx_dt(year: int, month: int, day: int, hour: int, minute: int, second: int = 0) -> datetime:
    return datetime(year, month, day, hour, minute, second, tzinfo=MX_TZ)


class TestDomainRules(unittest.TestCase):
    def test_boundaries_between_pm_and_am(self) -> None:
        # Caso de prueba: 2:59 pertenece a pm del día anterior; 3:00 a am del día actual
        self.assertEqual(identify_dose(mx_dt(2026, 12, 16, 2, 59)), DoseId("2026-12-15", "pm"))
        self.assertEqual(identify_dose(mx_dt(2026, 12, 16, 3, 0)), DoseId("2026-12-16", "am"))

    def test_boundaries_between_am_and_pm(self) -> None:
        self.assertEqual(identify_dose(mx_dt(2026, 12, 16, 14, 59)), DoseId("2026-12-16", "am"))
        self.assertEqual(identify_dose(mx_dt(2026, 12, 16, 15, 0)), DoseId("2026-12-16", "pm"))

    def test_one_am_belongs_to_previous_day_pm(self) -> None:
        self.assertEqual(identify_dose(mx_dt(2026, 12, 16, 1, 0)), DoseId("2026-12-15", "pm"))

    def test_all_am_reminder_slots(self) -> None:
        expected_times = [
            (7, 0, 1),
            (8, 30, 2),
            (10, 0, 3),
            (11, 30, 4),
            (13, 0, 5),
            (14, 30, 6),
        ]
        for hour, minute, slot in expected_times:
            dt = mx_dt(2026, 12, 15, hour, minute)
            self.assertTrue(should_send_reminder(dt), f"Debió enviar a las {hour}:{minute:02d}")
            self.assertEqual(reminder_slot_number(dt), slot)

    def test_all_pm_reminder_slots_across_midnight(self) -> None:
        expected_times = [
            (15, 19, 0, 1),
            (15, 20, 30, 2),
            (15, 22, 0, 3),
            (15, 23, 30, 4),
            (16, 1, 0, 5),
            (16, 2, 30, 6),
        ]
        for day, hour, minute, slot in expected_times:
            dt = mx_dt(2026, 12, day, hour, minute)
            self.assertTrue(should_send_reminder(dt), f"Debió enviar el día {day} a {hour}:{minute:02d}")
            self.assertEqual(reminder_slot_number(dt), slot)
            self.assertEqual(identify_dose(dt), DoseId("2026-12-15", "pm"))

    def test_non_reminder_half_hour_slots(self) -> None:
        non_slots = [
            (15, 3, 0),
            (15, 6, 30),
            (15, 7, 30),
            (15, 8, 0),
            (15, 9, 0),
            (15, 9, 30),
            (15, 15, 0),
            (15, 18, 30),
            (15, 19, 30),
            (15, 20, 0),
            (16, 0, 0),
            (16, 0, 30),
            (16, 1, 30),
            (16, 2, 0),
        ]
        for day, hour, minute in non_slots:
            dt = mx_dt(2026, 12, day, hour, minute)
            self.assertFalse(should_send_reminder(dt), f"No debió enviar el día {day} a {hour}:{minute:02d}")

    def test_timer_jitter_rounding_to_nearest_half_hour(self) -> None:
        # 8:32:40 debe redondear a 8:30 (+90 min desde 7:00)
        dt = mx_dt(2026, 12, 15, 8, 32, 40)
        self.assertEqual(minutes_since_reminder_start(dt), 90)
        self.assertTrue(should_send_reminder(dt))

    def test_utc_to_mexico_city_conversion(self) -> None:
        # 2026-12-16 07:00 UTC = 2026-12-16 01:00 America/Mexico_City (UTC-6)
        utc_dt = datetime(2026, 12, 16, 7, 0, tzinfo=timezone.utc)
        local = to_local(utc_dt, "America/Mexico_City")
        self.assertEqual(local.hour, 1)
        self.assertEqual(identify_dose(local), DoseId("2026-12-15", "pm"))

    def test_dose_id_parse_validation(self) -> None:
        self.assertEqual(DoseId.parse("2026-12-15_am"), DoseId("2026-12-15", "am"))
        self.assertEqual(DoseId.parse("2026-12-15_pm"), DoseId("2026-12-15", "pm"))
        self.assertIsNone(DoseId.parse("2026-02-30_am"))  # fecha inválida
        self.assertIsNone(DoseId.parse("2026-12-15_noon"))
        self.assertIsNone(DoseId.parse("invalido"))


if __name__ == "__main__":
    unittest.main()
