-- What the workflows record: every question, every rating, every approval, every failure.
--
-- n8n connects as `n8n_app`. It can write these logs and look up who a user is, but it has
-- no access to documents or chunks. The only way for a workflow to get document text is
-- through kb-service, where permissions are enforced.

CREATE TABLE runs (
    run_id         bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    created_at     timestamptz NOT NULL DEFAULT now(),
    workflow       text NOT NULL,
    execution_id   text,                 -- opens the matching execution in n8n
    user_id        text NOT NULL REFERENCES users,
    question       text NOT NULL,
    outcome        text NOT NULL CHECK (outcome IN ('answered', 'abstained', 'routed', 'withheld', 'error')),
                                         -- withheld = written, but failed /verify, so never sent
    reason         text,                 -- the gate's or verifier's reason; internal only
    retrieved_ids  text[] NOT NULL DEFAULT '{}',
    cited_ids      text[] NOT NULL DEFAULT '{}',
    max_level      smallint,             -- highest classification quoted in the answer
    model          text,
    input_tokens   int NOT NULL DEFAULT 0,
    output_tokens  int NOT NULL DEFAULT 0,
    cost_usd       numeric(10, 6) NOT NULL DEFAULT 0,
    latency_ms     int
);
CREATE INDEX runs_created_idx ON runs (created_at);

CREATE TABLE feedback (
    feedback_id  bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    created_at   timestamptz NOT NULL DEFAULT now(),
    run_id       bigint NOT NULL REFERENCES runs,
    rating       smallint NOT NULL CHECK (rating IN (-1, 1)),
    comment      text
);

CREATE TABLE approvals (
    approval_id     bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    requested_at    timestamptz NOT NULL DEFAULT now(),
    subject         text NOT NULL,       -- what is being approved, e.g. a doc_id
    type            text NOT NULL,       -- e.g. classification
    requested_from  text,
    decision        text CHECK (decision IN ('approved', 'rejected')),   -- NULL = still waiting
    decided_by      text,
    decided_at      timestamptz,
    notes           text
);

CREATE TABLE workflow_errors (
    error_id      bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    created_at    timestamptz NOT NULL DEFAULT now(),
    workflow      text NOT NULL,
    node          text,
    message       text NOT NULL,
    execution_id  text
);

-- Password set by 006_n8n_password.sh from N8N_DB_PASSWORD.
CREATE ROLE n8n_app LOGIN;
GRANT SELECT ON users TO n8n_app;
GRANT SELECT, INSERT ON runs, feedback, approvals, workflow_errors TO n8n_app;
GRANT UPDATE (decision, decided_by, decided_at, notes) ON approvals TO n8n_app;   -- logs themselves can't be edited
