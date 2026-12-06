# Moderation

## Responsibilities

Moderators judge whether a contribution fits Club values and its format. Members judge quality through discussion and votes. Telegram is the main review surface. Godmode can revise publication decisions. Admission belongs to the member account. [Moderator guide](https://vas3k.club/post/10857/)

## Intro review

- Look for an identifiable, reachable person and specific details about life, interests or work. A thoughtful intro with contact information can suffice without public profiles. For a pseudonym, reviewers look for consistent usage and a real audience. Leave that judgment to the reviewer.
- `users/views/intro.py` sets the account to review, upserts a hidden intro post and queues a moderator message. The Telegram callback checks the existing account decision.
- Approval publishes the intro, records its moderator, subscribes the author, indexes the member and starts welcome notifications. Rejection updates the user and sends the intro-specific reason. The member can revise and resubmit.
- Editing a published intro queues a change notice. Godmode can request a rewrite through the member action. Its post review queue excludes intros.

## Publication review

`Post.publish()` clears prior review data and enters pending, link-only visibility. Discussion can start before a decision. A draft with a pending status alone is outside the live queue.

- **Одобрить** sets general visibility and refreshes publication and activity times. Notify the author and route eligible announcements to chats, tag owners and room subscribers.
- **Оставить** (Telegram’s «Так себе») also sets general visibility and refreshes timestamps. Clear the collectible tag. Keep the decision silent for the author and leave the discussion open to community judgment. The explanatory notice is moderator-only.
- **Отклонить** returns the post to drafts and sends the author an actionable revision request. Use post-specific reasons. Store the reason body separately from the shared rejection header.

## Revision and delivery

[Telegram callbacks](../../bot/handlers/moderation.py) acknowledge an existing decision without overwriting it. The [Godmode action](../../godmode/actions/post_moderate.py) replaces the decision, refreshes search and reports each save to the admin chat. Notify the author only on a transition to approval or rejection. A reason-only correction stays silent for the author. Raw model edits have a separate save hook.

`record_moderator_decision` replaces moderator, UTC timestamp and optional rejection details while retaining the review message ID. Godmode edits Markdown and saves Telegram-compatible HTML. For missing reviews inspect `replay_stuck_reviews` for intros and `replay_pending_moderation_posts` for posts.
