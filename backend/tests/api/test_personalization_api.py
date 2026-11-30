"""Shared HTTP contracts for the existing UC05/UC06 demo, without paid calls."""

from importlib import reload
from unittest.mock import Mock
from uuid import UUID, uuid4

from fastapi.testclient import TestClient
import psycopg
from psycopg.pq import Format
import pytest

from ielts_agent.modules.study_planner import demo_uc05_uc06 as demo
from ielts_agent.modules.study_planner.demo_uc05_uc06 import DemoLLM, DemoRuntime, DemoService, LEARNER_ID
from ielts_agent.modules.study_planner.db import repositories
from ielts_agent.api.main import create_app
from ielts_agent.core.config import Settings
from tests.api.test_api import ApiBank, AUTH, TOKEN
from tests.unit.exercise_bank.test_pipeline import FakeAgents, practice_draft


def application(service=None):
    return create_app(settings=Settings(api_token=TOKEN), bank=ApiBank(),
                      agents=FakeAgents([practice_draft()]), personalization_service=service)


@pytest.fixture
def learning(tmp_path, monkeypatch):
    for name in ("SPEAKING_QUESTION_MODEL", "SPEAKING_GRADER_MODEL", "SPEAKING_GRADER_MODEL_B", "GROQ_API_KEY"):
        monkeypatch.setenv(name, "")
    service = DemoService(runtime=DemoRuntime(tmp_path / "learning", llm=DemoLLM()))
    with TestClient(application(service)) as client:
        yield client, service


def test_shared_app_exposes_learning_ui_and_three_modules_without_eager_state(tmp_path, monkeypatch):
    directory = tmp_path / "not-created"
    monkeypatch.setenv("PERSONALIZATION_DATA_DIR", str(directory))
    constructor = Mock(side_effect=AssertionError("Personalization runtime initialized eagerly"))
    monkeypatch.setattr(demo, "DemoRuntime", constructor)
    with TestClient(application()) as client:
        assert client.get("/health").json() == {"status": "ok"}
        assert client.get("/exam").status_code == 200
        for path in ("/learning", "/learning/"):
            page = client.get(path)
            assert page.status_code == 200
            assert page.headers["cache-control"] == "no-cache"
            assert "/api/dashboard" in page.text and "/api/uc05/start" in page.text
            assert "/api/uc06/start" in page.text
        schema = client.get("/openapi.json").json()["paths"]
        for path in ("/api/exercises", "/api/exam/sessions", "/api/uc05/start", "/api/uc06/start"):
            assert path in schema
        assert client.get("/api/exercises").status_code == 401
        assert client.get("/api/exercises", headers=AUTH).status_code == 200
    constructor.assert_not_called()
    assert not directory.exists()


def test_plan_remains_proposed_until_the_learner_accepts(learning):
    client, service = learning
    proposal = client.post("/api/uc05/start", json={}).json()
    plan_id = proposal["plan_id"]
    assert proposal["status"] == "awaiting_decision"
    assert service.runtime.repo.plans[plan_id].status.value == "proposed"
    assert service.runtime.repo.plans["baseline-plan"].status.value == "active"
    checkpoint = client.post("/api/uc05/state", json={"thread_id": proposal["thread_id"]}).json()
    assert checkpoint["awaiting_decision"] and not checkpoint["has_decision"]
    accepted = client.post("/api/uc05/decide", json={"thread_id": proposal["thread_id"], "accept": True})
    assert accepted.status_code == 200 and accepted.json()["status"] == "accepted"
    assert service.runtime.repo.plans[plan_id].status.value == "active"
    assert service.runtime.repo.plans["baseline-plan"].status.value == "superseded"


def test_rejecting_plan_requires_reason_and_preserves_active_plan(learning):
    client, service = learning
    proposal = client.post("/api/uc05/start", json={}).json()
    decision = {"thread_id": proposal["thread_id"], "accept": False}
    assert client.post("/api/uc05/decide", json=decision).status_code == 400
    assert service.runtime.repo.plans[proposal["plan_id"]].status.value == "proposed"
    response = client.post("/api/uc05/decide", json={**decision, "reason": "I need shorter study sessions"})
    assert response.status_code == 200 and response.json()["status"] == "rejected"
    plan = service.runtime.repo.plans[proposal["plan_id"]]
    assert plan.status.value == "rejected" and plan.reject_reason == "I need shorter study sessions"
    assert service.runtime.repo.plans["baseline-plan"].status.value == "active"


