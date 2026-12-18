"""Script rápido (sin dependencias externas) para probar el bot usando `.env`.

Uso:
    python3 scripts/test_bot.py
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _common import get_env_value, init_env, telegram_request  # noqa: E402


def _first_configured_chat_id() -> str:
    admin_id = get_env_value("TELEGRAM_ADMIN_CHAT_ID")
    if admin_id:
        return admin_id
    raw_list = get_env_value("TELEGRAM_ALLOWED_CHAT_IDS")
    if raw_list:
        for part in raw_list.replace(";", ",").split(","):
            item = part.strip()
            if item and not item.startswith(("tu-", "<")):
                return item
    return get_env_value("TELEGRAM_ALLOWED_CHAT_ID")


def main() -> None:
    loaded = init_env()
    if loaded is None:
        raise SystemExit(
            "No se encontró el archivo .env. Copia .env.example a .env y agrega TELEGRAM_BOT_TOKEN."
        )

    token = get_env_value("TELEGRAM_BOT_TOKEN")
    if not token:
        raise SystemExit("Falta TELEGRAM_BOT_TOKEN válido en tu archivo .env.")

    me = telegram_request(token, "getMe")
    bot_user = me.get("result", {})
    print(f"Bot conectado: @{bot_user.get('username')} (id={bot_user.get('id')})")

    chat_id = _first_configured_chat_id()
    if not chat_id:
        updates = telegram_request(token, "getUpdates")
        results = updates.get("result", [])
        chats: dict[str, str] = {}
        for item in results:
            msg = item.get("message") or item.get("edited_message") or {}
            chat = msg.get("chat") or {}
            if "id" in chat:
                label = chat.get("username") or chat.get("first_name") or "desconocido"
                chats[str(chat["id"])] = label

        if not chats:
            print(
                "\nNo hay mensajes recientes todavía.\n"
                f"Abre Telegram, busca @{bot_user.get('username')}, envíale /start o 'hola' "
                "y vuelve a ejecutar este script para detectar tu chat_id."
            )
            return

        print("\nChats detectados en getUpdates:")
        for cid, label in chats.items():
            print(f"  - chat_id: {cid} ({label})")

        if len(chats) == 1:
            chat_id = next(iter(chats))
        else:
            chat_id = input("\nEscribe el chat_id al que deseas enviar el mensaje de prueba: ").strip()

        print(
            "\nAgrega estas líneas a tu .env:\n"
            f"TELEGRAM_ADMIN_CHAT_ID={chat_id}\n"
            f"TELEGRAM_ALLOWED_CHAT_IDS={chat_id}"
        )

    resp = telegram_request(
        token,
        "sendMessage",
        {
            "chat_id": int(chat_id),
            "text": "Conexión verificada. mezubot v2 (multiusuario) responde correctamente.",
        },
    )
    if resp.get("ok"):
        print(f"\nMensaje de prueba enviado correctamente al chat_id {chat_id}.")
    else:
        print(f"\nRespuesta inesperada de Telegram: {resp}")


if __name__ == "__main__":
    main()
