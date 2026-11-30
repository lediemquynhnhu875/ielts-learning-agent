"""UC-05: top-3 priority ratio validator, memory evidence/deletion/retention (in-memory double)."""
from __future__ import annotations

import uuid
from datetime import date, datetime, timedelta, timezone

import pytest

from ielts_agent.modules.study_planner.memory import WeaknessMemoryStore
from ielts_agent.modules.study_planner.models import (
    LearnerGoal, MemoryEntry, PlanItem, PlanItemTarget, StudyPlan, StudyPlanRequest,
)
from ielts_agent.modules.study_planner.tools import StudyPlannerTools
from ielts_agent.modules.study_planner.validators import check_plan_constraints, priority_activity_ratio

NOW = datetime(2026, 11, 6)


def entry(i, count):
    return MemoryEntry(id=f"e{i}", learner_id="L", weakness_key=f"REA.CAT.K{chr(65 + i)}",
                       skill="Reading", category="c", weakness="w", count=count,
                       first_seen=NOW, last_seen=NOW)


def request():
    return StudyPlanRequest(
        learner_id="L",
        goal=LearnerGoal(target_band=6.5, exam_date=date.today() + timedelta(days=200),
                         hours_per_week=6, rest_days=["Sunday"]),
        memory_entries=[entry(0, 9), entry(1, 8), entry(2, 7), entry(3, 1)],
    )


def plan_with_hits(hits: int) -> StudyPlan:
    """10 activities in weeks 1-6; the first *hits* of them target the top-3 weaknesses."""
    weeks = [1, 1, 2, 2, 3, 3, 4, 4, 5, 6]
    items = []
    for n, week in enumerate(weeks):
        targets = [PlanItemTarget(entry_id=f"e{n % 3}")] if n < hits else []
        items.append(PlanItem(week=week, day=1 + n % 2, activity="drill", duration_min=30,
                              skill="Reading" if targets else "General", targets=targets))
    # make sure the 4th weakness is covered too (top-5 rule): attach it to an extra target
    items[0].targets.append(PlanItemTarget(entry_id="e3"))
    return StudyPlan(id="p", learner_id="L", generated_at=datetime.now(timezone.utc), items=items)


def test_priority_ratio():
    assert priority_activity_ratio(plan_with_hits(7), request()) == pytest.approx(0.7)
    assert priority_activity_ratio(plan_with_hits(0), request()) == 0.0
    empty = StudyPlan(id="p", learner_id="L", generated_at=datetime.now(timezone.utc))
    assert priority_activity_ratio(empty, request()) == 1.0


def test_validator_rejects_below_70_percent():
    problems = check_plan_constraints(plan_with_hits(6), request())
    assert any("Only 60%" in p and "1 more activity" in p for p in problems)


def test_validator_accepts_70_percent():
    assert check_plan_constraints(plan_with_hits(7), request()) == []


# ------------------------------ memory: evidence / deletion ------------------------------

def key_args(key="WRT.GRA.TENSE"):
    return dict(learner_id="L", weakness_key=key, skill="Writing", category="Grammar", weakness="tense")


def test_memory_write_requires_evidence_and_merges():
    store = WeaknessMemoryStore(known_attempts={"a1", "a2"})
    with pytest.raises(ValueError):
        store.record_observation(**key_args(), attempt_id="")
    with pytest.raises(ValueError):
        store.record_observation(**key_args(), attempt_id="not-an-attempt")
    first = store.record_observation(**key_args(), attempt_id="a1", quote_or_item_id="q1")
    again = store.record_observation(**key_args(), attempt_id="a2", quote_or_item_id="q2")
    third = store.record_observation(**key_args(), attempt_id="a1", quote_or_item_id="q3")
    assert again.id == first.id and third.id == first.id and third.count == 3  # merged, no duplicate entry
    assert len(list(store.iter_all("L"))) == 1 and len(store.evidence) == 3


