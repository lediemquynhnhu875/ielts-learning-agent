-- PostgreSQL schema used by the agent layer.
-- Apply with: python -m app.db.init_db

CREATE TABLE IF NOT EXISTS learner (
    id UUID PRIMARY KEY,
    external_ref TEXT UNIQUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Local demo authentication. One demo account maps to one learner; seed the
-- evaluation login onto an imported learner and create new learners at signup.
CREATE TABLE IF NOT EXISTS demo_account (
    id UUID PRIMARY KEY,
    email TEXT NOT NULL UNIQUE,
    display_name TEXT NOT NULL,
    password_hash TEXT NOT NULL,
    learner_id UUID NOT NULL UNIQUE REFERENCES learner(id) ON DELETE CASCADE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS learner_goal (
    id UUID PRIMARY KEY,
    learner_id UUID NOT NULL REFERENCES learner(id) ON DELETE CASCADE,
    target_band NUMERIC(2,1) NOT NULL CHECK (target_band BETWEEN 1 AND 9),
    exam_date DATE NOT NULL,
    hours_per_week NUMERIC(4,1) NOT NULL CHECK (hours_per_week > 0),
    rest_days TEXT[] NOT NULL DEFAULT '{}',
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS learner_goal_latest_idx ON learner_goal (learner_id, updated_at DESC);

CREATE TABLE IF NOT EXISTS taxonomy_error (
    code TEXT PRIMARY KEY,
    node_code TEXT,
    taxonomy_version TEXT NOT NULL DEFAULT 'v1',
    label TEXT NOT NULL,
    description TEXT NOT NULL,
    deprecated BOOLEAN NOT NULL DEFAULT false,
    replaced_by TEXT REFERENCES taxonomy_error(code)
);

-- Raw learning history. Import these if the source dataset has attempts/answers.
CREATE TABLE IF NOT EXISTS study_session (
    id UUID PRIMARY KEY,
    learner_id UUID NOT NULL REFERENCES learner(id) ON DELETE CASCADE,
    started_at TIMESTAMPTZ NOT NULL,
    ended_at TIMESTAMPTZ
);

CREATE TABLE IF NOT EXISTS content_item (
    id UUID PRIMARY KEY,
    skill TEXT NOT NULL CHECK (skill IN ('Reading', 'Writing', 'Listening', 'Speaking')),
    title TEXT,
    source_ref TEXT
);

CREATE TABLE IF NOT EXISTS attempt (
    id UUID PRIMARY KEY,
    learner_id UUID NOT NULL REFERENCES learner(id) ON DELETE CASCADE,
    session_id UUID REFERENCES study_session(id) ON DELETE SET NULL,
    item_id UUID REFERENCES content_item(id) ON DELETE SET NULL,
    skill TEXT NOT NULL CHECK (skill IN ('Reading', 'Writing', 'Listening', 'Speaking')),
    mode TEXT NOT NULL CHECK (mode IN ('text', 'voice')),
    text_or_transcript TEXT,
    audio_uri TEXT,
    submitted_at TIMESTAMPTZ NOT NULL,
    raw_score NUMERIC(5,2)
);
CREATE INDEX IF NOT EXISTS attempt_learner_submitted_idx ON attempt (learner_id, submitted_at DESC);

CREATE TABLE IF NOT EXISTS answer (
    id UUID PRIMARY KEY,
    attempt_id UUID NOT NULL REFERENCES attempt(id) ON DELETE CASCADE,
    question_ref TEXT,
    block_no INTEGER,
    response TEXT,
    is_correct BOOLEAN
);

CREATE TABLE IF NOT EXISTS assessment (
    id UUID PRIMARY KEY,
    attempt_id UUID NOT NULL REFERENCES attempt(id) ON DELETE CASCADE,
    purpose TEXT NOT NULL CHECK (purpose IN ('live', 'eval')),
    status TEXT NOT NULL CHECK (status IN ('final', 'provisional', 'pending_teacher', 'failed')),
    overall_band NUMERIC(2,1),
    word_count INTEGER,
    limitations TEXT,
    descriptors_version TEXT,
    trace_id TEXT,
    cost_usd NUMERIC(10,4),
    latency_ms INTEGER,
    assessed_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS grading (
    id UUID PRIMARY KEY,
    assessment_id UUID NOT NULL REFERENCES assessment(id) ON DELETE CASCADE,
    grader_role TEXT NOT NULL CHECK (grader_role IN ('A', 'B', 'teacher')),
    model TEXT,
    prompt_version TEXT,
    trace_id TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS grading_criterion (
    id UUID PRIMARY KEY,
    grading_id UUID NOT NULL REFERENCES grading(id) ON DELETE CASCADE,
    criterion TEXT NOT NULL,
    band NUMERIC(2,1),
    band_raw NUMERIC(4,2),
    comment TEXT
);

-- Normalized error signals from a grader. These bridge history to long-term memory.
CREATE TABLE IF NOT EXISTS error_observation (
    id UUID PRIMARY KEY,
    attempt_id UUID NOT NULL REFERENCES attempt(id) ON DELETE CASCADE,
    weakness_key TEXT NOT NULL REFERENCES taxonomy_error(code),
    quote_or_item_id TEXT,
    observed_at TIMESTAMPTZ NOT NULL,
    severity NUMERIC(3,2) CHECK (severity BETWEEN 0 AND 1)
);
CREATE INDEX IF NOT EXISTS error_observation_attempt_idx ON error_observation (attempt_id, weakness_key);

CREATE TABLE IF NOT EXISTS memory_entry (
    id UUID PRIMARY KEY,
    learner_id UUID NOT NULL REFERENCES learner(id) ON DELETE CASCADE,
    weakness_key TEXT NOT NULL REFERENCES taxonomy_error(code),
    skill TEXT NOT NULL CHECK (skill IN ('Reading', 'Writing', 'Listening', 'Speaking')),
    category TEXT NOT NULL,
    weakness TEXT NOT NULL,
    count INTEGER NOT NULL DEFAULT 1 CHECK (count >= 1),
    mastery NUMERIC(4,3) NOT NULL DEFAULT 0 CHECK (mastery BETWEEN 0 AND 1),
    status TEXT NOT NULL CHECK (status IN ('active', 'improving', 'resolved')),
    clean_streak INTEGER NOT NULL DEFAULT 0 CHECK (clean_streak >= 0),
    first_seen TIMESTAMPTZ NOT NULL,
    last_seen TIMESTAMPTZ NOT NULL,
    UNIQUE (learner_id, weakness_key)
);
CREATE INDEX IF NOT EXISTS memory_entry_actionable_idx ON memory_entry (learner_id, status, count DESC, mastery ASC);
ALTER TABLE memory_entry ADD COLUMN IF NOT EXISTS clean_streak INTEGER NOT NULL DEFAULT 0;

CREATE TABLE IF NOT EXISTS memory_evidence (
    id UUID PRIMARY KEY,
    entry_id UUID NOT NULL REFERENCES memory_entry(id) ON DELETE CASCADE,
    attempt_id UUID REFERENCES attempt(id) ON DELETE SET NULL,
    quote_or_item_id TEXT,
    recorded_at TIMESTAMPTZ NOT NULL
);

-- Tombstones: weaknesses the learner deleted must not be silently re-created by later observations.
CREATE TABLE IF NOT EXISTS deleted_memory_key (
    learner_id UUID NOT NULL REFERENCES learner(id) ON DELETE CASCADE,
    weakness_key TEXT NOT NULL,
    deleted_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (learner_id, weakness_key)
);

CREATE TABLE IF NOT EXISTS srs_card (
    id UUID PRIMARY KEY,
    learner_id UUID NOT NULL REFERENCES learner(id) ON DELETE CASCADE,
    entry_id UUID REFERENCES memory_entry(id) ON DELETE SET NULL,
    word TEXT NOT NULL,
    meaning TEXT NOT NULL,
    collocation TEXT NOT NULL DEFAULT '',
    example TEXT NOT NULL DEFAULT '',
    ease NUMERIC(5,3) NOT NULL DEFAULT 2.5 CHECK (ease >= 1.3),
    repetitions INTEGER NOT NULL DEFAULT 0 CHECK (repetitions >= 0),
    interval_days INTEGER NOT NULL DEFAULT 1 CHECK (interval_days >= 1),
    due_date DATE NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS srs_card_due_idx ON srs_card (learner_id, due_date);

-- Duplicate detection key (see app/agents/uc06_srs/normalize.py). Idempotent for existing databases.
-- If the unique index fails, list duplicates first:
--   SELECT learner_id, word_key, count(*) FROM srs_card GROUP BY 1, 2 HAVING count(*) > 1;
ALTER TABLE srs_card ADD COLUMN IF NOT EXISTS word_key TEXT;
UPDATE srs_card SET word_key = lower(regexp_replace(btrim(word), '\s+', ' ', 'g')) WHERE word_key IS NULL;
ALTER TABLE srs_card ALTER COLUMN word_key SET NOT NULL;
CREATE UNIQUE INDEX IF NOT EXISTS srs_card_learner_word_key_uq ON srs_card (learner_id, word_key);

CREATE TABLE IF NOT EXISTS srs_review (
    id UUID PRIMARY KEY,
    card_id UUID NOT NULL REFERENCES srs_card(id) ON DELETE CASCADE,
    learner_id UUID NOT NULL REFERENCES learner(id) ON DELETE CASCADE,
    quality SMALLINT NOT NULL CHECK (quality BETWEEN 0 AND 5),
    reviewed_at TIMESTAMPTZ NOT NULL,
    ease_before NUMERIC(5,3) NOT NULL,
    ease_after NUMERIC(5,3) NOT NULL,
    repetitions_before INTEGER NOT NULL,
    repetitions_after INTEGER NOT NULL,
    interval_before INTEGER NOT NULL,
    interval_after INTEGER NOT NULL,
    due_date_before DATE NOT NULL,
    due_date_after DATE NOT NULL
);
CREATE INDEX IF NOT EXISTS srs_review_card_time_idx ON srs_review (card_id, reviewed_at DESC);

CREATE TABLE IF NOT EXISTS placement_result (
    id UUID PRIMARY KEY,
    learner_id UUID NOT NULL REFERENCES learner(id) ON DELETE CASCADE,
    overall_estimate NUMERIC(2,1) NOT NULL CHECK (overall_estimate BETWEEN 0 AND 9),
    recommended_focus TEXT[] NOT NULL DEFAULT '{}',
    completed_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS placement_skill_result (
    id UUID PRIMARY KEY,
    placement_result_id UUID NOT NULL REFERENCES placement_result(id) ON DELETE CASCADE,
    skill TEXT NOT NULL CHECK (skill IN ('Reading', 'Writing', 'Listening', 'Speaking')),
    band_estimate NUMERIC(2,1) NOT NULL CHECK (band_estimate BETWEEN 0 AND 9),
    band_low NUMERIC(2,1) NOT NULL CHECK (band_low BETWEEN 0 AND 9),
    band_high NUMERIC(2,1) NOT NULL CHECK (band_high BETWEEN 0 AND 9),
    confidence NUMERIC(4,3) NOT NULL CHECK (confidence BETWEEN 0 AND 1)
);

CREATE TABLE IF NOT EXISTS study_plan (
    id UUID PRIMARY KEY,
    learner_id UUID NOT NULL REFERENCES learner(id) ON DELETE CASCADE,
    version INTEGER NOT NULL CHECK (version >= 1),
    status TEXT NOT NULL CHECK (status IN ('proposed', 'active', 'rejected', 'superseded')),
    rationale TEXT NOT NULL DEFAULT '',
    generated_at TIMESTAMPTZ NOT NULL,
    reject_reason TEXT,
    UNIQUE (learner_id, version)
);

-- Which paused LangGraph session is waiting for the learner's decision on this proposal.
ALTER TABLE study_plan ADD COLUMN IF NOT EXISTS review_thread_id TEXT;

CREATE TABLE IF NOT EXISTS plan_item (
    id UUID PRIMARY KEY,
    plan_id UUID NOT NULL REFERENCES study_plan(id) ON DELETE CASCADE,
    week INTEGER NOT NULL CHECK (week >= 1),
    day INTEGER NOT NULL CHECK (day BETWEEN 1 AND 7),
    activity TEXT NOT NULL,
    duration_min INTEGER NOT NULL CHECK (duration_min > 0),
    content_item_id UUID REFERENCES content_item(id) ON DELETE SET NULL
);

ALTER TABLE plan_item ADD COLUMN IF NOT EXISTS skill TEXT;

CREATE TABLE IF NOT EXISTS plan_item_target (
    plan_item_id UUID NOT NULL REFERENCES plan_item(id) ON DELETE CASCADE,
    entry_id UUID NOT NULL REFERENCES memory_entry(id) ON DELETE CASCADE,
    PRIMARY KEY (plan_item_id, entry_id)
);
