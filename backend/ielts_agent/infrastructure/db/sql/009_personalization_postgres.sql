CREATE SCHEMA IF NOT EXISTS personalization;
CREATE SCHEMA IF NOT EXISTS personalization_workflow;
CREATE TABLE IF NOT EXISTS personalization.runtime_state (
    learner_id TEXT PRIMARY KEY,
    payload JSONB NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);
