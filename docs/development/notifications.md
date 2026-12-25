# Email and Telegram notifications

## Ownership and flow

The originating view, bot handler or command decides which event occurred. It queues an ordinary function from `notifications/telegram/` or `notifications/email/` with `async_task`. The worker selects recipients, renders the message and calls a transport. Keep delivery policy with the event function so the same action from different clients can share it.

## Telegram

Use `notifications/telegram/common.py` for rendering and sends and the worker’s `SyncBot` from `notifications/telegram/bot.py`. Do not start an event loop in a queued job or send through a running bot. Store Club templates under `templates/notifications/`. Use Telegram-compatible HTML and the shared Markdown renderers for authored text. Comment notifications send Telegram Rich Messages (`send_telegram_rich_message` via `sendRichMessage` with Rich HTML from `markdown_tg_rich`) and fall back to `send_telegram_message` on `TelegramError`.

`notify_on_comment_created` evaluates post subscriptions, replies, the online channel, room broadcasts, followers and mentions. The per-call `notified_user_ids` set helps prevent duplicate personal delivery. Check mutes and recipient identity before personal sends. A room restriction belongs inside the room branch. [Comment delivery rules](../community/comments.md)

Publication and approval are separate events. Check `notifications/telegram/posts.py` for room subscribers, collectible tag owners and chat announcements. Periodic digests select their own candidates.

## Email

Use `send_transactional_email` for individual mail. It accepts an optional unsubscribe link and propagates send failures. `send_mass_email` requires an unsubscribe link and uses silent send failures. Both functions validate the address first and return zero for an invalid recipient. Both live in `notifications/email/sender.py`. Preserve subscription preferences and use member slugs for operational logs.

## Verify

Mock the delivery boundary. Check destination IDs and counts for an eligible recipient, a muted recipient and a person reached through multiple routes. Check an excluded broadcast still permits eligible personal deliveries. Keep message wording out of backend assertions.
