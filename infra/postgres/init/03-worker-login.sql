-- The email worker logs in as "worker", a member of app_worker: the job queue and the
-- waiting emails, which the API's login must not read.
-- Runs on first volume creation. For an existing volume, once:
--   docker compose -f infra/docker-compose.yml up -d --wait
--   docker compose -f infra/docker-compose.yml exec db psql -U postgres -d support -f /docker-entrypoint-initdb.d/03-worker-login.sql
\getenv worker_password WORKER_DB_PASSWORD
SELECT 'CREATE ROLE app_worker NOLOGIN'
 WHERE NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'app_worker') \gexec
SELECT format('CREATE ROLE worker LOGIN PASSWORD %L', :'worker_password')
 WHERE NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'worker') \gexec
GRANT app_worker TO worker;
