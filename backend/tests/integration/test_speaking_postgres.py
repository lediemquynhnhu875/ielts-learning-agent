"""Real PostgreSQL Speaking storage and restart-safe LangGraph integration."""

from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
import json
import os
from importlib.resources import files
from uuid import uuid4

from fastapi import FastAPI
from fastapi.testclient import TestClient
import psycopg
from psycopg import sql
import pytest

from ielts_agent.modules.speaking import exam_api
from ielts_agent.modules.speaking.server import install_speaking
from ielts_agent.modules.speaking.sessions import make_session
from ielts_agent.modules.speaking.workflow import workflow_for
from ielts_agent.modules.speaking.repository import PostgresSessionStore
from tests.speaking.test_workflow import REVIEW, graded


@pytest.fixture
def pg_store():
    database_url = os.getenv("TEST_DATABASE_URL")
    if not database_url:
        pytest.skip("Set TEST_DATABASE_URL for isolated PostgreSQL Speaking tests")
    suffix = uuid4().hex
    schema = "speaking_test_" + suffix
    workflow_schema = "speaking_workflow_test_" + suffix
    migrations = files("ielts_agent.infrastructure.db").joinpath("sql")
    script = (migrations / "008_speaking_postgres.sql").read_text(encoding="utf-8")
    # Both schemas are isolated and dropped only by their literal UUID names.
    script = script.replace("speaking_workflow", workflow_schema).replace("speaking.", schema + ".")
    script = script.replace("SCHEMA IF NOT EXISTS speaking;", f"SCHEMA IF NOT EXISTS {schema};")
    with psycopg.connect(database_url, autocommit=True) as db:
        db.execute(script)
        checkpoints = (migrations / "011_langgraph_checkpoints.sql").read_text(encoding="utf-8")
        speaking_checkpoints = "\n".join(statement + ";" for statement in checkpoints.split(";")
                                            if "speaking_workflow." in statement)
        db.execute(speaking_checkpoints.replace("speaking_workflow.", workflow_schema + "."))
    store = PostgresSessionStore(database_url, schema=schema, workflow_schema=workflow_schema)
    try:
        yield store
    finally:
        store.close()
        with psycopg.connect(database_url, autocommit=True) as db:
            db.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(workflow_schema)))
            db.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(schema)))


def new_session(store):
    state = make_session("text", "part2-skill", False, kind="practice")
    with store.connection() as db:
        store.write(db, state)
    return state


def test_postgres_roundtrips_sessions_answers_audio_and_history(pg_store):
    state = new_session(pg_store)
    sid = state["session_id"]
    audio = b"\x00\xffreal-byte-audio\x00"
    with pg_store.connection() as db:
        for index in range(2):
            db.execute("INSERT INTO answers VALUES (?,?,?,?,?,?)", (
                f"a{index}", sid, f"request{index}", json.dumps({"index": index}), audio, "audio/webm"))
        db.execute("INSERT OR REPLACE INTO grading VALUES (?,?)", (sid, '{"status":"first"}'))
        db.execute("INSERT OR REPLACE INTO grading VALUES (?,?)", (sid, '{"status":"second"}'))
        db.execute("INSERT INTO reviews VALUES (?,?)", (sid, '{"teacher":"test"}'))
        db.execute("INSERT INTO uc09_links VALUES (?,?)", ("mock-id", sid))
        for index in range(2):
            db.execute("INSERT INTO grading_history VALUES (?,?,?,?)", (f"h{index}", sid, "{}", str(index)))
    restarted = PostgresSessionStore(pg_store.database_url, schema=pg_store.schema,
                                     workflow_schema=pg_store.workflow_schema)
    try:
        with restarted.connection() as db:
            assert restarted.read(db, sid)["session_id"] == sid
            assert restarted.answers(db, sid) == [{"index": 0}, {"index": 1}]
            assert db.execute("SELECT audio,mime FROM answers WHERE id=? AND session_id=?", ("a0", sid)).fetchone() == (audio, "audio/webm")
            assert db.execute("SELECT content FROM grading WHERE session_id=?", (sid,)).fetchone()[0] == '{"status":"second"}'
            assert db.execute("SELECT content FROM reviews WHERE session_id=?", (sid,)).fetchone()[0] == '{"teacher":"test"}'
            assert db.execute("SELECT session_id FROM uc09_links WHERE mock_session_id=?", ("mock-id",)).fetchone()[0] == sid
            assert [row[0] for row in db.execute("SELECT id,created_at,content FROM grading_history WHERE session_id=? ORDER BY rowid DESC", (sid,))] == ["h1", "h0"]
    finally:
        restarted.close()


def test_postgres_rolls_back_failed_transactions(pg_store):
    state = make_session("text", "part2-skill", False, kind="practice")
    with pytest.raises(RuntimeError):
        with pg_store.connection() as db:
            pg_store.write(db, state)
            raise RuntimeError("rollback")
    with pg_store.connection() as db, pytest.raises(KeyError):
        pg_store.read(db, state["session_id"])


def test_postgres_serializes_duplicate_request_ids(pg_store):
    state = new_session(pg_store)
    sid = state["session_id"]

    def insert_once(index):
        with pg_store.connection() as db:
            duplicate = db.execute("SELECT content FROM answers WHERE session_id=? AND request_id=?", (sid, "same-request")).fetchone()
            if duplicate:
                return duplicate[0]
            content = json.dumps({"winner": index})
            db.execute("INSERT INTO answers VALUES (?,?,?,?,?,?)", (str(uuid4()), sid, "same-request", content, None, None))
            return content

    with ThreadPoolExecutor(max_workers=3) as pool:
        outcomes = list(pool.map(insert_once, range(3)))
    assert len(set(outcomes)) == 1
    with pg_store.connection() as db:
        assert len(pg_store.answers(db, sid)) == 1


def test_postgres_workflow_resumes_teacher_interrupt_after_restart(pg_store):
    result = graded("pending_teacher", (5, 6, 6), (6.5, 6, 6))
    first = workflow_for(pg_store.workflow_target, lambda *_args: deepcopy(result), exam_api.resolve_assessment)
    _, summary = first.start("session-restart", {"session_id": "session-restart"}, [])
    assert summary["status"] == "awaiting_teacher"
    pg_store.close()

    def forbidden(*_args):
        pytest.fail("A resumed workflow must not grade again")

    restarted = workflow_for(pg_store.workflow_target, forbidden, exam_api.resolve_assessment)
    assert restarted.pending(summary["thread_id"])
    assessment, after = restarted.resume(summary["thread_id"], REVIEW)
    assert assessment["status"] == "final"
    assert after["status"] == "completed"
    assert not restarted.pending(summary["thread_id"])
    assert restarted.inspect(summary["thread_id"])["checkpoints"]


def test_http_store_binding_preserves_sessions_without_changing_global_store(pg_store, monkeypatch):
    monkeypatch.setenv("SPEAKING_QUESTION_MODEL", "")
    original_store = exam_api.store
    app = FastAPI()
    install_speaking(app, session_store=pg_store)
    with TestClient(app) as client:
        response = client.post("/api/exam/sessions", json={"mode": "text", "kind": "practice"})
        assert response.status_code == 201
        sid = response.json()["session"]["id"]
        assert client.get(f"/api/exam/sessions/{sid}").json() == response.json()
    assert exam_api.store is original_store
    with pg_store.connection() as db:
        assert pg_store.read(db, sid)["session_id"] == sid
