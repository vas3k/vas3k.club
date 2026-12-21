# vas3k.club contributor guidelines

## Start here

- Read `git status`, the relevant code and its callers before editing. Preserve unrelated work. Avoid opportunistic refactors, formatting sweeps and dependency upgrades.
- Use [ARCHITECTURE.md](ARCHITECTURE.md) to locate owners and data flows. Read the relevant [development specs](docs/development/README.md) for implementation and [community specs](docs/community/README.md) for behavior, access and side effects.
- **Keep the harness current in the same patch.** Whenever module logic changes, update the affected specs and check `ARCHITECTURE.md` for changes to ownership, relationships and execution flow. Whenever `ARCHITECTURE.md` changes, reconcile the affected specs, indexes and instructions. Check specs against the code and verify local links. Update `README.md` and `AGENTS.md` only when their facts or instructions change or when requested. Keep change logs out of the harness.
- Use English for development, commits and documentation. Write member-facing copy in Russian following the [Club voice](docs/community/tone-of-voice.md).
- Do not commit, push or send real messages without authorization. **Never connect to or operate on production.** Keep private data out of public serializers, browser props and logs. Never commit secrets.

## Working rules

- Treat the current code as the source of truth. Follow the closest existing pattern. If none fits, use the examples in [VAS3K.md](VAS3K.md) to guide your decision.
- Write the simplest explicit code that handles the actual inputs. Reuse existing code, UI and dependencies. Keep a local feature in its owning app. Do not introduce service or repository layers, speculative abstractions or a new utility file for a local change.
- Extract utility helpers only with **3+ real call sites and 5+ meaningful lines**. Inline everything else. Never pad code or invent callers to qualify. Apply the same rule to shared React hooks. Framework entry points such as views, form cleaners and command handlers are exempt.
- Keep helpers used in one file there. Put shared Python helpers in the owning app’s `helpers.py` or an existing shared module. Check for an existing implementation before adding one.
- Use descriptive names. Never introduce leading underscores on functions, methods, variables or attributes. Do not disguise helpers as magic methods.
- Follow Flake8. Separate semantic steps with blank lines. Add a blank line before `if`, `for` and other blocks except adjacent blocks of the same kind. Keep Markdown paragraphs unwrapped.
- Never comment on simple code or narrate a change. Comment only to explain a function’s overall purpose or non-obvious behavior a future reviewer could easily break.

## Implementation

- Prefer function views, forms, model methods and ORM queries. Use `request.me`, Club auth decorators and server-side checks for methods, permissions, membership, visibility, moderation and limits.
- Use `id` for models with an `id` field, the declared key for exceptions such as `Room.slug`, and `<relation>_id` for foreign-key values. Never use `.pk`, `pk=`, `__pk` lookups or `"pk"` in ORM field expressions. Preserve naive UTC (`USE_TZ = False`).
- Generate migrations with Django. **Every model change or migration requires a corresponding Godmode change in the same patch.** Follow [database and migrations](docs/development/database-and-migrations.md).
- Trace all writers and readers, including bots, admin actions and jobs. Preserve counters, history, cached HTML, search, linked posts, unread state, subscriptions, notifications and duplicate-delivery safeguards. Bound queries and reuse domain operations.
- Keep Django pages, plain JS/JSX React islands and the Club CSS system. Read [frontend conventions](docs/development/frontend-and-islands.md) before UI changes. Edit source files only.
- Use Django Q2 for queued work and app management commands for manual and periodic operations. Keep schedules in `etc/crontab`. Avoid standalone Django scripts and additional schedulers. Follow [jobs and cron](docs/development/queues-and-cron.md).
- Reuse the Club Markdown renderers, image upload helpers and URL safety checks.

## Run and verify

- Work from the repository root. Use `uv` and the pinned runtime. See [local setup and deployment](docs/development/runtime-and-deployment.md) for native and Compose commands, dependencies and environment wiring.
- Run relevant backend tests for substantial logic, permission, persistence or shared Python changes. Use `make test` for broad backend changes. Add tests only for important backend behavior and persisted outcomes. Skip routine runs for small edits and frontend-only changes. See [verification](docs/development/testing-and-debugging.md).
- Run browser checks, automation or screenshots only on explicit request. Run scoped lint or build checks where warranted. Review the final diff, templates, props, CSS and affected callers. Report checks run and anything unverified.
