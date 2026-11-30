"""Writing adapter contracts on the unified server, without model/network calls."""

import builtins
import importlib
import json
import os

from fastapi.testclient import TestClient
import pytest

from ielts_agent.api.main import create_app
from ielts_agent.api.routes import writing
from ielts_agent.core.config import Settings
from tests.api.test_api import ApiBank, TOKEN
from tests.unit.exercise_bank.test_pipeline import FakeAgents, practice_draft


PAYLOAD = {
    "prompt_text": "Should universities teach practical skills?",
    "essay_text": "Many students benefit from practical classes. Theory also matters.",
    "mode": "demo",
}


@pytest.fixture
def client():
    app = create_app(settings=Settings(api_token=TOKEN), bank=ApiBank(),
                     agents=FakeAgents([practice_draft()]))
    with TestClient(app) as connection:
        yield connection


@pytest.fixture
def engine(monkeypatch, tmp_path):
    # Preserve the process environment even on the first lazy prototype import,
    # whose local dotenv/model-selection behavior remains backward compatible.
    before = dict(os.environ)
    try:
        module = importlib.import_module("ielts_agent.modules.writing.app")
    finally:
        os.environ.clear()
        os.environ.update(before)
    monkeypatch.setattr(module, "ROOT", tmp_path)

    def no_model(*_args, **_kwargs):
        raise AssertionError("Unexpected live model call in an offline adapter test")

    monkeypatch.setattr(module, "call_model", no_model)
    return module


def test_health_page_and_openapi_do_not_import_writing_engine(monkeypatch):
    original = builtins.__import__

    def guarded(name, globals=None, locals=None, fromlist=(), level=0):
        if name == "ielts_agent.modules.writing.app" or (name == "ielts_agent.modules.writing" and "app" in (fromlist or ())):
            raise AssertionError("Writing engine must remain lazy")
        return original(name, globals, locals, fromlist, level)

    monkeypatch.setattr(builtins, "__import__", guarded)
    app = create_app(settings=Settings(api_token=TOKEN), bank=ApiBank(),
                     agents=FakeAgents([practice_draft()]))
    env = dict(os.environ)
    with TestClient(app) as connection:
        assert connection.get("/health").status_code == 200
        for path in ("/writing", "/writing/"):
            response = connection.get(path)
            assert response.status_code == 200
            assert response.headers["cache-control"] == "no-cache"
            assert "text/html" in response.headers["content-type"]
        schema = connection.get("/openapi.json").json()
        for path in ("/api/assess", "/api/status", "/api/suggested-answer", "/api/exercises", "/api/exam/sessions"):
            assert path in schema["paths"]
    assert dict(os.environ) == env


def test_status_reports_validated_rubric_readiness_and_models(client, engine, monkeypatch):
    monkeypatch.setenv("WRITING_A_MODEL", "offline-a")
    monkeypatch.setenv("WRITING_B_MODEL", "offline-b")
    response = client.get("/api/status")
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    assert response.json()["models"]["A"] == "offline-a"
    assert response.json()["rubric_ready"] is False
    assert response.json()["task1_rubric_ready"] is False
    assert not (engine.ROOT / "local.sqlite3").exists()
    (engine.ROOT / "rubric.json").write_text("{}", encoding="utf-8")
    (engine.ROOT / "rubric-task1.json").write_text("{}", encoding="utf-8")
    assert client.get("/api/status").json()["rubric_ready"] is False
    for task, filename in engine.RUBRIC_FILES.items():
        (engine.ROOT / filename).write_text(json.dumps({
            "source_url": "https://example.test/rubric", "license": "test-only",
            "version": "offline-test-v1", "test_part": task,
            "chunks": engine.get_writing_rubric("demo"),
        }), encoding="utf-8")
    assert client.get("/api/status").json()["rubric_ready"] is True
    assert client.get("/api/status").json()["task1_rubric_ready"] is True


def test_demo_assessment_returns_null_band_and_persists_run(client, engine):
    response = client.post("/api/assess", json=PAYLOAD)
    assert response.status_code == 200
    result = response.json()
    assert result["status"] == "demo" and result["overall_band"] is None
    assert all(evidence["verified"] for row in result["criteria"] for evidence in row["evidence"])
    with engine.connect() as db:
        stored = db.execute("SELECT payload FROM runs WHERE run_id=?", (result["run_id"],)).fetchone()
    persisted = json.loads(stored[0])
    assert persisted["run_id"] == result["run_id"]
    assert persisted["status"] == result["status"]
    for row in persisted["criteria"]:
        for evidence in row["evidence"]:
            assert "quote" not in evidence
            assert evidence["quote_hash"]
    assert result["criteria"][0]["evidence"][0]["quote"]


def test_task1_requires_visual_and_accepts_valid_demo(client, engine):
    assert client.post("/api/assess", json={**PAYLOAD, "task": "task1"}).status_code == 400
    response = client.post("/api/assess", json={**PAYLOAD, "task": "task1", "visual": {
        "text": "The table shows 10 learners in January and 20 in February.",
    }})
    assert response.status_code == 200
    assert response.json()["status"] == "demo"
    assert response.json()["prompt_version"] == "task1-1"


