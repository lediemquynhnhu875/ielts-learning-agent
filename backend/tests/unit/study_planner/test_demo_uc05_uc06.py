"""Regression coverage for the local UC05/UC06 browser-demo adapters."""
from __future__ import annotations

from ielts_agent.modules.study_planner.demo_uc05_uc06 import DemoLLM, DemoRuntime, LEARNER_ID


def test_demo_persists_langgraph_interrupts_across_runtime_rebuild(tmp_path):
    first = DemoRuntime(tmp_path, llm=DemoLLM())
    assert first.context_report()["source_entries"] == 10

    proposal = first.uc05.start(LEARNER_ID)
    assert proposal["status"] == "awaiting_decision"

    # A new runtime has fresh graph objects, repository and card store; only
    # local persisted domain/checkpoint files connect it to the first one.
    second = DemoRuntime(tmp_path, llm=DemoLLM())
    approved = second.uc05.decide(proposal["thread_id"], LEARNER_ID, accept=True)
    assert approved["status"] == "accepted"
    assert second.repo.plans[proposal["plan_id"]].status.value == "active"

    review = second.uc06.start_session(LEARNER_ID)
    assert review["status"] == "awaiting_answer"
    third = DemoRuntime(tmp_path, llm=DemoLLM())
    next_card = third.uc06.submit_answer(review["thread_id"], LEARNER_ID, "to make less severe")
    assert next_card["status"] == "awaiting_answer"
    assert next_card["progress"] == {"current": 2, "total": 2}

    fourth = DemoRuntime(tmp_path, llm=DemoLLM())
    complete = fourth.uc06.submit_answer(next_card["thread_id"], LEARNER_ID, "to distribute resources")
    assert complete["status"] == "complete"


def test_chat_harness_routes_real_uc05_and_uc06_turns(tmp_path):
    runtime = DemoRuntime(tmp_path, llm=DemoLLM())
    proposal = runtime.chat("plan")
    assert proposal["uc05"]["status"] == "awaiting_decision"
    approved = runtime.chat("approve", uc05_thread=proposal["uc05"]["thread_id"])
    assert approved["uc05"]["status"] == "accepted"

    review = runtime.chat("review")
    assert review["uc06"]["status"] == "awaiting_answer"
    next_card = runtime.chat("to make less severe", uc06_thread=review["uc06"]["thread_id"])
    assert next_card["uc06"]["progress"] == {"current": 2, "total": 2}
    assert runtime.chat("stats")["data"]["status"] == "ok"


def test_default_runtime_uses_shared_llm_client(tmp_path, monkeypatch):
    from unittest.mock import MagicMock
    import ielts_agent.modules.study_planner.demo_uc05_uc06 as demo

    client = MagicMock()
    factory = MagicMock(return_value=client)
    monkeypatch.setattr(demo, "LLMClient", factory)
    runtime = DemoRuntime(tmp_path)
    assert runtime.uc05._agent._llm is client
    assert runtime.uc06._llm is client
    assert runtime.model == factory.call_args.args[0].model


def test_natural_topic_request_only_reviews_new_topic_cards(tmp_path):
    import json
    from types import SimpleNamespace

    class TopicLLM(DemoLLM):
        def chat(self, *, operation, messages, **kwargs):
            if operation == "demo.chat_intent":
                return SimpleNamespace(content='{"intent":"topic_review","topic":"environment"}')
            if operation == "uc06_generate_cards":
                return SimpleNamespace(content=json.dumps({"cards": [
                    {"word": w, "meaning": "a definition", "collocation": w + " resources",
                     "example": "People " + w + " resources carefully."}
                    for w in ("recycle", "conserve", "protect")
                ]}))
            return super().chat(operation=operation, messages=messages, **kwargs)

    runtime = DemoRuntime(tmp_path, llm=TopicLLM())
    turn = runtime.chat("Tui muốn ôn từ theo topic environment á")
    assert turn["uc06"]["status"] == "awaiting_answer"
    assert turn["uc06"]["progress"]["total"] == 3
    state = runtime.uc06._graph.get_state(runtime.uc06._config(turn["uc06"]["thread_id"]))
    assert {card["word"] for card in state.values["cards"]} == {"recycle", "conserve", "protect"}
    assert len(runtime.cards.get_all_cards(LEARNER_ID)) == 5


