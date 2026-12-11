import os

import mistralai.workflows as workflows
from mistralai.workflows.plugins.triggers import TriggerEvent

from worker import telegram

SYSTEM_PROMPT = (
    "You are MYAI, a friendly and helpful AI assistant chatting inside Telegram. "
    "Keep answers short and conversational: Telegram messages should stay readable, "
    "so prefer a few sentences over long essays unless the question needs detail. "
    "Use plain text, since Telegram messages in this bot do not render Markdown reliably."
)


async def mistral_chat(prompt: str, sender_name: str) -> str:
    from mistralai.workflows.client import get_mistral_client

    client = get_mistral_client()
    response = await client.chat.complete_async(
        model=telegram.get_model_name(),
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": f"{sender_name} says: {prompt}"},
        ],
    )
    content = response.choices[0].message.content
    if not content:
        raise RuntimeError("Mistral returned an empty completion")
    return content


def telegram_send(chat_id: int, text: str, reply_to: int) -> None:
    token = telegram.get_bot_token()
    telegram.send_message(token, chat_id, text, reply_to)


def fetch_bot_username() -> str:
    env_username = os.environ.get("TELEGRAM_BOT_USERNAME", "")
    if env_username:
        return env_username
    token = telegram.get_bot_token()
    return telegram.fetch_bot_username(token)


@workflows.activity()
async def generate_reply(prompt: str, sender_name: str) -> str:
    return await mistral_chat(prompt, sender_name)


@workflows.activity()
async def send_telegram_message(chat_id: int, text: str, reply_to: int) -> None:
    telegram_send(chat_id, text, reply_to)


@workflows.activity()
async def resolve_bot_username() -> str:
    return fetch_bot_username()


@workflows.workflow.define(name="telegram-chatbot")
class TelegramChatbotWorkflow:
    @workflows.workflow.entrypoint
    async def run(self, event: TriggerEvent) -> str:
        update = event.body
        message = telegram.parse_update(update)
        if message is None:
            return "ignored: no text message"

        bot_username = (await resolve_bot_username()).lstrip("@")

        if not telegram.should_reply(message, bot_username):
            return "ignored: not addressed to the bot"

        canned = telegram.command_reply(message, bot_username)
        if canned is not None:
            reply = canned
        else:
            reply = await generate_reply(message.text, message.sender_name)

        await send_telegram_message(message.chat_id, reply, message.message_id)
        return "replied"
