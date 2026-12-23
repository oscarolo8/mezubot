"""Textos y teclados en línea del bot (sin lógica de negocio)."""

from __future__ import annotations

from typing import Any

from src.i18n import t
from src.models import MAX_REMINDERS_PER_DOSE, EmergencyContact, Medication, slot_code
from src.schedule import DoseSlot

Keyboard = dict[str, Any]

HELP_TEXT = t("es", "help_text")

EDITABLE_FIELD_KEYS = (
    "nombre",
    "gramaje",
    "cantidad",
    "intervalo",
    "hora",
    "recordatorio",
    "avisos",
)


def help_text(lang: str = "es") -> str:
    return t(lang, "help_text")


def editable_field(field: str, lang: str = "es") -> tuple[str, str]:
    """Devuelve `(etiqueta, pregunta)` traducidas para un campo editable."""
    label = t(lang, f"ef_{field}_label")
    question = t(lang, f"ef_{field}_q", max=MAX_REMINDERS_PER_DOSE)
    return label, question


def button(text: str, data: str) -> dict[str, str]:
    return {"text": text, "callback_data": data}


def keyboard(*rows: list[dict[str, str]]) -> Keyboard:
    return {"inline_keyboard": [row for row in rows if row]}


EMPTY_KEYBOARD: Keyboard = {"inline_keyboard": []}


def yes_no(si: bool, lang: str = "es") -> str:
    return t(lang, "yes") if si else t(lang, "no")


def language_keyboard(next_cmd: str = "") -> Keyboard:
    suffix = f":{next_cmd}" if next_cmd else ""
    return keyboard(
        [
            button("🇲🇽 Español", f"lg:es{suffix}"),
            button("🇺🇸 English", f"lg:en{suffix}"),
        ]
    )


def med_title(med: Medication) -> str:
    return f"{med.nombre} {med.gramaje}".strip()


def med_summary(med: Medication, lang: str = "es") -> str:
    status = t(lang, "active") if med.activo else t(lang, "paused")
    lines = [
        f"{med_title(med)}",
        t(lang, "med_qty", qty=med.cantidad),
        t(lang, "med_sched", hours=med.intervalo_horas, start=med.hora_inicio),
        t(lang, "med_urgent", val=yes_no(med.urgente, lang)),
        t(lang, "med_rem", mins=med.recordatorio_min, max=med.max_avisos),
        t(lang, "med_status", val=status),
    ]
    if med.fecha_inicio or med.fecha_fin:
        lines.append(t(lang, "med_dates", start=med.fecha_inicio or "...", end=med.fecha_fin or "..."))
    return "\n".join(lines)


def med_list_keyboard(meds: list[Medication], lang: str = "es") -> Keyboard:
    paused_tag = t(lang, "paused_tag")
    rows = [[button(("" if m.activo else paused_tag) + med_title(m), f"m:{m.med_id}")] for m in meds]
    rows.append([button(t(lang, "btn_add_med"), "nuevo")])
    return keyboard(*rows)


def med_detail_keyboard(med: Medication, lang: str = "es") -> Keyboard:
    mid = med.med_id
    return keyboard(
        [button(t(lang, "btn_name"), f"e:{mid}:nombre"), button(t(lang, "btn_dosage"), f"e:{mid}:gramaje")],
        [button(t(lang, "btn_qty"), f"e:{mid}:cantidad"), button(t(lang, "btn_interval"), f"e:{mid}:intervalo")],
        [button(t(lang, "btn_start_hour"), f"e:{mid}:hora"), button(t(lang, "btn_reminders"), f"e:{mid}:recordatorio")],
        [
            button(t(lang, "btn_max_rem"), f"e:{mid}:avisos"),
            button(t(lang, "btn_urgent", val=yes_no(med.urgente, lang)), f"tu:{mid}"),
        ],
        [
            button(t(lang, "btn_pause") if med.activo else t(lang, "btn_resume"), f"ta:{mid}"),
            button(t(lang, "btn_delete"), f"d:{mid}"),
        ],
        [button(t(lang, "btn_back_meds"), "ml")],
    )


def delete_confirm_keyboard(med: Medication, lang: str = "es") -> Keyboard:
    return keyboard(
        [button(t(lang, "btn_yes_delete"), f"dy:{med.med_id}"), button(t(lang, "btn_no"), f"m:{med.med_id}")]
    )


def confirm_dose_keyboard(med_id: str, slot: DoseSlot, lang: str = "es") -> Keyboard:
    return keyboard([button(t(lang, "btn_taken_one"), f"tk:{med_id}:{slot_code(slot.programada)}")])


def reminder_text(med: Medication, slot: DoseSlot, numero: int, lang: str = "es") -> str:
    header_key = "rem_header_urgent" if med.urgente else "rem_header"
    header = t(lang, header_key, num=numero, max=med.max_avisos)
    body = t(lang, "rem_body", title=med_title(med), qty=med.cantidad, slot=fmt_slot(slot.programada))
    return f"{header}\n{body}"


