"""Cliente ligero para la API de bots de Telegram."""

from __future__ import annotations

from typing import Any, Protocol


class TelegramMessenger(Protocol):
    """Interfaz mínima de mensajería para desacoplar la lógica de red."""

    def send_message(
        self,
        chat_id: int,
        text: str,
        reply_markup: dict[str, Any] | None = None,
    ) -> None:
        """Envía un mensaje de texto a un chat."""

    def answer_callback_query(
        self,
        callback_query_id: str,
        text: str | None = None,
    ) -> None:
        """Responde a la pulsación de un botón en línea."""

    def edit_message_text(
        self,
        chat_id: int,
        message_id: int,
        text: str,
        reply_markup: dict[str, Any] | None = None,
    ) -> None:
        """Edita el texto y los botones de un mensaje existente."""


class TelegramClient:
    """Cliente HTTP síncrono sobre la Bot API usando `httpx`."""

    def __init__(self, bot_token: str, timeout_seconds: float = 10.0) -> None:
        import httpx

        self._client = httpx.Client(
            base_url=f"https://api.telegram.org/bot{bot_token}",
            timeout=timeout_seconds,
        )

    def _post(self, method: str, payload: dict[str, Any]) -> dict[str, Any]:
        import httpx

        try:
            response = self._client.post(f"/{method}", json=payload)
            response.raise_for_status()
        except httpx.HTTPStatusError as exc:
            # No incluir la URL completa en el error para no exponer el token en los logs.
            raise RuntimeError(
                f"Telegram API {method} devolvió HTTP {exc.response.status_code}"
            ) from None
        except httpx.RequestError as exc:
            raise RuntimeError(
                f"Error de red al llamar a Telegram API ({method}): {type(exc).__name__}"
            ) from None

        data = response.json()
        if not data.get("ok"):
            desc = data.get("description", "Error desconocido")
            raise RuntimeError(f"Telegram API {method} rechazó la petición: {desc}")
        return data

    def send_message(
        self,
        chat_id: int,
        text: str,
        reply_markup: dict[str, Any] | None = None,
    ) -> None:
        payload: dict[str, Any] = {"chat_id": chat_id, "text": text}
        if reply_markup is not None:
            payload["reply_markup"] = reply_markup
        self._post("sendMessage", payload)

    def answer_callback_query(
        self,
        callback_query_id: str,
        text: str | None = None,
    ) -> None:
        payload: dict[str, Any] = {"callback_query_id": callback_query_id}
        if text is not None:
            payload["text"] = text
        self._post("answerCallbackQuery", payload)

    def edit_message_text(
        self,
        chat_id: int,
        message_id: int,
        text: str,
        reply_markup: dict[str, Any] | None = None,
    ) -> None:
        payload: dict[str, Any] = {
            "chat_id": chat_id,
            "message_id": message_id,
            "text": text,
        }
        if reply_markup is not None:
            payload["reply_markup"] = reply_markup
        self._post("editMessageText", payload)
