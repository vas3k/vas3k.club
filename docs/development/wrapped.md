# Club Wrapped 2026

## Implementation scope

Implement one read-only annual report in the Club Django repository, starting from `master`. Keep the existing profile API unchanged. Use the existing PostgreSQL models and Club authentication. Cache only global statistics in a local JSON file. Calculate the authenticated member’s data on demand. No additional service, migration, volume or scheduled job is required.

| File | Responsibility |
| --- | --- |
| `club/urls.py` | Register the literal path `user/me/wrapped/2026.json` as `api_wrapped`. |
| `users/api.py` | Add the `api_wrapped` view. Authorize the caller and return the report or an error. |
| `users/wrapped.py` (new) | Implement `build_snapshot(now)` for the whole Club and `wrapped_report(user)` for one authenticated member. |
| `users/management/commands/warm_wrapped.py` (new) | Coordinate builders and publish a complete snapshot. |
| `users/tests/test_wrapped.py` (new) | Test the route and management command with isolated PostgreSQL and a temporary snapshot path. |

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
| 202 | Global calculation in progress. Return `{"status":"pending"}` with `Retry-After: 6` and `Cache-Control: private, no-store`. The client retries the same authenticated GET. |
| 400 | Missing or invalid credentials, or Club access denied. Check `error.code`, for example `membership_expired` |
| 405 | Unsupported method |
| 503 | Snapshot unreadable, launch failed or a recent background attempt exited without publishing. The response is `{"error":{"code":"wrapped_unavailable"}}` |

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
      "path": "/post/12345/",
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
    "posts_total": 1,
    "posts": [
      {"id": "aa52dc6a-7bfe-42bf-ac53-0cd0f9f93d02", "title": "Мой первый пет-проект", "path": "/post/12346/", "upvotes": 98}
    ],
    "comments": [
      {
        "id": "b9644c86-1d3a-40c1-b709-e6595c17f928",
        "text": "Спасибо за подборку!",
        "path": "/thread/12347/#comment-b9644c86-1d3a-40c1-b709-e6595c17f928",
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

## Global and personal calculations

### Time window

Capture one timezone-aware UTC instant `now` for the entire build. Set `year = 2026`, `generated_at` to that instant and `through` to the earlier of the Berlin calendar date of `now` and 2026-12-25. Use `ZoneInfo("Europe/Berlin")`.

The interval is half-open. Convert midnight on January 1 and midnight on the day **after** `through` from Berlin time to UTC, then remove timezone information because the Club stores naive UTC. Apply `field__gte=start` and `field__lt=end` for every field described as “in the window”. At the December cap this includes 2025-12-31T23:00:00Z and excludes 2026-12-25T23:00:00Z. The file freezes the global statistics and the reporting window. Personal queries use the same date bounds against current rows, so late inserts, edits and removals can affect personal results.

### ORM eligibility

| Set | Required predicates |
| --- | --- |
| Visible posts | `Post.objects.filter(visibility=Post.VISIBILITY_EVERYWHERE, deleted_at__isnull=True, published_at__isnull=False, is_room_only=False)`. Exclude `moderation_status__in=[Post.MODERATION_PENDING, Post.MODERATION_REJECTED]`. Include all eligible post types regardless of `is_public`. |
| Visible comments | `Comment.visible_objects().select_related(None)` supplies `is_visible=True` and `deleted_by__isnull=True`. Also require `is_deleted=False` and a visible parent post. |
| Posts eligible at build time | Visible posts with `published_at__lt=end`. Apply the lower bound only for the publication lists and title statistics. |
| Comments eligible at build time | Visible comments with `created_at__lt=end` and `post__published_at__lt=end`. Apply the lower bound for authored comments and their bot share. |
| Ranking group | `User.objects.filter(created_at__lte=utc_now, deleted_at__isnull=True, moderation_status=User.MODERATION_STATUS_APPROVED, membership_expires_at__gte=utc_now, last_activity_at__gte=start)`. Exclude `Q(is_banned_until__gt=utc_now) & ~Q(roles__contains=[User.ROLE_GOD])`. Here `utc_now` is the naive UTC build instant, even after December 25. |

Include the entire ranking group even when a score is zero. At request time, recheck the same eligibility predicates for the requesting member only. Accounts created after `generated_at` receive personal activity with all five ranks set to `null`. Only the lower bound applies to `last_activity_at` because a later visit overwrites the previous timestamp. Visits after the cutoff preserve eligibility. All scored events remain subject to the reporting window. Members outside the group still receive their own activity.

### Monthly meme threads

Apply the same exclusions by exact `Post.slug` in global and personal queries. The 2026 monthly threads in January through December order are listed below.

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
| `best.posts` | Include posts where the member is the primary author or their slug appears in `coauthors`. Exclude `Post.TYPE_INTRO`. | `-votes_in_year, id`, first 3 per author |
| `best.posts_total` | Count all distinct eligible posts in `best.posts` before the three-post limit, including posts with zero votes. Exclude intros and monthly meme threads. Return zero for an empty list. | No limit |
| `reading` | `PostView` with `user_id__isnull=False`, eligible post and `first_view_at` in the window. Count one row per member and post, including earlier publications. Repeat opens do not count. | First three posts by `first_view_at, post_id` |
| `favorite_authors` | Group votes by primary post author or comment author. Skip missing authors, deleted accounts and the voter’s own ID before applying the limit. | `-count, author_id`, first 5 per voter per list |
| `best.comments` | Eligible comments with `author_id__isnull=False` and `created_at` in the window. Annotate `Count("votes")` filtered by `votes__created_at` in the window. Keep comments with zero votes. | `-votes_in_year, id`, first 3 per author |
| `badges` | `UserBadge.created_at` in the window. Select rows sent or received by this member, subject to current target visibility. | `created_at, id`, all rows |
| `achievements` | `UserAchievement.created_at` in the window with `achievement__is_visible=True`. Filter by this member’s `user_id`. | `-created_at, id`, all rows |

**Reading activity.** Convert each first open from UTC to Berlin local time before counting ISO weekdays (Monday = 1) and months (January = 1). Choose the most frequent value in each group, breaking ties by the smaller number. Track the opened posts in the global top ten while preparing the response. The ownership override for `is_read` applies only to the response cards and never adds synthetic views to `reading.total`.

**First-open quiz.** Return up to three distinct first opens in chronological order. The first is the correct answer. The next two supply alternatives. If there are only one or two opens, the client completes the choices from `top_posts` in rank order, excluding duplicates. The client shuffles the three cards and keeps the correct post and its time together. Skip the quiz if the first open is missing or three distinct cards are unavailable.

**Title quiz.** The client fixes the answer to «Как». Return only `club_stats.posts_starting_with_how`. Count each eligible title published in the window once if its first word is exactly «как» after case folding. Ignore leading punctuation and emoji. Include titles outside the top ten. Exclude «Кактус» and titles where «как» occurs only later.

**Votes.** Use `PostVote` and `CommentVote` by vote `created_at` in the window, including votes on older eligible content. For both personal counts and global ranks, credit each post vote once to the primary author and once to each distinct coauthor. Deduplicate recipients by user ID. Credit comment votes only to the comment author. A missing voter can still contribute to received votes. Count each vote once for the voter, even if its author is missing or deleted. Sum posts and comments for each total. Never use lifetime upvote counters.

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

## Global file

Keep `/tmp/wrapped2026.json` private to the web container. All Gunicorn workers in `club_app` read the same file. The queue, cron, bots and mini-app have no filesystem dependency on it. Do not mount this directory into a public file server. No Wrapped data is stored in Redis.

| Key | JSON value |
| --- | --- |
| `year`, `through`, `generated_at` | The report year, Berlin cutoff and UTC generation instant. |
| `top_posts` | Up to ten ordered pairs `[post_id, votes_in_year]`. |
| `club_stats` | The title quiz count. |
| `thresholds` | Each of `reading`, `received_posts`, `received_comments`, `received` and `given` maps to ordered `[top_percent, minimum_score]` pairs. Keep the lowest score per percentage after processing ties, at most 100 pairs per metric. |

Do not persist member IDs, personal statistics, text, author profiles, credentials or per-member offsets. Only global top post IDs are needed. Do not expose the thresholds to API clients.

### Building and publishing

1. Start the server without a warmup. To precompute manually, run `docker exec club_app python3 manage.py warm_wrapped` in the running deployment or `uv run python manage.py warm_wrapped` in the local environment used by the server.
2. On the first authorized GET with no file, start the same management command in a separate process inside the web container and return 202. Use a nonblocking exclusive file lock on `/tmp/wrapped2026.lock` shared with manual runs. Pass the open lock descriptor to the child across process startup. Other requests return 202 while the lock is held. Check for an existing file before and after acquiring the lock.
3. In `transaction.atomic()`, issue `SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY` before the first data query. Aggregate counts per user in PostgreSQL for global rankings. Keep only the counters needed for the cutoff calculation in memory. Do not load individual views or build personal reports here.
4. Write the complete JSON to a private temporary file on the same filesystem and atomically replace the final path with mode 0600. Reuse an existing file without querying PostgreSQL. Recreating the container can discard it. A later manual run or the next authorized GET will rebuild it.
5. The lock is released on process exit. If a background launch exits without a file, suppress automatic launches for the remainder of the first minute after launch and return 503. Manual runs can retry immediately. An unreadable or damaged file returns 503 and needs operator attention.

### Serving one report

Read the global file once. Query each personal data source for `request.me` using the frozen Berlin window. For eligible members return the first percentage whose minimum is at most the member’s score, falling back to 100 if below all thresholds. Return null ranks if the group is empty or the member is ineligible.

- Fetch the union of top, first and personal best post IDs in one visible post query. Set `is_own` for the author or a listed coauthor. Set `is_read` for owners or an actual first open in the window. Skip hidden global top posts without filling gaps. Check visibility of the earliest three opens without substituting a later first post when the original is hidden.
- Return the current Club-relative `path` for `top_posts`, `best.posts` and `best.comments`. Resolve the `show_post` route with the post type and slug in the same way as `get_absolute_url()`. Select the parent post type and slug in the comment query and append `#comment-<id>` without extra queries.
- Select only visible awards where the member is the sender or recipient. Require a visible post for post badges or a visible comment with a visible parent for comment badges. Include the other party as `sender` or `recipient`. Omit notes.
- Fetch all referenced non-deleted authors and contacts together. Return their slug, full name and avatar. Use null for missing post authors or contacts and omit missing favorite authors.
- Select the member’s visible comments, achievements and favorite room using the predicates above. Preserve the documented UTC timestamp format and list ordering.

Keep SQL counts independent of list lengths. Personal requests must not calculate Club-wide ranks, rebuild the top ten or scan other members’ personal histories in Python. Use at most 17 batched SQL queries after authentication, including optional room resolution.

## Acceptance tests

Use Django `TransactionTestCase`, a fixed build clock, real local PostgreSQL, and the Club helpers in `debug/utils_for_tests.py`. Patch `users.wrapped.SNAPSHOT` to an isolated temporary directory for both writer and reader. Exercise the registered route with Django's test client and invoke the management command for warmup.

| Scenario | Expected result |
| --- | --- |
| Cookie and OAuth | A valid cookie returns its member’s report. A different valid bearer token wins over the cookie. Use two OAuth clients whose app owners differ from the token users. Each response belongs to its token user. An invalid or revoked bearer fails even with a valid cookie. |
| Denied requests | Reject anonymous requests, URL-only session tokens, service credentials alone or with a cookie, deleted accounts and expired membership. Check `membership_expired`, authenticated POST 405 and successful GET `private, no-store`. |
| Cold and empty reports | A cold authorized GET starts one background process and returns 202. Subsequent requests wait via 202. Check 503 on launch failure or invalid JSON and 200 with defaults for an empty history. |
| Berlin dates | Check both exact UTC boundaries, a summer timestamp crossing Berlin midnight, a build before December 25 and a later build capped on December 25. An older publication first opened this year counts. |
| Rankings and limits | Verify zero scores, ties, expired and absent members, registrations after the snapshot and a single leader among three members (34%). Check the 10/5/3 limits, deleted favorites, intro exclusion, deterministic tie order, coauthor read override and shared vote credit. |
| Monthly meme threads | Use all 12 slugs and a regular thread with the same title. Only the regular thread competes. Check both vote directions, both favorite lists, personal bests and ranks. Keep first opens, activity, badge details and title counts. |
| First-open quiz | Check zero to three opens, a fourth open, ties, and posts hidden after warmup. |
| Title quiz | Include mixed case, leading emoji, repeated words, «КАКТУС» and hidden posts. Check that the only field is the first-word count. |
| Votes and comments | Include votes on older content, votes outside the window, missing IPs, browser comments, bot comments outside the top three and a deleted comment. Verify totals and both bot denominators. |
| Infodesk | Verify repeated replies, self-replies, publication, roomless questions, responses to older questions, Berlin cutoffs, a combined score tie and a room hidden after warmup. |
| Awards and privacy | Verify badge directions, both target kinds, date order, visible achievements and absence of notes and private contact data. Hide a post or delete a comment after warmup and verify removal from the response while the global file stays unchanged. |
| Cache and concurrency | A second warmup after inserting new activity makes zero SQL queries and leaves the snapshot unchanged. Check file permissions, absence of per-member data and live updates to personal statistics. Two concurrent warmups must publish once. A failed build must not publish incomplete data. |
| Query bounds | Compare empty and full reports. Count SQL queries around `wrapped_report(user)` separately from authentication. A full report stays within the 17-query budget. |

Run `TESTS_RUN=true uv run python manage.py test users.tests.test_wrapped users.tests.test_api` from the repository root.
