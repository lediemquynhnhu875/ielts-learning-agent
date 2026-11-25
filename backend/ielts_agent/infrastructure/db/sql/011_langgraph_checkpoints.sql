-- Official langgraph-checkpoint-postgres 3.2.1 schema, applied by our transactional runner.
-- Concurrent index creation is replaced by normal CREATE INDEX within migration transaction.


CREATE TABLE IF NOT EXISTS speaking_workflow.checkpoint_migrations (
    v INTEGER PRIMARY KEY
);

INSERT INTO speaking_workflow.checkpoint_migrations(v) VALUES (0) ON CONFLICT DO NOTHING;

CREATE TABLE IF NOT EXISTS speaking_workflow.checkpoints (
    thread_id TEXT NOT NULL,
    checkpoint_ns TEXT NOT NULL DEFAULT '',
    checkpoint_id TEXT NOT NULL,
    parent_checkpoint_id TEXT,
    type TEXT,
    checkpoint JSONB NOT NULL,
    metadata JSONB NOT NULL DEFAULT '{}',
    PRIMARY KEY (thread_id, checkpoint_ns, checkpoint_id)
);

INSERT INTO speaking_workflow.checkpoint_migrations(v) VALUES (1) ON CONFLICT DO NOTHING;

CREATE TABLE IF NOT EXISTS speaking_workflow.checkpoint_blobs (
    thread_id TEXT NOT NULL,
    checkpoint_ns TEXT NOT NULL DEFAULT '',
    channel TEXT NOT NULL,
    version TEXT NOT NULL,
    type TEXT NOT NULL,
    blob BYTEA,
    PRIMARY KEY (thread_id, checkpoint_ns, channel, version)
);

INSERT INTO speaking_workflow.checkpoint_migrations(v) VALUES (2) ON CONFLICT DO NOTHING;

CREATE TABLE IF NOT EXISTS speaking_workflow.checkpoint_writes (
    thread_id TEXT NOT NULL,
    checkpoint_ns TEXT NOT NULL DEFAULT '',
    checkpoint_id TEXT NOT NULL,
    task_id TEXT NOT NULL,
    idx INTEGER NOT NULL,
    channel TEXT NOT NULL,
    type TEXT,
    blob BYTEA NOT NULL,
    PRIMARY KEY (thread_id, checkpoint_ns, checkpoint_id, task_id, idx)
);

INSERT INTO speaking_workflow.checkpoint_migrations(v) VALUES (3) ON CONFLICT DO NOTHING;

ALTER TABLE speaking_workflow.checkpoint_blobs ALTER COLUMN blob DROP not null;

INSERT INTO speaking_workflow.checkpoint_migrations(v) VALUES (4) ON CONFLICT DO NOTHING;

SELECT 1;

INSERT INTO speaking_workflow.checkpoint_migrations(v) VALUES (5) ON CONFLICT DO NOTHING;

CREATE INDEX IF NOT EXISTS checkpoints_thread_id_idx ON speaking_workflow.checkpoints(thread_id);

INSERT INTO speaking_workflow.checkpoint_migrations(v) VALUES (6) ON CONFLICT DO NOTHING;

CREATE INDEX IF NOT EXISTS checkpoint_blobs_thread_id_idx ON speaking_workflow.checkpoint_blobs(thread_id);

INSERT INTO speaking_workflow.checkpoint_migrations(v) VALUES (7) ON CONFLICT DO NOTHING;

CREATE INDEX IF NOT EXISTS checkpoint_writes_thread_id_idx ON speaking_workflow.checkpoint_writes(thread_id);

INSERT INTO speaking_workflow.checkpoint_migrations(v) VALUES (8) ON CONFLICT DO NOTHING;

ALTER TABLE speaking_workflow.checkpoint_writes ADD COLUMN IF NOT EXISTS task_path TEXT NOT NULL DEFAULT '';

INSERT INTO speaking_workflow.checkpoint_migrations(v) VALUES (9) ON CONFLICT DO NOTHING;

CREATE TABLE IF NOT EXISTS personalization_workflow.checkpoint_migrations (
    v INTEGER PRIMARY KEY
);

INSERT INTO personalization_workflow.checkpoint_migrations(v) VALUES (0) ON CONFLICT DO NOTHING;

CREATE TABLE IF NOT EXISTS personalization_workflow.checkpoints (
    thread_id TEXT NOT NULL,
    checkpoint_ns TEXT NOT NULL DEFAULT '',
    checkpoint_id TEXT NOT NULL,
    parent_checkpoint_id TEXT,
    type TEXT,
    checkpoint JSONB NOT NULL,
    metadata JSONB NOT NULL DEFAULT '{}',
    PRIMARY KEY (thread_id, checkpoint_ns, checkpoint_id)
);

INSERT INTO personalization_workflow.checkpoint_migrations(v) VALUES (1) ON CONFLICT DO NOTHING;

CREATE TABLE IF NOT EXISTS personalization_workflow.checkpoint_blobs (
    thread_id TEXT NOT NULL,
    checkpoint_ns TEXT NOT NULL DEFAULT '',
    channel TEXT NOT NULL,
    version TEXT NOT NULL,
    type TEXT NOT NULL,
    blob BYTEA,
    PRIMARY KEY (thread_id, checkpoint_ns, channel, version)
);

INSERT INTO personalization_workflow.checkpoint_migrations(v) VALUES (2) ON CONFLICT DO NOTHING;

CREATE TABLE IF NOT EXISTS personalization_workflow.checkpoint_writes (
    thread_id TEXT NOT NULL,
    checkpoint_ns TEXT NOT NULL DEFAULT '',
    checkpoint_id TEXT NOT NULL,
    task_id TEXT NOT NULL,
    idx INTEGER NOT NULL,
    channel TEXT NOT NULL,
    type TEXT,
    blob BYTEA NOT NULL,
    PRIMARY KEY (thread_id, checkpoint_ns, checkpoint_id, task_id, idx)
);

INSERT INTO personalization_workflow.checkpoint_migrations(v) VALUES (3) ON CONFLICT DO NOTHING;

ALTER TABLE personalization_workflow.checkpoint_blobs ALTER COLUMN blob DROP not null;

INSERT INTO personalization_workflow.checkpoint_migrations(v) VALUES (4) ON CONFLICT DO NOTHING;

SELECT 1;

INSERT INTO personalization_workflow.checkpoint_migrations(v) VALUES (5) ON CONFLICT DO NOTHING;

CREATE INDEX IF NOT EXISTS checkpoints_thread_id_idx ON personalization_workflow.checkpoints(thread_id);

INSERT INTO personalization_workflow.checkpoint_migrations(v) VALUES (6) ON CONFLICT DO NOTHING;

CREATE INDEX IF NOT EXISTS checkpoint_blobs_thread_id_idx ON personalization_workflow.checkpoint_blobs(thread_id);

INSERT INTO personalization_workflow.checkpoint_migrations(v) VALUES (7) ON CONFLICT DO NOTHING;

CREATE INDEX IF NOT EXISTS checkpoint_writes_thread_id_idx ON personalization_workflow.checkpoint_writes(thread_id);

INSERT INTO personalization_workflow.checkpoint_migrations(v) VALUES (8) ON CONFLICT DO NOTHING;

ALTER TABLE personalization_workflow.checkpoint_writes ADD COLUMN IF NOT EXISTS task_path TEXT NOT NULL DEFAULT '';

INSERT INTO personalization_workflow.checkpoint_migrations(v) VALUES (9) ON CONFLICT DO NOTHING;
