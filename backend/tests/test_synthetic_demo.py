"""Read-only synthetic dataset: row mapping and the /api/demo HTTP contract."""

from decimal import Decimal

from fastapi.testclient import TestClient
import pytest

from ielts_agent.api.main import create_app
from ielts_agent.core.config import Settings
from ielts_agent.modules.learners.synthetic_repository import (
    SyntheticDataUnavailable, answer_detail, criterion_of, learner_view, summarize_answer, summarize_errors,
)
from tests.api.test_api import AUTH, TOKEN, ApiBank
from tests.unit.exercise_bank.test_pipeline import FakeAgents


def writing_row(answer_id=1, task_type="task2", status="drift_exceeded_review", learner_id="L-0001"):
    return {
        "answer_id": answer_id, "skill": "writing", "task_type": task_type, "task_subtype": "discuss_both",
        "task_id": "W2-13", "learner_id": learner_id, "target_band": Decimal("5.0"), "split": "test", "model": "gen",
        "profile_dimensions": {"task_response": 5.0, "coherence": 5.0, "lexical_resource": 4.5, "grammar": 5.0},
        "learner_profile": {"age": 20},
        "answer_text": "People has many view about car.",
        "raw": {},
        "errors": [{"code": "WRI.GRA.SV_AGREEMENT", "snippet": "People has"},
                   {"code": "WRI.LEX.WRONG_WORD", "snippet": "view"},
                   {"code": "WRI.TR.UNCLEAR_POSITION", "snippet": ""}],
        "metrics": {"words": 7, "band_validation": {
            "status": status, "estimated_band": 6.5, "band_drift": 1.5, "max_band_drift": 1.0,
            "evaluator_model": "judge",
            "criteria": {"task_achievement": 6.0, "coherence_cohesion": 5.5, "lexical_resource": 6.5,
                         "grammatical_range_accuracy": 5.5},
            "rationale": {"lexical_resource": "Wide range."},
        }},
    }


def speaking_row():
    return {
        "answer_id": 70, "skill": "speaking", "task_type": None, "task_subtype": None, "task_id": None,
        "learner_id": None, "target_band": Decimal("4.0"), "split": "test", "model": "gen",
        "profile_dimensions": None, "learner_profile": {}, "answer_text": None,
        "raw": {"answers": [{"id": "p1-1", "text": "My friend give me book."}, {"id": "p1-2", "text": "I did."}]},
        "errors": [{"id": "p1-1", "code": "SPE.GRA.TENSE", "snippet": "friend give"},
                   {"id": "p1-1", "code": "SPE.FC.SHORT_ANSWER", "snippet": "", "verified": False}],
        "metrics": {"words": {"p1": 6}, "band_validation": {"status": "not_applicable", "estimated_band": None}},
    }


def test_error_codes_map_to_their_criterion():
    assert criterion_of("WRI.LEX.COLLOCATION") == "LR"
    assert criterion_of("WRI.TA.NO_OVERVIEW") == "TR"
    assert criterion_of("SPE.FC.FILLER") == "FC"
    assert criterion_of("GRA.TENSE") is None


def test_writing_detail_pairs_script_and_model_bands_per_criterion():
    detail = answer_detail(writing_row())
    by_code = {c["code"]: c for c in detail["criteria"]}
    assert list(by_code) == ["TR", "CC", "LR", "GRA"]
    assert by_code["LR"] == {"code": "LR", "name": "Lexical Resource", "profile_band": 4.5, "model_band": 6.5,
                             "model_rationale": "Wide range.", "disputed": True, "evidence": ["view"]}
    assert by_code["CC"]["disputed"] is False  # 5.0 vs 5.5 stays under one band
    assert by_code["TR"]["evidence"] == []  # empty snippets are not quotable
    assert detail["review_required"] is True and detail["target_band"] == 5.0


def test_task1_relabels_task_response_as_task_achievement():
    assert answer_detail(writing_row(task_type="task1"))["criteria"][0]["code"] == "TA"


def test_speaking_detail_joins_parts_and_keeps_unverified_flags_marked():
    detail = answer_detail(speaking_row())
    assert detail["text"] == "My friend give me book.\nI did."
    assert detail["parts"][0] == {"id": "p1-1", "text": "My friend give me book."}
    assert detail["criteria"] == [] and detail["word_count"] == 6
    assert [e["verified"] for e in detail["errors"]] == [True, False]
    assert summarize_answer(speaking_row())["review_required"] is False


