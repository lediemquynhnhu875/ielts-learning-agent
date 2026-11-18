"""Reusable UC-05 skills built from the tool layer.

Skills express user-level capabilities; tools remain the observable operations
that read/write external state.
"""
from __future__ import annotations

from datetime import datetime
from typing import Any, Callable

from .models import MemoryEntry, StudyPlan, StudyPlanRequest, WeaknessObservation
from .tools import StudyPlannerTools
from .validators import TOP_WEAKNESSES_REQUIRED, top_weaknesses

# generator(request, extra_instructions=...) -> StudyPlan   (StudyPlannerAgent.plan)
PlanGenerator = Callable[..., StudyPlan]


class WeaknessPrioritizationSkill:
    """Rank weaknesses by ``(count DESC, mastery ASC)`` and pick the top N."""

    name = "weakness_prioritization"

    def rank(self, request: StudyPlanRequest, top_n: int = TOP_WEAKNESSES_REQUIRED) -> list[MemoryEntry]:
        return top_weaknesses(request, top_n)

    def execute(self, request: StudyPlanRequest, top_n: int = TOP_WEAKNESSES_REQUIRED) -> dict[str, Any]:
        ranked = self.rank(request, top_n)
        return {
            "status": "ok",
            "data": {
                "top": [
                    {
                        "rank": i, "key": e.weakness_key, "skill": e.skill,
                        "weakness": e.weakness,
                        "reason": f"seen {e.count}x, mastery {e.mastery:.0%}",
                    }
                    for i, e in enumerate(ranked, start=1)
                ],
                "skills_covered": sorted({e.skill for e in ranked}),
            },
            "payload": ranked,
        }


class MemoryUpdateSkill:
    """Merge verified upstream error observations before planning.

    This is intentionally not an LLM extraction step. UC-02/UC-03 (or another
    assessor) must supply a taxonomy key, owned attempt and evidence excerpt.
    """

    name = "memory_update"

    def __init__(self, tools: StudyPlannerTools) -> None:
        self._tools = tools

    def apply(self, learner_id: str, observations: list[WeaknessObservation]) -> dict[str, Any]:
        written: list[dict[str, Any]] = []
        observed_by_skill: dict[str, set[str]] = {}
        for observation in observations:
            if observation.skill not in observed_by_skill:
                observed_by_skill[observation.skill] = set()
            observed_by_skill[observation.skill].add(observation.weakness_key)
            result = self._tools.memory_write(
                learner_id, observation.weakness_key, observation.skill, observation.category,
                observation.weakness, attempt_id=observation.attempt_id,
                quote_or_item_id=observation.quote_or_item_id,
            )
            if result["status"] != "ok":
                return result
            written.append(result["data"])

        cleared: list[dict[str, Any]] = []
        for skill, keys in observed_by_skill.items():
            result = self._tools.memory_record_clear_session(learner_id, skill, keys)
            if result["status"] != "ok":
                return result
            cleared.extend(result["data"]["updated"])
        return {"status": "ok", "data": {"written": written, "clear_session_updates": cleared}}


class StudyPlanGenerationSkill:
    """get_learner_context → compute_schedule_capacity → (LLM) → check_plan_constraints → save_plan."""

    name = "study_plan_generation"

    def __init__(self, tools: StudyPlannerTools, generator: PlanGenerator) -> None:
        self._tools = tools
        self._generator = generator

    def generate(self, request: StudyPlanRequest, *, extra_instructions: str | None = None) -> StudyPlan:
        """Capacity → LLM generation (with internal retries) → final code check. Not saved."""
        cap = self._tools.compute_schedule_capacity(request.goal)
        if cap["status"] != "ok":
            raise RuntimeError(cap["message"])
        plan = self._generator(request, extra_instructions=extra_instructions)
        check = self._tools.check_plan_constraints(plan, request)
        if check["status"] != "ok":
            raise RuntimeError("Generated plan failed final validation:\n- " + "\n- ".join(check["problems"]))
        return plan

    def run(self, learner_id: str, *, save: bool = True) -> StudyPlan:
        """Full pipeline for one learner. Raises LookupError if the learner has no goal."""
        ctx = self._tools.get_learner_context(learner_id)
        if ctx["status"] != "ok":
            raise LookupError(ctx["message"])
        plan = self.generate(ctx["payload"])
        if not save:
            return plan
        saved = self._tools.save_plan(plan)
        if saved["status"] != "ok":
            raise RuntimeError(saved["message"])
        return saved["payload"]


class PlanReplanningSkill:
    """Decide whether the current plan should be replaced, from mastery progress."""

    name = "plan_replanning"

    def assess(self, request: StudyPlanRequest, *, now: datetime | None = None) -> dict[str, Any]:
        plan = request.current_plan
        if plan is None:
            return {"status": "ok", "data": {"should_replan": True, "reasons": ["no current plan"]}}

        reasons: list[str] = []
        active_ids = {e.id for e in request.memory_entries}
        targeted = {t.entry_id for item in plan.items for t in item.targets}

        resolved = sorted(targeted - active_ids)
        if resolved:
            reasons.append(f"{len(resolved)} targeted weakness(es) are resolved or no longer active")

        uncovered = [e.weakness_key for e in top_weaknesses(request) if e.id not in targeted]
        if uncovered:
            reasons.append(f"top weaknesses not covered by the plan: {', '.join(uncovered)}")

        last_week = max((i.week for i in plan.items), default=1)
        current = now or datetime.now(plan.generated_at.tzinfo)
        age_days = (current - plan.generated_at).days
        if age_days >= last_week * 7:
            reasons.append(f"the plan's {last_week}-week window has elapsed ({age_days} days old)")

        return {
            "status": "ok",
            "data": {"should_replan": bool(reasons), "reasons": reasons or ["plan is still on track"],
                     "plan_version": plan.version, "plan_age_days": age_days},
        }
