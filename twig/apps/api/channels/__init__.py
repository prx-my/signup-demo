from dataclasses import dataclass

import httpx


@dataclass(frozen=True)
class Message:
    """One inbound chat message, the same shape for every channel."""

    channel: str  # "whatsapp", later "telegram", "slack", ...
    user: str  # channel-native sender id (WhatsApp: phone number in international format)
    text: str  # "" for media we don't handle yet
    button: str | None = None  # id of a tapped reply button
    id: str = ""


http = httpx.AsyncClient(timeout=10)
