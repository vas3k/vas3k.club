# Membership, profiles and discovery

## Account model

`users.User` holds the member’s identity, slug, contact links, roles, intro review state, membership dates, ban expiry and deletion state. Authentication identifies the account. The following [user predicates](../../users/models/user.py) answer different access questions.

- `is_active_membership` checks the paid-through date.
- `is_member` requires approved moderation, no current ban and no deletion.
- `is_active_member` requires both. Use this distinction for features such as the Telegram assistant.
- Moderator and curator are separate roles. The god role satisfies both role predicates. Godmode also checks explicit role sets.

## Admission and renewal

A subscription activation grants membership time. An invite links a payment to a claim. Check use and expiry before redemption. The email flow creates or retrieves the account and sends a login code. Both manual code entry and the email login button return to the same invite for explicit confirmation. The signed-in claim conditionally marks the unused invite and activates the subscription in a transaction. [Payments](../development/payments-and-webhooks.md)

A new member submits a profile and intro for [review](moderation.md). Submission also refreshes their map data. A rejected member can revise the intro. Keep authentication, the exact `/intro/` form and renewal paths reachable when normal content access is restricted. Guests can view public profiles. Signed-in readers go through the usual membership checks on all profile pages. Non-public intro posts require membership. Renewing paid time and approving an intro affect separate fields.

[Subscription notifications](../../payments/management/commands/send_subscription_notifications.py) run daily. Remind eligible members 14 days before expiry and on expiry. Keep chat access for four calendar months, clamping to the last day of shorter months. Send the final reminder by email and Telegram three calendar months after expiry only if Telegram confirms at least one current chat membership. Both messages list chats starting with the first one. Send the expiry notice even without chats. Recheck the current expiry at each stage. Skip recurring subscriptions and Patreon. Removal is a temporary kick, not a permanent ban.

## Profiles and discovery

Members use the people directory to find others by location and interests and ask for help. Direct recruiting to hiring threads and relevant chats. Respect profile visibility and keep private notes scoped to their writer. Following and muting are directional. [People guide](https://vas3k.club/post/2584/)

Profile publication lists match authors and coauthor slugs. The owner and review staff have additional visibility into pending and rejected work. Drafts, intro and weekly digests have separate display rules. Room badges depend on both chat presence and room subscriptions.

Directory filters, map visibility and full-text search have distinct queries. Check member coordinates separately from room markers. Account erasure removes personal relations and sessions and can reassign retained contributions to the deleted account. Include new personal fields in the [privacy review](../development/identity-and-access.md).
