"""Pruebas de mapeo de entidades de Table Storage y validadores de entrada."""

from __future__ import annotations

import unittest
from datetime import date, datetime, timezone

from fakes import USER_A, make_med
from src.models import (
    ESTADO_CONFIRMADA,
    DoseRecord,
    EmergencyContact,
    Session,
    UserProfile,
    ValidationError,
    parse_bool,
    parse_dose_key,
    parse_hora,
    parse_intervalo_horas,
    parse_max_avisos,
    parse_nombre,
    parse_recordatorio_min,
)
from src.storage import (
    contact_from_entity,
    contact_to_entity,
    dose_from_entity,
    dose_to_entity,
    medication_from_entity,
    medication_to_entity,
    session_from_entity,
    session_to_entity,
    user_from_entity,
    user_to_entity,
)


class TestEntityRoundTrip(unittest.TestCase):
    def test_user_entity_round_trip(self) -> None:
        user = UserProfile(
            chat_id=USER_A,
            nombre="Oscar",
            zona_horaria="America/Mexico_City",
            creado_en=datetime(2026, 12, 17, 18, 0, tzinfo=timezone.utc),
            saludo_enviado=True,
            idioma="en",
        )
        restored = user_from_entity(user_to_entity(user))
        self.assertEqual(restored, user)

    def test_contact_entity_round_trip_with_language(self) -> None:
        contact = EmergencyContact(
            patient_chat_id=USER_A,
            contact_id="c12345",
            contact_chat_id=987654,
            nombre="Sam",
            notificar_retrasos=True,
            notificar_reportes=True,
            activo=True,
            idioma="en",
            creado_en=datetime(2026, 12, 17, 18, 0, tzinfo=timezone.utc),
        )
        self.assertEqual(contact_from_entity(contact_to_entity(contact)), contact)

    def test_medication_entity_round_trip_with_temporary_dates(self) -> None:
        med = make_med(
            urgente=True,
            activo=False,
            fecha_inicio=date(2026, 12, 17),
            fecha_fin=date(2026, 12, 24),
        )
        restored = medication_from_entity(medication_to_entity(med))
        self.assertEqual(restored, med)

    def test_dose_entity_round_trip(self) -> None:
        dose = DoseRecord(
            chat_id=USER_A,
            med_id="a1b2c3",
            med_nombre="Metformina",
            programada_local=datetime(2026, 12, 17, 7, 0),
            programada_utc=datetime(2026, 12, 17, 13, 0, tzinfo=timezone.utc),
            estado=ESTADO_CONFIRMADA,
            avisos_enviados=2,
            ultimo_aviso_en=datetime(2026, 12, 17, 14, 30, tzinfo=timezone.utc),
            confirmada_en=datetime(2026, 12, 17, 14, 45, tzinfo=timezone.utc),
        )
        restored = dose_from_entity(dose_to_entity(dose))
        self.assertEqual(restored, dose)
        self.assertEqual(parse_dose_key(dose.key), ("a1b2c3", datetime(2026, 12, 17, 7, 0)))

    def test_session_entity_round_trip(self) -> None:
        session = Session(
            chat_id=USER_A,
            flujo="nuevo",
            paso="hora",
            datos={"nombre": "Ácido fólico", "intervalo": 24},
            actualizado_en=datetime(2026, 12, 17, 18, 30, tzinfo=timezone.utc),
        )
        restored = session_from_entity(session_to_entity(session))
        self.assertEqual(restored, session)


class TestValidators(unittest.TestCase):
    def test_parsers_accept_natural_inputs(self) -> None:
        self.assertEqual(parse_nombre("  Metformina   "), "Metformina")
        self.assertEqual(parse_intervalo_horas("8 hrs"), 8)
        self.assertEqual(parse_recordatorio_min("45 min"), 45)
        self.assertEqual(parse_max_avisos("4 avisos"), 4)
        self.assertEqual(parse_hora("7"), (7, 0))
        self.assertEqual(parse_hora("19.30"), (19, 30))
        self.assertTrue(parse_bool("Sí"))
        self.assertFalse(parse_bool("no"))

    def test_parsers_reject_invalid_inputs(self) -> None:
        for fn, bad in [
            (parse_nombre, "   "),
            (parse_nombre, "x" * 41),
            (parse_intervalo_horas, "0"),
            (parse_recordatorio_horas := parse_recordatorio_min, "10"),
            (parse_recordatorio_horas, "23"),
            (parse_max_avisos, "6"),
            (parse_max_avisos, "0"),
            (parse_hora, "24:00"),
            (parse_bool, "tal vez"),
        ]:
            with self.assertRaises(ValidationError):
                fn(bad)


if __name__ == "__main__":
    unittest.main()
