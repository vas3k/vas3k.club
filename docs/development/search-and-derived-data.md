# Search and derived data

## What is stored

PostgreSQL holds canonical posts, comments and users. `SearchIndex` holds searchable representations linked to those records, including weighted text, author, type, dates and popularity data. Rendered `html` on posts and comments is another derived value. Django’s Redis cache uses database 1. The queue uses `REDIS_DB`, defaulting to 0.

## Query flow

`parse_search_query` in `search/helpers.py` extracts author, title, type, exclusions and date bounds. `SearchIndex.search` applies these filters before text ranking. Filter-only queries get a constant rank. Quoted phrases use the simple configuration. Other queries combine simple and Russian full-text matching with a popularity contribution.

The website, JSON resources and AI tools apply their own result filters and ordering. Check the caller’s eligibility rules before returning a hit. The search page excludes deleted comments and omits intros from post-only results. Member directory filters are separate from full-text search.

## People search

Use `user_name_match` for names and slugs in autocomplete, the directory, global search and AI member search. Match the original spelling and Russian or Latin transliteration from two characters. Try the opposite Russian or English keyboard layout. Expand complete names from `NAME_GROUPS` only against whole first names and slugs. Rank direct prefixes above these alternatives. Global search reuses matching profile index IDs for the count and page queries. Broad matches stay in SQL. Skip name expansion in post-only and comment-only searches. Preserve full-text matching for other profile fields and leave quoted phrases and explicit author filters alone.

For exact profile lookups, POST up to 300 repeated `slugs` form fields to `/users.json`. Omit missing, deleted and unapproved users. Both batch lookup and autocomplete use `User.to_dict(compact=True)` for slug, full name and avatar only.

Coauthor and @mention suggestions in posts and comments use `/search/users.json?q=…`. Match approved members directly by name or slug, ignoring case and a leading `@`. Prefer exact matches and prefixes over substrings, then outgoing friends and recent activity. Keep profile text, contacts and email out of suggestions. The separate `prefix` parameter remains slug-only. Comments also suggest participants immediately and merge server results by slug.

## Write flow and recovery

Use `update_post_index`, `update_comment_index`, `update_user_index` or `update_user_tags` on `SearchIndex` for individual updates. Check both the write and removal paths when changing eligibility. Editing source Markdown requires clearing stored HTML separately. Check linked-post references when editing links.

Run `uv run python manage.py rebuild_search_index` locally for a full refresh. It updates eligible entries and prunes stale rows. Verify a changed term appears, the old term disappears and deleted or restricted records stay out of the relevant result set.
