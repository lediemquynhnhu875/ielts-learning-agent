import json

from types import SimpleNamespace

from ielts_agent.modules.study_planner.fake_uc05 import FakeRepo, valid_json
from ielts_agent.modules.study_planner.models import StudyPlanRequest
from ielts_agent.modules.study_planner.translate import TranslationService
from ielts_agent.modules.study_planner.validators import validate_llm_plan


class FakeLLM:
    """Queued translator responses; no provider or network access."""

    def __init__(self, replies):
        self.replies = {operation: list(values) for operation, values in replies.items()}
        self.calls = []

    def chat(self, *, operation, messages, **kwargs):
        self.calls.append((operation, messages))
        return SimpleNamespace(content=self.replies[operation].pop(0))


def reply(*items):
    return json.dumps({"translations": list(items)})


def test_translate_texts_keeps_blank_and_order():
    llm = FakeLLM({"shared.translate_vi": [reply("Xin chào", "Tạm biệt")]})
    res = TranslationService(llm).translate_texts(["Hello", "  ", "Goodbye"])
    assert res["data"]["translations"] == ["Xin chào", "", "Tạm biệt"]
    sent = llm.calls[0][1][-1]["content"]
    assert "Hello" in sent and "Goodbye" in sent and '"  "' not in sent   # blank text not sent


def test_retry_on_count_mismatch_then_error():
    llm = FakeLLM({"shared.translate_vi": [reply("chỉ một")],
                   "shared.translate_vi_retry": [reply("a", "b")]})
    res = TranslationService(llm).translate_texts(["x", "y"])
    assert res["status"] == "ok" and res["data"]["translations"] == ["a", "b"]
    bad = FakeLLM({"shared.translate_vi": ["garbage"], "shared.translate_vi_retry": ["still garbage"]})
    assert TranslationService(bad).translate_texts(["x"])["status"] == "error"


def test_translate_plan_aligns_items():
    repo = FakeRepo()
    request = StudyPlanRequest(learner_id="L", goal=repo.load_goal("L"),
                               memory_entries=list(repo.memory.iter_all("L")))
    plan, _ = validate_llm_plan(valid_json(), request)
    n = len(plan.items)
    llm = FakeLLM({"shared.translate_vi": [reply("lý do", *[f"hoạt động {i}" for i in range(n)])]})
    data = TranslationService(llm).translate_plan(plan)["data"]
    assert data["rationale"] == "lý do" and len(data["items"]) == n
    assert data["items"][0]["activity"] == "hoạt động 0" and data["items"][0]["week"] == 1


def test_llm_failure_returns_error_not_exception():
    class Boom:
        def chat(self, **_):
            raise RuntimeError("down")
    assert TranslationService(Boom()).translate_texts(["x"])["status"] == "error"