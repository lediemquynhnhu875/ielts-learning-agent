CREATE TABLE uc09_session (
    id uuid PRIMARY KEY,
    token_hash text NOT NULL CHECK (length(token_hash) = 64),
    state jsonb NOT NULL CHECK (jsonb_typeof(state) = 'object'),
    created_at timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE uc09_grading_job (
    session_id uuid NOT NULL REFERENCES uc09_session(id) ON DELETE CASCADE,
    skill text NOT NULL CHECK (skill IN ('writing', 'speaking')),
    attempts integer NOT NULL DEFAULT 0,
    available_at timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP,
    lease_id uuid,
    PRIMARY KEY (session_id, skill)
);

CREATE INDEX uc09_grading_job_available ON uc09_grading_job (available_at, session_id);
