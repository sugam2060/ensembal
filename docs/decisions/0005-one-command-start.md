# One command starts the whole stack

## Context
Phase 0 requires that a fresh clone starts with one documented command, on Windows too.

## Choice
`docker compose up --build` at the root. It builds the API and dashboard images, runs the
migrations once, then serves. The dashboard makes its own login secret on first start and keeps
it in a volume. `infra/docker-compose.yml` still starts only Postgres and mail for work from
source.

## Why
Docker is the only thing to install, it behaves the same on Windows and Linux, and no `.env`
file has to be written first. CI runs the same command, so it cannot rot unnoticed. Only the
migration container gets the superuser connection.

## Rejected
- A PowerShell script or Makefile around `uv` and `npm`: needs three toolchains installed, and
  one script per operating system.
- A default login secret in the compose file: it would be a secret in the repository.
- `next dev` in the container: slower. The production build needs `CLIENT_IP_HEADER`, set to the
  header Next.js fills itself, because there is no proxy locally.
