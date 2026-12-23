# Club Wrapped 2026

## Implementation scope

Implement one read-only annual report in the Club Django repository, starting from `master`. Keep the existing profile API unchanged. Use the existing PostgreSQL models, Redis connection and Club authentication. No schema migration, new dependencies, scheduled job or mini-app changes are required.

| File | Responsibility |
| --- | --- |
| `club/urls.py` | Register the literal path `user/me/wrapped/2026.json` as `api_wrapped`. |
| `users/api.py` | Add the `api_wrapped` view. Authorize the caller and return the report or an error. |
| `users/wrapped.py` (new) | Implement `build_snapshot(now)` for the whole Club and `wrapped_report(user)` for one authenticated member. |
| `users/management/commands/warm_wrapped.py` (new) | Coordinate builders and publish a complete snapshot. |
| `Makefile` | Run the warmup before starting the web server in all three web targets. |
| `users/tests/test_wrapped.py` (new) | Test the route and management command against isolated PostgreSQL and Redis. |

## Request

Signed-in members can open `/user/me/wrapped/2026.json` directly in the browser. The browser sends the Club session cookie (`token`). Any OAuth application can also request the token owner's report with a user access token.

```http
GET /user/me/wrapped/2026.json HTTP/1.1
Authorization: Bearer <user access token>
```

Use the Club's `@api(require_auth=True)` as the outer decorator and `@require_http_methods(["GET"])` inside it. Resolve the member exclusively through `request.me`. There is no user ID or year parameter. Fetch the member's own profile separately from `/user/me.json`.

1. Keep the shared account checks in `authn/helpers.py` and reject a member with `deleted_at` set. Access depends on current membership, independently of the snapshot's ranking group.
2. When `request.oauth_token` is present, accept only `token_type.lower() == "bearer"`. The Club decorator represents a service token as type `Service`. Reject that identity even with a valid cookie. A valid bearer token takes precedence over a cookie. An invalid bearer token must fail without falling back to the cookie.
3. Otherwise require a nonempty `request.COOKIES.get("token")` in addition to the session already validated by middleware. A session token supplied only in the query string must fail.
4. Use the Club's standard authentication errors and `ApiAccessDenied` for rejected identities. Return `JsonResponse` for a successful report or an unavailable snapshot.

| HTTP status | Meaning |
| --- | --- |
| 200 | Personal report with `Cache-Control: private, no-store` |
| 400 | Missing or invalid credentials, or Club access denied. Check `error.code`, for example `membership_expired` |
| 405 | Unsupported method |
| 503 | Snapshot missing or Redis read failed. The response is `{"error":{"code":"wrapped_unavailable"}}` |

## Response example

The example uses fictional data and shows one item per list. The response is a single JSON object. IDs are UUID strings. Instants use UTC with a trailing `Z`. The inclusive date `through` uses Europe/Berlin.