def test_srs_checkpoint_and_review_history_survive_shared_runtime_restart(learning):
    client, service = learning
    started = client.post("/api/uc06/start", json={}).json()
    assert started["status"] == "awaiting_answer"
    next_card = client.post("/api/uc06/answer", json={
        "thread_id": started["thread_id"], "answer": "to make less severe",
    }).json()
    assert next_card["progress"] == {"current": 2, "total": 2}
    restarted = client.post("/api/restart", json={"kind": "uc06", "thread_id": started["thread_id"]})
    assert restarted.status_code == 200
    assert restarted.json()["card_id"] == next_card["card_id"]
    assert restarted.json()["progress"] == next_card["progress"]
    finished = client.post("/api/uc06/answer", json={
        "thread_id": started["thread_id"], "answer": "to distribute resources",
    })
    assert finished.status_code == 200 and finished.json()["status"] == "complete"
    assert len(service.runtime.cards.history) == 2
    assert len(client.get("/api/dashboard").json()["reviews"]) == 2


@pytest.mark.parametrize("body", ["[]", '"text"', "{broken"])
def test_personalization_rejects_non_object_or_malformed_json(learning, body):
    client, _ = learning
    response = client.post("/api/uc05/decide", content=body, headers={"content-type": "application/json"})
    assert response.status_code == 422


def test_missing_inputs_and_unknown_endpoints_do_not_mutate_learning_state(learning):
    client, service = learning
    assert client.post("/api/uc05/decide", json={}).status_code == 400
    assert client.post("/api/memory/delete", json={"id": "weakness-0"}).status_code == 404
    assert service.runtime.repo.plans["baseline-plan"].status.value == "active"
    assert len(service.runtime.dashboard()["memory"]) == 10


def test_foreign_plan_threads_and_cards_are_not_accessible(learning):
    client, service = learning
    proposal = client.post("/api/uc05/start", json={}).json()
    workflow = service.runtime.uc05
    workflow._graph.update_state(workflow._config(proposal["thread_id"]), {"learner_id": "another-learner"})
    assert client.post("/api/uc05/state", json={"thread_id": proposal["thread_id"]}).status_code == 400
    assert client.post("/api/uc05/decide", json={
        "thread_id": proposal["thread_id"], "accept": True,
    }).status_code == 400
    assert service.runtime.repo.plans[proposal["plan_id"]].status.value == "proposed"
    existing = service.runtime.cards.get_all_cards(LEARNER_ID)[0]
    foreign = existing.model_copy(update={"id": str(uuid4()), "learner_id": "another-learner", "word": "foreign"})
    service.runtime.cards.add_card(foreign)
    assert client.post("/api/sentence/grade", json={
        "card_id": foreign.id, "sentence": "This is a foreign card.",
    }).status_code == 400
    assert foreign.id not in {card["id"] for card in client.get("/api/dashboard").json()["cards"]}


def test_reset_reinitializes_only_local_demo_state(learning):
    client, service = learning
    proposal = client.post("/api/uc05/start", json={}).json()
    original_cards = {card.id for card in service.runtime.cards.get_all_cards(LEARNER_ID)}
    response = client.post("/api/reset", json={})
    assert response.status_code == 200 and response.json() == {"status": "reset"}
    assert set(service.runtime.repo.plans) == {"baseline-plan"}
    assert service.runtime.cards.history == []
    assert original_cards.isdisjoint({card.id for card in service.runtime.cards.get_all_cards(LEARNER_ID)})
    assert client.post("/api/uc05/decide", json={"thread_id": proposal["thread_id"], "accept": True}).status_code == 400


def test_shared_lifespan_flushes_initialized_personalization_client(tmp_path):
    llm = DemoLLM()
    llm.flush = Mock()
    service = DemoService(runtime=DemoRuntime(tmp_path, llm=llm))
    with TestClient(application(service)) as client:
        assert client.get("/api/overview").status_code == 200
        llm.flush.assert_not_called()
    llm.flush.assert_called_once_with()


def test_personalization_repository_import_preserves_global_uuid_loader():
    before = psycopg.adapters.get_loader(2950, Format.TEXT)
    reload(repositories)
    after = psycopg.adapters.get_loader(2950, Format.TEXT)
    assert after is before
    value = after(2950).load(b"12345678-1234-1234-1234-123456789abc")
    assert isinstance(value, UUID)
