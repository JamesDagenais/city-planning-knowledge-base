#!/bin/bash
# Sets n8n_app's password from the N8N_DB_PASSWORD environment variable, so no secret is committed.
# Runs automatically on first init. To apply it to an existing database:
#   docker compose exec postgres bash /docker-entrypoint-initdb.d/006_n8n_password.sh
set -e
psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB" -v pw="$N8N_DB_PASSWORD" <<'SQL'
ALTER ROLE n8n_app PASSWORD :'pw';
SQL