```json
{
  "year": 2026,
  "through": "2026-12-23",
  "generated_at": "2026-12-23T12:00:00Z",
  "top_posts": [
    {
      "id": "12780142-3c12-4c7f-a505-d8be431b2435",
      "title": "Как я собрала домашний сервер",
      "author": {"slug": "anna", "full_name": "Анна", "avatar": "https://example.org/anna.jpg"},
      "upvotes": 470,
      "is_own": false,
      "is_read": true
    }
  ],
  "reading": {
    "total": 234,
    "top_percent": 10,
    "most_active_weekday": 3,
    "most_active_month": 12,
    "first_posts": [
      {
        "id": "12780142-3c12-4c7f-a505-d8be431b2435",
        "title": "Как я собрала домашний сервер",
        "author": {"slug": "anna", "full_name": "Анна", "avatar": "https://example.org/anna.jpg"},
        "first_view_at": "2026-01-02T16:00:00Z"
      }
    ]
  },
  "favorite_authors": {
    "posts": [
      {"slug": "anna", "full_name": "Анна", "avatar": "https://example.org/anna.jpg", "upvotes": 5}
    ],
    "comments": [
      {"slug": "lev", "full_name": "Лев", "avatar": "https://example.org/lev.jpg", "upvotes": 9}
    ]
  },
  "club_stats": {
    "posts_starting_with_how": 123
  },
  "upvotes": {
    "received": {
      "posts": 140,
      "comments": 60,
      "total": 200,
      "top_percent": 10,
      "posts_top_percent": 8,
      "comments_top_percent": 20
    },
    "given": {
      "posts": 25,
      "comments": 55,
      "total": 80,
      "top_percent": 25,
      "bot_percent": 12.5
    }
  },
  "best": {
    "posts": [
      {"id": "aa52dc6a-7bfe-42bf-ac53-0cd0f9f93d02", "title": "Мой первый пет-проект", "upvotes": 98}
    ],
    "comments": [
      {
        "id": "b9644c86-1d3a-40c1-b709-e6595c17f928",
        "text": "Спасибо за подборку!",
        "upvotes": 8,
        "created_at": "2026-03-17T11:30:00Z"
      }
    ],
    "comments_total": 124,
    "bot_comment_percent": 25
  },
  "badges": {
    "received": [
      {
        "kind": "post",
        "post_title": "Мой первый пет-проект",
        "code": "cool",
        "created_at": "2026-10-18T10:20:00Z",
        "sender": {"slug": "anna", "full_name": "Анна", "avatar": "https://example.org/anna.jpg"}
      }
    ],
    "sent": [
      {
        "kind": "comment",
        "post_title": "Как я собрала домашний сервер",
        "code": "insight",
        "created_at": "2026-11-02T16:00:00Z",
        "recipient": {"slug": "lev", "full_name": "Лев", "avatar": "https://example.org/lev.jpg"}
      }
    ]
  },
  "infodesk": {
    "questions_asked": 12,
    "questions_answered": 23,
    "favorite_room": "Путешествия"
  },
  "achievements": [
    {
      "code": "mydudes",
      "name": "Золотая лягуха",
      "image": "/mydudes.png",
      "description": "Всем среда, мои чуваки!",
      "created_at": "2026-11-18T10:00:00Z"
    }
  ]
}
```

## Snapshot calculation

### Time window

Capture one timezone-aware UTC instant `now` for the entire build. Set `year = 2026`, `generated_at` to that instant and `through` to the earlier of the Berlin calendar date of `now` and 2026-12-25. Use `ZoneInfo("Europe/Berlin")`.

The interval is half-open. Convert midnight on January 1 and midnight on the day **after** `through` from Berlin time to UTC, then remove timezone information because the Club stores naive UTC. Apply `field__gte=start` and `field__lt=end` for every field described as “in the window”. At the December cap this includes 2025-12-31T23:00:00Z and excludes 2026-12-25T23:00:00Z. Only rows present at snapshot time can contribute.

### ORM eligibility

| Set | Required predicates |
| --- | --- |
| Visible posts | `Post.objects.filter(visibility=Post.VISIBILITY_EVERYWHERE, deleted_at__isnull=True, published_at__isnull=False, is_room_only=False)`. Exclude `moderation_status__in=[Post.MODERATION_PENDING, Post.MODERATION_REJECTED]`. Include all eligible post types regardless of `is_public`. |
| Visible comments | `Comment.visible_objects().select_related(None)` supplies `is_visible=True` and `deleted_by__isnull=True`. Also require `is_deleted=False` and a visible parent post. |
| Posts eligible at build time | Visible posts with `published_at__lt=end`. Apply the lower bound only for the publication lists and title statistics. |
| Comments eligible at build time | Visible comments with `created_at__lt=end` and `post__published_at__lt=end`. Apply the lower bound for authored comments and their bot share. |
| Ranking group | `User.objects.filter(deleted_at__isnull=True, moderation_status=User.MODERATION_STATUS_APPROVED, membership_expires_at__gte=utc_now, last_activity_at__gte=start, last_activity_at__lt=end)`. Exclude `Q(is_banned_until__gt=utc_now) & ~Q(roles__contains=[User.ROLE_GOD])`. Here `utc_now` is the naive UTC build instant, even after December 25. |

Initialize a zero record for every member in the ranking group. Also accumulate personal statistics for other member IDs encountered during calculation. Only the ranking step restricts its input to the group.

### Monthly meme threads

Resolve the following 2026 `Post.slug` values to a set of eligible post IDs once per build, in January through December order.

```text
30417 30701 30962 31250 31502 31759 31978 32241 32512 32755 33071 33345
```

Use exact slug matches. Other recurring threads and posts with similar titles remain eligible.

- Skip these IDs before filling the global top ten and each author's best three posts. Skip their comments before filling the best three comments.
- Exclude both `PostVote` and `CommentVote` rows whose `post_id` is in the set before grouping. This affects votes given and received, their ranks, the bot vote percentage and both favorite author lists.
- Count every eligible first open in personal reading activity, including these threads. Use only first opens outside this set for the reader rank. Keep the same ranking population.
- Keep the original data for the title quiz, bot share of authored comments, badges and achievements. Apply these exclusions during aggregation so that visibility checks can still resolve a first post or badge from a meme thread.

