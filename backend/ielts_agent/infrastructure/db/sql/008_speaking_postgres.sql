CREATE SCHEMA IF NOT EXISTS speaking;
CREATE SCHEMA IF NOT EXISTS speaking_workflow;
CREATE TABLE IF NOT EXISTS speaking.sessions (id TEXT PRIMARY KEY, state TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS speaking.answers (
    id TEXT PRIMARY KEY, session_id TEXT NOT NULL REFERENCES speaking.sessions(id),
    request_id TEXT NOT NULL, content TEXT NOT NULL, audio BYTEA, mime TEXT,
    sequence_id BIGSERIAL UNIQUE, UNIQUE (session_id, request_id)
);
CREATE INDEX IF NOT EXISTS speaking_answers_session_idx ON speaking.answers(session_id, sequence_id);
CREATE TABLE IF NOT EXISTS speaking.grading (session_id TEXT PRIMARY KEY REFERENCES speaking.sessions(id), content TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS speaking.reviews (session_id TEXT PRIMARY KEY REFERENCES speaking.sessions(id), content TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS speaking.uc09_links (mock_session_id TEXT PRIMARY KEY, session_id TEXT NOT NULL UNIQUE REFERENCES speaking.sessions(id));
CREATE TABLE IF NOT EXISTS speaking.grading_history (
    id TEXT PRIMARY KEY, session_id TEXT NOT NULL REFERENCES speaking.sessions(id),
    content TEXT NOT NULL, created_at TEXT NOT NULL, sequence_id BIGSERIAL UNIQUE
);
CREATE INDEX IF NOT EXISTS speaking_history_session_idx ON speaking.grading_history(session_id, sequence_id);
