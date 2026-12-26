# Dashboard

Login (Better Auth) and the pages for accounts, members and workspaces. Permissions are
decided by the API; this app forwards the signed-in user's JWT to it from the server.

Colors, type and layout: [docs/design/DESIGN.md](../../docs/design/DESIGN.md); tokens in
`src/app/globals.css`.

## Code layout (`src/`)

| Folder | Holds |
|---|---|
| `app/` | Routes only: check the session, load data, compose components |
| `app/actions/` | Server actions, one file per feature (all changes to data) |
| `app/api/v1/` | Read-only proxy the browser uses to refetch; adds the JWT on the server |
| `components/<Feature>Components/`, `components/dashboard/` | One feature's components |
| `components/shared/` | Used by more than one feature |
| `components/ui/` | shadcn components (`npx shadcn add <name>`) |
| `types/<feature>/` | Zod schemas and the types inferred from them |
| `hooks/`, `lib/` | Mutation hooks; API, auth and query helpers |

Forms use react-hook-form with `zodResolver`. API responses are parsed with the same schemas,
so a changed API fails loudly.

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
`infra/postgres/init/02-dashboard-login.sql`. Emails are queued in the database and sent by the API's worker
(`uv run python src/worker.py` in `apps/api`); they arrive at http://localhost:8025.

## Google sign-in

1. In Google Cloud Console, under APIs and services, set up the OAuth consent screen, then
   create an OAuth client ID of type "Web application".
2. Add the redirect URI `http://localhost:3000/api/auth/callback/google`.
3. Put the values in `.env.local` as `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET`, and
   restart `npm run dev`.

## Registration

Step 1 asks for the organization name and website (optional), step 2 for the owner. The website
is saved on the account; it is meant to pre-fill the widget's allowed domain later. The account needs a signed-in
owner with a confirmed email, so both wait in the browser and the home page creates the
account after sign-in. Confirmed on another device, the owner is asked for the name again. After
Google the owner's email was not known when the name was saved, so it is only pre-filled and the
owner confirms it: on a shared browser it may be someone else's.

## Avatar menu and settings

The menu shows the name, photo (from Google) and the role in the organization being viewed, not
the email. `/settings` is the person's own name and password. `/accounts/<id>/settings` is the
organization's name and website, for owners and admins. A rename also calls `POST /v1/me/sync`,
which copies the name from the login token into the member lists.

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
