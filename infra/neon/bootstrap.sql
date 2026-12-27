-- Creates the three logins on a hosted Postgres such as Neon, where the owner role is not a
-- superuser. Run once, as that owner, before the first migration. See docs/deploy.md.
--
-- Needs APP_DB_PASSWORD, DASHBOARD_DB_PASSWORD and WORKER_DB_PASSWORD in the environment.
-- Create logins here, never in Neon's console: console roles can bypass row-level security.
\set ON_ERROR_STOP on

-- A role that creates a role may manage it but not act as it. The migrations must do both.
SET createrole_self_grant = 'set, inherit';

\ir ../postgres/init/01-app-login.sql
\ir ../postgres/init/02-dashboard-login.sql
\ir ../postgres/init/03-worker-login.sql