def test_dashboard_and_review_history_survive_restart(tmp_path):
    runtime = DemoRuntime(tmp_path, llm=DemoLLM())
    dashboard = runtime.dashboard()
    assert dashboard["goal"]["hours_per_week"] == 6
    assert dashboard["plans"][0]["status"] == "active"
    assert dashboard["stats"]["due_today"] == 2
    turn = runtime.uc06.start_session(LEARNER_ID)
    runtime.uc06.submit_answer(turn["thread_id"], LEARNER_ID, "to make less severe")
    restored = DemoRuntime(tmp_path, llm=DemoLLM()).dashboard()
    assert len(restored["reviews"]) == 1
    assert restored["reviews"][0]["card_id"] == turn["card_id"]


def test_attempt_suggestions_are_from_source_and_only_estimates(tmp_path):
    import json
    from types import SimpleNamespace
    import pytest

    class AttemptLLM(DemoLLM):
        def chat(self, *, operation, messages, **kwargs):
            if operation == "demo.attempt_vocabulary":
                return SimpleNamespace(content=json.dumps({"cards": [
                    {"word": "renewable energy", "meaning": "energy from sources that replenish",
                     "collocation": "renewable energy investment",
                     "example": "Cities invest in renewable energy.", "estimated_level": "B2"},
                    {"word": "fabricated", "meaning": "made up", "collocation": "fabricated story",
                     "example": "He fabricated a story.", "estimated_level": "C1"},
                ]}))
            return super().chat(operation=operation, messages=messages, **kwargs)

    runtime = DemoRuntime(tmp_path, llm=AttemptLLM())
    result = runtime.suggest_attempt_vocabulary("demo-writing-01", "B2")
    assert [c["word"] for c in result["cards"]] == ["renewable energy"]
    assert result["source"] == "LLM estimate"
    assert runtime.suggest_attempt_vocabulary("demo-writing-01", "B2", "renewable energy")["cards"]
    with pytest.raises(ValueError):
        runtime.suggest_attempt_vocabulary("demo-writing-01", "B2", "fabricated")
    with pytest.raises(ValueError):
        runtime.suggest_attempt_vocabulary("unknown", "B2")
    assert runtime.dashboard()["context"]["kept_count"] <= 8


def test_dashboard_exposes_memory_read_only_and_real_checkpoint(tmp_path):
    import json
    import threading
    from http.client import HTTPConnection
    from http.server import ThreadingHTTPServer
    from ielts_agent.modules.study_planner.demo_uc05_uc06 import Handler

    runtime = DemoRuntime(tmp_path, llm=DemoLLM())
    turn = runtime.uc05.start(LEARNER_ID)
    handler = type("TestHandler", (Handler,), {"runtime": runtime})
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    connection = HTTPConnection("127.0.0.1", server.server_port, timeout=5)
    try:
        connection.request("POST", "/api/uc05/state", json.dumps({"thread_id": turn["thread_id"]}),
                           {"Content-Type": "application/json"})
        response = connection.getresponse()
        snapshot = json.loads(response.read())
        assert response.status == 200 and snapshot["awaiting_decision"]
        connection.request("POST", "/api/memory/delete", json.dumps({"id": "weakness-0"}),
                           {"Content-Type": "application/json"})
        response = connection.getresponse()
        response.read()
        assert response.status == 404
        assert len(runtime.dashboard()["memory"]) == 10
    finally:
        connection.close()
        server.shutdown()
        server.server_close()
        thread.join()
