"""Cross-module HTTP verification against the same isolated test database."""

import json
import os
from unittest.mock import Mock

from fastapi.testclient import TestClient
import psycopg
import pytest

from ielts_agent.api.main import create_app
from ielts_agent.core.config import Settings
from ielts_agent.modules.exercise_bank.repository import Bank
from tests.unit.exercise_bank.test_pipeline import FakeAgents


def test_active_api_routes_share_postgres_without_local_files(tmp_path, monkeypatch):
    url = os.getenv("TEST_DATABASE_URL")
    if not url:
        pytest.skip("Set TEST_DATABASE_URL to verify the shared PostgreSQL API")
    from ielts_agent.modules.writing import app as writing
    from ielts_agent.modules.speaking import exam_api

    monkeypatch.setattr(writing, "ROOT", tmp_path)
    monkeypatch.setenv("SPEAKING_QUESTION_MODEL", "")
    monkeypatch.setenv("PERSONALIZATION_DATA_DIR", str(tmp_path / "unused-personalization"))
    mock_exam = Mock()
    mock_exam.grade_one.return_value = False
    bank = Bank(url)
    application = create_app(settings=Settings(database_url=url), bank=bank,
                             agents=FakeAgents([]), mock_exam=mock_exam)
    session_id = run_id = None
    try:
        with TestClient(application) as client:
            assert application.state.speaking_store.database_url == url
            assert client.get("/api/exercises").status_code == 200
            session = client.post("/api/exam/sessions", json={"mode": "text", "kind": "practice"})
            assert session.status_code == 201
            session_id = session.json()["session"]["id"]
            result = client.post("/api/assess", json={"prompt_text": "Discuss public transport.",
                                "essay_text": "Public transport helps people travel. It also reduces pollution.",
                                "mode": "demo"})
            assert result.status_code == 200 and result.json()["status"] == "demo"
            run_id = result.json()["run_id"]
            assert client.get("/writing").status_code == 200
            assert client.get("/learning").status_code == 200
            with psycopg.connect(url) as connection:
                assert connection.execute("SELECT state FROM speaking.sessions WHERE id=%s", (session_id,)).fetchone()
                stored = connection.execute("SELECT payload FROM writing.runs WHERE run_id=%s", (run_id,)).fetchone()
                assert json.loads(stored[0])["status"] == "demo"
            # Requests do not mutate the legacy global store or create local DBs.
            assert exam_api.store is not application.state.speaking_store
            assert not list(tmp_path.glob("*.sqlite3"))
            assert not (tmp_path / "unused-personalization").exists()
    finally:
        with psycopg.connect(url) as connection:
            if session_id:
                connection.execute("DELETE FROM speaking.sessions WHERE id=%s", (session_id,))
            if run_id:
                connection.execute("DELETE FROM writing.runs WHERE run_id=%s", (run_id,))
