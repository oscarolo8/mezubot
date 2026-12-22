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

    def send_document(
        self,
        chat_id: int,
        filename: str,
        content: bytes,
        caption: str | None = None,
    ) -> None:
        """Envía un archivo binario (por ejemplo un reporte PDF) a un chat."""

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

    def get_bot_username(self) -> str | None:
        """Devuelve el @username del bot (sin `@`) para construir enlaces de invitación."""


class TelegramClient:
    """Cliente HTTP síncrono sobre la Bot API usando `httpx`."""

    def __init__(
        self,
        bot_token: str,
        timeout_seconds: float = 15.0,
        bot_username: str | None = None,
    ) -> None:
        import httpx

        self._client = httpx.Client(
            base_url=f"https://api.telegram.org/bot{bot_token}",
            timeout=timeout_seconds,
        )
        self._bot_username = bot_username.lstrip("@") if bot_username else None

    def _post(
        self,
        method: str,
        payload: dict[str, Any] | None = None,
        *,
        data: dict[str, Any] | None = None,
        files: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        import httpx

        try:
            if files is not None:
                response = self._client.post(f"/{method}", data=data, files=files)
            else:
                response = self._client.post(f"/{method}", json=payload or {})
            response.raise_for_status()
        except httpx.HTTPStatusError as exc:
            raise RuntimeError(
                f"Telegram API {method} devolvió HTTP {exc.response.status_code}"
            ) from None
        except httpx.RequestError as exc:
            raise RuntimeError(
                f"Error de red al llamar a Telegram API ({method}): {type(exc).__name__}"
            ) from None

        parsed = response.json()
        if not parsed.get("ok"):
            desc = parsed.get("description", "Error desconocido")
            raise RuntimeError(f"Telegram API {method} rechazó la petición: {desc}")
        return parsed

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

    def send_document(
        self,
        chat_id: int,
        filename: str,
        content: bytes,
        caption: str | None = None,
    ) -> None:
        form: dict[str, Any] = {"chat_id": str(chat_id)}
        if caption:
            form["caption"] = caption
        self._post(
            "sendDocument",
            data=form,
            files={"document": (filename, content, "application/pdf")},
        )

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

    def get_bot_username(self) -> str | None:
        if not self._bot_username:
            info = self._post("getMe")
            username = (info.get("result") or {}).get("username")
            if username:
                self._bot_username = str(username).lstrip("@")
        return self._bot_username
