# MYAI — Telegram AI chatbot

A Telegram chatbot (t.me/Okeeno_Myai_bot) that answers messages with a Mistral model.
It runs as a [Mistral Workflow](https://docs.mistral.ai/studio/workflows/) on a managed
deployment: a webhook trigger receives Telegram updates, the workflow generates a reply,
and it is sent back through the Telegram Bot API.

## Behavior

- **Private chats**: replies to every text message.
- **Groups** (e.g. the FUTURE group): replies only when addressed — either the message
  @mentions the bot or is a reply to one of the bot's messages.
- `/start` and `/help` get canned answers without an LLM call.
- The model is `mistral-small-latest` by default (override with the `MISTRAL_MODEL` env var).

## Layout

- `src/worker/entrypoints/worker.py` — worker entrypoint, discovers workflows.
- `src/worker/telegram.py` — Telegram Bot API helpers and update parsing.
- `src/worker/workflows/telegram_bot.py` — the `telegram-chatbot` workflow and activities.
- `tests/` — unit tests plus Temporal test-environment workflow tests.
- `deploy/docker/Dockerfile.worker` — worker image built by the managed deployment.

## Local development

```bash
uv sync
cp .env.example .env   # fill in MISTRAL_API_KEY and TELEGRAM_BOT_TOKEN
uv run pytest
```

## Deployment

The workflow deploys as a managed workflow deployment building
`deploy/docker/Dockerfile.worker`. Required workspace secrets:

| Secret | Used for |
|---|---|
| `telegram_bot_token` | Telegram Bot API calls (`TELEGRAM_BOT_TOKEN` env var) |

Optional env var `TELEGRAM_BOT_USERNAME` skips the `getMe` lookup of the bot username.

After deployment, a webhook event source and trigger connect Telegram to the workflow,
and `setWebhook` points Telegram at the webhook ingest URL.