def test_error_summary_counts_verified_errors_and_links_first_example():
    rows = [writing_row(1), writing_row(2), speaking_row()]
    summary = {s["code"]: s for s in summarize_errors(rows)}
    assert summary["WRI.GRA.SV_AGREEMENT"] == {"code": "WRI.GRA.SV_AGREEMENT", "skill": "writing", "criterion": "GRA",
                                                "count": 2, "example": {"answer_id": 1, "snippet": "People has"}}
    assert summary["WRI.TR.UNCLEAR_POSITION"]["example"] is None
    assert "SPE.FC.SHORT_ANSWER" not in summary  # unverified flag is not a recorded weakness
    assert summary["SPE.GRA.TENSE"]["skill"] == "speaking"


def test_learner_view_converts_decimals():
    view = learner_view({"learner_id": "L-1", "bands": {"reading": Decimal("6.5")}, "target_band": Decimal("7.0"),
                         "weaknesses": ["GRA.TENSE"], "profile_dimensions": {}, "exam_date": None})
    assert view["bands"] == {"reading": 6.5} and view["target_band"] == 7.0 and view["is_synthetic"] is True


class FakeStore:
    def __init__(self, available=True):
        self.available, self.calls = available, []

    def _check(self):
        if not self.available:
            raise SyntheticDataUnavailable("missing")

    def list_learners(self, limit, offset, **filters):
        self._check(); self.calls.append(("learners", limit, offset))
        return {"total": 1, "items": [{"learner_id": "L-0001"}]}

    def get_learner(self, learner_id):
        self._check()
        return {"learner_id": learner_id} if learner_id == "L-0001" else None

    def list_answers(self, **filters):
        self._check(); self.calls.append(("answers", filters))
        return {"total": 0, "items": []}

    def get_answer(self, answer_id):
        self._check()
        return answer_detail(writing_row(answer_id)) if answer_id == 1 else None


def client_for(store):
    return TestClient(create_app(settings=Settings(api_token=TOKEN), bank=ApiBank(), agents=FakeAgents([]),
                                 synthetic_store=store))


@pytest.fixture
def store():
    return FakeStore()


def test_demo_routes_require_the_api_token(store):
    with client_for(store) as client:
        assert client.get("/api/demo/learners").status_code == 401


def test_demo_routes_read_learners_and_answers(store):
    with client_for(store) as client:
        listed = client.get("/api/demo/learners?limit=5", headers=AUTH)
        assert listed.status_code == 200 and listed.headers["cache-control"] == "no-store"
        assert client.get("/api/demo/learners/L-0001", headers=AUTH).json() == {"learner_id": "L-0001"}
        assert client.get("/api/demo/learners/L-9999", headers=AUTH).status_code == 404
        assert client.get("/api/demo/answers?skill=writing&review=true&learner_id=L-0001", headers=AUTH).status_code == 200
        assert client.get("/api/demo/answers/1", headers=AUTH).json()["criteria"][2]["code"] == "LR"
        assert client.get("/api/demo/answers/2", headers=AUTH).status_code == 404
    assert store.calls == [("learners", 5, 0), ("answers", {"skill": "writing", "learner_id": "L-0001", "review": True,
                                                             "limit": 50, "offset": 0})]


@pytest.mark.parametrize("path", ["/api/demo/learners/..%2Fx", "/api/demo/answers?skill=reading",
                                  "/api/demo/answers/0", "/api/demo/learners?limit=500"])
def test_demo_routes_reject_invalid_input(store, path):
    with client_for(store) as client:
        assert client.get(path, headers=AUTH).status_code in (404, 422)


def test_missing_synthetic_schema_returns_503():
    with client_for(FakeStore(available=False)) as client:
        response = client.get("/api/demo/learners", headers=AUTH)
    assert response.status_code == 503 and "import_synthetic" in response.json()["detail"]


def test_rest_weekdays_default_to_weekend_then_follow_saved_choice():
    from ielts_agent.modules.learners.synthetic_repository import rest_weekdays
    assert rest_weekdays({"rest_days": 2, "raw": {}}) == [0, 6]
    assert rest_weekdays({"rest_days": 1, "raw": {}}) == [0]
    assert rest_weekdays({"rest_days": None, "raw": {}}) == []
    assert rest_weekdays({"rest_days": 2, "raw": {"rest_weekdays": [3, 1]}}) == [1, 3]


class ProfileStore(FakeStore):
    def update_profile(self, learner_id, **fields):
        self.calls.append(("profile", learner_id, fields))
        return {"learner_id": learner_id, **fields} if learner_id == "L-0001" else None


