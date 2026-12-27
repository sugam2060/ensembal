-- Runs once, when the data volume is first created.
-- The API and worker log in as "app": a member of app_rw that owns nothing.
-- On Neon it may run after the migrations, which create app_rw too.
\getenv app_password APP_DB_PASSWORD
SELECT 'CREATE ROLE app_rw NOLOGIN'  -- migration 0001 skips roles that already exist
 WHERE NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'app_rw') \gexec
SELECT format('CREATE ROLE app LOGIN PASSWORD %L', :'app_password')
 WHERE NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'app') \gexec
GRANT app_rw TO app;
