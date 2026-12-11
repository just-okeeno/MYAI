import pytest

from worker import telegram
from worker.workflows import telegram_bot


def group_update(text: str, sender_is_bot: bool = False) -> dict:
    update = {
        "update_id": 1,
        "message": {
            "message_id": 10,
            "from": {"id": 500, "first_name": "Okeeno"},
            "chat": {"id": -100200, "type": "group", "title": "FUTURE"},
            "text": text,
        },
    }
    if sender_is_bot:
        update["message"]["reply_to_message"] = {"from": {"id": 900, "is_bot": True}}
    return update


def private_update(text: str) -> dict:
    return {
        "update_id": 2,
        "message": {
            "message_id": 11,
            "from": {"id": 500, "first_name": "Okeeno"},
            "chat": {"id": 500, "type": "private", "first_name": "Okeeno"},
            "text": text,
        },
    }


def test_parse_update_group_mention():
    update = group_update("@myai_bot hello there")
    update["message"]["entities"] = [{"type": "mention", "offset": 0, "length": 9}]
    message = telegram.parse_update(update)
    assert message is not None
    assert message.chat_id == -100200
    assert message.chat_type == "group"
    assert message.text == "@myai_bot hello there"
    assert message.bot_mentions == ["myai_bot"]
    assert message.sender_name == "Okeeno"


def test_parse_update_reply_to_bot():
    message = telegram.parse_update(group_update("what do you think?", sender_is_bot=True))
    assert message is not None
    assert message.is_reply_to_bot is True


def test_parse_update_ignores_non_messages():
    assert telegram.parse_update({"edited_message": {"text": "x"}}) is None
    assert telegram.parse_update({"message": {"chat": {"id": 1}, "photo": {}}}) is None
    assert telegram.parse_update("not a dict") is None
    assert telegram.parse_update(None) is None


def test_should_reply_rules():
    mention_update = group_update("@myai_bot hi")
    mention_update["message"]["entities"] = [{"type": "mention", "offset": 0, "length": 9}]
    mention = telegram.parse_update(mention_update)
    assert mention is not None
    assert telegram.should_reply(mention, "myai_bot")

    plain = telegram.parse_update(group_update("just talking"))
    assert plain is not None
    assert telegram.should_reply(plain, "myai_bot") is False

    reply = telegram.parse_update(group_update("following up", sender_is_bot=True))
    assert reply is not None
    assert telegram.should_reply(reply, "myai_bot")

    private = telegram.parse_update(private_update("hello"))
    assert private is not None
    assert telegram.should_reply(private, "myai_bot")


def test_command_reply_start_and_help():
    start = telegram.parse_update(private_update("/start"))
    assert start is not None
    canned = telegram.command_reply(start, "myai_bot")
    assert canned is not None
    assert "@myai_bot" in canned

    no_command = telegram.parse_update(private_update("who are you?"))
    assert no_command is not None
    assert telegram.command_reply(no_command, "myai_bot") is None


async def test_workflow_replies_in_private_chat(temporal_env):
    from mistralai.workflows.testing import create_test_worker
    from mistralai.workflows.plugins.triggers import TriggerEvent

    sent = {}

    async def fake_chat(prompt, sender_name):
        return f"Hi {sender_name}, you said: {prompt}"

    def fake_send(chat_id, text, reply_to):
        sent["chat_id"] = chat_id
        sent["text"] = text
        sent["reply_to"] = reply_to

    import worker.workflows.telegram_bot as mod

    original_chat, original_send, original_fetch = mod.mistral_chat, mod.telegram_send, mod.fetch_bot_username
    mod.mistral_chat = fake_chat
    mod.telegram_send = fake_send
    mod.fetch_bot_username = lambda: "myai_bot"  # patched symbol used by the activity
    try:
        async with create_test_worker(
                temporal_env,
                [telegram_bot.TelegramChatbotWorkflow],
                activities=[
                    telegram_bot.generate_reply,
                    telegram_bot.send_telegram_message,
                    telegram_bot.resolve_bot_username,
                ],
            ):
            handle = await temporal_env.client.start_workflow(
                telegram_bot.TelegramChatbotWorkflow.run,
                TriggerEvent(method="POST", body=private_update("hello world")),
                id="test-private",
                task_queue="test-task-queue",
            )
            result = await handle.result()
    finally:
        mod.mistral_chat = original_chat
        mod.telegram_send = original_send
        mod.fetch_bot_username = original_fetch

    assert result == {"result": "replied"}
    assert sent["chat_id"] == 500
    assert "hello world" in sent["text"]


async def test_workflow_ignores_ungrouped_group_message(temporal_env):
    from mistralai.workflows.testing import create_test_worker
    from mistralai.workflows.plugins.triggers import TriggerEvent

    import worker.workflows.telegram_bot as mod

    original_fetch = mod.fetch_bot_username
    mod.fetch_bot_username = lambda: "myai_bot"  # patched symbol used by the activity
    try:
        async with create_test_worker(
                temporal_env,
                [telegram_bot.TelegramChatbotWorkflow],
                activities=[
                    telegram_bot.generate_reply,
                    telegram_bot.send_telegram_message,
                    telegram_bot.resolve_bot_username,
                ],
            ):
            handle = await temporal_env.client.start_workflow(
                telegram_bot.TelegramChatbotWorkflow.run,
                TriggerEvent(method="POST", body=group_update("casual group chatter")),
                id="test-group-ignore",
                task_queue="test-task-queue",
            )
            result = await handle.result()
    finally:
        mod.fetch_bot_username = original_fetch

    assert result == {"result": "ignored: not addressed to the bot"}
