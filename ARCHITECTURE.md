# vas3k.club architecture

The Club runs one Django project backed by PostgreSQL. The website, two Telegram bots, Django Q2 workers and scheduled commands share settings, models and domain operations. Each process has its own entry point and lifetime. A web request can finish before its notifications run.

## Processes and boundaries

| Entry point | Responsibility |
| --- | --- |
| `club/wsgi.py` and `club/urls.py` | Gunicorn serves Django pages, JSON resources, Godmode and provider callbacks. Development uses Django’s runserver. |
| `frontend/src/main.js` | Vite loads page behaviors and mounts independent React islands into server-rendered HTML. Django owns routes, initial values and form submissions. |
| `bot/main.py` | The Club bot handles account linking, comments, votes, moderation, chat membership and assistant requests. |
| `helpdeskbot/main.py` | Справочная collects questions, publishes them to Telegram and routes answers back to askers. It has separate credentials and records. |
| `manage.py qcluster` | Django Q2 workers consume jobs from Redis, including email, Telegram delivery and maintenance work. |
| `etc/crontab` | Supercronic starts Django commands in a separate container. A command may do the work itself or enqueue it. |

`club/settings.py` registers apps and configures middleware, databases, caches and providers. The Makefile defines process startup. [Runtime and setup](docs/development/runtime-and-deployment.md)

## Who owns the data

- **Identity.** `users.User` holds profile, roles, admission state and membership dates. `authn` owns codes, sessions and OAuth credentials. Telegram IDs associate external accounts with members. `payments` and `invites` grant membership time. `gdpr` handles export and erasure. [Membership](docs/community/membership-and-profiles.md)
- **Publishing.** `posts` owns the shared `Post` record, its typed forms, rendering, feeds, votes and subscriptions. An intro is a post attached to a member’s admission process. A post has an author, optional coauthor slugs and an optional room. `comments` owns replies, comment votes and discussion counters. [Publication](docs/community/posts-and-types.md) · [Comments](docs/community/comments.md)
- **Rooms.** `rooms.Room` can represent a website topic, a Telegram chat or a directory service. A `misc.NetworkGroup` groups entries for the network. A user-room subscription stores notification and chat flags. Mutes are separate rows. `map` uses member and room locations. [Rooms and network](docs/community/rooms-and-network.md)
- **Participation.** `bookmarks`, `clickers`, `badges` and `tags` own distinct member actions. Event participation lives in post metadata. `tickets` records paid sales through a dedicated Stripe webhook. [Participation](docs/community/participation.md)
- **Discovery.** Feed queries read domain rows. `search.SearchIndex` holds derived PostgreSQL search data for posts, comments and users. `ai` exposes selected searches and reads to the assistant. The moderation and ranking callers build their own context. [Search](docs/development/search-and-derived-data.md) · [AI](docs/development/ai-tools-and-data-access.md)

## How changes travel

**Web reads.** Session middleware sets `request.me` and `request.my_session`. JSON endpoints may resolve a token identity. A view applies access and audience rules, builds its queryset and renders a template or response. The same post may be accessible by URL and absent from a feed. Apply the destination’s visibility rules before passing data to a template, island or external service.

**Writes.** The owning app validates input and applies a transition. Website forms, Telegram callbacks and Godmode can reach the same records under different permissions. A post publication queues review. The moderator’s decision controls later distribution. The author’s public audience choice is independent. [Moderation](docs/community/moderation.md)

**Derived state.** PostgreSQL holds domain records as well as denormalized counters, rendered HTML and search entries. Django’s Redis cache and the queue use separately configured databases. A write may need to update several projections and enqueue delivery. Inspect the existing writer before using a bulk update. [Jobs](docs/development/queues-and-cron.md) · [Notifications](docs/development/notifications.md)

## Where changes belong

Extend the owning app first. Put reusable rendering, upload and request behavior in the existing `common/` modules. Check `utils/` for existing general utilities. Keep administrative registration and role checks in `godmode` and domain effects in their owners. The [development index](docs/development/README.md) maps implementation tasks to specs. The [community index](docs/community/README.md) maps member actions to behavior and permissions.
