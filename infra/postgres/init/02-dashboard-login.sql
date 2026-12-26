-- Better Auth (apps/dashboard) logs in as "dashboard", a member of dashboard_auth.
-- That role owns the auth schema (migration 0001) and no application table.
-- Runs on first volume creation. For an existing volume, after the migrations:
--   docker compose -f infra/docker-compose.yml up -d --wait
--   docker compose -f infra/docker-compose.yml exec db psql -U postgres -d support -f /docker-entrypoint-initdb.d/02-dashboard-login.sql
\getenv dashboard_password DASHBOARD_DB_PASSWORD
SELECT 'CREATE ROLE dashboard_auth NOLOGIN'
 WHERE NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'dashboard_auth') \gexec
SELECT format('CREATE ROLE dashboard LOGIN PASSWORD %L', :'dashboard_password')
 WHERE NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'dashboard') \gexec
GRANT dashboard_auth TO dashboard;
ALTER ROLE dashboard SET search_path = auth;
