"""Script (sin dependencias externas) para registrar el webhook y los comandos del bot leyendo `.env`.

Uso:
    python3 scripts/register_webhook.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _common import get_env_value, init_env, telegram_request  # noqa: E402

BOT_COMMANDS = [
    {"command": "nuevo", "description": "Registrar un medicamento"},
    {"command": "medicamentos", "description": "Ver, editar, pausar o eliminar medicamentos"},
    {"command": "tome", "description": "Confirmar tomas pendientes"},
    {"command": "estado", "description": "Ver estado y próximas tomas"},
    {"command": "deshacer", "description": "Anular una confirmación reciente"},
    {"command": "contactos", "description": "Gestionar contactos de emergencia"},
    {"command": "reporte", "description": "Generar tu reporte semanal en PDF"},
    {"command": "cancelar", "description": "Cancelar el asistente en curso"},
    {"command": "ayuda", "description": "Mostrar ayuda y comandos"},
]


def main() -> None:
    loaded = init_env()
    if loaded is None:
        raise SystemExit(
            "No se encontró el archivo .env. Copia .env.example a .env y completa las variables."
        )

    token = get_env_value("TELEGRAM_BOT_TOKEN")
    secret = get_env_value("TELEGRAM_WEBHOOK_SECRET")
    webhook_url = get_env_value("WEBHOOK_URL")

    if not token or not secret or not webhook_url:
        raise SystemExit(
            "Faltan variables en .env: asegúrate de haber definido TELEGRAM_BOT_TOKEN, "
            "TELEGRAM_WEBHOOK_SECRET y WEBHOOK_URL."
        )

    if not webhook_url.startswith("https://"):
        raise SystemExit("Telegram exige que la URL del webhook comience con https://")

    res = telegram_request(
        token,
        "setWebhook",
        {
            "url": webhook_url,
            "secret_token": secret,
            "allowed_updates": ["message", "callback_query"],
            "drop_pending_updates": True,
        },
    )
    print("setWebhook:", res)

    cmd_res = telegram_request(token, "setMyCommands", {"commands": BOT_COMMANDS})
    print("setMyCommands:", cmd_res)

    info = telegram_request(token, "getWebhookInfo")
    print("\nEstado actual (getWebhookInfo):")
    print(json.dumps(info.get("result", {}), indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
