# Deploying: Render (free) and Neon

Why this shape: [decision 0020](decisions/0020-deployment.md). The migrations and login tables have been run on a
Neon Postgres 18 database; nothing has been run on Render yet.

| Service | Address | Runs |
|---|---|---|
| API | `widget.<domain>` | FastAPI, the widget, the worker and the keep-awake clock |
| Dashboard | `app.<domain>` | Next.js |

## Before you start

- A Neon account, a Render account, and this repository on GitHub. No card is needed.
- Your domain's DNS, the R2 bucket, and a Resend domain that is already verified.
- **Never put a secret in the repository.** They go into Render's settings or your terminal.

Free-plan terms change. Check [Render's](https://render.com/docs/free) and
[Neon's](https://neon.com/pricing) before relying on the numbers below.

## 1. Database

Create a Neon project with **Postgres 17 or later**, in the region closest to the Render region you
will use. In the compute settings set the **maximum size to 0.25 CU**.

Use the **direct** connection string, without `-pooler` in the host: the job queue needs
`LISTEN`, which the pooler does not carry.

Neon's owner role (`neondb_owner`) can bypass row-level security. Use it only for the three
commands below and for granting credit. **Never give it to Render.**

**The short way:** put `NEON_OWNER_URL=<the connection string>` in `infra/neon/.env` (ignored by
git), start Docker and run `bash infra/neon/setup.sh` in Git Bash
(on Windows, plain `bash` may start WSL instead). It
does everything in this section and adds the three URLs and the login secret for Render to
that file. The same by hand:

Run these from the repository root. Make each password long and random, with letters and
digits only so it needs no escaping in a URL.

```powershell
$env:APP_DB_PASSWORD = "<new password>"; $env:DASHBOARD_DB_PASSWORD = "<new password>"; $env:WORKER_DB_PASSWORD = "<new password>"
```

The logins (once):

```powershell
docker run --rm -v "${PWD}/infra:/infra" -e APP_DB_PASSWORD -e DASHBOARD_DB_PASSWORD -e WORKER_DB_PASSWORD pgvector/pgvector:pg17 psql "<owner connection string as Neon shows it>" -f /infra/neon/bootstrap.sql
```

The tables (again after every new migration, before deploying the code that needs it). Here
the URL starts `postgresql+asyncpg://`, ends `?ssl=verify-full`, and has no `channel_binding`:

```powershell
cd apps/api; $env:PGSSLROOTCERT = uv run python -c "import certifi; print(certifi.where())"; $env:MIGRATION_DATABASE_URL = "postgresql+asyncpg://neondb_owner:<password>@<host>/neondb?ssl=verify-full"; uv run alembic upgrade head
```

The login tables (again after a Better Auth upgrade):

```powershell
docker compose build dashboard; docker run --rm -e "DATABASE_URL=postgresql://dashboard:<dashboard password>@<host>/neondb?sslmode=verify-full" -e BETTER_AUTH_SECRET="<the secret Render will use>" support-platform-dashboard node node_modules/auth/dist/index.mjs migrate --config src/lib/auth.ts --yes
```

Check that no application login can bypass row-level security. All three must show `f` and `f`:

```sql
select rolname, rolbypassrls, pg_has_role(rolname, 'neon_superuser', 'member') as neon_superuser
  from pg_roles where rolname in ('app', 'worker', 'dashboard');
```

## 2. API service

Render: **New → Web Service**, this repository, **Docker**, instance type **Free**.

| Setting | Value |
|---|---|
| Dockerfile path | `apps/api/Dockerfile` |
| Docker build context | `.` (the repository root) |
| Health check path | `/health` |
| Custom domain | `widget.<domain>` |

Environment:

| Name | Value |
|---|---|
| `PORT` | `8000` |
| `PGSSLROOTCERT` | `/etc/ssl/certs/ca-certificates.crt`, to check Neon's certificate |
| `DATABASE_URL` | `postgresql+asyncpg://app:<password>@<host>/neondb?ssl=verify-full` |
| `WORKER_DATABASE_URL` | the same with `worker` and its password |
| `RUN_WORKER_IN_API` | `true` |
| `DB_POOL_SIZE`, `DB_MAX_OVERFLOW` | `3`, `5` |
| `PUBLIC_URL` | `https://widget.<domain>` |
| `DASHBOARD_URL`, `AUTH_ISSUER`, `AUTH_AUDIENCE` | `https://app.<domain>` |
| `AUTH_JWKS_URL` | `https://app.<domain>/api/auth/jwks` |
| `CLIENT_IP_HEADER` | see "After the first deploy" |
| `KEEP_AWAKE_URLS` | `https://widget.<domain>/health,https://app.<domain>/api/health` |
| `KEEP_AWAKE_HOURS`, `KEEP_AWAKE_TIMEZONE` | `08:00-19:00`, `Asia/Kathmandu` |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_STARTTLS` | `smtp.resend.com`, `2587`, `true` |
| `SMTP_USERNAME`, `SMTP_PASSWORD` | `resend`, your Resend key |
| `EMAIL_FROM` | `no-reply@<your verified domain>` |
| `R2_ENDPOINT_URL`, `R2_ACCESS_KEY_ID`, `R2_SECRET_ACCESS_KEY`, `R2_BUCKET` | all four: the service has no disk |
| `ANTHROPIC_API_KEY`, `OPENAI_API_KEY`, `VOYAGE_API_KEY`, `LLAMA_CLOUD_API_KEY` | your keys |
| `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY` | optional |

The port is `2587` because free Render services cannot send on 25, 465 or 587.

## 3. Dashboard service

Render: **New → Web Service**, the same repository, **Docker**, **Free**.

| Setting | Value |
|---|---|
| Root directory | `apps/dashboard` |
| Health check path | `/api/health` |
| Custom domain | `app.<domain>` |

| Name | Value |
|---|---|
| `PORT` | `3000` |
| `DATABASE_URL` | `postgresql://dashboard:<password>@<host>/neondb?sslmode=verify-full` |
| `BETTER_AUTH_URL` | `https://app.<domain>` |
| `BETTER_AUTH_SECRET` | 32 or more random characters, the same as in step 1 |
| `API_URL` | `https://widget.<domain>` |
| `SKIP_AUTH_MIGRATE` | `true` |
| `CLIENT_IP_HEADER` | see below |
| `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET` | optional; add `https://app.<domain>/api/auth/callback/google` in Google |

## 4. DNS

Add the `CNAME` records Render shows for `app` and `widget`, and wait for its certificates.

## After the first deploy

**Visitor addresses.** Rate limits count by the visitor's address. Both services need
`CLIENT_IP_HEADER`: a header Render's proxy sets **and overwrites**. Render is expected to
send `True-Client-IP`; confirm it before trusting it. Send a request with a made-up value,

```powershell
curl.exe -H "True-Client-IP: 1.2.3.4" https://widget.<domain>/health
```

and check in Render's request log which address it saw. If a forged header gets through,
use another one. Until it is set on the API, all visitors share one limit.

**Waking.** The clock keeps a service awake but cannot wake a sleeping one. At
[cron-job.org](https://cron-job.org) (free) request `https://widget.<domain>/health` once a
day at the start of the window (08:00 Kathmandu is 02:15 UTC). The request may time out
there while the service starts; it still wakes it. The API's first ping then wakes the
dashboard.

**Nightly clean-ups** run at 03:00 and 03:17 UTC, inside the default window. If you move the
window off those times, add a job that requests `/health` every 10 minutes from 02:50 to
03:20 UTC.

**Credit.** New accounts have none. With `MIGRATION_DATABASE_URL` set as in step 1:

```powershell
cd apps/api; uv run python src/cli.py grant <account id> 100
```

## The free limits

- **Render:** 750 running hours a month, shared by both services. 11 hours a day on two
  services is 682. Do not widen the window, and do not add uptime monitors.
- **Neon:** 100 compute-hours. The worker keeps the database awake whenever the API is, so
  11 hours a day at 0.25 CU is about 85.
- Outside the window the first request takes about two minutes or more: the API took 119 s to
  start in a local container limited to 0.1 CPU and 512 MB (275 MB used when idle).
- A service that sleeps in the middle of a long job runs it again when it wakes; a document
  parse may be charged twice.
- Documents and evals are slow on 0.1 CPU and 512 MB.
