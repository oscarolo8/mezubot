"""Catálogo de internacionalización (Español / Inglés) sin dependencias externas."""

from __future__ import annotations

from typing import Any

DEFAULT_LANG = "es"
SUPPORTED_LANGS = ("es", "en")

UNAUTHORIZED_START_TEXT = (
    "Thanks for messaging mezubot, this bot's access is not open to the public, "
    "contact with the developer and share your chat_id with him.\n"
    "Gracias por contactar con mezubot, el acceso a este bot aun no está abierto "
    "al público, contacta con el desarrollador y comparte tu chat_id con el.\n"
    "chat id: {chat_id}"
)

CHOOSE_LANG_TEXT = "Please choose your language / Por favor elige tu idioma:"

STRINGS: dict[str, dict[str, str]] = {
    "es": {
        "yes": "Sí",
        "no": "No",
        "active": "Activo",
        "paused": "Pausado",
        "paused_tag": "(pausado) ",
        "pending_tag": "(pendiente) ",
        "help_text": (
            "Comandos disponibles:\n"
            "/nuevo - Registrar un medicamento\n"
            "/medicamentos - Ver, editar, pausar o eliminar tus medicamentos\n"
            "/tome - Confirmar las tomas pendientes\n"
            "/estado - Ver el estado de tus tomas\n"
            "/deshacer - Anular una confirmación\n"
            "/contactos - Gestionar contactos de emergencia\n"
            "/reporte - Generar tu reporte semanal en PDF\n"
            "/idioma - Cambiar idioma (Español / English)\n"
            "/cancelar - Cancelar el asistente en curso\n"
            "/ayuda - Mostrar esta ayuda"
        ),
        "lang_saved": "Idioma configurado: Español 🇲🇽",
        "lang_picker_prompt": "Elige tu idioma preferido:",
        "start_greeting_named": "Hola, {name}. Te ayudaré a recordar tus medicamentos.\n\n{help}",
        "start_greeting_anon": "Hola. Te ayudaré a recordar tus medicamentos.\n\n{help}",
        "unknown_command": "No conozco ese comando.\n\n{help}",
        "unknown_message": "No entendí el mensaje.\n\n{help}",
        "cancelled": "Listo, no hay ningún asistente en curso.",
        # Validaciones
        "val_empty": "{label} no puede estar vacío.",
        "val_maxlen": "{label} admite hasta {max_len} caracteres.",
        "val_int_range": "{label} debe ser un número entero entre {min} y {max}.",
        "val_between": "{label} debe estar entre {min} y {max}.",
        "val_rem_mult5": "El intervalo de recordatorio debe ser múltiplo de 5 minutos.",
        "val_hour_fmt": "Escribe la hora en formato de 24 horas, por ejemplo 07:00 o 19:30.",
        "val_hour_invalid": "Hora inválida. Usa valores de 00:00 a 23:59.",
        "val_bool": "Responde sí o no.",
        "lbl_nombre": "El nombre",
        "lbl_gramaje": "El gramaje",
        "lbl_cantidad": "La cantidad por toma",
        "lbl_intervalo": "El intervalo",
        "lbl_recordatorio": "El intervalo de recordatorio",
        "lbl_avisos": "El máximo de recordatorios",
        # Campos editables
        "ef_nombre_label": "Nombre",
        "ef_nombre_q": "Escribe el nuevo nombre del medicamento.",
        "ef_gramaje_label": "Gramaje",
        "ef_gramaje_q": "Escribe el nuevo gramaje (por ejemplo, 500 mg).",
        "ef_cantidad_label": "Cantidad por toma",
        "ef_cantidad_q": "Escribe la nueva cantidad por toma (por ejemplo, 1 tableta).",
        "ef_intervalo_label": "Cada cuántas horas",
        "ef_intervalo_q": "¿Cada cuántas horas se toma? (de 1 a 72)",
        "ef_hora_label": "Hora de la primera toma",
        "ef_hora_q": "Escribe la hora de la primera toma en formato de 24 horas (por ejemplo, 07:00).",
        "ef_recordatorio_label": "Intervalo de recordatorios",
        "ef_recordatorio_q": "¿Cada cuántos minutos repito el recordatorio? (múltiplo de 5, de 15 a 240)",
        "ef_avisos_label": "Máximo de recordatorios",
        "ef_avisos_q": "¿Cuántos recordatorios como máximo por toma? (de 1 a {max})",
        # Resumen y botones de medicamentos
        "med_qty": "Cantidad por toma: {qty}",
        "med_sched": "Cada {hours} h, a partir de las {start}",
        "med_urgent": "Urgente: {val}",
        "med_rem": "Recordatorios: cada {mins} min, máximo {max}",
        "med_status": "Estado: {val}",
        "med_dates": "Vigencia: {start} a {end}",
        "btn_add_med": "+ Agregar medicamento",
        "btn_name": "Nombre",
        "btn_dosage": "Gramaje",
        "btn_qty": "Cantidad",
        "btn_interval": "Cada cuántas horas",
        "btn_start_hour": "Hora de inicio",
        "btn_reminders": "Recordatorios",
        "btn_max_rem": "Máx. avisos",
        "btn_urgent": "Urgente: {val}",
        "btn_pause": "Pausar",
        "btn_resume": "Reactivar",
        "btn_delete": "Eliminar",
        "btn_back_meds": "« Volver a la lista",
        "btn_yes_delete": "Sí, eliminar",
        "btn_no": "No",
        "btn_taken_one": "💊 Ya la tomé",
        "btn_taken_named": "💊 Tomé {name}",
        "btn_confirm_all": "✅ Confirmar todas",
        "meds_empty": "Aún no tienes medicamentos registrados.",
        "meds_list_title": "Tus medicamentos. Elige uno para ver o editar:",
        "med_not_found": "Ese medicamento ya no existe.",
        "med_delete_confirm": "¿Eliminar {title}? El historial de tomas se conserva.",
        "med_deleted": "{title} eliminado.",
        "cb_deleted": "Eliminado.",
        "cb_urgent_updated": "Urgencia actualizada.",
        "cb_resumed": "Medicamento reactivado.",
        "cb_paused": "Medicamento pausado.",
        "cb_unknown": "Acción no reconocida.",
        "cb_invalid_btn": "Botón inválido.",
        "cb_stale": "Esta opción ya no está disponible.",
        # Asistente /nuevo y edición
        "wiz_limit": "Llegaste al límite de {max} medicamentos. Elimina alguno con /medicamentos.",
        "wiz_intro": "Vamos a registrar un medicamento. Puedes escribir /cancelar en cualquier momento.",
        "wiz_s1": "Paso 1/8. ¿Cómo se llama el medicamento?",
        "wiz_s2": "Paso 2/8. ¿Cuál es el gramaje? (por ejemplo, 500 mg)",
        "wiz_s3": "Paso 3/8. ¿Cuánto tomas en cada toma? (por ejemplo, 1 tableta)",
        "wiz_s4": "Paso 4/8. ¿Cada cuántas horas? Elige una opción o escribe un número de 1 a 72.",
        "wiz_s5": "Paso 5/8. ¿A qué hora es la primera toma del día? Formato de 24 horas, por ejemplo 07:00.",
        "wiz_s6": "Paso 6/8. ¿Es un medicamento urgente? (no debe omitirse)",
        "wiz_s7": "Paso 7/8. Si no confirmas, ¿cada cuántos minutos te lo recuerdo? Elige o escribe un múltiplo de 5 entre 15 y 240.",
        "wiz_s8": "Paso 8/8. ¿Cuántos recordatorios como máximo te mando por toma? Elige o escribe un número de 1 a {max}.",
        "wiz_saved": "Medicamento registrado:\n\n{summary}{next_line}",
        "wiz_next_dose": "\n\nPróxima toma: {slot}",
        "edit_prompt": "{name} - {label}\nValor actual: {current}\n\n{question}\n(/cancelar para salir)",
        "edit_saved": "Cambios guardados:\n\n{summary}{next_line}",
        # Recordatorios y confirmaciones
        "rem_header": "💊 Recordatorio {num}/{max}",
        "rem_header_urgent": "💊 URGENTE - Recordatorio {num}/{max}",
        "rem_body": "Es hora de tomar {title} ({qty}).\nToma programada: {slot}",
        "rem_group_header": "💊 Recordatorio de tus medicamentos",
        "rem_group_header_urgent": "💊 URGENTE - Recordatorio de tus medicamentos",
        "rem_group_urgent_tag": " [URGENTE]",
        "tome_none": "No tienes tomas pendientes en este momento.",
        "tome_one_ok": "Confirmada: {title}, toma de las {slot}.",
        "tome_choose": "Tienes varias tomas pendientes. ¿Cuál tomaste?",
        "tome_cb_confirmed": "✅ {title}: toma de las {slot} confirmada.",
        "tome_cb_part": "✅ {title} confirmada.",
        "tome_cb_already": "Ya estaba confirmada.",
        "tome_cb_ok": "Toma confirmada.",
        "tome_all_ok": "✅ Confirmadas {count} tomas.",
        "tome_all_cb": "Tomas confirmadas.",
        "med_fallback": "Medicamento",
        "estado_empty": "Aún no tienes medicamentos. Usa /nuevo para registrar uno.",
        "estado_title": "Estado de tus tomas:\n\n{body}",
        "estado_paused": "- {title}: pausado",
        "estado_confirmed": "CONFIRMADA",
        "estado_not_yet": "aún no es hora",
        "estado_pending": "PENDIENTE",
        "estado_dose_line": "  Toma de las {slot}: {state}",
        "estado_next_line": "  Próxima: {slot}",
        "undo_none": "No hay confirmaciones que deshacer en este momento.",
        "undo_one_ok": "Anulada la confirmación de {title} ({slot}). Los avisos se reanudan en el siguiente horario.",
        "undo_choose": "¿Qué confirmación quieres anular?",
        "undo_cb_ok_msg": "Confirmación anulada. Los avisos se reanudan en el siguiente horario.",
        "undo_cb_ok": "Confirmación anulada.",
        "undo_cb_none": "No había confirmación que anular.",
        # Contactos de emergencia e invitaciones
        "contacts_empty": (
            "Aún no tienes contactos de emergencia (máximo {max}).\n"
            "Invita a un familiar para que reciba alertas de tomas urgentes y tu reporte semanal."
        ),
        "contacts_title": "Tus contactos de emergencia ({count}/{max}). Elige uno para configurar:",
        "contact_summary": (
            "Contacto: {name}\n"
            "Estado: {state}\n"
            "Alertas de retraso (urgentes): {delays}\n"
            "Reporte semanal (PDF): {reports}"
        ),
        "contact_state_pending": "Pendiente de tu aprobación",
        "btn_invite_contact": "+ Invitar contacto",
        "btn_approve": "✅ Aprobar contacto",
        "btn_reject": "❌ Rechazar",
        "btn_delays": "Retrasos: {val}",
        "btn_weekly_rep": "Reporte semanal: {val}",
        "btn_del_contact": "Eliminar contacto",
        "btn_back_contacts": "« Volver a contactos",
        "contact_limit": "Ya tienes el máximo de {max} contactos de emergencia.",
        "cb_limit": "Límite alcanzado.",
        "invite_link_msg": (
            "Comparte este enlace de un solo uso (válido por 24 horas) con tu contacto de emergencia:\n\n"
            "{link}\n\n"
            "Cuando abra el enlace y pulse Iniciar, te pediré tu confirmación antes de activarlo."
        ),
        "invite_cmd_msg": (
            "Pide a tu contacto de emergencia que envíe este mensaje al bot (válido por 24 horas):\n\n"
            "/start {prefix}{code}"
        ),
        "cb_link_created": "Enlace generado.",
        "invite_invalid": "Este enlace de invitación no es válido.",
        "invite_used": "Este enlace de invitación ya fue usado o no es válido.",
        "invite_expired": "Este enlace de invitación caducó. Pide uno nuevo al paciente.",
        "invite_self": "No puedes agregarte a ti mismo como contacto de emergencia.",
        "invite_dup": "Ya estás registrado como contacto de emergencia de este paciente.",
        "invite_full": "El paciente ya alcanzó el límite de contactos de emergencia.",
        "invite_sent_contact": "Solicitud enviada a {patient}. Recibirás alertas y reportes en cuanto apruebe tu vinculación.",
        "invite_req_patient": (
            "Solicitud de contacto de emergencia:\n{name}{username} abrió tu enlace de invitación.\n\n"
            "¿Confirmas agregarlo como contacto de emergencia?"
        ),
        "contact_invalid": "Contacto inválido.",
        "contact_not_found": "Ese contacto ya no existe.",
        "contact_approved_patient": "Contacto aprobado:\n\n{summary}",
        "contact_approved_contact": "Tu vinculación como contacto de emergencia de {patient} fue aprobada.",
        "cb_approved": "Contacto aprobado.",
        "contact_rejected": "Solicitud de {name} rechazada.",
        "cb_rejected": "Solicitud rechazada.",
        "cb_delays_updated": "Preferencia de retrasos actualizada.",
        "cb_reports_updated": "Preferencia de reportes actualizada.",
        "contact_del_confirm": "¿Eliminar a {name} de tus contactos de emergencia?",
        "contact_deleted": "{name} eliminado de tus contactos.",
        "cb_contact_deleted": "Contacto eliminado.",
        "patient_fallback": "el paciente",
        "emergency_alert": (
            "⚠️ Alerta de emergencia — Paciente: {patient}\n\n"
            "No se ha confirmado la toma urgente de {title} ({qty}), "
            "programada para las {slot}, tras {max} recordatorios."
        ),
        # Reporte semanal PDF y captions
        "rep_caption_patient": "Reporte semanal ({start} - {end}): {pct}% de adherencia ({done}/{exp} tomas).",
        "rep_caption_contact": "Reporte semanal — Paciente: {patient}\nPeriodo: {start} - {end} · Adherencia: {pct}% ({done}/{exp}).",
        "pdf_filename": "reporte_semanal_{date}.pdf",
        "pdf_kicker": "MEZUBOT  ·  ANÁLISIS SEMANAL DE ADHERENCIA",
        "pdf_patient": "Paciente: {name}",
        "pdf_period": "Periodo: {period}",
        "pdf_kpi1_title": "Adherencia global",
        "pdf_kpi1_delta": "{sign}{delta:.1f}% vs semana anterior",
        "pdf_kpi1_sub": "Confirmaciones sobre tomas esperadas",
        "pdf_kpi2_title": "Tomas realizadas",
        "pdf_kpi2_sub": "{missed} omitidas en la semana",
        "pdf_kpi3_title": "Demora promedio",
        "pdf_kpi3_sub": "Tras la hora programada",
        "pdf_card_bar_title": "Cumplimiento por medicamento",
        "pdf_card_bar_sub": "Tomas confirmadas vs esperadas (%)",
        "pdf_no_meds": "Sin medicamentos activos esta semana",
        "pdf_card_ring_title": "Puntualidad y ritmo diario",
        "pdf_leg_ontime": "A tiempo: {n}",
        "pdf_leg_late": "Retraso: {n}",
        "pdf_leg_missed": "Omitidas: {n}",
        "pdf_daily_title": "Cumplimiento por día",
        "pdf_card_tbl_title": "Detalle por medicamento",
        "pdf_card_tbl_sub": "Tomas esperadas vs realizadas, hora promedio real y demora",
        "pdf_col_med": "Medicamento",
        "pdf_col_exp": "Esperadas",
        "pdf_col_done": "Realizadas",
        "pdf_col_pct": "Cumpl.",
        "pdf_col_avg": "Hora prom.",
        "pdf_col_delay": "Demora",
        "pdf_col_status": "Estado",
        "pdf_badge_opt": "Óptimo",
        "pdf_badge_rev": "Revisar",
        "pdf_badge_crit": "Crítico",
        "pdf_tbl_empty": "Registra medicamentos con /nuevo para ver tu análisis semanal aquí.",
        "pdf_urgent_note": "* Medicamento marcado como urgente.",
        "pdf_footer": "mezubot  ·  Reporte informativo de adherencia; no sustituye valoración médica.",
    },
    "en": {
        "yes": "Yes",
        "no": "No",
        "active": "Active",
        "paused": "Paused",
        "paused_tag": "(paused) ",
        "pending_tag": "(pending) ",
        "help_text": (
            "Available commands:\n"
            "/new - Register a medication\n"
            "/meds - View, edit, pause, or delete your medications\n"
            "/taken - Confirm pending doses\n"
            "/status - View status of your doses\n"
            "/undo - Undo a confirmation\n"
            "/contacts - Manage emergency contacts\n"
            "/report - Generate your weekly PDF report\n"
            "/lang - Switch language (English / Español)\n"
            "/cancel - Cancel the active wizard\n"
            "/help - Show this help"
        ),
        "lang_saved": "Language set: English 🇺🇸",
        "lang_picker_prompt": "Choose your preferred language:",
        "start_greeting_named": "Hi, {name}. I'll help you stay on top of your medications.\n\n{help}",
        "start_greeting_anon": "Hi! I'll help you stay on top of your medications.\n\n{help}",
        "unknown_command": "I don't recognize that command.\n\n{help}",
        "unknown_message": "I didn't understand that message.\n\n{help}",
        "cancelled": "Done, no active wizard right now.",
        # Validations
        "val_empty": "{label} cannot be empty.",
        "val_maxlen": "{label} allows up to {max_len} characters.",
        "val_int_range": "{label} must be a whole number between {min} and {max}.",
        "val_between": "{label} must be between {min} and {max}.",
        "val_rem_mult5": "Reminder interval must be a multiple of 5 minutes.",
        "val_hour_fmt": "Enter the time in 24-hour format, e.g. 07:00 or 19:30.",
        "val_hour_invalid": "Invalid time. Use values from 00:00 to 23:59.",
        "val_bool": "Please answer yes or no.",
        "lbl_nombre": "Name",
        "lbl_gramaje": "Dosage",
        "lbl_cantidad": "Amount per dose",
        "lbl_intervalo": "Interval",
        "lbl_recordatorio": "Reminder interval",
        "lbl_avisos": "Maximum reminders",
        # Editable fields
        "ef_nombre_label": "Name",
        "ef_nombre_q": "Enter the new medication name.",
        "ef_gramaje_label": "Dosage",
        "ef_gramaje_q": "Enter the new dosage (e.g., 500 mg).",
        "ef_cantidad_label": "Amount per dose",
        "ef_cantidad_q": "Enter the new amount per dose (e.g., 1 tablet).",
        "ef_intervalo_label": "Every how many hours",
        "ef_intervalo_q": "Every how many hours do you take it? (1 to 72)",
        "ef_hora_label": "First dose time",
        "ef_hora_q": "Enter the first dose time in 24-hour format (e.g., 07:00).",
        "ef_recordatorio_label": "Reminder interval",
        "ef_recordatorio_q": "Every how many minutes should I repeat reminders? (multiple of 5, from 15 to 240)",
        "ef_avisos_label": "Max reminders",
        "ef_avisos_q": "How many reminders at most per dose? (1 to {max})",
        # Medication summary & buttons
        "med_qty": "Amount per dose: {qty}",
        "med_sched": "Every {hours} h, starting at {start}",
        "med_urgent": "Urgent: {val}",
        "med_rem": "Reminders: every {mins} min, max {max}",
        "med_status": "Status: {val}",
        "med_dates": "Active dates: {start} to {end}",
        "btn_add_med": "+ Add medication",
        "btn_name": "Name",
        "btn_dosage": "Dosage",
        "btn_qty": "Amount",
        "btn_interval": "Interval (h)",
        "btn_start_hour": "Start time",
        "btn_reminders": "Reminders",
        "btn_max_rem": "Max reminders",
        "btn_urgent": "Urgent: {val}",
        "btn_pause": "Pause",
        "btn_resume": "Resume",
        "btn_delete": "Delete",
        "btn_back_meds": "« Back to list",
        "btn_yes_delete": "Yes, delete",
        "btn_no": "No",
        "btn_taken_one": "💊 Taken",
        "btn_taken_named": "💊 Took {name}",
        "btn_confirm_all": "✅ Confirm all",
        "meds_empty": "You don't have any medications registered yet.",
        "meds_list_title": "Your medications. Choose one to view or edit:",
        "med_not_found": "That medication no longer exists.",
        "med_delete_confirm": "Delete {title}? Past dose history will be kept.",
        "med_deleted": "{title} deleted.",
        "cb_deleted": "Deleted.",
        "cb_urgent_updated": "Urgency updated.",
        "cb_resumed": "Medication resumed.",
        "cb_paused": "Medication paused.",
        "cb_unknown": "Unrecognized action.",
        "cb_invalid_btn": "Invalid button.",
        "cb_stale": "This option is no longer available.",
        # Wizard /new & editing
        "wiz_limit": "You reached the limit of {max} medications. Delete one using /meds.",
        "wiz_intro": "Let's register a medication. You can type /cancel at any time.",
        "wiz_s1": "Step 1/8. What is the medication's name?",
        "wiz_s2": "Step 2/8. What is the dosage? (e.g., 500 mg)",
        "wiz_s3": "Step 3/8. How much do you take per dose? (e.g., 1 tablet)",
        "wiz_s4": "Step 4/8. Every how many hours? Pick an option or type a number from 1 to 72.",
        "wiz_s5": "Step 5/8. What time is the first dose of the day? 24-hour format, e.g. 07:00.",
        "wiz_s6": "Step 6/8. Is this an urgent medication? (should not be missed)",
        "wiz_s7": "Step 7/8. If unconfirmed, every how many minutes should I remind you? Pick or type a multiple of 5 between 15 and 240.",
        "wiz_s8": "Step 8/8. How many reminders at most per dose? Pick or type a number from 1 to {max}.",
        "wiz_saved": "Medication registered:\n\n{summary}{next_line}",
        "wiz_next_dose": "\n\nNext dose: {slot}",
        "edit_prompt": "{name} - {label}\nCurrent value: {current}\n\n{question}\n(/cancel to exit)",
        "edit_saved": "Changes saved:\n\n{summary}{next_line}",
        # Reminders & confirmations
        "rem_header": "💊 Reminder {num}/{max}",
        "rem_header_urgent": "💊 URGENT - Reminder {num}/{max}",
        "rem_body": "Time to take {title} ({qty}).\nScheduled dose: {slot}",
        "rem_group_header": "💊 Medication reminder",
        "rem_group_header_urgent": "💊 URGENT - Medication reminder",
        "rem_group_urgent_tag": " [URGENT]",
        "tome_none": "You have no pending doses right now.",
        "tome_one_ok": "Confirmed: {title}, {slot} dose.",
        "tome_choose": "You have multiple pending doses. Which one did you take?",
        "tome_cb_confirmed": "✅ {title}: {slot} dose confirmed.",
        "tome_cb_part": "✅ {title} confirmed.",
        "tome_cb_already": "Already confirmed.",
        "tome_cb_ok": "Dose confirmed.",
        "tome_all_ok": "✅ Confirmed {count} doses.",
        "tome_all_cb": "Doses confirmed.",
        "med_fallback": "Medication",
        "estado_empty": "You don't have any medications yet. Use /new to add one.",
        "estado_title": "Status of your doses:\n\n{body}",
        "estado_paused": "- {title}: paused",
        "estado_confirmed": "CONFIRMED",
        "estado_not_yet": "not due yet",
        "estado_pending": "PENDING",
        "estado_dose_line": "  {slot} dose: {state}",
        "estado_next_line": "  Next: {slot}",
        "undo_none": "There are no confirmations to undo right now.",
        "undo_one_ok": "Undid confirmation for {title} ({slot}). Reminders will resume at the next scheduled interval.",
        "undo_choose": "Which confirmation would you like to undo?",
        "undo_cb_ok_msg": "Confirmation undone. Reminders will resume at the next scheduled interval.",
        "undo_cb_ok": "Confirmation undone.",
        "undo_cb_none": "No confirmation to undo.",
        # Emergency contacts & invites
        "contacts_empty": (
            "You don't have any emergency contacts yet (max {max}).\n"
            "Invite a trusted person to receive urgent missed-dose alerts and your weekly report."
        ),
        "contacts_title": "Your emergency contacts ({count}/{max}). Choose one to configure:",
        "contact_summary": (
            "Contact: {name}\n"
            "Status: {state}\n"
            "Missed-dose alerts (urgent): {delays}\n"
            "Weekly report (PDF): {reports}"
        ),
        "contact_state_pending": "Pending your approval",
        "btn_invite_contact": "+ Invite contact",
        "btn_approve": "✅ Approve contact",
        "btn_reject": "❌ Reject",
        "btn_delays": "Alerts: {val}",
        "btn_weekly_rep": "Weekly report: {val}",
        "btn_del_contact": "Remove contact",
        "btn_back_contacts": "« Back to contacts",
        "contact_limit": "You already reached the maximum of {max} emergency contacts.",
        "cb_limit": "Limit reached.",
        "invite_link_msg": (
            "Share this one-time link (valid for 24 hours) with your emergency contact:\n\n"
            "{link}\n\n"
            "Once they open it and tap Start, I'll ask for your approval before activating them."
        ),
        "invite_cmd_msg": (
            "Ask your emergency contact to send this message to the bot (valid for 24 hours):\n\n"
            "/start {prefix}{code}"
        ),
        "cb_link_created": "Link generated.",
        "invite_invalid": "This invite link is invalid.",
        "invite_used": "This invite link has already been used or is invalid.",
        "invite_expired": "This invite link has expired. Ask the patient for a new one.",
        "invite_self": "You cannot add yourself as an emergency contact.",
        "invite_dup": "You are already registered as an emergency contact for this patient.",
        "invite_full": "This patient has already reached their emergency contact limit.",
        "invite_sent_contact": "Request sent to {patient}. You'll receive alerts and reports once they approve your link.",
        "invite_req_patient": (
            "Emergency contact request:\n{name}{username} opened your invite link.\n\n"
            "Do you approve adding them as an emergency contact?"
        ),
        "contact_invalid": "Invalid contact.",
        "contact_not_found": "That contact no longer exists.",
        "contact_approved_patient": "Contact approved:\n\n{summary}",
        "contact_approved_contact": "Your link as an emergency contact for {patient} was approved.",
        "cb_approved": "Contact approved.",
        "contact_rejected": "Request from {name} rejected.",
        "cb_rejected": "Request rejected.",
        "cb_delays_updated": "Alert preference updated.",
        "cb_reports_updated": "Report preference updated.",
        "contact_del_confirm": "Remove {name} from your emergency contacts?",
        "contact_deleted": "{name} removed from your contacts.",
        "cb_contact_deleted": "Contact removed.",
        "patient_fallback": "the patient",
        "emergency_alert": (
            "⚠️ Emergency alert — Patient: {patient}\n\n"
            "The urgent dose of {title} ({qty}), scheduled for {slot}, "
            "has not been confirmed after {max} reminders."
        ),
        # Weekly PDF report & captions
        "rep_caption_patient": "Weekly report ({start} - {end}): {pct}% adherence ({done}/{exp} doses).",
        "rep_caption_contact": "Weekly report — Patient: {patient}\nPeriod: {start} - {end} · Adherence: {pct}% ({done}/{exp}).",
        "pdf_filename": "weekly_report_{date}.pdf",
        "pdf_kicker": "MEZUBOT  ·  WEEKLY ADHERENCE ANALYSIS",
        "pdf_patient": "Patient: {name}",
        "pdf_period": "Period: {period}",
        "pdf_kpi1_title": "Overall adherence",
        "pdf_kpi1_delta": "{sign}{delta:.1f}% vs previous week",
        "pdf_kpi1_sub": "Confirmed vs expected doses",
        "pdf_kpi2_title": "Completed doses",
        "pdf_kpi2_sub": "{missed} missed this week",
        "pdf_kpi3_title": "Average delay",
        "pdf_kpi3_sub": "After scheduled time",
        "pdf_card_bar_title": "Adherence by medication",
        "pdf_card_bar_sub": "Confirmed vs expected doses (%)",
        "pdf_no_meds": "No active medications this week",
        "pdf_card_ring_title": "Punctuality & daily rhythm",
        "pdf_leg_ontime": "On time: {n}",
        "pdf_leg_late": "Delayed: {n}",
        "pdf_leg_missed": "Missed: {n}",
        "pdf_daily_title": "Daily adherence",
        "pdf_card_tbl_title": "Medication breakdown",
        "pdf_card_tbl_sub": "Expected vs completed doses, avg confirmation time & delay",
        "pdf_col_med": "Medication",
        "pdf_col_exp": "Expected",
        "pdf_col_done": "Taken",
        "pdf_col_pct": "Rate",
        "pdf_col_avg": "Avg time",
        "pdf_col_delay": "Delay",
        "pdf_col_status": "Status",
        "pdf_badge_opt": "Optimal",
        "pdf_badge_rev": "Review",
        "pdf_badge_crit": "Critical",
        "pdf_tbl_empty": "Register medications with /new to see your weekly analysis here.",
        "pdf_urgent_note": "* Medication marked as urgent.",
        "pdf_footer": "mezubot  ·  Informational adherence report; not a substitute for medical advice.",
    },
}

MONTHS: dict[str, tuple[str, ...]] = {
    "es": ("ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"),
    "en": ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"),
}

DAYS: dict[str, tuple[str, ...]] = {
    "es": ("L", "M", "X", "J", "V", "S", "D"),
    "en": ("M", "T", "W", "T", "F", "S", "S"),
}


def normalize_lang(lang: str | None) -> str:
    """Devuelve `'en'` o `'es'` (predeterminado `'es'`)."""
    if lang and lang.strip().lower().startswith("en"):
        return "en"
    return DEFAULT_LANG


def detect_lang(language_code: str | None) -> str:
    """Detecta idioma inicial a partir del `language_code` de Telegram."""
    return normalize_lang(language_code)


def t(lang: str | None, key: str, **kwargs: Any) -> str:
    """Obtiene una cadena traducida formateada con `kwargs`."""
    code = normalize_lang(lang)
    template = STRINGS[code][key]
    return template.format(**kwargs) if kwargs else template
