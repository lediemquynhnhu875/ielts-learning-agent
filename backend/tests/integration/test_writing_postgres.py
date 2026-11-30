"""Real PostgreSQL Writing persistence; every row is scoped to unique test IDs."""

import hashlib
import json
import os
from uuid import uuid4

import psycopg
import pytest

from ielts_agent.modules.exercise_bank.repository import Bank
from ielts_agent.modules.writing.repository import PostgresWritingStore, WritingStorageError


@pytest.fixture
def postgres_writing():
    url = os.environ.get("TEST_DATABASE_URL")
    if not url:
        pytest.skip("Set TEST_DATABASE_URL to test Writing PostgreSQL persistence")
    Bank(url).initialize()
    prefix = "writing-test-" + uuid4().hex
    store = PostgresWritingStore(url)
    try:
        yield store, prefix
    finally:
        with store.connection() as connection:
            connection.execute("DELETE FROM writing.runs WHERE run_id LIKE %s", (prefix + "%",))
            connection.execute("DELETE FROM writing.errors WHERE attempt_id LIKE %s", (prefix + "%",))
            connection.execute("DELETE FROM writing.rubric_vectors WHERE chunk_id LIKE %s", (prefix + "%",))


def test_postgres_run_payload_survives_reconnection(postgres_writing):
    store, prefix = postgres_writing
    payload = json.dumps({"run_id": prefix, "comment": "Nhận xét tiếng Việt", "overall_band": None}, ensure_ascii=False)
    store.save_run(prefix, payload)
    reopened = PostgresWritingStore(store.database_url)
    with reopened.connection() as connection:
        row = connection.execute("SELECT payload FROM writing.runs WHERE run_id=%s", (prefix,)).fetchone()
    assert row == (payload,)


def test_postgres_errors_preserve_quote_hash_and_idempotency(postgres_writing):
    from ielts_agent.modules.writing import app

    store, prefix = postgres_writing
    quote = "Learner's original text"
    error = {"error_code": "grammar_tense", "quote": quote, "suggestion": "Corrected text"}
    with app.database_context(store.database_url):
        app.save_writing_errors(prefix, [error, error])
    with store.connection() as connection:
        rows = connection.execute("SELECT quote,payload FROM writing.errors WHERE attempt_id=%s", (prefix,)).fetchall()
    assert len(rows) == 1
    assert rows[0][0] == hashlib.sha256(quote.encode()).hexdigest()
    assert "quote" not in json.loads(rows[0][1])
    assert quote not in rows[0][1]


def test_postgres_rubric_vectors_are_reused_and_refreshed(postgres_writing):
    store, prefix = postgres_writing
    data = {"version": "v1", "chunks": {prefix: {"test_part": "task2", "criterion": "TR",
                                                  "band": 6, "text": "Original descriptor"}}}
    embed = lambda text: [float(len(text)), 0.25]
    vectors, indexed = store.ensure_rubric_vectors(data, "task2", embed)
    assert indexed == 1 and vectors[prefix]["band"] == "6"
    assert store.ensure_rubric_vectors(data, "task2", embed)[1] == 0
    data["chunks"][prefix]["text"] = "Updated descriptor content"
    vectors, indexed = store.ensure_rubric_vectors(data, "task2", embed)
    assert indexed == 1 and vectors[prefix]["vector"] == embed("Updated descriptor content")


def test_postgres_demo_assessment_never_creates_sqlite(postgres_writing, monkeypatch, tmp_path):
    from ielts_agent.modules.writing import app

    store, prefix = postgres_writing
    monkeypatch.setattr(app, "ROOT", tmp_path)
    with app.database_context(store.database_url):
        result = app.assess({"attempt_id": prefix, "prompt_text": "Should practical skills be taught?",
                             "essay_text": "Practical classes help students. Theory also matters.", "mode": "demo"})
    # Generated run IDs are not prefix-scoped; register its exact cleanup even
    # when assertions below fail, without deleting any other learner records.
    try:
        with store.connection() as connection:
            row = connection.execute("SELECT payload FROM writing.runs WHERE run_id=%s", (result["run_id"],)).fetchone()
        assert result["status"] == "demo" and result["overall_band"] is None
        assert json.loads(row[0])["attempt_id"] == prefix
        assert not list(tmp_path.glob("*.sqlite3"))
    finally:
        with store.connection() as connection:
            connection.execute("DELETE FROM writing.runs WHERE run_id=%s", (result["run_id"],))


def test_database_context_is_scoped_and_does_not_fallback(monkeypatch, tmp_path):
    from ielts_agent.modules.writing import app

    monkeypatch.setattr(app, "ROOT", tmp_path)
    def fail(*_args, **_kwargs):
        raise psycopg.OperationalError("private connection details")
    monkeypatch.setattr(psycopg, "connect", fail)
    with app.database_context("postgresql://private-connection"):
        with pytest.raises(WritingStorageError, match="^Writing PostgreSQL storage is unavailable\\.$"):
            app._save_run("offline-failure", "{}")
    assert app._postgres_store() is None
    assert not list(tmp_path.glob("*.sqlite3"))
