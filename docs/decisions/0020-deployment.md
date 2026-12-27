# 0020: Deploying on Render's free tier with Neon

## Context

The app has to run online at no cost, with no payment card. It is three processes (API,
worker, dashboard) and Postgres with pgvector. Steps: [docs/deploy.md](../deploy.md).

## Choice

- **Neon** for Postgres. Its owner is not a superuser, so migrations run with
  `createrole_self_grant`, and the logins are made by SQL (`infra/neon/bootstrap.sql`),
  never in Neon's console, where roles can bypass row-level security.
- **Two free Render services.** `RUN_WORKER_IN_API` runs the worker inside the API.
  Measured on Windows, each process alone needs about 250 MB and both together about 260
  (330 with the eval library), against a limit of 512. In a container limited to 512 MB and
  0.1 CPU it used 275 MB idle and took 119 s to start.
- **A keep-awake clock** in the API for 11 hours a day (`core/keep_awake.py`), woken each
  morning by a free external job.
- **`CLIENT_IP_HEADER`** names the proxy's address header, as the dashboard already did.

## Why

- A free worker does not exist on Render.
- When the service sleeps the worker stops, so the database sleeps too. Neon's free hours
  run out after about 16 days if the worker never stops.
- Around the clock, two services need about 1,460 hours a month against 750 free.

## Rejected

- Oracle and Google free virtual machines: both need a card.
- The dashboard on Vercel: request bodies are limited to about 4.5 MB, uploads are 20 MB.
- A tunnel to a home computer: the app is offline when it is off.
- A paid Neon plan.

## Limits

- This is a demo deployment: slow first requests outside the window, little memory and CPU.
- The handoff's "one codebase, two processes" still holds locally and in Compose; on Render
  one process does both, and a heavy job slows replies.
