"""Shared UC-05 test doubles (importable as ``fakes_uc05`` or ``tests.fakes_uc05``)."""
from __future__ import annotations

import json
from datetime import date, datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import MagicMock

from ielts_agent.modules.study_planner.agent import StudyPlannerAgent
from ielts_agent.modules.study_planner.memory import WeaknessMemoryStore
from ielts_agent.modules.study_planner.models import (
    LearnerGoal, MemoryEntry, PlanItem, PlanStatus, StudyPlan,
)

NOW = datetime(2026, 11, 6)


class FakeRepo:
    """Mirrors the PostgresStudyPlannerRepository semantics for plans."""

    def __init__(self):
        self.memory = WeaknessMemoryStore()
        for i in range(3):
            e = MemoryEntry(id=f"e{i}", learner_id="L", weakness_key=f"REA.CAT.K{chr(65 + i)}",
                            skill="Reading", category="c", weakness="w", count=9 - i,
                            first_seen=NOW, last_seen=NOW)
            self.memory._store[e.id] = e
            self.memory._index[("L", e.weakness_key)] = e.id
        self.plans: dict[str, StudyPlan] = {}

    def load_goal(self, learner_id):
        return LearnerGoal(target_band=6.5, exam_date=date.today() + timedelta(days=200),
                           hours_per_week=6, rest_days=["Sunday"])

    def load_latest_placement(self, learner_id):
        return None

    def load_current_plan(self, learner_id):
        live = [p for p in self.plans.values() if p.learner_id == learner_id
                and p.status in (PlanStatus.proposed, PlanStatus.active)]
        live.sort(key=lambda p: (p.status == PlanStatus.active, p.version), reverse=True)
        return live[0] if live else None

    def get_plan(self, plan_id):
        return self.plans.get(plan_id)

    def list_pending_plans(self, learner_id):
        pending = [p for p in self.plans.values()
                   if p.learner_id == learner_id and p.status == PlanStatus.proposed]
        return sorted(pending, key=lambda p: p.version, reverse=True)

    def set_review_thread(self, plan_id, thread_id):
        self.plans[plan_id].review_thread_id = thread_id

    def save_plan(self, plan):
        mine = [p for p in self.plans.values() if p.learner_id == plan.learner_id]
        for p in mine:
            if p.status == PlanStatus.proposed:
                p.status = PlanStatus.superseded
        saved = plan.model_copy(update={"version": max((p.version for p in mine), default=0) + 1,
                                        "status": PlanStatus.proposed})
        self.plans[saved.id] = saved
        return saved

    def accept_plan(self, plan_id):
        plan = self.plans[plan_id]
        if plan.status != PlanStatus.proposed:
            raise ValueError(f"Plan is '{plan.status.value}'; only a proposed plan can be accepted")
        for p in self.plans.values():
            if p.learner_id == plan.learner_id and p.status == PlanStatus.active:
                p.status = PlanStatus.superseded
        plan.status = PlanStatus.active
        return plan

    def reject_plan(self, plan_id, reason):
        plan = self.plans[plan_id]
        if plan.status != PlanStatus.proposed:
            raise ValueError(f"Plan is '{plan.status.value}'; only a proposed plan can be rejected")
        plan.status, plan.reject_reason = PlanStatus.rejected, reason
        return plan


def valid_json():
    keys = [f"REA.CAT.K{c}" for c in "ABC"]
    items = [{"week": w, "day": 1, "skill": "Reading", "activity": "Drill", "duration_min": 360,
              "target_weakness_keys": keys} for w in range(1, 7)]
    return json.dumps({"weeks": 6, "rationale": "r", "items": items})


def repo_with_active_plan() -> FakeRepo:
    repo = FakeRepo()
    repo.plans["old"] = StudyPlan(
        id="old", learner_id="L", version=1, status=PlanStatus.active,
        generated_at=datetime.now(timezone.utc),
        items=[PlanItem(week=1, day=1, activity="old", duration_min=60)])
    return repo


def make_workflow(repo, checkpointer=None):
    """A 'process': fresh agent + LLM + workflow over *repo* (and an optional checkpointer)."""
    llm = MagicMock()
    llm.chat.side_effect = lambda **_: SimpleNamespace(content=valid_json())
    agent = StudyPlannerAgent(SimpleNamespace(database_url="x"), repository=repo, llm=llm)
    return agent.create_approval_workflow(checkpointer=checkpointer)