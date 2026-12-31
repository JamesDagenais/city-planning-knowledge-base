-- Users, a least-privilege app role, and Row-Level Security.
--
-- Two locks on every search:
--   1. retrieve.py filters by clearance/groups in its SQL (the app-level filter)
--   2. Postgres itself hides rows the session's user may not see (this file)
-- If a code change ever drops lock 1, lock 2 still holds.
--
-- RLS never applies to superusers or table owners, so `kb` (which owns everything and
-- runs ingestion) bypasses it. Retrieval connects as `kb_app`, which owns nothing.

CREATE TABLE users (
    user_id    text PRIMARY KEY,
    name       text NOT NULL,
    role       text NOT NULL,
    email      text,
    slack_id   text UNIQUE,          -- filled in when Slack is connected (Phase 5)
    clearance  smallint NOT NULL CHECK (clearance BETWEEN 0 AND 3),
    groups     text[] NOT NULL DEFAULT '{}'
);

-- Mirrors `users` in data/facts.yaml.
INSERT INTO users (user_id, name, role, clearance, groups) VALUES
    ('u-director',  'Elena Marsh',     'Planning Director',           3, '{all}'),
    ('u-manager',   'Tomas Reyes',     'Current Planning Manager',    2, '{current-planning}'),
    ('u-senior',    'Priya Natarajan', 'Senior Planner',              2, '{long-range}'),
    ('u-planner',   'Sam Okafor',      'Associate Planner',           1, '{current-planning}'),
    ('u-enforce',   'Dana Whitlock',   'Code Enforcement Officer',    2, '{zoning-enforcement}'),
    ('u-procure',   'Marcus Lee',      'Procurement Officer',         2, '{admin-procurement,rfp-2026-014-committee}'),
    ('u-evaluator', 'Hana Kowalski',   'Evaluation Committee Member', 1, '{}'),
    ('u-public',    'Resident',        'Public',                      0, '{}');

-- The role retrieval runs as: can read, can't write, owns nothing.
-- Its password is set by 004_app_password.sh from APP_DB_PASSWORD (no secret in git).
CREATE ROLE kb_app LOGIN;
GRANT SELECT ON documents, chunks, users TO kb_app;

-- retrieve.py sets these per transaction: set_config('app.clearance', '2', true).
-- Unset or empty → NULL → every comparison is NULL → no rows. The policy fails closed.
CREATE FUNCTION app_clearance() RETURNS smallint LANGUAGE sql STABLE AS $$
    SELECT nullif(current_setting('app.clearance', true), '')::smallint
$$;
CREATE FUNCTION app_groups() RETURNS text[] LANGUAGE sql STABLE AS $$
    SELECT string_to_array(nullif(current_setting('app.groups', true), ''), ',')
$$;

ALTER TABLE documents ENABLE ROW LEVEL SECURITY;
ALTER TABLE chunks ENABLE ROW LEVEL SECURITY;

-- The access rule, enforced by the database.
CREATE POLICY documents_visible ON documents FOR SELECT TO kb_app USING (
    level <= app_clearance()
    AND (groups = '{}' OR groups && app_groups() OR 'all' = ANY (app_groups()))
);

-- A chunk is visible exactly when its document is: the subquery below is itself
-- filtered by documents_visible, so permissions are defined once, on documents.
CREATE POLICY chunks_visible ON chunks FOR SELECT TO kb_app USING (
    EXISTS (SELECT 1 FROM documents d WHERE d.doc_id = chunks.doc_id)
);