@pytest.mark.parametrize("body", [b"", b"{", b"[]", b"null", b'"text"'])
@pytest.mark.parametrize("endpoint", ["/api/assess", "/api/suggested-answer"])
def test_invalid_json_is_rejected_before_engine(client, monkeypatch, body, endpoint):
    def forbidden(*_args):
        pytest.fail("Invalid JSON reached the Writing engine")

    monkeypatch.setattr(writing, "_dispatch", forbidden)
    assert client.post(endpoint, content=body).status_code == 400


@pytest.mark.parametrize("payload", [{}, {**PAYLOAD, "essay_text": " "}, {**PAYLOAD, "mode": "invalid"}])
def test_invalid_assessment_fields_return_400(client, engine, payload):
    assert client.post("/api/assess", json=payload).status_code == 400
    assert not (engine.ROOT / "local.sqlite3").exists()


@pytest.mark.parametrize("length", ["invalid", "0", str(writing.MAX_REQUEST_BYTES + 1)])
def test_declared_body_limits_prevent_engine_dispatch(client, monkeypatch, length):
    def forbidden(*_args):
        pytest.fail("Oversized body reached the Writing engine")

    monkeypatch.setattr(writing, "_dispatch", forbidden)
    assert client.post("/api/assess", content=b"{}", headers={"content-length": length}).status_code == 400


def test_streamed_body_limit_is_enforced_independently_of_declared_length(client, monkeypatch):
    def forbidden(*_args):
        pytest.fail("Oversized stream reached the Writing engine")

    monkeypatch.setattr(writing, "_dispatch", forbidden)
    response = client.post("/api/assess", content=iter([b" " * (writing.MAX_REQUEST_BYTES + 1)]))
    assert response.status_code == 400


@pytest.mark.parametrize("endpoint", ["/api/assess", "/api/suggested-answer"])
def test_foreign_origin_is_rejected_before_parsing_or_engine(client, monkeypatch, endpoint):
    async def forbidden(*_args):
        pytest.fail("Foreign origin reached body parser")

    monkeypatch.setattr(writing, "_read_json", forbidden)
    response = client.post(endpoint, content=b"{", headers={"origin": "https://foreign.example"})
    assert response.status_code == 403


@pytest.mark.parametrize("headers", [{}, {"origin": "http://testserver"}])
def test_no_origin_and_same_origin_requests_are_permitted(client, engine, headers):
    response = client.post("/api/assess", json=PAYLOAD, headers=headers)
    assert response.status_code == 200 and response.json()["status"] == "demo"


@pytest.mark.parametrize("status,code", [("success", 200), ("failed", 502)])
def test_suggested_answer_maps_engine_status(client, engine, monkeypatch, status, code):
    result = {"status": status, "answer": "An offline suggested answer."}
    calls = []

    def generate(data):
        calls.append(data)
        return result

    monkeypatch.setattr(engine, "generate_suggested_answer", generate)
    response = client.post("/api/suggested-answer", json={"prompt_text": PAYLOAD["prompt_text"]})
    assert response.status_code == code
    assert response.json() == result
    assert calls == [{"prompt_text": PAYLOAD["prompt_text"]}]


def test_live_provider_failure_stays_failed_with_null_band_and_redacted_secret(client, engine, monkeypatch):
    rubric = engine.get_writing_rubric("demo")
    monkeypatch.setattr(engine, "get_writing_rubric", lambda *_args, **_kwargs: rubric)

    def failed_model(*_args, **_kwargs):
        raise RuntimeError("secret-provider-key-123")

    monkeypatch.setattr(engine, "call_model", failed_model)
    response = client.post("/api/assess", json={**PAYLOAD, "mode": "live"})
    assert response.status_code == 200
    assert response.json()["status"] == "failed"
    assert response.json()["overall_band"] is None
    assert "secret-provider-key-123" not in response.text


def test_live_assessment_uses_existing_engine_with_stubbed_model(client, engine, monkeypatch):
    rubric = engine.get_writing_rubric("demo")
    (engine.ROOT / "rubric.json").write_text(json.dumps({
        "source_url": "https://example.test/rubric", "license": "test-only", "version": "offline-test-v1", "chunks": rubric,
    }), encoding="utf-8")
    calls = []

    def model(role, payload):
        calls.append(role)
        if role == "FEEDBACK":
            return {"corrections": []}
        return engine.demo_judge("A", PAYLOAD, rubric)

    monkeypatch.setattr(engine, "call_model", model)
    response = client.post("/api/assess", json={**PAYLOAD, "mode": "live"})
    assert response.status_code == 200
    assert response.json()["status"] == "final"
    assert response.json()["overall_band"] == 6.0
    assert set(calls) == {"A", "B", "FEEDBACK"}