def test_profile_update_writes_goal_and_schedule():
    store = ProfileStore()
    body = {"target_band": 7.5, "exam_date": "2027-02-07", "hours_per_week": 6.0, "rest_weekdays": [0, 3]}
    with client_for(store) as client:
        assert client.patch("/api/demo/learners/L-0001/profile", json=body).status_code == 401
        response = client.patch("/api/demo/learners/L-0001/profile", json=body, headers=AUTH)
        assert client.patch("/api/demo/learners/L-9999/profile", json=body, headers=AUTH).status_code == 404
    assert response.status_code == 200 and response.headers["cache-control"] == "no-store"
    assert store.calls[0][2]["target_band"] == 7.5 and str(store.calls[0][2]["exam_date"]) == "2027-02-07"


@pytest.mark.parametrize("patch", [{"target_band": 7.3}, {"target_band": 10}, {"hours_per_week": 0},
                                   {"rest_weekdays": [7]}, {"rest_weekdays": [1, 1]},
                                   {"rest_weekdays": [0, 1, 2, 3, 4, 5, 6]}, {"extra": 1}])
def test_profile_update_rejects_invalid_values(patch):
    body = {"target_band": 7.0, "exam_date": None, "hours_per_week": 6.0, "rest_weekdays": [0], **patch}
    with client_for(ProfileStore()) as client:
        assert client.patch("/api/demo/learners/L-0001/profile", json=body, headers=AUTH).status_code == 422


def test_rejection_messages_group_into_categories():
    from ielts_agent.modules.learners.synthetic_repository import rejection_reason
    assert rejection_reason("text has 313 words, above the limit of 228 (target 183); shorten") == "too_long"
    assert rejection_reason("text has 120 words, minimum is 150; write longer (target 183)") == "too_short"
    assert rejection_reason("planned errors missing: WRI.GRA.SV_AGREEMENT x1 (found 0)") == "missing_planned_errors"
    assert rejection_reason("average sentence length is 20.7 words; required range is 8-16") == "sentence_length"
    assert rejection_reason("answer p1-2 contains Vietnamese characters") == "vietnamese_text"
    assert rejection_reason("something new") == "other"


def test_generation_stats_counts_first_pass_and_cost():
    from ielts_agent.modules.learners.synthetic_repository import generation_stats
    jobs = [{"job_id": "a", "attempt": 1, "status": "ok"}, {"job_id": "b", "attempt": 3, "status": "ok"},
            {"job_id": "c", "attempt": 5, "status": "invalid"}]
    attempts = [{"status": "ok", "latency_s": 10, "tokens_in": 100, "tokens_out": 20, "model": "m"},
                {"status": "invalid", "latency_s": 30, "tokens_in": 100, "tokens_out": 20, "model": "m",
                 "errors": ["long-word ratio is 30%; limit is 20%"]}]
    stats = generation_stats(jobs, attempts)
    assert stats["first_pass_rate"] == round(1 / 3, 4) and stats["jobs_ok"] == 2 and stats["jobs_invalid"] == 1
    assert stats["avg_latency_s"] == 20.0 and stats["tokens_in"] == 200 and stats["models"] == ["m"]
    assert stats["rejections"] == [{"reason": "long_words", "count": 1}]
    assert stats["attempts_per_job"] == [{"attempts": 1, "jobs": 1}, {"attempts": 3, "jobs": 1}, {"attempts": 5, "jobs": 1}]


def test_disagreement_counts_criteria_differing_by_one_band():
    from ielts_agent.modules.learners.synthetic_repository import disagreement_stats
    rows = [writing_row(1), writing_row(2, task_type="task1")]
    by_code = {s["criterion"]: s for s in disagreement_stats(rows)}
    assert by_code["LR"] == {"skill": "writing", "criterion": "LR", "cases": 2, "disputed": 2, "rate": 1.0}
    assert by_code["CC"]["disputed"] == 0 and by_code["TR"]["cases"] == 2  # Task 1 TA counts under TR


def test_stats_route_and_learner_filters():
    class StatsStore(FakeStore):
        def stats(self):
            return {"learners": {"total": 1}}

        def list_learners(self, limit, offset, **filters):
            self.calls.append(("learners", limit, offset, filters))
            return {"total": 0, "items": []}

    store = StatsStore()
    with client_for(store) as client:
        assert client.get("/api/demo/stats", headers=AUTH).json() == {"learners": {"total": 1}}
        assert client.get("/api/demo/learners?with_answers=true&q=L-01", headers=AUTH).status_code == 200
        assert client.get("/api/demo/learners?q=a%20b", headers=AUTH).status_code == 422
    assert store.calls == [("learners", 50, 0, {"with_answers": True, "q": "L-01"})]
