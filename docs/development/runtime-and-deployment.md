# Local runtime and deployment

## Native checkout

Run from the repository root. Use uv with `.python-version`, Node.js 22 with npm, PostgreSQL with libpq and Redis. Provision a local database and credentials. Settings default to `vas3k_club` as `postgres` on localhost and Redis on localhost. Use PostgreSQL locally and in tests. `club/settings.py` loads the optional ignored root `.env` through python-dotenv. Create it yourself if needed. `club/.env.example` lists commented examples for `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_HOST`, `POSTGRES_PORT`, `REDIS_HOST`, `REDIS_PORT` and provider settings. Shell exports work too. Keep unused credentials unset.

Run these commands in order.

```sh
uv sync --frozen
npm ci --prefix frontend
make build-frontend
make migrate
uv run python manage.py update_tags
make run-dev
```

Start `make run-queue` and `npm run dev --prefix frontend` in separate terminals as needed. Debug pages outside tests use the Vite development server. Website work can run without either Telegram bot. Keep `pyproject.toml` and `uv.lock` synchronized, likewise the frontend package manifest and lockfile.

## Compose checkout

`docker compose up --build --pull always` supplies PostgreSQL, Redis, web, queue and Vite. The app waits for PostgreSQL, migrates and initializes tags on startup. Use `docker compose exec club_app python3 manage.py <command>` inside that environment. Native commands need independently reachable database and Redis endpoints because Compose keeps those ports internal. The Dockerfile downloads amd64 Supercronic. On ARM use `DOCKER_DEFAULT_PLATFORM=linux/amd64` for that image.

## Release wiring

`.github/workflows/deploy.yml` builds the Docker image and deploys Compose over SSH. The Makefile’s `docker-run-production` applies migrations, updates achievements, copies static assets and starts Gunicorn. Queue, cron and both bots have separate startup targets.

Keep the existing deployment stack. Wire new configuration in the same patch through the consumer, `club/.env.example`, workflow and relevant Compose services, including the separate queue environment. For secrets use the workflow’s `secret_NAME` mapping to `${{ secrets.NAME }}`. Keep local and test defaults usable and report required operator settings. Check `.github/workflows/check_build_and_run.yml` for packaged startup and asset checks.

## Client IP

Before deploying the app, install `etc/nginx/snippets/club-real-ip.conf` under `/etc/nginx/snippets/`, update the virtual hosts, run `nginx -t` and reload nginx. Keep the trusted ranges in sync with [Cloudflare](https://www.cloudflare.com/ips/). Only those peers can supply `CF-Connecting-IP`. Direct clients and the Russian proxies use their connection address.

In production nginx overwrites `X-Real-IP` and `X-Forwarded-For` with the resulting address. Keep Gunicorn reachable only from trusted infrastructure. Django always trusts `X-Real-IP` and falls back to `REMOTE_ADDR` when the header is absent or empty.
