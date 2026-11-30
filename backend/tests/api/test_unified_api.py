"""Shared-server contracts, using local fake agents and isolated Speaking storage."""

from uuid import uuid4

from fastapi.testclient import TestClient
import pytest

from ielts_agent.modules.speaking import exam_api
from ielts_agent.modules.speaking.server import MAX_BYTES
from ielts_agent.modules.speaking.sessions import SessionStore
from ielts_agent.api.main import create_app
from ielts_agent.core.config import Settings
from tests.api.test_api import ApiBank, AUTH, TOKEN
from tests.unit.exercise_bank.test_pipeline import FakeAgents, practice_draft


@pytest.fixture
def unified(monkeypatch, tmp_path):
    # Explicit empty values survive dotenv reloads and disable paid model calls.
    for name in ("SPEAKING_QUESTION_MODEL", "SPEAKING_GRADER_MODEL", "SPEAKING_GRADER_MODEL_B", "GROQ_API_KEY"):
        monkeypatch.setenv(name, "")
    monkeypatch.setattr(exam_api, "store", SessionStore(tmp_path / "sessions.sqlite3"))
    bank = ApiBank()
    app = create_app(settings=Settings(api_token=TOKEN), bank=bank,
                     agents=FakeAgents([practice_draft()]))
    with TestClient(app) as client:
        yield client, bank


def test_shared_server_preserves_reading_listening_auth_and_speaking_access(unified):
    client, bank = unified
    assert client.get("/health").json() == {"status": "ok"}
    assert client.get(f"/api/exercises/{bank.item_id}").status_code == 401
    assert client.get(f"/api/exercises/{bank.item_id}", headers=AUTH).json() == bank.item
    script = {"script": "Speaker 1: Hello there.\nSpeaker 2: Good morning."}
    assert client.post("/api/listening/turns", json=script).status_code == 401
    assert client.post("/api/listening/turns", json=script, headers=AUTH).status_code == 200
    assert client.get("/api/questions").status_code == 200
    assert client.get("/api/exam/capabilities").status_code == 200


def test_shared_openapi_contains_both_modules_without_duplicate_operation_ids(unified):
    client, _ = unified
    schema = client.get("/openapi.json").json()
    for path in ("/api/exercises", "/api/listening/turns", "/api/exam/sessions",
                 "/api/exam/sessions/{session_id}/weakness-profile", "/api/transcribe"):
        assert path in schema["paths"]
    operation_ids = [operation["operationId"] for methods in schema["paths"].values()
                     for operation in methods.values() if "operationId" in operation]
    assert len(operation_ids) == len(set(operation_ids))
    assert client.get("/docs").status_code == 200


@pytest.mark.parametrize("path", ["/", "/exam", "/static/exam.js", "/static/exam.css"])
def test_speaking_pages_and_assets_share_origin_and_revalidate(unified, path):
    client, _ = unified
    response = client.get(path)
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-cache"
    assert response.content


@pytest.mark.parametrize("path", ["/api/transcribe", f"/api/exam/sessions/{uuid4()}/voice"])
@pytest.mark.parametrize("length", [str(MAX_BYTES + 65537), "invalid"])
def test_shared_server_keeps_speaking_upload_guard(unified, path, length):
    client, _ = unified
    response = client.post(path, content=b"", headers={"content-length": length})
    assert response.status_code == 413
    assert "24 MB" in response.json()["detail"]


def test_speaking_session_and_planning_export_work_on_shared_server(unified):
    client, _ = unified
    response = client.post("/api/exam/sessions", json={"mode": "text", "kind": "practice"})
    assert response.status_code == 201
    created = response.json()
    session_id = created["session"]["id"]
    assert client.get(f"/api/exam/sessions/{session_id}").json() == created
    profile = client.get(f"/api/exam/sessions/{session_id}/weakness-profile")
    assert profile.status_code == 200
    assert profile.json()["status"] == "unavailable"
    assert profile.json()["session_id"] == session_id
    assert profile.json()["write_target"] is None