### Counts and ordering

Use the following source fields and ordering before applying list limits. In each ordering, a leading minus means descending order. Use ascending database IDs to resolve ties.

| Result | Rows and calculation | Ordering and limit |
| --- | --- | --- |
| `top_posts` | Eligible posts published in the window. Annotate `Count("voters")` filtered by `voters__created_at` in the window. Keep posts with zero votes. | `-votes_in_year, id`, first 10 overall |
| `best.posts` | Reuse the same post rows and counts, grouped by primary `author_id`. Coauthorship alone does not qualify. | `-votes_in_year, id`, first 3 per author |
| `reading` | `PostView` with `user_id__isnull=False`, eligible post and `first_view_at` in the window. Count one row per member and post, including earlier publications. Repeat opens do not count. | First three posts by `first_view_at, post_id` |
| `favorite_authors` | Count votes by voter and target author separately for posts and comments. Skip missing authors and the voter’s own ID. | `-count, author_id`, first 5 per voter per list |
| `best.comments` | Eligible comments with `author_id__isnull=False` and `created_at` in the window. Annotate `Count("votes")` filtered by `votes__created_at` in the window. Keep comments with zero votes. | `-votes_in_year, id`, first 3 per author |
| `badges` | `UserBadge.created_at` in the window. Append each row ID to the recipient's received list and, when `from_user_id` exists, to the sender's sent list. | `created_at, id`, all rows |
| `achievements` | `UserAchievement.created_at` in the window with `achievement__is_visible=True`. Group by `user_id`. | `-created_at, id`, all rows |

**Reading activity.** Convert each first open from UTC to Berlin local time before counting ISO weekdays (Monday = 1) and months (January = 1). Choose the most frequent value in each group, breaking ties by the smaller number. Save the IDs of opened posts in the global top ten. The ownership override for `is_read` applies only to the response cards and never adds synthetic views to `reading.total`.

**First-open quiz.** Return up to three distinct first opens in chronological order. The first is the correct answer. The next two supply alternatives. If there are only one or two opens, the client completes the choices from `top_posts` in rank order, excluding duplicates. The client shuffles the three cards and keeps the correct post and its time together. Skip the quiz if the first open is missing or three distinct cards are unavailable.

**Title quiz.** The client fixes the answer to «Как». Return only `club_stats.posts_starting_with_how`. Count each eligible title published in the window once if its first word is exactly «как» after case folding. Ignore leading punctuation and emoji. Include titles outside the top ten. Exclude «Кактус» and titles where «как» occurs only later.

**Votes.** Use `PostVote` and `CommentVote` by vote `created_at` in the window, including votes on older eligible content. Group by `user_id` and either `post__author_id` or `comment__author_id`. Credit the author whenever present and the voter whenever present. A missing voter can still contribute to received votes. Sum posts and comments for each total. Use the same grouped counts for favorite authors. Never use lifetime upvote counters.

**Comment count.** `best.comments_total` counts all eligible comments by the member in the window, including monthly meme threads. Use the same denominator as `best.bot_comment_percent`, before limiting the list to three. Return zero for members who wrote no comments.

**Bot percentages.** For `upvotes.given.bot_percent`, divide the number of votes with `ipaddress__isnull=True` by all votes given. This is an estimate. For `best.bot_comment_percent`, divide the number of comments with `useragent == "TelegramBot (like TwitterBot)"` by all eligible comments authored in the window, before the top-three limit. Return `round(100 * count / total, 2)` or `null` for a zero denominator.

### Infodesk

Use `helpdeskbot.models.Question` and `Answer`. A published question has a non-null, non-empty `channel_msg_id`. Require a known question author. Count actions in the same Berlin window as the other metrics.

- `questions_asked` counts the member's published questions by `Question.created_at`.
- `questions_answered` counts distinct published questions by other members with an answer by this member in the window, using `Answer.created_at`. An older question qualifies. Ignore unlinked answers and self-replies. Multiple replies to one question count once, including replies from different chats.
- For `favorite_room`, group both counts by `Question.room_id` and add them. Roomless questions count toward totals only. Break ties by latest action time, including follow-up answers, then by greatest room slug. Return the visible room's title or `null` if unavailable. With no activity return both zeros and `null`. Never include question text, answers or Telegram payloads.

### Ranks and empty results

