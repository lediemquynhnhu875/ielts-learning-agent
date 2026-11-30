CREATE SCHEMA IF NOT EXISTS writing;
CREATE TABLE IF NOT EXISTS writing.runs (run_id TEXT PRIMARY KEY, payload TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS writing.errors (
    attempt_id TEXT NOT NULL, code TEXT NOT NULL, quote TEXT NOT NULL,
    payload TEXT NOT NULL, PRIMARY KEY (attempt_id, code, quote)
);
CREATE TABLE IF NOT EXISTS writing.rubric_vectors (
    chunk_id TEXT PRIMARY KEY, test_part TEXT NOT NULL, criterion TEXT NOT NULL,
    band TEXT NOT NULL, version TEXT NOT NULL, content_hash TEXT NOT NULL, vector TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS writing_vectors_task_idx ON writing.rubric_vectors(test_part);
