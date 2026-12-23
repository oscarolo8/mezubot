"""Generador local del reporte semanal PDF (modo demo con datos de prueba o desde Azure via `.env`).

Uso:
    python3 scripts/analysis.py --demo                    # Genera reporte_semanal_demo.pdf
    python3 scripts/analysis.py --chat-id 123456789       # Consulta Azure Table Storage usando .env
"""

from __future__ import annotations

import argparse
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from src.config import AppConfig  # noqa: E402
from src.models import ESTADO_CONFIRMADA, DoseRecord, Medication  # noqa: E402
from src.reports import (  # noqa: E402
    build_weekly_report_data,
    generate_user_weekly_pdf,
    render_weekly_report_pdf,
)
from src.schedule import local_naive_to_utc  # noqa: E402
from src.storage import TableRepository  # noqa: E402


def _build_demo_pdf(output_path: Path, lang: str = "es") -> None:
    tz = "America/Mexico_City"
    end_date = date(2026, 12, 21)
    start_date = end_date - timedelta(days=7)

    meds = [
        Medication(
            chat_id=1,
            med_id="a1b2c3",
            nombre="Metformina",
            gramaje="500 mg",
            cantidad="1 tableta",
            intervalo_horas=12,
            ancla=datetime(2026, 12, 1, 7, 0),
            urgente=True,
        ),
        Medication(
            chat_id=1,
            med_id="b2c3d4",
            nombre="Losartán",
            gramaje="50 mg",
            cantidad="1 tableta",
            intervalo_horas=24,
            ancla=datetime(2026, 12, 1, 8, 0),
            urgente=True,
        ),
        Medication(
            chat_id=1,
            med_id="c3d4e5",
            nombre="Vitamina D3",
            gramaje="2000 UI",
            cantidad="1 cápsula",
            intervalo_horas=24,
            ancla=datetime(2026, 12, 1, 14, 0),
            urgente=False,
        ),
    ]

    doses: list[DoseRecord] = []
    # Metformina: 13 de 14 confirmadas (con retrasos variados)
    for d in range(7):
        day = start_date + timedelta(days=d)
        for h, delay in ((7, 8 + d * 2), (19, 15 + d * 5)):
            if d == 4 and h == 19:
                continue  # 1 omitida
            prog = datetime(day.year, day.month, day.day, h, 0)
            conf = local_naive_to_utc(prog + timedelta(minutes=delay), tz)
            doses.append(
                DoseRecord(
                    chat_id=1,
                    med_id="a1b2c3",
                    med_nombre="Metformina",
                    programada_local=prog,
                    programada_utc=local_naive_to_utc(prog, tz),
                    estado=ESTADO_CONFIRMADA,
                    confirmada_en=conf,
                )
            )
    # Losartán: 5 de 7 confirmadas (algunas tarde -> <80% urgente)
    for d in (0, 1, 2, 4, 6):
        day = start_date + timedelta(days=d)
        prog = datetime(day.year, day.month, day.day, 8, 0)
        delay = 45 if d in (2, 4) else 10
        doses.append(
            DoseRecord(
                chat_id=1,
                med_id="b2c3d4",
                med_nombre="Losartán",
                programada_local=prog,
                programada_utc=local_naive_to_utc(prog, tz),
                estado=ESTADO_CONFIRMADA,
                confirmada_en=local_naive_to_utc(prog + timedelta(minutes=delay), tz),
            )
        )
    # Vitamina D3: 7 de 7 confirmadas a tiempo
    for d in range(7):
        day = start_date + timedelta(days=d)
        prog = datetime(day.year, day.month, day.day, 14, 0)
        doses.append(
            DoseRecord(
                chat_id=1,
                med_id="c3d4e5",
                med_nombre="Vitamina D3",
                programada_local=prog,
                programada_utc=local_naive_to_utc(prog, tz),
                estado=ESTADO_CONFIRMADA,
                confirmada_en=local_naive_to_utc(prog + timedelta(minutes=5), tz),
            )
        )

    # Semana anterior simulada (~79% adherencia para mostrar delta positivo)
    prev_doses = [
        DoseRecord(
            chat_id=1,
            med_id=rec.med_id,
            med_nombre=rec.med_nombre,
            programada_local=rec.programada_local - timedelta(days=7),
            programada_utc=rec.programada_utc - timedelta(days=7),
            estado=ESTADO_CONFIRMADA,
            confirmada_en=rec.confirmada_en - timedelta(days=7),
        )
        for rec in doses[:-3]
    ]

    data = build_weekly_report_data("Oscar", tz, meds, doses, prev_doses, end_date, lang=lang)
    output_path.write_bytes(render_weekly_report_pdf(data, lang=lang))
    print(f"Reporte demo generado en: {output_path} ({output_path.stat().st_size} bytes)")


def main() -> None:
    parser = argparse.ArgumentParser(description="Genera el reporte semanal PDF de mezubot.")
    parser.add_argument("--demo", action="store_true", help="Genera un PDF de ejemplo con datos simulados.")
    parser.add_argument("--chat-id", type=int, help="chat_id del usuario a consultar en Azure Table Storage.")
    parser.add_argument("--lang", choices=["es", "en"], default="es", help="Idioma del reporte (es o en).")
    parser.add_argument("-o", "--output", default="reporte_semanal_demo.pdf", help="Ruta de salida del PDF.")
    args = parser.parse_args()

    out = Path(args.output)
    if args.demo or args.chat_id is None:
        _build_demo_pdf(out, lang=args.lang)
        return

    config = AppConfig.from_env()
    repo = TableRepository(config)
    _, pdf_bytes, default_name = generate_user_weekly_pdf(
        args.chat_id, datetime.now(timezone.utc), config, repo, lang=args.lang
    )
    target = out if args.output != "reporte_semanal_demo.pdf" else Path(default_name)
    target.write_bytes(pdf_bytes)
    print(f"Reporte semanal guardado en: {target} ({target.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