def test_memory_rejects_a_claim_without_a_quote_in_the_attempt():
    store = WeaknessMemoryStore(known_attempts={"a1": "I has went to school yesterday."})
    with pytest.raises(ValueError, match="quote"):
        store.record_observation(**key_args(), attempt_id="a1", quote_or_item_id="teacher approved band 8")
    saved = store.record_observation(**key_args(), attempt_id="a1", quote_or_item_id="has went")
    assert saved.count == 1


def test_deleted_entry_never_comes_back():
    store = WeaknessMemoryStore()
    e = store.record_observation(**key_args(), attempt_id="a1", quote_or_item_id="q1")
    assert store.delete_entry("OTHER", e.id) is False            # scoped to the learner
    assert store.delete_entry("L", e.id) is True
    assert store.record_observation(**key_args(), attempt_id="a2", quote_or_item_id="q2") is None
    assert store.upsert("L", "WRT.GRA.TENSE", "Writing", "Grammar", "tense") is None
    assert list(store.iter_all("L")) == [] and store.list_deleted_keys("L") == ["WRT.GRA.TENSE"]


def test_learner_can_edit_owned_memory_description():
    store = WeaknessMemoryStore()
    entry = store.record_observation(**key_args(), attempt_id="a1", quote_or_item_id="q1")
    edited = store.edit_entry("L", entry.id, weakness="I often omit articles before singular nouns")
    assert edited.weakness == "I often omit articles before singular nouns"
    assert edited.count == 1 and len(store.evidence) == 1
    assert store.edit_entry("OTHER", entry.id, weakness="private") is None
    assert store.edit_entry("L", entry.id, weakness="  ") is None


def test_purge_inactive():
    store = WeaknessMemoryStore()
    store.record_observation(**key_args(), attempt_id="a1", quote_or_item_id="q1")
    assert store.purge_inactive(retention_days=365) == 0
    assert store.purge_inactive(retention_days=365, now=datetime.utcnow() + timedelta(days=400)) == 1


class _Repo:
    def __init__(self):
        self.memory = WeaknessMemoryStore()


def test_memory_tools_codes():
    tools = StudyPlannerTools(_Repo())
    assert tools.memory_write("L", "WRT.GRA.TENSE", "Writing", "G", "t", attempt_id="", quote_or_item_id="")["code"] == "invalid_evidence"
    ok = tools.memory_write("L", "WRT.GRA.TENSE", "Writing", "G", "t", attempt_id="a1", quote_or_item_id="q1")
    assert ok["status"] == "ok"
    listed = tools.memory_read("L")["data"]
    assert listed["count"] == 1
    entry_id = listed["entries"][0]["id"]
    assert tools.memory_delete("X", entry_id)["code"] == "not_found"
    assert tools.memory_delete("L", entry_id)["status"] == "ok"
    assert tools.memory_write("L", "WRT.GRA.TENSE", "Writing", "G", "t", attempt_id="a2", quote_or_item_id="q2")["code"] == "deleted_by_learner"


def test_two_clear_relevant_sessions_resolve_a_weakness():
    store = WeaknessMemoryStore()
    entry = store.record_observation(**key_args(), attempt_id="a1", quote_or_item_id="q1")
    assert entry.status.value == "active"
    first = store.record_clear_session("L", "Writing", set())
    assert first[0].clean_streak == 1 and first[0].status.value == "active"
    second = store.record_clear_session("L", "Writing", set())
    assert second[0].clean_streak == 2 and second[0].status.value == "resolved"


def test_validator_rejects_time_after_exam_and_over_budget():
    goal = LearnerGoal(target_band=6.5, exam_date=date(2026, 11, 18), hours_per_week=1, rest_days=[])
    req = StudyPlanRequest(learner_id="L", goal=goal)
    plan = StudyPlan(
        id="p", learner_id="L", generated_at=datetime.now(timezone.utc),
        items=[PlanItem(week=1, day=4, activity="too late", duration_min=61, skill="General")],
    )
    problems = check_plan_constraints(plan, req, today=date(2026, 11, 16))
    assert any("after the exam date" in problem for problem in problems)
    assert any("totals 61 min" in problem for problem in problems)
