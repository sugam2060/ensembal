# Support platform

A business builds a support assistant from its own documents, tests it, and embeds it with one
script tag. No assistant version goes live until it passes an evaluation run.

Built so far: accounts, login, roles and workspaces. Ingestion, answers, evaluation and the
widget are not built yet. The spec is [docs/handoff.md](docs/handoff.md).

## Start

You need Docker (Docker Desktop on Windows or macOS). From a fresh clone:

```powershell
docker compose up --build
```

The first run takes a few minutes. Then:

| | |
|---|---|
| Dashboard | http://localhost:3000 |
| Emails (confirmation links arrive here) | http://localhost:8025 |
| API docs | http://localhost:8000/docs |

This is for local development only. A port already in use can be moved with `DASHBOARD_PORT`,
`API_PORT`, `POSTGRES_PORT`, `SMTP_PUBLISHED_PORT` or `MAIL_UI_PORT`.

To work on the code, run the database and mail in Docker and the apps from source:
[apps/api](apps/api/README.md), [apps/dashboard](apps/dashboard/README.md).
