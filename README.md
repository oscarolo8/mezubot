🇺🇸 English | 🇲🇽 [Español](README.es.md)

# mezubot

**mezubot** is a serverless **Telegram** bot built on **Azure Functions (Python 3.13, Flex Consumption)** and **Azure Table Storage** that helps multiple authorized users track and remember their medications—with full **English / Spanish** support.

## Features (Version 1.2)

- **Multi-user with developer-controlled access:** allowlist via `TELEGRAM_ALLOWED_CHAT_IDS`, plus automatic notification to `TELEGRAM_ADMIN_CHAT_ID` the first time a new user sends `/start` (repeated `/start` requests are silently ignored to prevent spam).
- **Bilingual experience (English & Spanish):**
  - Authorized users pick their preferred language on their first command (and continue immediately with what they requested), or switch anytime with `/lang` (`/idioma`).
  - Reminders, wizards, emergency alerts, and weekly PDF reports are localized per recipient.
- **Full medication management inside Telegram:**
  - Step-by-step wizard (`/new`, 8 steps) to configure name, dosage, amount per dose, interval (`1..72` h), first dose time, urgency (`Yes`/`No`), reminder interval (`15..240` min, multiple of 5), and max reminders per dose (`1..5`).
  - Interactive panel (`/meds`) with inline buttons to edit any field, pause/resume, or delete medications.
- **Smart, grouped, and idempotent reminders:**
  - When two or more medications share the same reminder time, they are sent in **a single message** with `💊` and individual confirmation buttons (confirming one preserves the remaining buttons).
  - Non-overlapping dynamic confirmation windows (`[scheduled - interval/3, scheduled + 2*interval/3)`).
  - Tracks `avisos_enviados` in Table Storage to prevent duplicates or bursts after delayed timer runs.
- **Emergency contacts via invite links (`/contacts`):**
  - Single-use invite links (24-hour expiration), explicit patient approval before activation, cap of 3 contacts per patient, and strict role isolation.
  - Automatic alerts after urgent doses exhaust their reminders (+30 min grace period) and **weekly PDF adherence reports** (Mondays 09:00 `America/Mexico_City`, or on demand via `/report`).
- **Lightweight pure-Python PDF engine:** generates ~6 KB vector weekly reports using only the Python standard library (`src/pdf_canvas.py`), avoiding heavy dependencies like `pandas`/`matplotlib` in serverless 512 MB instances.
- **Per-user data isolation:** partitioned by `chat_id` across 5 tables (`usuarios`, `medicamentos`, `tomas`, `sesiones`, `contactos`), supporting both *Connection String* and *Managed Identity*.

## Bot commands

| Command (EN) | Alias (ES) | Description |
|---|---|---|
| `/start` | `/start` | Welcome message or access request with `chat_id` |
| `/new` | `/nuevo` | Start the wizard to register a medication |
| `/meds` | `/medicamentos` | View, edit, pause, or delete medications |
| `/taken` | `/tome` | Confirm pending doses in the current window |
| `/status` | `/estado` | Check current status and upcoming doses |
| `/undo` | `/deshacer` | Undo a confirmation in the current window |
| `/contacts` | `/contactos` | Invite, approve, configure, or remove emergency contacts |
| `/report` | `/reporte` | Generate and send your weekly adherence PDF report |
| `/lang` | `/idioma` | Switch language (English / Español) |
| `/cancel` | `/cancelar` | Cancel the active wizard |
| `/help` | `/ayuda` | Show available commands |

## Environment configuration

Copy `.env.example` to `.env` (excluded from Git and Azure deployments via `.gitignore` and `.funcignore`), and configure the same variables in your Azure Function App (**Settings → Environment variables**):

- `TELEGRAM_BOT_TOKEN`: HTTP API token from `@BotFather`.
- `TELEGRAM_WEBHOOK_SECRET`: Random secret string validating `X-Telegram-Bot-Api-Secret-Token`.
- `TELEGRAM_ALLOWED_CHAT_IDS`: Comma-separated list of authorized `chat_id` values.
- `TELEGRAM_ADMIN_CHAT_ID`: Developer/admin `chat_id` (always authorized and receives access requests).
- `APP_TIMEZONE`: Default time zone (`America/Mexico_City`).
- `TABLE_PREFIX`: Optional alphanumeric prefix for Table Storage table names.
- `TELEGRAM_BOT_USERNAME`: *(Optional)* Bot `@username` without `@` for invite links (auto-detected via `getMe` if omitted).

## Unit tests & local PDF demo

Run the full unit test suite with no network or Azure dependencies (uses an in-memory repository and fake Telegram client):

```bash
python3 -m unittest discover -s tests -v
```

Generate a sample weekly PDF report locally (in English or Spanish):

```bash
python3 scripts/analysis.py --demo --lang en -o weekly_report_demo.pdf
```

## Roadmap

The data model and schedule engine are already prepared for:
1. **Temporary prescriptions** (`fecha_inicio` and `fecha_fin` are already supported in the scheduling engine; only wizard capture remains).
2. **Automated deployment with GitHub Actions** and an optional **web dashboard**.

> **Disclaimer:** mezubot is a personal learning project, not a medical device. It does not replace alarms or your doctor's instructions.
