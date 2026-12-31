-- Slack bookkeeping (WF2a).

-- One row per Slack message we have started on. Slack re-sends an event if it doesn't get a
-- quick reply; the primary key makes the second copy a no-op (idempotency).
CREATE TABLE slack_events (
    channel      text NOT NULL,
    ts           text NOT NULL,          -- Slack's message id within a channel
    received_at  timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (channel, ts)
);

-- Which run produced which Slack message, so a 👍 on the message can be traced to the answer.
CREATE TABLE slack_replies (
    channel  text NOT NULL,
    ts       text NOT NULL,
    run_id   bigint NOT NULL REFERENCES runs,
    PRIMARY KEY (channel, ts)
);

ALTER TABLE feedback ADD COLUMN user_id text REFERENCES users;
ALTER TABLE feedback ADD UNIQUE (run_id, user_id, rating);   -- clicking twice counts once

GRANT SELECT, INSERT ON slack_events, slack_replies TO n8n_app;