Use the same ranking group, including zero scores, for all five fields. Map `reading.top_percent` to first opens outside the monthly meme threads, `upvotes.received.posts_top_percent` and `comments_top_percent` to their respective received counts, and each of `upvotes.received.top_percent` and `upvotes.given.top_percent` to its own total.

For each metric, group members by score and walk scores in descending order. Add the entire tied group before calculating `ceil(100 × cumulative member count / total ranking population)`. Scores of 7, 3, 3 and 0 give percentages of 25, 75, 75 and 100. Members outside the population get `null` ranks. An empty population assigns no ranks.

Return empty lists and zero counts for missing activity. Without first opens, `reading.first_posts` is empty and `most_active_weekday` and `most_active_month` are `null`. Without matching titles, `posts_starting_with_how` is zero.

## Redis snapshot

Use the raw Redis connection from `get_redis_connection("default")`. Store a single hash named `club:wrapped:2026:v5` with no expiry. Serialize each field independently as JSON with `DjangoJSONEncoder`. UUIDs become strings. Store only the following fields.

| Hash field | JSON value |
| --- | --- |
| `summary` | Object with `year`, `through`, `generated_at`, `club_stats` as in the response and `top_posts` as ordered pairs `[post_id, votes_in_year]`. |
| `str(user.id)` | One object per accumulated member, with the fields below. |

| Member field | Stored representation |
| --- | --- |
| `reading` | Response counters and activity peaks. Store `first_posts` as an ordered array of up to three `[naive_utc_first_view_at, post_id]` pairs. |
| `read` | Array of top-post IDs first opened by this member, used internally for set membership. |
| `upvotes` | Same as the response, including ranks and bot percentage. |
| `favorite_authors.posts`, `favorite_authors.comments` | Ordered pairs `[author_id, count]`. |
| `best.posts`, `best.comments` | Ordered pairs `[content_id, votes_in_year]`. Store `best.comments_total` and `best.bot_comment_percent` alongside them. |
| `badges.received`, `badges.sent` | Arrays of `UserBadge.id` values. |
| `achievements` | Array of `UserAchievement.id` values. |
| `infodesk` | Both counters and the winning room slug in `favorite_room`, or `null` for no room. |

Keep titles, comment bodies, profile details, award notes, IP addresses, user agents and credentials out of the snapshot. For the title quiz, store only the number of titles starting with «Как».

### Startup and failure handling

1. Run `warm_wrapped` before web workers in `run-dev`, `docker-run-dev` and `docker-run-production`. Use `-uv run python manage.py warm_wrapped` for native development and `-python3 manage.py warm_wrapped` after Docker migrations and tag or achievement initialization. The leading Makefile minus lets the site start if warmup fails. For a direct Django launch, run `uv run python manage.py warm_wrapped` after migrations.
2. If the hash exists, return immediately without querying PostgreSQL. Otherwise acquire `club:wrapped:2026:v5:lock` with a 1,800-second lease and a 30-second acquisition timeout. Check the hash again inside the lock. A process that cannot acquire the lock must not start another calculation.
3. Inside `transaction.atomic()`, issue `SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY` before the first data query. Build the complete mapping from this consistent snapshot.
4. After the transaction succeeds, publish all fields with one `HSET` while still holding the lock. Release the lock on exit. An interrupted build must leave no partially populated report.
5. Reuse an existing snapshot across restarts without refreshing it. A lost hash can be rebuilt on startup or by running the command manually. HTTP requests never trigger calculation. A later visit overwrites `last_activity_at`, so a rebuild after the cutoff cannot recover every historical visit.

## Serving one report

Read `summary` and `str(request.me.id)` together with one `HMGET`. Return the documented 503 for a missing summary or a Redis read error. A missing member field with a valid summary is a successful report with empty personal data and null ranks. Keep the shared top posts and quiz statistics.

Resolve display details from current PostgreSQL rows. Apply the same visibility predicates as above without reopening the reporting window. Preserve the cached order for ranked lists. Skip removed or ineligible entries without backfilling, reranking or changing frozen totals.

