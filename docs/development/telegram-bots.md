# Telegram applications

## Process model

`bot/main.py` and `helpdeskbot/main.py` bootstrap Django before importing models or handlers. Each builds its own python-telegram-bot application with its own token. Both poll during debug development and use webhooks in production. Run one locally with development credentials using `make run-bot` or `uv run python helpdeskbot/main.py`.

## Club bot

Register the handler in `build_application()`. Select the update type, chat, command or callback with existing filters in `bot/filters.py`. Register specific handlers before the private-message fallback. A reply to a Club notification can write a comment. A conversational reply to the bot can invoke the [assistant](ai-tools-and-data-access.md). Keep these dispatch paths distinct.

Resolve the sender through the linked Telegram identity. Check membership, roles and the target object inside the handler. Moderation callbacks act on the original target and must recognize a completed decision. [Decision rules](../community/moderation.md)

`bot/handlers/membership.py` consumes live member updates. The separate reconciliation command uses Telethon with a fresh `StringSession`, `TELEGRAM_API_ID`, `TELEGRAM_API_HASH` and the existing `TELEGRAM_TOKEN`. [Roster rules](../community/rooms-and-network.md)

## Справочная

`helpdeskbot/handlers/question.py` checks the linked user, helpdesk ban and question quota, then collects title, body and optional room in a conversation. Review precedes publication. The channel send creates a message ID stored on `Question`. A successful optional room send adds the room and its message ID. A room failure can leave a valid channel question.

`helpdeskbot/handlers/answers.py` matches a channel reply by forwarded channel message ID or a room reply by room and message ID. Preserve the discussion mapping, `Answer` records and asker notification. Use `helpdeskbot/config.py` and `helpdeskbot/templates/messages/` for this bot.

## Execution and checks

Use `async def`, await Telegram calls and preserve `ensure_fresh_db_connection` on database entry handlers. Keep the synchronous ORM allowance local to bot startup. Threads must clean up their own connections. Queue background deliveries through Django Q2. Mock Telegram and check which handler ran, the target record and recipient.
