# Feeds and ranking

## Candidates

The home page, room, label and type feeds share [the feed view](../../posts/views/feed.py). Start with `Post.visible_objects()` for guests or `Post.objects_for_user()` for signed-in readers. The latter includes the author’s link-only posts and annotates votes and unread counts. Drafts stay outside this base query.

Apply type, room and label restrictions before sorting. Guests see public posts and no intros when anonymous access is enabled. Exclude muted authors. Outside a specific room, room mutes affect new, hot and activity ordering. Outside both room and label feeds, a room-only post needs an `is_notified` subscription for general inclusion.

## Presentation and ordering

Activity extracts current pins before pagination. On unfiltered activity and new feeds, authors see their own recent rejections and pending reviews. Moderators and curators can see these across authors. Rejections rejoin the ordered list. Pending non-drafts get a separate section and are removed from the list and pins.

- **Activity** orders by latest activity, including discussion.
- **New** uses publication time with an update-time fallback for unpublished entries, then creation time.
- **Top** orders by upvotes. Period filters use publication time. Explicit month or year parameters select calendar boundaries. Defaults use rolling windows.
- **Hot** orders by stored hotness. `update_hotness` resets old scores and weights recent non-deleted comments by recency with one contribution per author on eligible posts.

Keep ordering names in `club/urls.py` aligned with `sort_feed` in `posts/helpers.py`.

## Wider distribution

The general and per-author RSS feeds show the title and link for members-only posts. Ordinary members-only posts keep the access notice for all readers. Weekly digests show text to readers who can open the issue. Other readers see only the public Open Graph summary (`metadata.og_description`) or an empty description if none exists. Never derive a public summary from the private body.

Telegram top, [digest sections](../../notifications/digests.py) and channel selection each build their own candidate sets. Some digest sections accept enough community votes in place of approval. Others require approval.

`send_best_post` looks up the UTC weekday and hour in `WEEKLY_SCHEDULE`. An empty slot skips publication. The shared candidate query requires approved, published, generally visible posts and excludes selected types and prior announcements for the target channel. It can include room posts. Recent ranking, AI selection and historical selection choose their own templates. Automatic and manual sends share the per-channel marker in post metadata.
