"""Punto de entrada de Azure Functions (modelo de programación v2 en Python)."""

from __future__ import annotations

from datetime import datetime, timezone
from functools import lru_cache

import azure.functions as func

from src.config import AppConfig
from src.handlers import handle_webhook
from src.reminders import run_reminders
from src.reports import run_weekly_reports
from src.storage import TableRepository
from src.telegram import TelegramClient

app = func.FunctionApp()


@lru_cache(maxsize=1)
def _get_dependencies() -> tuple[AppConfig, TableRepository, TelegramClient]:
    """Inicializa configuración y clientes una sola vez por proceso worker."""
    config = AppConfig.from_env()
    return (
        config,
        TableRepository(config),
        TelegramClient(config.telegram_bot_token, bot_username=config.bot_username),
    )


@app.timer_trigger(
    schedule="0 */5 * * * *",
    arg_name="mytimer",
    run_on_startup=False,
    use_monitor=True,
)
def recordar(mytimer: func.TimerRequest) -> None:
    """Cada 5 minutos envía recordatorios pendientes y alertas de emergencia."""
    del mytimer
    config, repo, tg = _get_dependencies()
    run_reminders(now_utc=datetime.now(timezone.utc), config=config, repo=repo, tg=tg)


@app.timer_trigger(
    schedule="0 0 15 * * 1",
    arg_name="mytimer",
    run_on_startup=False,
    use_monitor=True,
)
def reporte_semanal(mytimer: func.TimerRequest) -> None:
    """Lunes 15:00 UTC (09:00 America/Mexico_City): envía el reporte semanal en PDF."""
    del mytimer
    config, repo, tg = _get_dependencies()
    run_weekly_reports(now_utc=datetime.now(timezone.utc), config=config, repo=repo, tg=tg)


@app.route(route="webhook", methods=["POST"], auth_level=func.AuthLevel.ANONYMOUS)
def webhook(req: func.HttpRequest) -> func.HttpResponse:
    """Recibe comandos, botones y respuestas de los asistentes desde Telegram."""
    config, repo, tg = _get_dependencies()
    status_code, body = handle_webhook(
        headers=req.headers,
        body_bytes=req.get_body(),
        now_utc=datetime.now(timezone.utc),
        config=config,
        repo=repo,
        tg=tg,
    )
    return func.HttpResponse(body=body, status_code=status_code)
