"""Telegram Bot API helpers.

Pure parsing logic is separated from the HTTP calls so tests can cover it
without network access.
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from dataclasses import dataclass

TELEGRAM_API_BASE = "https://api.telegram.org"
DEFAULT_MODEL = "mistral-small-latest"


@dataclass(frozen=True)
class IncomingMessage:
    chat_id: int
    chat_type: str
    text: str
    sender_name: str
    is_reply_to_bot: bool
    bot_mentions: list[str]
    message_id: int


def get_bot_token() -> str:
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "")
    if not token:
        raise RuntimeError("TELEGRAM_BOT_TOKEN is not set; bind the workspace secret to the deployment")
    return token


def get_model_name() -> str:
    return os.environ.get("MISTRAL_MODEL", DEFAULT_MODEL)


def parse_update(update: object) -> IncomingMessage | None:
    """Extract the text message from a Telegram update payload, or None."""
    if not isinstance(update, dict):
        return None
    message = update.get("message")
    if not isinstance(message, dict):
        return None
    text = message.get("text")
    if not isinstance(text, str) or not text.strip():
        return None
    chat = message.get("chat")
    if not isinstance(chat, dict) or not isinstance(chat.get("id"), int):
        return None
    sender = message.get("from") or {}
    sender_name = sender.get("first_name") or sender.get("username") or "there"

    reply = message.get("reply_to_message") or {}
    is_reply_to_bot = isinstance(reply.get("from"), dict) and bool(reply["from"].get("is_bot"))

    mentions: list[str] = []
    for entity in message.get("entities") or []:
        if not isinstance(entity, dict):
            continue
        if entity.get("type") not in ("mention", "text_mention"):
            continue
        offset = entity.get("offset")
        length = entity.get("length")
        if not isinstance(offset, int) or not isinstance(length, int):
            continue
        mentions.append(text[offset : offset + length].lstrip("@").lower())

    return IncomingMessage(
        chat_id=chat["id"],
        chat_type=chat.get("type", "private"),
        text=text.strip(),
        sender_name=sender_name,
        is_reply_to_bot=is_reply_to_bot,
        bot_mentions=mentions,
        message_id=message.get("message_id", 0),
    )


def should_reply(message: IncomingMessage, bot_username: str) -> bool:
    """Reply in private chats always; in groups only when addressed."""
    if message.chat_type == "private":
        return True
    username = bot_username.lstrip("@").lower()
    return username in message.bot_mentions or message.is_reply_to_bot


def command_reply(message: IncomingMessage, bot_username: str) -> str | None:
    """Canned answers for commands, so they skip the LLM call."""
    if message.text.startswith("/start"):
        return (
            "Hi! I'm MYAI, your AI assistant. "
            f"Message me here anytime. In groups, mention @{bot_username.lstrip('@')} or reply to me."
        )
    if message.text.startswith("/help"):
        return (
            "Ask me anything and I'll answer. Commands:\n"
            "/start - introduction\n/help - this message"
        )
    return None


def telegram_api_call(token: str, method: str, payload: dict) -> dict:
    request = urllib.request.Request(
        f"{TELEGRAM_API_BASE}/bot{token}/{method}",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=15) as response:
        body = json.loads(response.read().decode("utf-8"))
    if not body.get("ok"):
        raise RuntimeError(f"Telegram API error from {method}: {body}")
    return body


def fetch_bot_username(token: str) -> str:
    return telegram_api_call(token, "getMe", {})["result"]["username"]


def send_message(token: str, chat_id: int, text: str, reply_to: int) -> None:
    telegram_api_call(
        token,
        "sendMessage",
        {
            "chat_id": chat_id,
            "text": text[:4096],
            "reply_to_message_id": reply_to,
        },
    )