- Fetch the union of top, first and personal best post IDs. Set `is_own` when `post.author_id == user.id` or the current member slug is in `post.coauthors`. Set `is_read` when owned or in the cached `read` set. Omit the internal `read` field. If the earliest post is unavailable, return `first_posts: []` so a later post cannot become the correct answer. Omit unavailable alternatives. Append one trailing `Z` to each UTC timestamp.
- Require current primary authorship for personal best posts and comments. Return `Comment.text` and UTC `created_at` for visible comments.
- Load only cached badge IDs with `from_user=user` or `to_user=user`. A comment badge requires a visible comment and uses its parent post title. A post badge requires `comment_id__isnull=True` and a visible post. Use `badge_id` as the code. Received items include `sender`, sent items include `recipient`. Omit notes.
- Fetch all referenced profiles in one batch with `deleted_at__isnull=True`. Expose only `slug`, `full_name` and `get_avatar()` as `avatar`. Unavailable authors, senders and recipients become `null`. Omit unavailable favorites and add `upvotes` directly to each remaining favorite's profile.
- Resolve the cached room slug to `Room.title` with `is_visible=True` at read time. A hidden or deleted room leaves the counters unchanged.
- Fetch the member's cached achievement row IDs with `achievement__is_visible=True` and `select_related("achievement")`. Return the achievement code, name, image and description plus the award row's UTC timestamp. Apply the documented date and ID ordering to badges and achievements.

### Performance requirements

- Keep database query counts independent of the number of members and list items. Use one indexed lookup for monthly meme thread IDs and one bulk query per source during warmup (cohort, posts, views, two vote queries, comments, badges, achievements, questions and answers). Use filtered database counts and group votes by voter and author. Avoid a full scan for each member.
- Stream rows with `iterator()`. Read views in chunks of 10,000 with just `user_id`, `post_id` and `first_view_at`. Retain counters and bounded selections for ranked lists. Keep all eligible badge and achievement IDs.
- After authentication, allow one Redis report read and at most six batched SQL reads for display data (posts, badges, profiles, comments, achievements and the favorite room). Skip empty lookups. Do not fetch full post bodies or run annual aggregations on the request path.

## Acceptance tests

Use Django `TransactionTestCase`, a fixed build clock, real local PostgreSQL and Redis, and the Club helpers in `debug/utils_for_tests.py`. Use a unique Redis key per test for both writer and reader. Clean up only that test's keys. Exercise the registered route with Django's test client and invoke the management command for warmup.

| Scenario | Expected result |
| --- | --- |
| Cookie and OAuth | A valid cookie returns its member’s report. A different valid bearer token wins over the cookie. Use two OAuth clients whose app owners differ from the token users. Each response belongs to its token user. An invalid or revoked bearer fails even with a valid cookie. |
| Denied requests | Reject anonymous requests, URL-only session tokens, service credentials alone or with a cookie, deleted accounts and expired membership. Check `membership_expired`, authenticated POST 405 and successful GET `private, no-store`. |
| Cold and empty reports | A missing summary or failed Redis read returns 503 without building. An empty snapshot and a missing member field retain the full response shape with the defaults above. |
| Berlin dates | Check both exact UTC boundaries, a summer timestamp crossing Berlin midnight, a build before December 25 and a later build capped on December 25. An older publication first opened this year counts. |
| Rankings and limits | Verify zero scores, ties, expired and absent members, and a single leader among three members (34%). Check the 10/5/3 limits, deterministic tie order and coauthor read override. |
| Monthly meme threads | Use all 12 slugs and a regular thread with the same title. Only the regular thread competes. Check both vote directions, both favorite lists, personal bests and ranks. Keep first opens, activity, badge details and title counts. |
| First-open quiz | Check zero to three opens, a fourth open, ties, and posts hidden after warmup. |
| Title quiz | Include mixed case, leading emoji, repeated words, «КАКТУС» and hidden posts. Check that the only field is the first-word count. |
| Votes and comments | Include votes on older content, votes outside the window, missing IPs, browser comments, bot comments outside the top three and a deleted comment. Verify totals and both bot denominators. |
| Infodesk | Verify repeated replies, self-replies, publication, roomless questions, responses to older questions, Berlin cutoffs, a combined score tie and a room hidden after warmup. |
| Awards and privacy | Verify badge directions, both target kinds, date order, visible achievements and absence of notes and private contact data. Hide a post or delete a comment after warmup and verify removal from the response without changing counts. |
| Cache and concurrency | A second warmup after inserting new activity makes zero SQL queries and leaves the snapshot unchanged. Check Redis TTL `-1`. Two concurrent warmups must publish once. A failed build must not publish incomplete data. |
| Query bounds | Compare empty and full reports. Count SQL queries around `wrapped_report(user)` separately from authentication. A full report stays within the six-query budget. |

Run `TESTS_RUN=true uv run python manage.py test users.tests.test_wrapped users.tests.test_api` from the repository root.
