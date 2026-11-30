"""Local persistence import preserves source files and detects conflicts."""

import os
from pathlib import Path
import sqlite3
from types import SimpleNamespace
from uuid import uuid4

import psycopg
from psycopg import sql
import pytest

from ielts_agent.infrastructure.db import local_import
from tests.integration.test_speaking_postgres import pg_store


def make_source(path, *, payload="original", binary=False):
    connection = sqlite3.connect(path)
    try:
        connection.execute("CREATE TABLE runs(run_id TEXT PRIMARY KEY,payload TEXT NOT NULL)")
        connection.execute("INSERT INTO runs VALUES (?,?)", ("local-test-run", payload))
        if binary:
            connection.execute("CREATE TABLE answers(id TEXT PRIMARY KEY,session_id TEXT,request_id TEXT,content TEXT,audio BLOB,mime TEXT)")
            connection.execute("INSERT INTO answers VALUES (?,?,?,?,?,?)", ("a", "s", "r", "{}", b"\x00\xffaudio", "audio/wav"))
        connection.commit()
    finally:
        connection.close()


@pytest.fixture
def import_database():
    url = os.environ.get("TEST_DATABASE_URL")
    if not url:
        pytest.skip("Set TEST_DATABASE_URL to test local import against PostgreSQL")
    schema = "import_test_" + uuid4().hex
    with psycopg.connect(url) as connection:
        connection.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
        connection.execute(sql.SQL("CREATE TABLE {} (run_id TEXT PRIMARY KEY,payload TEXT NOT NULL)").format(sql.Identifier(schema, "runs")))
        connection.execute(sql.SQL("CREATE TABLE {} (id TEXT PRIMARY KEY,session_id TEXT,request_id TEXT,content TEXT,audio BYTEA,mime TEXT)").format(sql.Identifier(schema, "answers")))
    try:
        yield url, schema
    finally:
        with psycopg.connect(url) as connection:
            connection.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(schema)))


def test_import_rows_idempotent_and_source_unchanged(import_database, tmp_path):
    url, schema = import_database
    path = tmp_path / "local.sqlite3"
    make_source(path, binary=True)
    original = path.read_bytes()
    tables = {**local_import.WRITING, "answers": local_import.SPEAKING["answers"]}
    with psycopg.connect(url) as connection:
        assert local_import.import_sqlite(connection, path, schema, tables) == {
            f"{schema}.runs": 1, f"{schema}.answers": 1}
    with psycopg.connect(url) as connection:
        assert local_import.import_sqlite(connection, path, schema, tables) == {
            f"{schema}.runs": 0, f"{schema}.answers": 0}
        audio = connection.execute(sql.SQL("SELECT audio FROM {}").format(sql.Identifier(schema, "answers"))).fetchone()[0]
    assert bytes(audio) == b"\x00\xffaudio"
    assert path.read_bytes() == original


def test_import_conflict_rolls_back_other_inserts(import_database, tmp_path):
    url, schema = import_database
    path = tmp_path / "local.sqlite3"
    make_source(path)
    with sqlite3.connect(path) as source:
        source.execute("INSERT INTO runs VALUES (?,?)", ("conflicting-run", "new"))
    with psycopg.connect(url) as connection:
        connection.execute(sql.SQL("INSERT INTO {} VALUES (%s,%s)").format(sql.Identifier(schema, "runs")), ("conflicting-run", "existing"))
    with pytest.raises(ValueError, match="conflicts with local data"):
        with psycopg.connect(url) as connection:
            local_import.import_sqlite(connection, path, schema, local_import.WRITING)
    with psycopg.connect(url) as connection:
        rows = connection.execute(sql.SQL("SELECT run_id,payload FROM {}").format(sql.Identifier(schema, "runs"))).fetchall()
    assert rows == [("conflicting-run", "existing")]


def test_import_requires_explicit_checkpoint_trust_before_connecting(monkeypatch):
    def unexpected(*_args, **_kwargs):
        raise AssertionError("Database should not be touched before trust validation")
    monkeypatch.setattr(local_import.psycopg, "connect", unexpected)
    with pytest.raises(ValueError, match="trust-local-checkpoints"):
        local_import.import_local("unused", speaking_checkpoints="checkpoints.sqlite3")


def checkpoint_item(**changes):
    values = {
        "config": {"configurable": {"thread_id": "thread", "checkpoint_id": "001", "checkpoint_ns": ""}},
        "checkpoint": {"id": "001", "channel_versions": {}, "channel_values": {"value": "existing"}},
        "metadata": {"source": "loop", "step": 1},
        "parent_config": None,
        "pending_writes": [("task", "channel", "value")],
    }
    values.update(changes)
    return SimpleNamespace(**values)


@pytest.mark.parametrize("changes", [
    {"checkpoint": {"id": "001", "channel_versions": {}, "channel_values": {"value": "changed"}}},
    {"metadata": {"source": "loop", "step": 2}},
    {"pending_writes": [("task", "channel", "changed")]},
    {"parent_config": {"configurable": {"thread_id": "thread", "checkpoint_id": "000", "checkpoint_ns": ""}}},
])
def test_checkpoint_import_rejects_changed_existing_state(changes):
    original = checkpoint_item()
    source = SimpleNamespace(list=lambda _config: [original])
    destination = SimpleNamespace(get_tuple=lambda _config: checkpoint_item(**changes))
    with pytest.raises(ValueError, match="checkpoint conflicts"):
        local_import.copy_checkpoints(source, destination)


def test_identical_checkpoint_import_is_idempotent():
    original = checkpoint_item()
    source = SimpleNamespace(list=lambda _config: [original])
    destination = SimpleNamespace(get_tuple=lambda _config: original)
    assert local_import.copy_checkpoints(source, destination) == 1


def test_sqlite_checkpoint_import_resumes_pending_teacher_in_postgres(pg_store, tmp_path):
    from copy import deepcopy
    from contextlib import closing
    from langgraph.checkpoint.sqlite import SqliteSaver
    from langgraph.checkpoint.postgres import PostgresSaver
    from ielts_agent.modules.speaking.workflow import GradingWorkflow, workflow_for
    from ielts_agent.modules.speaking.exam_api import resolve_assessment
    from tests.speaking.test_workflow import REVIEW, graded

    path = tmp_path / "grading.sqlite3"
    result = graded("pending_teacher", (5, 6, 6), (6.5, 6, 6))
    original = GradingWorkflow(path, lambda *_args: deepcopy(result), resolve_assessment)
    _, summary = original.start("imported-session", {"session_id": "imported-session"}, [])
    original.close()
    source_bytes = path.read_bytes()

    def no_regrade(*_args):
        pytest.fail("Importing and resuming must not call the graders again")

    destination = workflow_for(pg_store.workflow_target, no_regrade, resolve_assessment)
    with local_import._source(path) as source, closing(sqlite3.connect(":memory:")) as snapshot:
        source.backup(snapshot)
        saver = SqliteSaver(snapshot)
        target = PostgresSaver(destination.conn)
        assert local_import.copy_checkpoints(saver, target) > 0
        assert local_import.copy_checkpoints(saver, target) > 0
    assert path.read_bytes() == source_bytes
    assert destination.pending(summary["thread_id"])
    assessment, after = destination.resume(summary["thread_id"], REVIEW)
    assert assessment["status"] == "final"
    assert after["status"] == "completed"
