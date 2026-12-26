# Dashboard

Login (Better Auth) and the pages for accounts, members and workspaces. Permissions are
decided by the API; this app forwards the signed-in user's JWT to it from the server.

## First run

Start Postgres and Mailpit, run the API migrations (`apps/api`), then:

```powershell
docker compose -f ../../infra/docker-compose.yml up -d --wait
```

```powershell
Copy-Item .env.example .env.local
```

Set `BETTER_AUTH_SECRET` in `.env.local`, then:

```powershell
npm install
```

```powershell
npm run auth:migrate
```

```powershell
npm run dev
```

A database volume created before the `dashboard` login existed needs it once: see
`infra/postgres/init/02-dashboard-login.sql`. Emails arrive at http://localhost:8025.

## Checks

```powershell
npm run typecheck; npm run lint; npm run build
```

## Local test logins

Made-up accounts for walking through the flows on your own machine. Register them once.

| Email | Password |
|---|---|
| `owner@acme.example.com` | `local-walkthrough-1` |
| `member@acme.example.com` | `local-walkthrough-1` |
| `third@acme.example.com` | `local-walkthrough-1` |
