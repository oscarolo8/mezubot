"""Utilidades compartidas (sin dependencias externas) para los scripts locales."""

from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from src.env_loader import load_env_file  # noqa: E402

_PLACEHOLDER_PREFIXES = ("tu-", "<")


def init_env() -> Path | None:
    """Carga el archivo `.env` de la raíz del proyecto si existe."""
    return load_env_file(ROOT_DIR / ".env")


def get_env_value(key: str) -> str:
    """Obtiene una variable desde `.env`/entorno ignorando placeholders sin editar."""
    val = os.environ.get(key, "").strip()
    if not val or val.startswith(_PLACEHOLDER_PREFIXES):
        return ""
    return val


def telegram_request(token: str, method: str, payload: dict | None = None) -> dict:
    """Llama a un método de la Telegram Bot API usando solo la librería estándar."""
    url = f"https://api.telegram.org/bot{token}/{method}"
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    headers = {"Content-Type": "application/json"} if data is not None else {}
    req = urllib.request.Request(
        url, data=data, headers=headers, method="POST" if data else "GET"
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"Error HTTP {exc.code} en {method}: {body}") from None
