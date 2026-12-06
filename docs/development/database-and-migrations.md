# PostgreSQL and migrations

## Storage conventions

Domain apps own their tables and migrations. Read the model’s `Meta`, field types, constraints and history registration before changing storage. The Club uses explicit table names, UUIDs, natural keys, PostgreSQL arrays, JSON and full-text search. A URL slug need not be the primary key. `Post` has an ID and slug, `Room` uses its slug, and `Ticket` uses its code. Consequently `Post.room_id` contains a slug.

Check how existing rows represent absence. Preserve unrelated keys when editing shared metadata and handle older rows with missing keys. Keep uniqueness constraints, transactions and atomic `F()` counter updates in the write path. Queryset updates can bypass model saves, soft deletion and history.

## Change a schema or backfill data

1. Edit the owning models. Include constraints, indexes and tracked history models. Make the corresponding Godmode registration, fields or access change in the same patch.
2. From the repository root run `uv run python manage.py makemigrations <app>`. For a data migration generate `uv run python manage.py makemigrations <app> --empty --name <name>` and fill in its operations. Always generate the migration file with Django. Fix generation problems or report the blocker.
3. Review dependencies and operations, including effects on existing data. In `RunPython` resolve historical models with `apps.get_model()`. Check whether reversing the transformation can recover the old values.
4. Confirm the configured database is local. Inspect `uv run python manage.py migrate --plan` and apply with `make migrate`. Local application needs no extra approval. In the Compose stack use `docker compose exec club_app python3 manage.py migrate`.

## Verify

Run `uv run python manage.py makemigrations --check --dry-run`. Check existing rows, new writes and related history. The release web process applies migrations on startup. Account for workers and queued payloads that can still use the previous representation.
