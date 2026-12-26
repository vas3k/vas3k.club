# Rooms, chats and network

## Concepts and records

A room is a website topic that can also represent a Telegram chat or a directory service. A chat can exist before organizers request an official listing. Organizers choose whether to admit outsiders, arrange moderation and pin any local exceptions to Club rules. [Chat organizer guide](https://vas3k.club/post/9542/)

- `Room` in `rooms` uses `slug` as its primary key. `Post.room_id` stores that slug or null. `Post.is_room_only` controls feed distribution. Room admins are stored as user slugs.
- `Room.network_group` optionally references `misc.NetworkGroup` by code. The group selects the network section and template. A service can have an external URL without a posting feed or Telegram chat.
- `RoomSubscription` in `room_subscriptions` has at most one row per user and room. `RoomMuted` in `room_muted` stores an independent mute. [Room models](../../rooms/models.py)

## Writes

Website subscription and mute resources accept GET to read, POST to enable and DELETE to disable. Unsubscribing clears `is_notified`. Unmuting deletes the mute row.

The Club bot matches linked users and rooms by Telegram IDs. Join and leave update `is_chat_member` and `chat_membership_updated_at`. A newly created presence record starts with notifications off. Existing notification preferences survive both transitions.

## Reads

- A profile can list a visible room when either flag is true. With both false the retained row contributes no membership. The profile links to the room feed unless the member is in the chat and a chat URL exists.
- `is_notified` admits room-only posts to the general feed. Joining Telegram alone leaves that filter unchanged. A room mute hides selected feed orderings outside that room.
- `/rooms/` lists visible rooms open for posting by recent activity. `/room/<slug>/` reuses the post feed. The authenticated chat redirect currently prefers `url` and falls back to `chat_url`. Check both fields when changing links.
- `/network/` lists visible groups. Services sort by room index. Other sections can use the default descending member count then index.

## Reconciliation

`recalculate_chat_members` repairs presence from Telethon. Skip failed or incomplete lists. Inspect participant status even in a complete list. Exclude bots, departed users and bans that prevent reading. Retain restricted users who still belong and can read. Preserve live updates newer than the fetch start. [Reconciliation command](../../rooms/management/commands/recalculate_chat_members.py)

## Bulk Telegram actions

Run `uv run python manage.py bulk_chat_action --telegram-ids 123,456 --action list` for Telegram users, including people without a Club account. Alternatively use `--users` with comma-separated Club slugs or emails. The command and Godmode wrap raw Telegram IDs in unsaved `User` instances for the room helpers. They never create Club accounts. `ban` requests a permanent Telegram ban in each configured room. `unban` acts only on banned users. These actions leave Club account status alone.

Moderators can queue a ban for one numeric Telegram ID from «✈️ Бан во всех чатах» on the Godmode homepage or under «Разное». «Навсегда» defaults to a permanent ban. Clearing it requests a temporary kick in supported chats. The page confirms queueing only. `ban_user_in_all_chats` reports successful bans or kicks to the admin chat with the Telegram ID by default. Only the subscription expiry command suppresses this report. For Club accounts, link the full name to the profile. List only chats where the target was an active member and Telegram confirmed the action. Skip empty reports. Permanent bans still apply across all configured chats.
