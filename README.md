# Support platform

A business builds a support assistant from its own documents, tests it, and embeds it with one
script tag. No assistant version goes live until it passes an evaluation run.

Built: accounts, documents, answers with citations, evaluation, publishing and the widget.
What is left is in [docs/handoff.md](docs/handoff.md), which is also the spec. To put it online:
[docs/deploy.md](docs/deploy.md).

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

## Upgrading an existing database

A database created before the email worker had its own login needs it once, from the root:

```powershell
docker compose up -d --wait db
```

```powershell
docker compose exec db psql -U postgres -d support -f /docker-entrypoint-initdb.d/03-worker-login.sql
```

## Real email

Emails are queued in the database and sent by the `worker` service, with retries. They go to the
local catcher above unless a `.env` file at the root points at a mail provider. For Resend:

```
SMTP_HOST=smtp.resend.com
SMTP_PORT=587
SMTP_STARTTLS=true
SMTP_USERNAME=resend
SMTP_PASSWORD=<your API key>
EMAIL_FROM=no-reply@<a domain you verified in Resend>
```

When running from source, put the same lines in `apps/api/.env`.

To work on the code, run the database and mail in Docker and the apps from source:
[apps/api](apps/api/README.md), [apps/dashboard](apps/dashboard/README.md).
