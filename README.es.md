🇺🇸 [English](README.md) | 🇲🇽 Español

# mezubot

**mezubot** es un bot de **Telegram** serverless construido sobre **Azure Functions (Python 3.13, Flex Consumption)** y **Azure Table Storage** para gestionar y recordar la toma de medicamentos de múltiples usuarios autorizados, con soporte completo en **Español e Inglés**.

## Características actuales (Versión 1.2)

- **Multiusuario con control de acceso por desarrollador:** lista de `chat_id` permitidos (`TELEGRAM_ALLOWED_CHAT_IDS`) más notificación automática al administrador (`TELEGRAM_ADMIN_CHAT_ID`) la primera vez que un usuario nuevo envía `/start` (los `/start` repetidos se ignoran para evitar spam).
- **Soporte bilingüe (Español / Inglés):**
  - Al ejecutar su primer comando, cada usuario autorizado elige su idioma y el bot continúa automáticamente con la acción solicitada (además puede cambiarlo en cualquier momento con `/idioma` o `/lang`).
  - Recordatorios, asistentes, alertas de emergencia y reportes PDF semanales se entregan en el idioma de cada destinatario.
- **Gestión completa de medicamentos desde Telegram:**
  - Asistente paso a paso (`/nuevo`, 8 pasos) para capturar nombre, gramaje, cantidad por toma, intervalo en horas (`1..72`), hora de primera toma, urgencia (`Sí`/`No`), intervalo de recordatorios (`15..240` min en múltiplos de 5) y máximo de recordatorios por toma (`1..5`).
  - Panel interactivo (`/medicamentos`) con botones en línea para editar cualquier campo, pausar/reactivar o eliminar medicamentos.
- **Recordatorios inteligentes, agrupados e idempotentes:**
  - Si dos o más medicamentos coinciden en el mismo horario de recordatorio, se envían en **un solo mensaje** con `💊` y un botón independiente por medicamento (confirmar uno conserva los botones pendientes).
  - Ventanas dinámicas sin traslape (`[programada - intervalo/3, programada + 2*intervalo/3)`).
  - Seguimiento de `avisos_enviados` en Table Storage para evitar duplicados o ráfagas.
- **Contactos de emergencia por enlace de invitación (`/contactos`):**
  - Enlaces de un solo uso con vigencia de 24 h, confirmación explícita del paciente antes de activarse, tope de 3 contactos por paciente y aislamiento de rol.
  - Alertas automáticas tras agotar avisos urgentes (+30 min de margen de gracia) y envío del **reporte semanal en PDF** (lunes 09:00 `America/Mexico_City`, o bajo demanda con `/reporte`).
- **Aislamiento de datos:** particionado por `chat_id` en 5 tablas (`usuarios`, `medicamentos`, `tomas`, `sesiones`, `contactos`), compatible tanto con *Connection String* como con *Managed Identity*.

## Comandos del bot

| Comando (ES) | Alias (EN) | Descripción |
|---|---|---|
| `/start` | `/start` | Muestra bienvenida o solicita acceso con `chat_id` |
| `/nuevo` | `/new` | Inicia el asistente para registrar un medicamento |
| `/medicamentos` | `/meds` | Lista tus medicamentos para ver, editar, pausar o eliminar |
| `/tome` | `/taken` | Confirma tomas pendientes en la ventana actual |
| `/estado` | `/status` | Consulta el estado actual y la próxima toma de cada medicamento |
| `/deshacer` | `/undo` | Anula una confirmación de la ventana actual |
| `/contactos` | `/contacts` | Invita, aprueba, configura o elimina contactos de emergencia |
| `/reporte` | `/report` | Genera y envía tu reporte semanal de adherencia en PDF |
| `/idioma` | `/lang` | Cambia el idioma del bot (Español / English) |
| `/cancelar` | `/cancel` | Cancela el asistente de alta o edición en curso |
| `/ayuda` | `/help` | Muestra los comandos disponibles |

## Configuración de entorno

Copia `.env.example` a `.env` (excluido de Git y de Azure mediante `.gitignore` y `.funcignore`) y configura las mismas variables en tu Function App (**Settings -> Environment variables**):

- `TELEGRAM_BOT_TOKEN`: Token HTTP API entregado por `@BotFather`.
- `TELEGRAM_WEBHOOK_SECRET`: Cadena secreta aleatoria para validar `X-Telegram-Bot-Api-Secret-Token`.
- `TELEGRAM_ALLOWED_CHAT_IDS`: Lista de `chat_id` autorizados separados por comas.
- `TELEGRAM_ADMIN_CHAT_ID`: `chat_id` del administrador/desarrollador (siempre tiene acceso y recibe solicitudes).
- `APP_TIMEZONE`: Zona horaria predeterminada (`America/Mexico_City`).
- `TABLE_PREFIX`: Prefijo alfanumérico opcional para las tablas de almacenamiento.
- `TELEGRAM_BOT_USERNAME`: *(Opcional)* `@usuario` del bot sin `@` para generar enlaces de invitación (si se omite, se consulta automáticamente con `getMe`).

## Pruebas unitarias y demo PDF local

El proyecto incluye una suite de pruebas sin dependencias de red ni de Azure (usando repositorio en memoria y cliente simulado de Telegram):

```bash
python3 -m unittest discover -s tests -v
```

Generar un reporte semanal PDF de ejemplo en local (español o inglés):

```bash
python3 scripts/analysis.py --demo --lang es -o reporte_semanal_demo.pdf
```

## Preparado para próximas iteraciones

El modelo de datos y el motor de horarios ya dejan base lista para:
1. **Tomas temporales** (`fecha_inicio` y `fecha_fin` ya soportadas en el cálculo de horarios; solo falta capturarlas en el asistente `/nuevo`).
2. **Despliegue automático con GitHub Actions** y **panel web** opcional.

> **Aviso:** mezubot es un proyecto personal de aprendizaje, no un dispositivo médico. No sustituye alarmas ni las indicaciones de tu médico.
