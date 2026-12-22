"""Textos y teclados en línea del bot (sin lógica de negocio)."""

from __future__ import annotations

from typing import Any

from src.models import EmergencyContact, MAX_REMINDERS_PER_DOSE, Medication, slot_code
from src.schedule import DoseSlot

Keyboard = dict[str, Any]

HELP_TEXT = (
    "Comandos disponibles:\n"
    "/nuevo - Registrar un medicamento\n"
    "/medicamentos - Ver, editar, pausar o eliminar tus medicamentos\n"
    "/tome - Confirmar las tomas pendientes\n"
    "/estado - Ver el estado de tus tomas\n"
    "/deshacer - Anular una confirmación\n"
    "/contactos - Gestionar contactos de emergencia\n"
    "/reporte - Generar tu reporte semanal en PDF\n"
    "/cancelar - Cancelar el asistente en curso\n"
    "/ayuda - Mostrar esta ayuda"
)

# Campos editables: nombre visible y texto de la solicitud.
EDITABLE_FIELDS: dict[str, tuple[str, str]] = {
    "nombre": ("Nombre", "Escribe el nuevo nombre del medicamento."),
    "gramaje": ("Gramaje", "Escribe el nuevo gramaje (por ejemplo, 500 mg)."),
    "cantidad": ("Cantidad por toma", "Escribe la nueva cantidad por toma (por ejemplo, 1 tableta)."),
    "intervalo": ("Cada cuántas horas", "¿Cada cuántas horas se toma? (de 1 a 72)"),
    "hora": ("Hora de la primera toma", "Escribe la hora de la primera toma en formato de 24 horas (por ejemplo, 07:00)."),
    "recordatorio": ("Intervalo de recordatorios", "¿Cada cuántos minutos repito el recordatorio? (múltiplo de 5, de 15 a 240)"),
    "avisos": ("Máximo de recordatorios", f"¿Cuántos recordatorios como máximo por toma? (de 1 a {MAX_REMINDERS_PER_DOSE})"),
}


def button(text: str, data: str) -> dict[str, str]:
    return {"text": text, "callback_data": data}


def keyboard(*rows: list[dict[str, str]]) -> Keyboard:
    return {"inline_keyboard": [row for row in rows if row]}


EMPTY_KEYBOARD: Keyboard = {"inline_keyboard": []}


def yes_no(si: bool) -> str:
    return "Sí" if si else "No"


def med_title(med: Medication) -> str:
    return f"{med.nombre} {med.gramaje}".strip()


def med_summary(med: Medication) -> str:
    lines = [
        f"{med_title(med)}",
        f"Cantidad por toma: {med.cantidad}",
        f"Cada {med.intervalo_horas} h, a partir de las {med.hora_inicio}",
        f"Urgente: {yes_no(med.urgente)}",
        f"Recordatorios: cada {med.recordatorio_min} min, máximo {med.max_avisos}",
        f"Estado: {'Activo' if med.activo else 'Pausado'}",
    ]
    if med.fecha_inicio or med.fecha_fin:
        lines.append(f"Vigencia: {med.fecha_inicio or '...'} a {med.fecha_fin or '...'}")
    return "\n".join(lines)


def med_list_keyboard(meds: list[Medication]) -> Keyboard:
    rows = [[button(("" if m.activo else "(pausado) ") + med_title(m), f"m:{m.med_id}")] for m in meds]
    rows.append([button("+ Agregar medicamento", "nuevo")])
    return keyboard(*rows)


def med_detail_keyboard(med: Medication) -> Keyboard:
    mid = med.med_id
    return keyboard(
        [button("Nombre", f"e:{mid}:nombre"), button("Gramaje", f"e:{mid}:gramaje")],
        [button("Cantidad", f"e:{mid}:cantidad"), button("Cada cuántas horas", f"e:{mid}:intervalo")],
        [button("Hora de inicio", f"e:{mid}:hora"), button("Recordatorios", f"e:{mid}:recordatorio")],
        [button("Máx. avisos", f"e:{mid}:avisos"), button(f"Urgente: {yes_no(med.urgente)}", f"tu:{mid}")],
        [button("Pausar" if med.activo else "Reactivar", f"ta:{mid}"), button("Eliminar", f"d:{mid}")],
        [button("« Volver a la lista", "ml")],
    )


def delete_confirm_keyboard(med: Medication) -> Keyboard:
    return keyboard(
        [button("Sí, eliminar", f"dy:{med.med_id}"), button("No", f"m:{med.med_id}")]
    )


