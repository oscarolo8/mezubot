"""Pruebas del cálculo de horarios, ventanas y recordatorios."""

from __future__ import annotations

import unittest
from datetime import date, datetime

from fakes import make_med
from src.schedule import (
    current_slot,
    due_reminder_index,
    next_slot,
    reminders_already_due,
    to_local_naive,
)


def dt(day: int, hour: int, minute: int = 0) -> datetime:
    return datetime(2026, 12, day, hour, minute)


class TestSlots12h(unittest.TestCase):
    """Con 12 horas se reproducen exactamente las reglas de la versión 1."""

    med = make_med(intervalo_horas=12, ancla=dt(15, 7))

    def test_boundary_259_vs_300(self) -> None:
        self.assertEqual(current_slot(self.med, dt(16, 2, 59)).programada, dt(15, 19))
        self.assertEqual(current_slot(self.med, dt(16, 3, 0)).programada, dt(16, 7))

    def test_boundary_1459_vs_1500(self) -> None:
        self.assertEqual(current_slot(self.med, dt(16, 14, 59)).programada, dt(16, 7))
        self.assertEqual(current_slot(self.med, dt(16, 15, 0)).programada, dt(16, 19))

    def test_one_am_belongs_to_previous_evening(self) -> None:
        slot = current_slot(self.med, dt(16, 1, 0))
        self.assertEqual(slot.programada, dt(15, 19))
        self.assertEqual(slot.ventana_inicio, dt(15, 15))
        self.assertEqual(slot.ventana_fin, dt(16, 3))

    def test_works_days_after_anchor_and_before(self) -> None:
        self.assertEqual(current_slot(self.med, dt(28, 20)).programada, dt(28, 19))
        self.assertEqual(current_slot(self.med, dt(10, 8)).programada, dt(10, 7))

    def test_reminder_schedule_matches_v1(self) -> None:
        slot = current_slot(self.med, dt(16, 7))
        expected = {dt(16, 7): 0, dt(16, 8, 30): 1, dt(16, 10): 2, dt(16, 11, 30): 3, dt(16, 13): 4, dt(16, 14, 30): 5}
        for moment, index in expected.items():
            self.assertEqual(due_reminder_index(slot, moment, 90, 6, index), index, moment)

    def test_no_reminder_before_time_or_after_max(self) -> None:
        slot = current_slot(self.med, dt(16, 6))
        self.assertIsNone(due_reminder_index(slot, dt(16, 6, 50), 90, 6, 0))
        self.assertIsNone(due_reminder_index(slot, dt(16, 14, 50), 90, 6, 6))
        self.assertIsNone(due_reminder_index(slot, dt(16, 14, 50), 90, 3, 0))  # máximo 3

    def test_reminder_not_repeated_and_missed_timer_sends_latest(self) -> None:
        slot = current_slot(self.med, dt(16, 7))
        self.assertIsNone(due_reminder_index(slot, dt(16, 7, 5), 90, 6, 1))
        # El timer no corrió entre 7:00 y 8:40: solo toca el aviso 2 (índice 1).
        self.assertEqual(due_reminder_index(slot, dt(16, 8, 40), 90, 6, 0), 1)

    def test_timer_tolerance(self) -> None:
        slot = current_slot(self.med, dt(16, 7))
        self.assertEqual(due_reminder_index(slot, datetime(2026, 12, 16, 6, 59, 30), 90, 6, 0), 0)

    def test_reminders_already_due(self) -> None:
        slot = current_slot(self.med, dt(16, 7))
        self.assertEqual(reminders_already_due(slot, dt(16, 6, 30), 90), 0)
        self.assertEqual(reminders_already_due(slot, dt(16, 7, 45), 90), 1)
        self.assertEqual(reminders_already_due(slot, dt(16, 9), 90), 2)


class TestOtherIntervals(unittest.TestCase):
    def test_8h_doses_and_window(self) -> None:
        med = make_med(intervalo_horas=8, ancla=dt(15, 7))
        slot = current_slot(med, dt(16, 15))
        self.assertEqual(slot.programada, dt(16, 15))
        self.assertEqual(slot.ventana_inicio, dt(16, 12, 20))
        self.assertEqual(slot.ventana_fin, dt(16, 20, 20))
        self.assertEqual(current_slot(med, dt(16, 23, 30)).programada, dt(16, 23))

    def test_24h_window(self) -> None:
        med = make_med(intervalo_horas=24, ancla=dt(15, 9))
        self.assertEqual(current_slot(med, dt(16, 0, 59)).programada, dt(15, 9))
        self.assertEqual(current_slot(med, dt(16, 1, 0)).programada, dt(16, 9))

    def test_next_slot(self) -> None:
        med = make_med(intervalo_horas=8, ancla=dt(15, 7))
        self.assertEqual(next_slot(med, dt(16, 14)).programada, dt(16, 15))
        self.assertEqual(next_slot(med, dt(16, 15, 30)).programada, dt(16, 23))

    def test_temporary_treatment_range(self) -> None:
        med = make_med(fecha_inicio=date(2026, 12, 16), fecha_fin=date(2026, 12, 18))
        self.assertIsNone(current_slot(med, dt(15, 8)))
        self.assertIsNotNone(current_slot(med, dt(17, 8)))
        self.assertIsNone(current_slot(med, dt(19, 8)))
        self.assertIsNone(next_slot(med, dt(18, 20)))


class TestTimezone(unittest.TestCase):
    def test_utc_to_local(self) -> None:
        from datetime import timezone

        utc = datetime(2026, 12, 16, 7, 0, tzinfo=timezone.utc)
        self.assertEqual(to_local_naive(utc, "America/Mexico_City"), dt(16, 1))


if __name__ == "__main__":
    unittest.main()
