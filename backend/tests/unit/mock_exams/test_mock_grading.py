import json
from uuid import uuid4

import httpx
import pytest

from ielts_agent.modules.mock_exams.grading import GradingUnavailable, MockGraders


WRITING = [
    {"id": "one", "task": "task1", "prompt": "Describe the chart.",
     "visual": {"text": "Trips: 31 in January, 43 in February.", "image_url": "https://example.test/chart.png"}},
    {"id": "two", "task": "task2", "prompt": "Discuss cycling infrastructure."},
]


def test_speaking_defaults_to_unified_server_and_respects_overrides(monkeypatch):
    monkeypatch.delenv("SPEAKING_BACKEND_URL", raising=False)
    monkeypatch.delenv("BACKEND_URL", raising=False)
    monkeypatch.delenv("UC09_SPEAKING_PUBLIC_URL", raising=False)
    assert MockGraders().speaking_url == "http://127.0.0.1:8000"
    monkeypatch.setenv("BACKEND_URL", "http://127.0.0.1:9000/")
    assert MockGraders().speaking_url == "http://127.0.0.1:9000"
    monkeypatch.setenv("SPEAKING_BACKEND_URL", "https://speaking.test/")
    assert MockGraders().speaking_url == "https://speaking.test"


def test_writing_defaults_to_unified_server_and_respects_overrides(monkeypatch):
    monkeypatch.delenv("WRITING_BACKEND_URL", raising=False)
    monkeypatch.delenv("BACKEND_URL", raising=False)
    assert MockGraders().writing_url == "http://127.0.0.1:8000"
    monkeypatch.setenv("BACKEND_URL", "http://127.0.0.1:9000/")
    assert MockGraders().writing_url == "http://127.0.0.1:9000"
    monkeypatch.setenv("WRITING_BACKEND_URL", "https://writing.test/")
    assert MockGraders().writing_url == "https://writing.test"


def test_writing_sends_both_live_tasks_and_weights_task2_twice():
    requests = []

    def accept(request):
        assert request.url.path == "/api/assess"
        payload = json.loads(request.content)
        requests.append(payload)
        assert payload["mode"] == "live"
        return httpx.Response(200, json={"mode": "live", "status": "final", "attempt_id": payload["attempt_id"],
                                         "overall_band": 5 if payload["task"] == "task1" else 8})

    result = MockGraders(transport=httpx.MockTransport(accept)).grade_writing(
        WRITING, {"one": "January was lower.", "two": "Cycling yields many benefits."}, "session")
    assert result["band"] == 7
    assert requests[0]["visual"] == WRITING[0]["visual"]
    assert "visual" not in requests[1]
    assert [task["attempt_id"] for task in requests] == ["session:task1", "session:task2"]


def test_writing_never_accepts_a_demo_grade_or_retries_a_blank_task():
    payloads = []

    def send_demo(request):
        payloads.append(json.loads(request.content))
        return httpx.Response(200, json={"status": "demo", "overall_band": 6})

    graders = MockGraders(transport=httpx.MockTransport(send_demo))
    assert graders.grade_writing(WRITING, {}, "session")["band"] == 0
    with pytest.raises(GradingUnavailable):
        graders.grade_writing(WRITING, {"two": "My essay"}, "session")
    assert [payload["task"] for payload in payloads] == ["task2"]


def test_speaking_uses_shared_token_and_a_distinct_public_browser_url(monkeypatch):
    token, speaking_id = "integration-test-token", str(uuid4())
    monkeypatch.setenv("UC09_SPEAKING_TOKEN", token)
    monkeypatch.setenv("SPEAKING_BACKEND_URL", "http://private-speaking.test")
    monkeypatch.setenv("UC09_SPEAKING_PUBLIC_URL", "https://speaking.test")
    mock_id = str(uuid4())

    def accept(request):
        assert request.url.host == "private-speaking.test"
        assert request.headers["authorization"] == f"Bearer {token}"
        if request.url.path == "/api/uc09/sessions":
            assert json.loads(request.content) == {"mock_session_id": mock_id, "topic_id": "part2-skill"}
            return httpx.Response(201, json={"id": speaking_id})
        assert request.url.path == f"/api/uc09/sessions/{speaking_id}/assessment"
        assert request.method == "POST"
        return httpx.Response(200, json={"submitted": True, "band": None, "review_pending": True})

    graders = MockGraders(transport=httpx.MockTransport(accept))
    assert graders.start_speaking(mock_id, {"topic_id": "part2-skill"}) == {
        "id": speaking_id, "url": f"https://speaking.test/exam?uc09_session={speaking_id}"}
    assert graders.read_speaking(speaking_id, grade=True)["review_pending"] is True
