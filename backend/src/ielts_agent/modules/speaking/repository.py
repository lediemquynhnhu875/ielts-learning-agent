"""PostgreSQL storage for Speaking's existing transaction and payload contracts."""

from contextlib import contextmanager
import re
from uuid import uuid4

import psycopg
from psycopg import sql

from ielts_agent.modules.speaking.sessions import SessionStore


# These are the only SQLite-specific inserts used by the Speaking domain. Keep
# this adapter finite: unsupported SQL is rejected rather than rewritten loosely.
_INSERTS = {
    "INSERT OR REPLACE INTO sessions VALUES (?,?)":
        "INSERT INTO sessions(id,state) VALUES (%s,%s) ON CONFLICT(id) DO UPDATE SET state=EXCLUDED.state",
    "INSERT INTO answers VALUES (?,?,?,?,?,?)":
        "INSERT INTO answers(id,session_id,request_id,content,audio,mime) VALUES (%s,%s,%s,%s,%s,%s)",
    "INSERT INTO uc09_links VALUES (?,?)":
        "INSERT INTO uc09_links(mock_session_id,session_id) VALUES (%s,%s)",
    "INSERT INTO grading_history VALUES (?,?,?,?)":
        "INSERT INTO grading_history(id,session_id,content,created_at) VALUES (%s,%s,%s,%s)",
    "INSERT OR REPLACE INTO grading VALUES (?,?)":
        "INSERT INTO grading(session_id,content) VALUES (%s,%s) ON CONFLICT(session_id) DO UPDATE SET content=EXCLUDED.content",
    "INSERT INTO reviews VALUES (?,?)":
        "INSERT INTO reviews(session_id,content) VALUES (%s,%s)",
}
_QUERIES = {
    "SELECT state FROM sessions WHERE id=?",
    "SELECT content FROM answers WHERE session_id=? ORDER BY rowid",
    "SELECT 1 FROM grading WHERE session_id=?",
    "SELECT content FROM answers WHERE session_id=? AND request_id=?",
    "SELECT session_id FROM uc09_links WHERE mock_session_id=?",
    "SELECT audio,mime FROM answers WHERE id=? AND session_id=?",
    "SELECT id,created_at,content FROM grading_history WHERE session_id=? ORDER BY rowid DESC",
    "SELECT content FROM grading WHERE session_id=?",
    "SELECT content FROM reviews WHERE session_id=?",
    "DELETE FROM reviews WHERE session_id=?",
    "SELECT 1 FROM reviews WHERE session_id=?",
    "UPDATE grading SET content=? WHERE session_id=?",
    "SELECT count(*) FROM answers WHERE session_id=? AND audio IS NOT NULL",
    "SELECT audio FROM answers WHERE session_id=? ORDER BY rowid",
}
_TRANSACTION_LOCK = 0x535045414B


class SpeakingConnection:
    def __init__(self, connection):
        self.connection = connection

    def execute(self, query, parameters=()):
        if query in _INSERTS:
            statement = _INSERTS[query]
        elif query in _QUERIES:
            statement = query.replace("?", "%s").replace("rowid", "sequence_id")
        else:
            raise ValueError("Unsupported Speaking storage statement")
        return self.connection.execute(statement, parameters)


class PostgresSessionStore(SessionStore):
    """Use short PostgreSQL transactions; preserve SQLite's serialized writes.

    The explicit schema arguments permit isolated integration tests. Runtime
    schemas are managed by the application's numbered database migrations.
    """

    def __init__(self, database_url, *, schema="speaking", workflow_schema="speaking_workflow"):
        for name in (schema, workflow_schema):
            if not re.fullmatch(r"[a-z_][a-z0-9_]*", name):
                raise ValueError("Invalid Speaking storage schema")
        self.database_url = database_url
        self.schema = schema
        self.workflow_schema = workflow_schema
        self._workflow_target = (database_url, workflow_schema, uuid4().hex)

    @property
    def path(self):
        raise AttributeError("PostgreSQL Speaking storage has no SQLite path")

    @property
    def workflow_target(self):
        return self._workflow_target

    @contextmanager
    def connection(self):
        with psycopg.connect(self.database_url) as connection:
            connection.execute(sql.SQL("SET LOCAL search_path TO {}, public").format(sql.Identifier(self.schema)))
            # Existing code relies on BEGIN IMMEDIATE across reads + writes,
            # including duplicate request IDs and compare-and-swap regrades.
            connection.execute("SELECT pg_advisory_xact_lock(%s)", (_TRANSACTION_LOCK,))
            yield SpeakingConnection(connection)

    def close(self):
        from ielts_agent.modules.speaking.workflow import close_workflow

        close_workflow(self.workflow_target)
