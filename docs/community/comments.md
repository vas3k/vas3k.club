# Comments and replies

## Discussion model

A `Comment` belongs to one post. A null `reply_to` starts a thread. Replies point to another comment on that post. The model limits depth. When replying at maximum depth, the Telegram handler attaches the new reply to the parent of the target. The post renderer controls ordering and battle filtering. Discussion links use the post URL and a comment ID fragment.

Members can disagree and use informal language. A personal attack or persistent hostility calls for intervention. Members can flag behavior to the author and involve a moderator. The house rules distinguish a frustrated remark from a pattern that drives people away. [House rules](https://vas3k.club/docs/about/#rules)

## Create and deliver

- The website and the Telegram bot publish through [`publish_comment`](../../comments/helpers.py). It takes an unsaved comment and checks in order that comments are open, with a moderator exception, that the parent is not deleted and belongs to the same post, and that the author is within the rate limit. It returns the saved comment or raises a Club exception. Each entry point decides how to show the refusal.
- The web view selects a reply, battle or regular form. It checks whether comments are open before validating the form. When comments are closed, the limit is reached or the form is invalid, the error page returns the member’s text. Telegram identifies a reply to a Club post or comment notification and resolves its target before publishing. On an open discussion it reports an exhausted limit before checking the message itself. It rejects top-level comments on closed posts from everyone, including moderators.
- Publishing uses [comment rate limits](../../comments/rate_limits.py). Moderators bypass them. For other members count visible comments in the rolling window against both the optional per-post limit and the user-wide limit. A user override replaces the default.
- Preserve post counts, activity, unread state, linked posts, indexing and queued delivery. With the web subscription option selected, the post author subscribes to all comments and other commenters to top-level comments.
- A reply can notify the parent author and subscribers. Top-level comments on non-drafts can reach the online channel and eligible followers. A room broadcast requires a top-level comment, a room chat ID and enabled comment forwarding. Suppress it for drafts and posts awaiting moderation. Keep mentions and personal sends independent. [Delivery](../../notifications/telegram/comments.py)

## Edit and remove

Check ownership, time limits and post state before ordinary edits or removals. The post author and comment author have different deletion windows. Ordinary deletion records who removed the comment. The deleting actor or a moderator can restore it subject to the view’s access checks. Refresh counts, unread state and search without bumping activity. Moderator thread deletion handles the subtree separately. Only top-level comments can be pinned.
