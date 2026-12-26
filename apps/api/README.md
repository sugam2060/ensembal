# API

FastAPI backend and its background worker. Run these from `apps/api`.

Start Postgres first (needs Docker Desktop), from the repository root:

```powershell
docker compose -f infra/docker-compose.yml up -d --wait
```

```powershell
uv sync
```

```powershell
uv run fastapi dev src/main.py
```

The worker sends the queued email, so run it in a second terminal. It needs
`WORKER_DATABASE_URL` in `.env`:

```powershell
uv run python src/worker.py
```

```powershell
uv run ruff check; uv run ruff format --check; uv run mypy; uv run pytest
```

```powershell
uv run alembic upgrade head
```

Print the migration SQL without a database:

```powershell
uv run alembic upgrade head --sql
```

A database volume created before the `worker` login existed needs it once: see
`infra/postgres/init/03-worker-login.sql`.

Copy `.env.example` to `.env` for local settings: database URLs, connection pool sizes, `/docs`.

## Layout

| Path | Role | NestJS equivalent |
|---|---|---|
| `src/main.py` | Builds the app | `main.ts` |
| `src/app_module.py` | Registers feature routers | `app.module.ts` |
| `src/core/` | Config and shared infrastructure | `ConfigModule`, common |
| `src/database/` | Engine, session, tables, migrations | `DatabaseModule` |
| `src/<feature>/` | One folder per feature | feature module |

## Inside a web module

Add a file only when the module needs it. `health/` is the working example.

| File | Holds | NestJS equivalent |
|---|---|---|
| `router.py` | HTTP only | controller |
| `service.py` | Business logic | provider |
| `repository.py` | Database queries | repository |
| `schemas.py` | Request and response models | DTOs |
| `dependencies.py` | `Depends` wiring | module providers |

Tables are not kept in feature modules. All SQLModel tables are in `src/database/schema/`.

## Database

- Routes take `session: SessionDep` (`database/dependencies.py`). The worker and CLI use `get_session_factory()`.
- Call `set_tenant(session, tenant_id)` before the first query. Every transaction on that session then sets `app.tenant_id`.
- `get_session` does not commit. Services commit, and never hold a transaction open across a model call.
- Without relationships, the ORM does not order inserts between tables: `flush()` a parent before adding its child.
- After changing a table: `uv run alembic revision --autogenerate -m "..."`, then add RLS and grants by hand.

Rules:

- Dependencies point one way: router → service → repository.
- A module uses another module through its service, never its repository.
- `core/` imports no feature module.
- `ingestion/`, `retrieval/` and `evals/` import no web or widget code. A test enforces this.

## Permissions

Login happens in the dashboard (Better Auth); the API only verifies the JWT. Pick the route's guard from `auth/dependencies.py`: `CurrentUserDep`, `MemberAccess`, `ManagerAccess`, `OwnerAccess`, `ViewerAccess`, `EditorAccess`. They scope the session to the tenant, so do not call `set_tenant` again. Add the route to the matrix in `tests/integration/test_permissions.py`.

Invitation emails go to Mailpit in development: http://localhost:8025

## Tests

`tests/integration/` creates a throwaway `support_test` database, migrates it and checks tenant isolation. It is skipped when Postgres is not running, except when `CI` is set.
