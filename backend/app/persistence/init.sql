-- Only executed by the PostGIS entrypoint on a fresh disposable volume.
\set ON_ERROR_STOP on
CREATE EXTENSION IF NOT EXISTS postgis;
REVOKE CREATE ON SCHEMA public FROM PUBLIC;
DO $setup$
BEGIN
    EXECUTE format('CREATE ROLE oq_app LOGIN PASSWORD %L',
        trim(pg_read_file('/run/secrets/oq_app')));
END
$setup$;
GRANT CREATE ON DATABASE oq TO oq_app;
CREATE SCHEMA AUTHORIZATION oq_app;
ALTER ROLE oq_app SET search_path = oq_app, public;
