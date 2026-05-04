-- =============================================================================
-- Step 1 of 2: Create the database
-- Run as the postgres superuser BEFORE local_setup.sql
--
--   psql -U postgres -f scripts/create_db.sql
-- =============================================================================

SELECT 'CREATE DATABASE textsql_db ENCODING ''UTF8'' LC_COLLATE ''en_US.UTF-8'' LC_CTYPE ''en_US.UTF-8'' TEMPLATE template0'
WHERE NOT EXISTS (
    SELECT 1 FROM pg_database WHERE datname = 'textsql_db'
)\gexec
