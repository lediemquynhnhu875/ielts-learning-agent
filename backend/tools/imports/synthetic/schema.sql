-- PostgreSQL schema for learners.json, grid_full.json, gen_jobs.json and answers_full.json
-- Assumption: each file is JSON Lines (one JSON object per line).
-- Import JSONL files into the *_raw staging tables, then run the INSERT statements below.
-- PostgreSQL 14+ recommended.

BEGIN;

CREATE TABLE IF NOT EXISTS learners (
    learner_id          TEXT PRIMARY KEY,
    is_synthetic        BOOLEAN,
    native_language     TEXT,
    age                 SMALLINT CHECK (age IS NULL OR age >= 0),
    years_english       NUMERIC(5,2),
    overall_band        NUMERIC(3,1),
    bands               JSONB NOT NULL DEFAULT '{}'::jsonb,
    theta               JSONB NOT NULL DEFAULT '{}'::jsonb,
    target_band         NUMERIC(3,1),
    hours_per_week      NUMERIC(5,2),
    rest_days           SMALLINT,
    exam_date           DATE,
    joined_at           TIMESTAMP,
    placement_at        TIMESTAMP,
    weaknesses          JSONB NOT NULL DEFAULT '[]'::jsonb,
    profile_dimensions  JSONB NOT NULL DEFAULT '{}'::jsonb,
    raw                 JSONB NOT NULL,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS grid_cells (
    cell_id              TEXT PRIMARY KEY,
    stage                TEXT,
    skill                TEXT,
    task_type            TEXT,
    task_id              TEXT,
    task_subtype         TEXT,
    intended_band        NUMERIC(3,1),
    learner_id           TEXT REFERENCES learners(learner_id),
    learner_band         NUMERIC(3,1),
    learner_profile_mode TEXT,
    replica_index        INTEGER,
    split                TEXT,
    persona              JSONB NOT NULL DEFAULT '{}'::jsonb,
    target_words         INTEGER,
    min_words            INTEGER,
    plan                 JSONB NOT NULL DEFAULT '{}'::jsonb,
    seed                 BIGINT,
    raw                  JSONB NOT NULL,
    created_at           TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_grid_cells_learner_id ON grid_cells(learner_id);
CREATE INDEX IF NOT EXISTS idx_grid_cells_skill_task ON grid_cells(skill, task_type, task_id);
CREATE INDEX IF NOT EXISTS idx_grid_cells_split ON grid_cells(split);

CREATE TABLE IF NOT EXISTS gen_jobs (
    job_id       TEXT PRIMARY KEY,
    cell_id      TEXT NOT NULL REFERENCES grid_cells(cell_id),
    model        TEXT,
    attempt      INTEGER,
    status       TEXT,
    errors       JSONB NOT NULL DEFAULT '[]'::jsonb,
    metrics      JSONB NOT NULL DEFAULT '{}'::jsonb,
    latency_s    NUMERIC(12,3),
    tokens_in    INTEGER,
    tokens_out   INTEGER,
    cached       INTEGER,
    raw          JSONB NOT NULL,
    created_at   TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_gen_jobs_cell_id ON gen_jobs(cell_id);
CREATE INDEX IF NOT EXISTS idx_gen_jobs_status ON gen_jobs(status);
CREATE INDEX IF NOT EXISTS idx_gen_jobs_model ON gen_jobs(model);

-- One answer row per generated cell/job. Keep flexible nested evaluation data in JSONB.
CREATE TABLE IF NOT EXISTS answers (
    answer_id       BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    cell_id         TEXT NOT NULL REFERENCES grid_cells(cell_id),
    job_id          TEXT REFERENCES gen_jobs(job_id),
    skill           TEXT,
    model           TEXT,
    prompt_version  TEXT,
    target_band     NUMERIC(3,1),
    learner_id      TEXT REFERENCES learners(learner_id),
    learner_band    NUMERIC(3,1),
    replica_index   INTEGER,
    split           TEXT,
    task_type       TEXT,
    task_subtype    TEXT,
    task_id         TEXT,
    learner_profile JSONB NOT NULL DEFAULT '{}'::jsonb,
    profile_dimensions JSONB NOT NULL DEFAULT '{}'::jsonb,
    plan            JSONB NOT NULL DEFAULT '{}'::jsonb,
    metrics         JSONB NOT NULL DEFAULT '{}'::jsonb,
    errors          JSONB NOT NULL DEFAULT '[]'::jsonb,
    unverified_flags JSONB NOT NULL DEFAULT '[]'::jsonb,
    accept_mode     TEXT,
    injection       JSONB NOT NULL DEFAULT '{}'::jsonb,
    base_text       TEXT,
    answer_text     TEXT,
    raw             JSONB NOT NULL,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (cell_id, job_id)
);

CREATE INDEX IF NOT EXISTS idx_answers_cell_id ON answers(cell_id);
CREATE INDEX IF NOT EXISTS idx_answers_learner_id ON answers(learner_id);
CREATE INDEX IF NOT EXISTS idx_answers_task ON answers(skill, task_type, task_id);
CREATE INDEX IF NOT EXISTS idx_answers_metrics_gin ON answers USING GIN(metrics);
CREATE INDEX IF NOT EXISTS idx_answers_errors_gin ON answers USING GIN(errors);

-- Staging tables: load each JSONL line as one JSONB value.
CREATE TABLE IF NOT EXISTS learners_raw (doc JSONB NOT NULL);
CREATE TABLE IF NOT EXISTS grid_full_raw (doc JSONB NOT NULL);
CREATE TABLE IF NOT EXISTS gen_jobs_raw (doc JSONB NOT NULL);
CREATE TABLE IF NOT EXISTS answer_full_raw (doc JSONB NOT NULL);

-- After loading staging tables, run these statements in this order.
INSERT INTO learners (
    learner_id, is_synthetic, native_language, age, years_english, overall_band,
    bands, theta, target_band, hours_per_week, rest_days, exam_date, joined_at,
    placement_at, weaknesses, profile_dimensions, raw
)
SELECT
    doc->>'learner_id',
    (doc->>'is_synthetic')::boolean,
    doc->>'native_language',
    NULLIF(doc->>'age','')::smallint,
    NULLIF(doc->>'years_english','')::numeric,
    NULLIF(doc->>'overall_band','')::numeric,
    COALESCE(doc->'bands','{}'::jsonb),
    COALESCE(doc->'theta','{}'::jsonb),
    NULLIF(doc->>'target_band','')::numeric,
    NULLIF(doc->>'hours_per_week','')::numeric,
    NULLIF(doc->>'rest_days','')::smallint,
    NULLIF(doc->>'exam_date','')::date,
    NULLIF(doc->>'joined_at','')::timestamp,
    NULLIF(doc->>'placement_at','')::timestamp,
    COALESCE(doc->'weaknesses','[]'::jsonb),
    COALESCE(doc->'profile_dimensions','{}'::jsonb),
    doc
FROM learners_raw
ON CONFLICT (learner_id) DO UPDATE SET
    is_synthetic = EXCLUDED.is_synthetic,
    native_language = EXCLUDED.native_language,
    age = EXCLUDED.age,
    years_english = EXCLUDED.years_english,
    overall_band = EXCLUDED.overall_band,
    bands = EXCLUDED.bands,
    theta = EXCLUDED.theta,
    target_band = EXCLUDED.target_band,
    hours_per_week = EXCLUDED.hours_per_week,
    rest_days = EXCLUDED.rest_days,
    exam_date = EXCLUDED.exam_date,
    joined_at = EXCLUDED.joined_at,
    placement_at = EXCLUDED.placement_at,
    weaknesses = EXCLUDED.weaknesses,
    profile_dimensions = EXCLUDED.profile_dimensions,
    raw = EXCLUDED.raw;

INSERT INTO grid_cells (
    cell_id, stage, skill, task_type, task_id, task_subtype, intended_band,
    learner_id, learner_band, learner_profile_mode, replica_index, split,
    persona, target_words, min_words, plan, seed, raw
)
SELECT
    doc->>'cell_id', doc->>'stage', doc->>'skill', doc->>'task_type',
    doc->>'task_id', doc->>'task_subtype',
    NULLIF(doc->>'intended_band','')::numeric,
    doc->>'learner_id',
    NULLIF(doc->>'learner_band','')::numeric,
    doc->>'learner_profile_mode',
    NULLIF(doc->>'replica_index','')::integer,
    doc->>'split',
    COALESCE(doc->'persona','{}'::jsonb),
    NULLIF(doc->>'target_words','')::integer,
    NULLIF(doc->>'min_words','')::integer,
    COALESCE(doc->'plan','{}'::jsonb),
    NULLIF(doc->>'seed','')::bigint,
    doc
FROM grid_full_raw
ON CONFLICT (cell_id) DO UPDATE SET
    stage = EXCLUDED.stage,
    skill = EXCLUDED.skill,
    task_type = EXCLUDED.task_type,
    task_id = EXCLUDED.task_id,
    task_subtype = EXCLUDED.task_subtype,
    intended_band = EXCLUDED.intended_band,
    learner_id = EXCLUDED.learner_id,
    learner_band = EXCLUDED.learner_band,
    learner_profile_mode = EXCLUDED.learner_profile_mode,
    replica_index = EXCLUDED.replica_index,
    split = EXCLUDED.split,
    persona = EXCLUDED.persona,
    target_words = EXCLUDED.target_words,
    min_words = EXCLUDED.min_words,
    plan = EXCLUDED.plan,
    seed = EXCLUDED.seed,
    raw = EXCLUDED.raw;

INSERT INTO gen_jobs (
    job_id, cell_id, model, attempt, status, errors, metrics,
    latency_s, tokens_in, tokens_out, cached, raw
)
SELECT DISTINCT ON (doc->>'job_id')
    doc->>'job_id', doc->>'cell_id', doc->>'model',
    NULLIF(doc->>'attempt','')::integer, doc->>'status',
    COALESCE(doc->'errors','[]'::jsonb),
    COALESCE(doc->'metrics','{}'::jsonb),
    NULLIF(doc->>'latency_s','')::numeric,
    NULLIF(doc->>'tokens_in','')::integer,
    NULLIF(doc->>'tokens_out','')::integer,
    NULLIF(doc->>'cached','')::integer,
    doc
FROM gen_jobs_raw
ORDER BY doc->>'job_id', (doc->>'attempt')::integer DESC
ON CONFLICT (job_id) DO UPDATE SET
    cell_id = EXCLUDED.cell_id,
    model = EXCLUDED.model,
    attempt = EXCLUDED.attempt,
    status = EXCLUDED.status,
    errors = EXCLUDED.errors,
    metrics = EXCLUDED.metrics,
    latency_s = EXCLUDED.latency_s,
    tokens_in = EXCLUDED.tokens_in,
    tokens_out = EXCLUDED.tokens_out,
    cached = EXCLUDED.cached,
    raw = EXCLUDED.raw;

INSERT INTO answers (
    cell_id, job_id, skill, model, prompt_version, target_band, learner_id,
    learner_band, replica_index, split, task_type, task_subtype, task_id,
    learner_profile, profile_dimensions, plan, metrics, errors,
    unverified_flags, accept_mode, injection, base_text, answer_text, raw
)
SELECT
    doc->>'cell_id',
    doc->>'job_id',
    doc->>'skill',
    doc->>'model',
    doc->>'prompt_version',
    NULLIF(doc->>'target_band','')::numeric,
    doc->>'learner_id',
    NULLIF(doc->>'learner_band','')::numeric,
    NULLIF(doc->>'replica_index','')::integer,
    doc->>'split',
    doc->>'task_type',
    doc->>'task_subtype',
    doc->>'task_id',
    COALESCE(doc->'learner_profile','{}'::jsonb),
    COALESCE(doc->'profile_dimensions','{}'::jsonb),
    COALESCE(doc->'plan','{}'::jsonb),
    COALESCE(doc->'metrics','{}'::jsonb),
    COALESCE(doc->'errors','[]'::jsonb),
    COALESCE(doc->'unverified_flags','[]'::jsonb),
    doc->>'accept_mode',
    COALESCE(doc->'injection','{}'::jsonb),
    doc->>'base_text',
    doc->>'text',
    doc
FROM answer_full_raw
ON CONFLICT (cell_id, job_id) DO UPDATE SET
    skill = EXCLUDED.skill,
    model = EXCLUDED.model,
    prompt_version = EXCLUDED.prompt_version,
    target_band = EXCLUDED.target_band,
    learner_id = EXCLUDED.learner_id,
    learner_band = EXCLUDED.learner_band,
    replica_index = EXCLUDED.replica_index,
    split = EXCLUDED.split,
    task_type = EXCLUDED.task_type,
    task_subtype = EXCLUDED.task_subtype,
    task_id = EXCLUDED.task_id,
    learner_profile = EXCLUDED.learner_profile,
    profile_dimensions = EXCLUDED.profile_dimensions,
    plan = EXCLUDED.plan,
    metrics = EXCLUDED.metrics,
    errors = EXCLUDED.errors,
    unverified_flags = EXCLUDED.unverified_flags,
    accept_mode = EXCLUDED.accept_mode,
    injection = EXCLUDED.injection,
    base_text = EXCLUDED.base_text,
    answer_text = EXCLUDED.answer_text,
    raw = EXCLUDED.raw;

COMMIT;

-- Example psql import flow (run separately in psql; adjust paths):
-- \copy learners_raw(doc) FROM PROGRAM 'cat learners.json' WITH (FORMAT text);
-- \copy grid_full_raw(doc) FROM PROGRAM 'cat grid_full.json' WITH (FORMAT text);
-- \copy gen_jobs_raw(doc) FROM PROGRAM 'cat gen_jobs.json' WITH (FORMAT text);
-- \copy answer_full_raw(doc) FROM PROGRAM 'cat answers_full.json' WITH (FORMAT text);
-- Then run the four INSERT ... SELECT blocks above (or rerun this script).
--
-- For a JSON array file rather than JSONL, first convert it to JSONL
-- (one object per line), or load the array into a single staging row and expand
-- it with jsonb_array_elements().
