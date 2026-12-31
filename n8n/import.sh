#!/bin/bash
# Load the credentials and workflows into n8n and publish them.
#
#     ./n8n/import.sh
#
# The files in n8n/workflows/ are the source of truth: this OVERWRITES edits made in the
# n8n editor to the same workflows. Export first if you want to keep them.
set -euo pipefail
cd "$(dirname "$0")/.."
in_n8n() { docker compose exec -T n8n "$@"; }
setting() { grep "^$1=" .env | tail -1 | cut -d= -f2- || true; }

slack_token=${SLACK_BOT_TOKEN:-$(setting SLACK_BOT_TOKEN)}
slack_secret=${SLACK_SIGNING_SECRET:-$(setting SLACK_SIGNING_SECRET)}

# Built here from .env and piped in, so no password is ever written to the repo.
in_n8n sh -c 'umask 077; cat > /tmp/c.json; n8n import:credentials --input=/tmp/c.json; s=$?; rm -f /tmp/c.json; exit $s' <<JSON
[{"id": "andilayPostgres1", "name": "Andilay Postgres (n8n_app)", "type": "postgres",
  "data": {"host": "postgres", "port": 5432, "database": "$(setting POSTGRES_DB)", "user": "n8n_app",
           "password": "$(setting N8N_DB_PASSWORD)", "ssl": "disable"}},
 {"id": "andilaySlack0001", "name": "Ask Planning (Slack bot)", "type": "slackApi",
  "data": {"accessToken": "${slack_token:-not-set}", "signatureSecret": "$slack_secret"}}]
JSON

# One import for all files (each n8n command takes seconds to start).
python3 -c 'import json, sys; print(json.dumps([json.load(open(f)) for f in sys.argv[1:]]))' n8n/workflows/*.json |
  in_n8n sh -c 'cat > /tmp/w.json; n8n import:workflow --input=/tmp/w.json; s=$?; rm -f /tmp/w.json; exit $s'

# Sub-workflows first: a workflow can only be published once the ones it calls are.
ids="onError000000001 logRun0000000001 resolveUser00001 askKb00000000001 wf2bPublicChat01"
if [ -n "$slack_token" ] && [ -n "$slack_secret" ]; then
  ids="$ids wf2aStaffSlack01"
else
  echo "SLACK_BOT_TOKEN / SLACK_SIGNING_SECRET not set in .env: leaving WF2a (Slack) unpublished."
fi
for id in $ids; do
  in_n8n n8n publish:workflow --id="$id"
done
echo "Published. n8n picks the change up within about a minute."