def grouped_reminder_text(items: list[tuple[Medication, DoseSlot, int]], lang: str = "es") -> str:
    has_urgent = any(med.urgente for med, _, _ in items)
    header = t(lang, "rem_group_header_urgent" if has_urgent else "rem_group_header")
    urgent_tag = t(lang, "rem_group_urgent_tag")
    lines = [header, ""]
    for med, slot, numero in items:
        flag = urgent_tag if med.urgente else ""
        lines.append(
            f"• {med_title(med)} ({med.cantidad}){flag} — {fmt_slot(slot.programada)} ({numero}/{med.max_avisos})"
        )
    return "\n".join(lines)


def grouped_reminder_keyboard(items: list[tuple[Medication, DoseSlot, int]], lang: str = "es") -> Keyboard:
    rows = [
        [button(t(lang, "btn_taken_named", name=med.nombre), f"tk:{med.med_id}:{slot_code(slot.programada)}")]
        for med, slot, _ in items
    ]
    rows.append([button(t(lang, "btn_confirm_all"), "tkall")])
    return keyboard(*rows)


def emergency_alert_text(patient_name: str, med: Medication, slot: DoseSlot, lang: str = "es") -> str:
    who = patient_name or t(lang, "patient_fallback")
    return t(
        lang,
        "emergency_alert",
        patient=who,
        title=med_title(med),
        qty=med.cantidad,
        slot=fmt_slot(slot.programada),
        max=med.max_avisos,
    )


def contact_summary(contact: EmergencyContact, lang: str = "es") -> str:
    state = t(lang, "active") if contact.activo else t(lang, "contact_state_pending")
    return t(
        lang,
        "contact_summary",
        name=contact.nombre or contact.contact_chat_id,
        state=state,
        delays=yes_no(contact.notificar_retrasos, lang),
        reports=yes_no(contact.notificar_reportes, lang),
    )


def contact_list_keyboard(contacts: list[EmergencyContact], can_add: bool, lang: str = "es") -> Keyboard:
    pending_tag = t(lang, "pending_tag")
    rows = [
        [button(("" if c.activo else pending_tag) + (c.nombre or str(c.contact_chat_id)), f"c:{c.contact_id}")]
        for c in contacts
    ]
    if can_add:
        rows.append([button(t(lang, "btn_invite_contact"), "cnew")])
    return keyboard(*rows)


def contact_detail_keyboard(contact: EmergencyContact, lang: str = "es") -> Keyboard:
    cid = contact.contact_id
    rows = []
    if not contact.activo:
        rows.append([button(t(lang, "btn_approve"), f"ca:{cid}"), button(t(lang, "btn_reject"), f"cr:{cid}")])
    else:
        rows.append([button(t(lang, "btn_delays", val=yes_no(contact.notificar_retrasos, lang)), f"ctd:{cid}")])
        rows.append([button(t(lang, "btn_weekly_rep", val=yes_no(contact.notificar_reportes, lang)), f"ctr:{cid}")])
        rows.append([button(t(lang, "btn_del_contact"), f"cd:{cid}")])
    rows.append([button(t(lang, "btn_back_contacts"), "cl")])
    return keyboard(*rows)


def contact_approval_keyboard(contact: EmergencyContact, lang: str = "es") -> Keyboard:
    cid = contact.contact_id
    return keyboard([button(t(lang, "btn_approve"), f"ca:{cid}"), button(t(lang, "btn_reject"), f"cr:{cid}")])


def contact_delete_confirm_keyboard(contact: EmergencyContact, lang: str = "es") -> Keyboard:
    return keyboard([button(t(lang, "btn_yes_delete"), f"cdy:{contact.contact_id}"), button(t(lang, "btn_no"), f"c:{contact.contact_id}")])


def fmt_slot(programada) -> str:
    return programada.strftime("%d/%m %H:%M")


# Opciones rápidas del asistente.
INTERVAL_PRESETS = (6, 8, 12, 24)
REMINDER_PRESETS = (30, 60, 90)
AVISOS_PRESETS = tuple(range(1, MAX_REMINDERS_PER_DOSE + 1))


def interval_keyboard() -> Keyboard:
    return keyboard([button(f"{h} h", f"w:intervalo:{h}") for h in INTERVAL_PRESETS])


def reminder_keyboard() -> Keyboard:
    return keyboard([button(f"{m} min", f"w:recordatorio:{m}") for m in REMINDER_PRESETS])


def urgent_keyboard(lang: str = "es") -> Keyboard:
    return keyboard([button(t(lang, "yes"), "w:urgente:si"), button(t(lang, "no"), "w:urgente:no")])


def max_avisos_keyboard() -> Keyboard:
    return keyboard([button(str(n), f"w:avisos:{n}") for n in AVISOS_PRESETS])
