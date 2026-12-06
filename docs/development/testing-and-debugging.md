# Testing and debugging

## Local prerequisites

Use the [local stack](runtime-and-deployment.md) with PostgreSQL and Redis. `TESTS_RUN=true` disables Vite dev mode. A missing manifest in a Django template test usually requires `make build-frontend`. Configure a local database role able to create test databases.

## Select the check

| Scope | Command |
| --- | --- |
| Backend app, case or method | `TESTS_RUN=true uv run python manage.py test <dotted.label>` |
| Full Django suite | `make test` |
| Existing Vitest suite | `make test-frontend` |
| Both suites | `make test-all` |
| Python style | `make lint` |
| Asset compilation | `make build-frontend` |

Use `create_approved_user` and `login` from `debug/utils_for_tests.py` for member and session setup. Exercise the real entry point and reload persisted state. Check an allowed and denied actor for permission changes. For callbacks and jobs, mock external transports and check results after redelivery. Check destinations and counts independently of message text.

Keep new tests focused on backend decisions, state, limits, privacy and access. Skip tests of templates, CSS, buttons, copy and notification wording. Existing UI tests do not set a precedent for adding more. Leave unrelated tests and CI alone. Browser work requires an explicit request.

## Diagnose CI differences

`.github/workflows/tests.yml` sets up PostgreSQL and Redis, builds assets before Django tests, runs existing Vitest tests separately and enforces selected Flake8 checks. `make test-ci` expects an already configured Python environment. Check the workflow’s interpreter, lockfiles and service configuration when a local result differs.
