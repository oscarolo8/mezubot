"""Pruebas unitarias para la carga segura de variables desde `.env`."""

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from src.config import AppConfig
from src.env_loader import load_env_file, parse_env_content


class TestEnvLoader(unittest.TestCase):
    def test_parse_env_content_handles_comments_quotes_and_equals(self) -> None:
        raw = """
        # Comentario completo
        TELEGRAM_BOT_TOKEN="12345:ABC"
        export TELEGRAM_WEBHOOK_SECRET='mi-secreto#con-gato'
        TELEGRAM_ALLOWED_CHAT_ID=987654321 # comentario al final
        AzureWebJobsStorage=DefaultEndpointsProtocol=https;AccountName=demo;AccountKey=abc==
        """
        parsed = parse_env_content(raw)
        self.assertEqual(parsed["TELEGRAM_BOT_TOKEN"], "12345:ABC")
        self.assertEqual(parsed["TELEGRAM_WEBHOOK_SECRET"], "mi-secreto#con-gato")
        self.assertEqual(parsed["TELEGRAM_ALLOWED_CHAT_ID"], "987654321")
        self.assertEqual(
            parsed["AzureWebJobsStorage"],
            "DefaultEndpointsProtocol=https;AccountName=demo;AccountKey=abc==",
        )

    def test_load_env_file_does_not_override_existing_env(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            env_path = Path(tmpdir) / ".env"
            env_path.write_text(
                "TELEGRAM_BOT_TOKEN=from-dotenv\nTABLE_NAME=tomas_local\n",
                encoding="utf-8",
            )
            with patch.dict(os.environ, {"TELEGRAM_BOT_TOKEN": "from-azure"}, clear=True):
                loaded = load_env_file(env_path)
                self.assertEqual(loaded, env_path)
                self.assertEqual(os.environ["TELEGRAM_BOT_TOKEN"], "from-azure")
                self.assertEqual(os.environ["TABLE_NAME"], "tomas_local")

    def test_missing_env_file_returns_none(self) -> None:
        missing = Path("/tmp/no-existe-este-archivo-env-12345")
        self.assertIsNone(load_env_file(missing))

    def test_config_rejects_unedited_placeholders(self) -> None:
        with self.assertRaises(ValueError):
            AppConfig.from_env(
                {
                    "TELEGRAM_BOT_TOKEN": "tu-token-de-botfather",
                    "TELEGRAM_WEBHOOK_SECRET": "secreto",
                    "TELEGRAM_ALLOWED_CHAT_ID": "12345",
                    "AzureWebJobsStorage": "UseDevelopmentStorage=true",
                }
            )


if __name__ == "__main__":
    unittest.main()
