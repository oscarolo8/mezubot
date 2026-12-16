"""Punto de entrada de Azure Functions (modelo de programación v2 en Python)."""

from __future__ import annotations

from datetime import datetime, timezone
from functools import lru_cache

import azure.functions as func

from src.config import AppConfig
from src.handlers import handle_webhook, run_reminder_check
from src.storage import TableDoseRepository
from src.telegram import TelegramClient

app = func.FunctionApp()


@lru_cache(maxsize=1)
def _get_dependencies() -> tuple[AppConfig, TableDoseRepository, TelegramClient]:
    """Inicializa configuración y clientes una sola vez por proceso worker."""
    config = AppConfig.from_env()
    repo = TableDoseRepository(config)
    tg = TelegramClient(config.telegram_bot_token)
    return config, repo, tg


@app.timer_trigger(
    schedule="0 */30 * * * *",
    arg_name="mytimer",
    run_on_startup=False,
    use_monitor=True,
)
def recordar(mytimer: func.TimerRequest) -> None:
    """Se ejecuta cada 30 minutos y envía aviso si corresponde y no hay confirmación."""
    del mytimer
    config, repo, tg = _get_dependencies()
    now_utc = datetime.now(timezone.utc)
    run_reminder_check(now_utc=now_utc, config=config, repo=repo, tg=tg)


@app.route(route="webhook", methods=["POST"], auth_level=func.AuthLevel.ANONYMOUS)
def webhook(req: func.HttpRequest) -> func.HttpResponse:
    """Recibe botones y comandos enviados desde Telegram Bot API."""
    config, repo, tg = _get_dependencies()
    now_utc = datetime.now(timezone.utc)
    status_code, body = handle_webhook(
        headers=req.headers,
        body_bytes=req.get_body(),
        now_utc=now_utc,
        config=config,
        repo=repo,
        tg=tg,
    )
    return func.HttpResponse(body=body, status_code=status_code)
