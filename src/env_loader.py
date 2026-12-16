"""Cargador ligero de variables de entorno desde archivo `.env`."""

from __future__ import annotations

import os
from pathlib import Path

DEFAULT_ENV_PATH = Path(__file__).resolve().parent.parent / ".env"


def parse_env_content(content: str) -> dict[str, str]:
    """Parsea el contenido de un archivo `.env` devolviendo un diccionario clave -> valor."""
    parsed: dict[str, str] = {}
    for raw_line in content.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[len("export ") :].lstrip()
        if "=" not in line:
            continue

        key, raw_value = line.split("=", 1)
        key = key.strip()
        if not key:
            continue

        parsed[key] = _unquote_value(raw_value.strip())
    return parsed


def _unquote_value(value: str) -> str:
    if len(value) >= 2 and value[0] == value[-1] and value[0] in {'"', "'"}:
        quote = value[0]
        inner = value[1:-1]
        if quote == '"':
            return inner.replace('\\"', '"').replace("\\n", "\n")
        return inner

    # En valores sin comillas, un `#` precedido por espacio inicia comentario en línea.
    for idx, ch in enumerate(value):
        if ch == "#" and idx > 0 and value[idx - 1].isspace():
            return value[:idx].rstrip()
    return value


def load_env_file(env_path: Path | None = None, *, override: bool = False) -> Path | None:
    """Carga variables desde `.env` en `os.environ` si el archivo existe.

    Cuando `override` es `False` (predeterminado), las variables ya definidas en el
    entorno (por ejemplo, las configuradas en Azure Portal) conservan prioridad.
    """
    path = env_path if env_path is not None else DEFAULT_ENV_PATH
    if not path.is_file():
        return None

    values = parse_env_content(path.read_text(encoding="utf-8"))
    for key, value in values.items():
        if override:
            os.environ[key] = value
        else:
            os.environ.setdefault(key, value)
    return path
