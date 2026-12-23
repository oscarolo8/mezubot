"""Cálculo de métricas semanales, generación del PDF ejecutivo y envío por Telegram."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from src.config import AppConfig
from src.i18n import DAYS, MONTHS, normalize_lang, t
from src.models import DoseRecord, Medication
from src.pdf_canvas import PdfCanvas, hex_color
from src.schedule import (
    local_naive_to_utc,
    next_slot,
    to_local_naive,
)
from src.storage import Repository
from src.telegram import TelegramMessenger

logger = logging.getLogger(__name__)

ON_TIME_THRESHOLD_MIN = 30


@dataclass(frozen=True)
class MedWeeklyStats:
    med_id: str
    nombre: str
    gramaje: str
    urgente: bool
    esperadas: int
    realizadas: int
    a_tiempo: int
    con_retraso: int
    omitidas: int
    hora_promedio: str
    retraso_promedio_min: int | None

    @property
    def adherencia_pct(self) -> float:
        return (self.realizadas / self.esperadas * 100.0) if self.esperadas else 0.0


@dataclass(frozen=True)
class WeeklyReportData:
    patient_name: str
    week_start: date
    week_end: date  # inclusivo (7 días: week_start .. week_end)
    total_esperadas: int
    total_realizadas: int
    total_a_tiempo: int
    total_con_retraso: int
    total_omitidas: int
    retraso_promedio_min: int | None
    delta_pct: float | None  # diferencia en puntos porcentuales vs semana previa
    daily_pcts: list[tuple[str, float | None]]
    meds: list[MedWeeklyStats]

    @property
    def adherencia_pct(self) -> float:
        return (self.total_realizadas / self.total_esperadas * 100.0) if self.total_esperadas else 0.0


def scheduled_slots_in_range(med: Medication, start_local: datetime, end_local: datetime) -> list[datetime]:
    """Devuelve todas las horas locales programadas de `med` dentro de `[start_local, end_local)`."""
    slots: list[datetime] = []
    cursor = start_local - timedelta(seconds=1)
    guard = 0
    while guard < 500:
        guard += 1
        nxt = next_slot(med, cursor)
        if nxt is None or nxt.programada >= end_local:
            break
        if nxt.programada >= start_local:
            slots.append(nxt.programada)
        cursor = nxt.programada
    return slots


def _format_avg_times(confirmed: list[tuple[datetime, datetime]]) -> str:
    """Calcula la hora promedio real agrupada por hora programada (evita promediar 7am con 7pm)."""
    if not confirmed:
        return "--"
    buckets: dict[int, list[int]] = {}
    for prog, real in confirmed:
        mins = real.hour * 60 + real.minute
        buckets.setdefault(prog.hour, []).append(mins)
    parts: list[str] = []
    for sched_hour in sorted(buckets)[:2]:
        avg_min = round(sum(buckets[sched_hour]) / len(buckets[sched_hour])) % (24 * 60)
        parts.append(f"{avg_min // 60:02d}:{avg_min % 60:02d}")
    if len(buckets) > 2:
        parts.append("...")
    return ", ".join(parts)


def _compute_period_totals(
    meds: list[Medication],
    doses: list[DoseRecord],
    start_local: datetime,
    end_local: datetime,
    tz: str,
    lang: str = "es",
) -> tuple[list[MedWeeklyStats], list[tuple[str, float | None]], list[int]]:
    dose_map = {d.key: d for d in doses}
    daily_expected = [0] * 7
    daily_done = [0] * 7
    all_delays: list[int] = []
    med_stats: list[MedWeeklyStats] = []

    for med in meds:
        slots = scheduled_slots_in_range(med, start_local, end_local)
        if not slots and not med.activo:
            continue
        done = 0
        on_time = 0
        delayed = 0
        delays: list[int] = []
        confirmed_pairs: list[tuple[datetime, datetime]] = []

        for prog in slots:
            day_idx = (prog.date() - start_local.date()).days
            if 0 <= day_idx < 7:
                daily_expected[day_idx] += 1
            key = f"{med.med_id}_{prog.strftime('%Y%m%d%H%M')}"
            rec = dose_map.get(key)
            if rec and rec.confirmada and rec.confirmada_en is not None:
                done += 1
                if 0 <= day_idx < 7:
                    daily_done[day_idx] += 1
                real_local = to_local_naive(rec.confirmada_en, tz)
                confirmed_pairs.append((prog, real_local))
                diff_min = max(0, round((real_local - prog).total_seconds() / 60))
                delays.append(diff_min)
                all_delays.append(diff_min)
                if diff_min <= ON_TIME_THRESHOLD_MIN:
                    on_time += 1
                else:
                    delayed += 1

        esperadas = len(slots)
        med_stats.append(
            MedWeeklyStats(
                med_id=med.med_id,
                nombre=med.nombre,
                gramaje=med.gramaje,
                urgente=med.urgente,
                esperadas=esperadas,
                realizadas=done,
                a_tiempo=on_time,
                con_retraso=delayed,
                omitidas=max(0, esperadas - done),
                hora_promedio=_format_avg_times(confirmed_pairs),
                retraso_promedio_min=round(sum(delays) / len(delays)) if delays else None,
            )
        )

    days = DAYS[normalize_lang(lang)]
    daily_pcts: list[tuple[str, float | None]] = []
    for i in range(7):
        day_date = start_local.date() + timedelta(days=i)
        label = days[day_date.weekday()]
        pct = (daily_done[i] / daily_expected[i] * 100.0) if daily_expected[i] else None
        daily_pcts.append((label, pct))

    return med_stats, daily_pcts, all_delays


def build_weekly_report_data(
    patient_name: str,
    tz: str,
    meds: list[Medication],
    doses_current: list[DoseRecord],
    doses_previous: list[DoseRecord],
    end_date_exclusive: date,
    lang: str = "es",
) -> WeeklyReportData:
    """Calcula todas las métricas del reporte semanal (7 días terminando en end_date_exclusive)."""
    start_date = end_date_exclusive - timedelta(days=7)
    start_local = datetime.combine(start_date, datetime.min.time())
    end_local = datetime.combine(end_date_exclusive, datetime.min.time())

    med_stats, daily_pcts, all_delays = _compute_period_totals(
        meds, doses_current, start_local, end_local, tz, lang=lang
    )

    total_esp = sum(m.esperadas for m in med_stats)
    total_real = sum(m.realizadas for m in med_stats)
    total_ok = sum(m.a_tiempo for m in med_stats)
    total_late = sum(m.con_retraso for m in med_stats)
    total_miss = sum(m.omitidas for m in med_stats)

    delta_pct: float | None = None
    if doses_previous:
        prev_start = start_local - timedelta(days=7)
        prev_stats, _, _ = _compute_period_totals(meds, doses_previous, prev_start, start_local, tz, lang=lang)
        prev_esp = sum(m.esperadas for m in prev_stats)
        prev_real = sum(m.realizadas for m in prev_stats)
        if prev_esp > 0 and total_esp > 0:
            delta_pct = (total_real / total_esp * 100.0) - (prev_real / prev_esp * 100.0)

    fallback_name = "Patient" if normalize_lang(lang) == "en" else "Paciente"
    return WeeklyReportData(
        patient_name=patient_name or fallback_name,
        week_start=start_date,
        week_end=end_date_exclusive - timedelta(days=1),
        total_esperadas=total_esp,
        total_realizadas=total_real,
        total_a_tiempo=total_ok,
        total_con_retraso=total_late,
        total_omitidas=total_miss,
        retraso_promedio_min=round(sum(all_delays) / len(all_delays)) if all_delays else None,
        delta_pct=delta_pct,
        daily_pcts=daily_pcts,
        meds=med_stats,
    )


def _fmt_date(d: date, lang: str = "es") -> str:
    months = MONTHS[normalize_lang(lang)]
    return f"{d.day:02d} {months[d.month - 1]}"


def render_weekly_report_pdf(data: WeeklyReportData, lang: str = "es") -> bytes:
    """Renderiza el reporte semanal en PDF en el idioma indicado (`es` o `en`)."""
    code = normalize_lang(lang)
    c = PdfCanvas(612.0, 792.0)

    # Paleta clara y uniforme: hero editorial luminoso + tarjetas analíticas limpias.
    bg_page = hex_color("#F2F5F9")
    hero_bg = hex_color("#FFFFFF")
    hero_divider = hex_color("#DCE3EC")
    wave_soft = hex_color("#DCE9FA")
    wave_accent = hex_color("#467FD0")
    card_bg = hex_color("#FFFFFF")
    card_border = hex_color("#DCE3EC")
    ink = hex_color("#0F172A")
    muted = hex_color("#64748B")
    blue_bar = hex_color("#467FD0")
    emerald = hex_color("#14B881")
    amber = hex_color("#F59E0B")
    coral = hex_color("#E05A47")
    grid_line = hex_color("#E6ECF4")

    # Fondo general
    c.rect(0, 0, 612, 792, fill=bg_page)

    # --- SECCIÓN SUPERIOR: HERO EDITORIAL CLARO ---
    c.rect(0, 542, 612, 250, fill=hero_bg)
    c.line(0, 542, 612, 542, stroke=hero_divider, line_width=1.0)

    # Curva orgánica estilo editorial en la esquina superior derecha
    c.bezier_path(
        (270, 792),
        [(335, 735, 395, 690, 445, 725), (495, 760, 535, 775, 612, 735)],
        stroke=wave_soft,
        line_width=8.0,
    )
    c.bezier_path(
        (285, 792),
        [(350, 740, 405, 698, 455, 732), (505, 766, 545, 778, 612, 742)],
        stroke=wave_accent,
        line_width=2.2,
    )

    c.text(36, 756, t(code, "pdf_kicker"), font="bold", size=8.5, color=blue_bar)
    period_str = f"{_fmt_date(data.week_start, code)} - {_fmt_date(data.week_end, code)} {data.week_end.year}"
    c.text(36, 734, t(code, "pdf_patient", name=data.patient_name), font="bold", size=14.0, color=ink)
    c.text(36, 716, t(code, "pdf_period", period=period_str), font="regular", size=9.5, color=muted)

    # 3 KPIs gigantes en tipografía serif de alto contraste sobre fondo claro
    kpi_y_val = 636
    kpi_y_title = 608
    kpi_y_sub = 592

    # KPI 1: Adherencia global + delta semanal
    adh_str = f"{round(data.adherencia_pct)} %" if data.total_esperadas else "--"
    c.text(36, kpi_y_val, adh_str, font="serif_bold", size=38.0, color=ink)
    c.text(36, kpi_y_title, t(code, "pdf_kpi1_title"), font="serif_bold", size=12.0, color=ink)
    if data.delta_pct is not None:
        sign = "+" if data.delta_pct >= 0 else ""
        delta_color = emerald if data.delta_pct >= 0 else coral
        c.text(36, kpi_y_sub, t(code, "pdf_kpi1_delta", sign=sign, delta=data.delta_pct), font="bold", size=9.2, color=delta_color)
    else:
        c.text(36, kpi_y_sub, t(code, "pdf_kpi1_sub"), font="regular", size=8.8, color=muted)

    # KPI 2: Tomas completadas
    c.text(226, kpi_y_val, f"{data.total_realizadas}/{data.total_esperadas}", font="serif_bold", size=38.0, color=ink)
    c.text(226, kpi_y_title, t(code, "pdf_kpi2_title"), font="serif_bold", size=12.0, color=ink)
    c.text(226, kpi_y_sub, t(code, "pdf_kpi2_sub", missed=data.total_omitidas), font="regular", size=8.8, color=muted)

    # KPI 3: Demora promedio
    delay_str = f"{data.retraso_promedio_min} min" if data.retraso_promedio_min is not None else "--"
    c.text(420, kpi_y_val, delay_str, font="serif_bold", size=34.0, color=ink)
    c.text(420, kpi_y_title, t(code, "pdf_kpi3_title"), font="serif_bold", size=12.0, color=ink)
    c.text(420, kpi_y_sub, t(code, "pdf_kpi3_sub"), font="regular", size=8.8, color=muted)

    # --- FILA CENTRAL: 2 TARJETAS ANALÍTICAS ---
    # Tarjeta izquierda: Gráfica de barras por medicamento
    c.rounded_rect(28, 300, 344, 224, 12, fill=card_bg, stroke=card_border, line_width=1.0)
    c.text(44, 502, t(code, "pdf_card_bar_title"), font="bold", size=11.0, color=ink)
    c.text(44, 488, t(code, "pdf_card_bar_sub"), font="regular", size=8.2, color=muted)

    chart_x, chart_y, chart_w, chart_h = 58.0, 340.0, 294.0, 126.0
    for pct in (0, 25, 50, 75, 100):
        gy = chart_y + (pct / 100.0) * chart_h
        c.line(chart_x, gy, chart_x + chart_w, gy, stroke=grid_line, line_width=0.8)
        c.text(chart_x - 6, gy - 3, f"{pct}%", font="regular", size=7.2, color=muted, align="right")

    bars = data.meds[:6]
    if bars:
        slot_w = chart_w / len(bars)
        bar_w = min(44.0, slot_w * 0.62)
        for idx, m in enumerate(bars):
            bx = chart_x + idx * slot_w + (slot_w - bar_w) / 2.0
            bh = max(3.0, (m.adherencia_pct / 100.0) * chart_h) if m.esperadas else 2.0
            if m.urgente and m.adherencia_pct < 80:
                bcolor = coral
            elif m.adherencia_pct >= 99.5:
                bcolor = emerald
            else:
                bcolor = blue_bar
            c.rounded_rect(bx, chart_y, bar_w, bh, 4, fill=bcolor)
            pct_label = f"{round(m.adherencia_pct)}%"
            if bh >= 22:
                c.text(bx + bar_w / 2.0, chart_y + bh - 13, pct_label, font="bold", size=8.2, color=card_bg, align="center")
            else:
                c.text(bx + bar_w / 2.0, chart_y + bh + 4, pct_label, font="bold", size=8.0, color=ink, align="center")
            short_name = (m.nombre[:11] + ".") if len(m.nombre) > 12 else m.nombre
            c.text(bx + bar_w / 2.0, chart_y - 14, short_name, font="bold", size=7.8, color=ink, align="center")
            c.text(bx + bar_w / 2.0, chart_y - 25, f"{m.realizadas}/{m.esperadas}", font="regular", size=7.2, color=muted, align="center")
    else:
        c.text(chart_x + chart_w / 2.0, chart_y + 56, t(code, "pdf_no_meds"), font="regular", size=9.5, color=muted, align="center")

    # Tarjeta derecha: Dona de puntualidad + ritmo diario L-D
    c.rounded_rect(384, 300, 200, 224, 12, fill=card_bg, stroke=card_border, line_width=1.0)
    c.text(398, 502, t(code, "pdf_card_ring_title"), font="bold", size=10.5, color=ink)

    cx, cy = 438.0, 446.0
    c.donut_ring(
        cx,
        cy,
        36.0,
        23.0,
        [
            (data.total_a_tiempo, emerald),
            (data.total_con_retraso, amber),
            (data.total_omitidas, coral),
        ],
        bg_color=grid_line,
    )
    c.text(cx, cy - 4, f"{round(data.adherencia_pct)}%", font="bold", size=12.0, color=ink, align="center")

    legend = [
        (emerald, t(code, "pdf_leg_ontime", n=data.total_a_tiempo)),
        (amber, t(code, "pdf_leg_late", n=data.total_con_retraso)),
        (coral, t(code, "pdf_leg_missed", n=data.total_omitidas)),
    ]
    for i, (col, lbl) in enumerate(legend):
        ly = 464 - i * 18
        c.rounded_rect(488, ly, 8, 8, 2, fill=col)
        c.text(501, ly + 1, lbl, font="regular", size=8.0, color=ink)

    # Separador + barras de 7 días (L..D)
    c.line(398, 396, 570, 396, stroke=grid_line, line_width=0.8)
    c.text(398, 382, t(code, "pdf_daily_title"), font="bold", size=8.2, color=muted)
    day_x0, day_y0, day_h = 402.0, 326.0, 46.0
    for i, (day_lbl, pct) in enumerate(data.daily_pcts):
        dx = day_x0 + i * 24.0
        c.rounded_rect(dx, day_y0, 14, day_h, 3, fill=grid_line)
        if pct is not None and pct > 0:
            dh = max(4.0, (pct / 100.0) * day_h)
            col = emerald if pct >= 85 else (amber if pct >= 50 else coral)
            c.rounded_rect(dx, day_y0, 14, dh, 3, fill=col)
        c.text(dx + 7, day_y0 - 12, day_lbl, font="bold", size=7.8, color=muted, align="center")

    # --- TARJETA INFERIOR: DETALLE POR MEDICAMENTO ---
    c.rounded_rect(28, 42, 556, 244, 12, fill=card_bg, stroke=card_border, line_width=1.0)
    c.text(44, 266, t(code, "pdf_card_tbl_title"), font="bold", size=11.0, color=ink)
    c.text(44, 253, t(code, "pdf_card_tbl_sub"), font="regular", size=8.0, color=muted)

    # Encabezados de tabla
    hy = 232
    c.rect(40, hy - 5, 532, 18, fill=bg_page)
    c.text(46, hy, t(code, "pdf_col_med"), font="bold", size=8.2, color=muted)
    c.text(244, hy, t(code, "pdf_col_exp"), font="bold", size=8.2, color=muted, align="center")
    c.text(302, hy, t(code, "pdf_col_done"), font="bold", size=8.2, color=muted, align="center")
    c.text(358, hy, t(code, "pdf_col_pct"), font="bold", size=8.2, color=muted, align="center")
    c.text(432, hy, t(code, "pdf_col_avg"), font="bold", size=8.2, color=muted, align="center")
    c.text(500, hy, t(code, "pdf_col_delay"), font="bold", size=8.2, color=muted, align="center")
    c.text(564, hy, t(code, "pdf_col_status"), font="bold", size=8.2, color=muted, align="right")

    rows = data.meds[:7]
    if rows:
        for idx, m in enumerate(rows):
            ry = 207 - idx * 24
            if idx > 0:
                c.line(40, ry + 15, 572, ry + 15, stroke=grid_line, line_width=0.7)
            title = f"{m.nombre} {m.gramaje}".strip()
            if m.urgente:
                title += " *"
            if len(title) > 30:
                title = title[:29] + "."
            c.text(46, ry, title, font="bold", size=8.5, color=ink)
            c.text(244, ry, str(m.esperadas), font="regular", size=8.5, color=ink, align="center")
            c.text(302, ry, str(m.realizadas), font="regular", size=8.5, color=ink, align="center")
            c.text(358, ry, f"{round(m.adherencia_pct)}%", font="bold", size=8.5, color=ink, align="center")
            c.text(432, ry, m.hora_promedio, font="regular", size=8.3, color=ink, align="center")
            d_txt = f"+{m.retraso_promedio_min}m" if m.retraso_promedio_min is not None else "--"
            c.text(500, ry, d_txt, font="regular", size=8.3, color=muted, align="center")

            if m.adherencia_pct >= 90:
                badge_col, badge_txt = emerald, t(code, "pdf_badge_opt")
            elif m.adherencia_pct >= 70:
                badge_col, badge_txt = amber, t(code, "pdf_badge_rev")
            else:
                badge_col, badge_txt = coral, t(code, "pdf_badge_crit")
            c.rounded_rect(524, ry - 4, 46, 15, 7, fill=badge_col)
            c.text(547, ry + 0.5, badge_txt, font="bold", size=7.4, color=card_bg, align="center")
    else:
        c.text(306, 150, t(code, "pdf_tbl_empty"), font="regular", size=9.5, color=muted, align="center")

    c.text(44, 52, t(code, "pdf_urgent_note"), font="regular", size=7.5, color=muted)
    c.text(306, 20, t(code, "pdf_footer"), font="regular", size=7.8, color=muted, align="center")

    return c.to_bytes()


def generate_user_weekly_pdf(
    chat_id: int,
    now_utc: datetime,
    config: AppConfig,
    repo: Repository,
    *,
    lang: str | None = None,
) -> tuple[WeeklyReportData, bytes, str]:
    """Construye el reporte semanal (últimos 7 días) para un usuario y devuelve `(data, pdf, filename)`."""
    user = repo.get_user(chat_id)
    tz = user.zona_horaria if user else config.default_timezone
    code = normalize_lang(lang if lang is not None else (user.idioma if user else None))
    fallback_name = f"User {chat_id}" if code == "en" else f"Usuario {chat_id}"
    patient_name = user.nombre if user else fallback_name
    local_today = to_local_naive(now_utc, tz).date()

    # Últimos 7 días completos cerrados (de hace 7 días hasta ayer).
    end_local = datetime.combine(local_today, datetime.min.time())
    start_local = end_local - timedelta(days=7)
    prev_start_local = start_local - timedelta(days=7)

    meds = repo.list_medications(chat_id)
    doses_current = repo.list_doses(
        chat_id, local_naive_to_utc(start_local, tz), local_naive_to_utc(end_local, tz)
    )
    doses_previous = repo.list_doses(
        chat_id, local_naive_to_utc(prev_start_local, tz), local_naive_to_utc(start_local, tz)
    )

    data = build_weekly_report_data(patient_name, tz, meds, doses_current, doses_previous, local_today, lang=code)
    pdf = render_weekly_report_pdf(data, lang=code)
    filename = t(code, "pdf_filename", date=data.week_start.isoformat())
    return data, pdf, filename


def send_weekly_report_to_user_and_contacts(
    chat_id: int,
    now_utc: datetime,
    config: AppConfig,
    repo: Repository,
    tg: TelegramMessenger,
    *,
    include_contacts: bool = True,
) -> int:
    """Genera y envía el PDF semanal al paciente y (opcionalmente) a sus contactos activos."""
    user = repo.get_user(chat_id)
    patient_lang = normalize_lang(user.idioma if user else None)
    data, pdf, filename = generate_user_weekly_pdf(chat_id, now_utc, config, repo, lang=patient_lang)
    rendered_cache: dict[str, tuple[WeeklyReportData, bytes, str]] = {
        patient_lang: (data, pdf, filename)
    }

    caption_patient = t(
        patient_lang,
        "rep_caption_patient",
        start=_fmt_date(data.week_start, patient_lang),
        end=_fmt_date(data.week_end, patient_lang),
        pct=round(data.adherencia_pct),
        done=data.total_realizadas,
        exp=data.total_esperadas,
    )
    sent = 0
    tg.send_document(chat_id=chat_id, filename=filename, content=pdf, caption=caption_patient)
    sent += 1

    if include_contacts:
        contacts = [c for c in repo.list_contacts(chat_id) if c.activo and c.notificar_reportes]
        for contact in contacts:
            c_lang = normalize_lang(contact.idioma)
            if c_lang not in rendered_cache:
                rendered_cache[c_lang] = generate_user_weekly_pdf(
                    chat_id, now_utc, config, repo, lang=c_lang
                )
            c_data, c_pdf, c_filename = rendered_cache[c_lang]
            caption_contact = t(
                c_lang,
                "rep_caption_contact",
                patient=c_data.patient_name,
                start=_fmt_date(c_data.week_start, c_lang),
                end=_fmt_date(c_data.week_end, c_lang),
                pct=round(c_data.adherencia_pct),
                done=c_data.total_realizadas,
                exp=c_data.total_esperadas,
            )
            try:
                tg.send_document(
                    chat_id=contact.contact_chat_id,
                    filename=c_filename,
                    content=c_pdf,
                    caption=caption_contact,
                )
                sent += 1
            except Exception:  # noqa: BLE001
                logger.warning("No se pudo enviar reporte semanal al contacto %s.", contact.contact_id)

    return sent


def run_weekly_reports(
    now_utc: datetime,
    config: AppConfig,
    repo: Repository,
    tg: TelegramMessenger,
) -> int:
    """Envía el reporte semanal PDF a todos los usuarios autorizados con medicamentos."""
    total_sent = 0
    for chat_id in config.all_user_ids:
        try:
            if not repo.list_medications(chat_id):
                continue
            total_sent += send_weekly_report_to_user_and_contacts(
                chat_id, now_utc, config, repo, tg, include_contacts=True
            )
        except Exception:  # noqa: BLE001
            logger.exception("Error al generar o enviar reporte semanal de un usuario.")
    return total_sent
