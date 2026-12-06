# Queue workers and scheduled commands

## Choose the execution path

A request or bot handler queues follow-up work through `django_q.tasks.async_task`. Redis holds jobs until a separate `qcluster` process runs them. Supercronic starts scheduled Django commands directly. A command can enqueue additional work if it needs workers.

## Queued work

- Place an importable synchronous callable in the owning app. Delivery functions live in `notifications/telegram/` or `notifications/email/`. Keep bot update context and live clients in their originating process.
- Pass the callable and its arguments to `async_task`. Existing jobs may carry serialized model instances. Preserve the callable path and argument contract across releases. Decide whether the job needs the original snapshot or a fresh lookup.
- When a worker must read committed rows, enqueue after the transaction commits. Account for retries before making external sends or charging a member.
- Start workers with `make run-queue`. Check the producer and worker share `Q_CLUSTER` settings and the same Redis database. Keep retry above timeout to avoid overlapping attempts.

## Manual and scheduled work

Create `<app>/management/commands/<name>.py` with `Command(BaseCommand)`, `handle()` and `add_arguments()` for options. Use this entry point for backfills, imports, rebuilds and maintenance. Run `uv run python manage.py <name> [options]` locally.

For periodic work add the command to `etc/crontab`. The Makefile’s `docker-run-cron` target runs Supercronic against `/app/etc/crontab`. Check the schedule, UTC assumptions, arguments and command-level eligibility before investigating workers.

## Verify

Mock external calls. Check the producer enqueues the expected work, then exercise the callable separately with representative arguments and a repeated invocation. A preview option can still perform reads or invoke providers. Inspect its path first.