def confirm_dose_keyboard(med_id: str, slot: DoseSlot) -> Keyboard:
    return keyboard([button("💊 Ya la tomé", f"tk:{med_id}:{slot_code(slot.programada)}")])


def reminder_text(med: Medication, slot: DoseSlot, numero: int) -> str:
    header = "💊 URGENTE - " if med.urgente else "💊 "
    return (
        f"{header}Recordatorio {numero}/{med.max_avisos}\n"
        f"Es hora de tomar {med_title(med)} ({med.cantidad}).\n"
        f"Toma programada: {fmt_slot(slot.programada)}"
    )


def grouped_reminder_text(items: list[tuple[Medication, DoseSlot, int]]) -> str:
    has_urgent = any(med.urgente for med, _, _ in items)
    header = "💊 URGENTE - Recordatorio de tus medicamentos" if has_urgent else "💊 Recordatorio de tus medicamentos"
    lines = [header, ""]
    for med, slot, numero in items:
        flag = " [URGENTE]" if med.urgente else ""
        lines.append(
            f"• {med_title(med)} ({med.cantidad}){flag} — {fmt_slot(slot.programada)} ({numero}/{med.max_avisos})"
        )
    return "\n".join(lines)


def grouped_reminder_keyboard(items: list[tuple[Medication, DoseSlot, int]]) -> Keyboard:
    rows = [
        [button(f"💊 Tomé {med.nombre}", f"tk:{med.med_id}:{slot_code(slot.programada)}")]
        for med, slot, _ in items
    ]
    rows.append([button("✅ Confirmar todas", "tkall")])
    return keyboard(*rows)


def emergency_alert_text(patient_name: str, med: Medication, slot: DoseSlot) -> str:
    who = patient_name or "Tu contacto"
    return (
        f"⚠️ Alerta de emergencia — Paciente: {who}\n\n"
        f"No se ha confirmado la toma urgente de {med_title(med)} ({med.cantidad}), "
        f"programada para las {fmt_slot(slot.programada)}, tras {med.max_avisos} recordatorios."
    )


def contact_summary(contact: EmergencyContact) -> str:
    estado = "Activo" if contact.activo else "Pendiente de tu aprobación"
    return "\n".join(
        [
            f"Contacto: {contact.nombre or contact.contact_chat_id}",
            f"Estado: {estado}",
            f"Alertas de retraso (urgentes): {yes_no(contact.notificar_retrasos)}",
            f"Reporte semanal (PDF): {yes_no(contact.notificar_reportes)}",
        ]
    )


def contact_list_keyboard(contacts: list[EmergencyContact], can_add: bool) -> Keyboard:
    rows = [
        [button(("" if c.activo else "(pendiente) ") + (c.nombre or str(c.contact_chat_id)), f"c:{c.contact_id}")]
        for c in contacts
    ]
    if can_add:
        rows.append([button("+ Invitar contacto", "cnew")])
    return keyboard(*rows)


def contact_detail_keyboard(contact: EmergencyContact) -> Keyboard:
    cid = contact.contact_id
    rows = []
    if not contact.activo:
        rows.append([button("✅ Aprobar contacto", f"ca:{cid}"), button("❌ Rechazar", f"cr:{cid}")])
    else:
        rows.append([button(f"Retrasos: {yes_no(contact.notificar_retrasos)}", f"ctd:{cid}")])
        rows.append([button(f"Reporte semanal: {yes_no(contact.notificar_reportes)}", f"ctr:{cid}")])
        rows.append([button("Eliminar contacto", f"cd:{cid}")])
    rows.append([button("« Volver a contactos", "cl")])
    return keyboard(*rows)


def contact_approval_keyboard(contact: EmergencyContact) -> Keyboard:
    cid = contact.contact_id
    return keyboard([button("✅ Aprobar contacto", f"ca:{cid}"), button("❌ Rechazar", f"cr:{cid}")])


def contact_delete_confirm_keyboard(contact: EmergencyContact) -> Keyboard:
    return keyboard([button("Sí, eliminar", f"cdy:{contact.contact_id}"), button("No", f"c:{contact.contact_id}")])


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


def urgent_keyboard() -> Keyboard:
    return keyboard([button("Sí", "w:urgente:si"), button("No", "w:urgente:no")])


def max_avisos_keyboard() -> Keyboard:
    return keyboard([button(str(n), f"w:avisos:{n}") for n in AVISOS_PRESETS])
