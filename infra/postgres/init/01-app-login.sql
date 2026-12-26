-- Runs once, when the data volume is first created.
-- The API and worker log in as "app": a member of app_rw that owns nothing.
\getenv app_password APP_DB_PASSWORD
CREATE ROLE app_rw NOLOGIN;  -- migration 0001 skips roles that already exist
CREATE ROLE app LOGIN PASSWORD :'app_password' IN ROLE app_rw;
