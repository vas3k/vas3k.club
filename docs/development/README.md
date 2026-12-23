# Development specs

Start with the [architecture](../../ARCHITECTURE.md) for process and domain ownership. Use the [community index](../community/README.md) for product behavior and the [contributor rules](../../AGENTS.md) for repository-wide constraints.

## Build a feature

- [Django modules and routes](django-backend.md) — choose the owning app, register a module and expose HTML or JSON.
- [Identity and access](identity-and-access.md) — resolve sessions, tokens, roles and account restrictions.
- [PostgreSQL and migrations](database-and-migrations.md) — change storage and apply migrations locally.
- [Godmode](godmode.md) — register models, actions, role checks and standalone pages.
- [Frontend and React islands](frontend-and-islands.md) — connect templates, JS, forms and Club CSS.
- [Markdown, uploads and OG previews](rendering-and-media.md) — select renderers and image paths.

## Connect processes and data

- [Club Wrapped 2026](wrapped.md) — build the annual snapshot and return the authenticated member's report.
- [Queue workers and cron](queues-and-cron.md) — choose queued work or a scheduled command.
- [Telegram applications](telegram-bots.md) — route Club bot updates and Справочная conversations.
- [Notifications](notifications.md) — choose recipients, templates and transports.
- [Payments and webhooks](payments-and-webhooks.md) — correlate callbacks with products and entitlements.
- [Search and derived data](search-and-derived-data.md) — index, query and refresh content.
- [AI tools and data access](ai-tools-and-data-access.md) — constrain assistant tools and provider inputs.

## Run locally

- [Setup and deployment](runtime-and-deployment.md) — native and Compose startup, builds and configuration.
- [Testing and debugging](testing-and-debugging.md) — choose checks and isolate failures.
