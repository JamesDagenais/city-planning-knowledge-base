#!/bin/bash
# Sets kb_app's password from the APP_DB_PASSWORD environment variable, so no secret is committed.
# Runs automatically on first init. To apply it to an existing database:
#   docker compose exec postgres bash /docker-entrypoint-initdb.d/004_app_password.sh
set -e
psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB" -v pw="$APP_DB_PASSWORD" <<'SQL'
ALTER ROLE kb_app PASSWORD :'pw';
SQL
