"""Tool layer for UC-05 (Study Planner).

Tools are the observable, individually testable operations:

- get_learner_context       load goal, placement, active weaknesses, current plan
- compute_schedule_capacity precompute weeks / minutes-per-week / usable days
- check_plan_constraints    code-only validation (no LLM) of a plan
- save_plan                 persist the plan (older plans become ``superseded``)
- export_document           export a plan / cards / schedule to docx or pdf

Result convention: every tool returns a dict with ``status`` (``"ok"`` /
``"error"`` / ``"invalid"``), a JSON-safe ``data`` (or ``message`` / ``problems``)
and, for in-process orchestration only, a typed ``payload``.  ``public_view``
strips ``payload`` so the result can be shown to an LLM.
"""
from __future__ import annotations

import logging
from datetime import date
from typing import Any, Protocol

from .capacity import compute_capacity
from .models import LearnerGoal, StudyPlan, StudyPlanRequest
from .validators import check_plan_constraints as _check_built_plan
from .validators import validate_llm_plan

logger = logging.getLogger(__name__)

ToolResult = dict[str, Any]


def public_view(result: ToolResult) -> ToolResult:
    """The LLM-safe part of a tool result (drops the typed ``payload``)."""
    return {k: v for k, v in result.items() if k != "payload"}


class ExportServiceLike(Protocol):
    def export_document(self, learner_id: str, kind: str, fmt: str) -> ToolResult: ...


class StudyPlannerTools:
    """Callable tools exposed to the UC-05 skills and agent loop."""

    def __init__(self, repository: Any, export_service: ExportServiceLike | None = None) -> None:
        self._repo = repository
        self._export = export_service

    # ------------------------------------------------------------------
    def get_learner_context(self, learner_id: str) -> ToolResult:
        """Load everything the planner needs from persistent storage."""
        try:
            goal = self._repo.load_goal(learner_id)
        except LookupError as exc:
            return {"status": "error", "message": str(exc)}

        placement = self._repo.load_latest_placement(learner_id)
        entries = self._repo.memory.get_active_weaknesses(learner_id)
        current = self._repo.load_current_plan(learner_id)
        request = StudyPlanRequest(
            learner_id=learner_id,
            goal=goal,
            placement=placement,
            memory_entries=entries,
            current_plan=current,
        )
        data = {
            "learner_id": learner_id,
            "goal": goal.model_dump(mode="json"),
            "placement_overall": placement.overall_estimate if placement else None,
            "weaknesses": [
                {
                    "key": e.weakness_key, "skill": e.skill, "weakness": e.weakness,
                    "count": e.count, "mastery": round(e.mastery, 2), "status": e.status.value,
                }
                for e in entries
            ],
            "current_plan": (
                {"id": current.id, "version": current.version,
                 "status": current.status.value, "items": len(current.items)}
                if current else None
            ),
        }
        logger.info("get_learner_context learner=%s weaknesses=%d", learner_id, len(entries))
        return {"status": "ok", "data": data, "payload": request}

    # ------------------------------------------------------------------
    def compute_schedule_capacity(
        self, goal: LearnerGoal, *, today: date | None = None
    ) -> ToolResult:
        """Precompute the time budget so the LLM does not have to do arithmetic."""
        capacity = compute_capacity(goal, today=today)
        if not capacity.usable_days:
            return {"status": "error", "message": "Every day is a rest day; no study days available."}
        return {"status": "ok", "data": capacity.model_dump(mode="json"), "payload": capacity}

    # ------------------------------------------------------------------
    def check_plan_constraints(
        self, plan: StudyPlan | dict[str, Any] | str, request: StudyPlanRequest
    ) -> ToolResult:
        """Validate with code only.

        *plan* may be raw LLM output (str / dict) – all validation layers run – or an
        already-built ``StudyPlan`` – only the business constraints run.
        """
        if isinstance(plan, StudyPlan):
            problems = _check_built_plan(plan, request)
            built: StudyPlan | None = None if problems else plan
        else:
            built, problems = validate_llm_plan(plan, request)
        if problems:
            return {"status": "invalid", "problems": problems, "payload": None}
        return {"status": "ok", "problems": [], "payload": built}

    # ------------------------------------------------------------------
    def save_plan(self, plan: StudyPlan) -> ToolResult:
        """Persist *plan*; the repository marks older plans ``superseded``."""
        try:
            saved = self._repo.save_plan(plan)
        except Exception as exc:  # noqa: BLE001
            logger.exception("save_plan failed")
            return {"status": "error", "message": f"Could not save plan: {exc}"}
        data = {
            "plan_id": saved.id, "version": saved.version,
            "status": saved.status.value, "items": len(saved.items),
        }
        return {"status": "ok", "data": data, "payload": saved}

    # ------------------------------------------------------------------
    def export_document(self, learner_id: str, kind: str, fmt: str) -> ToolResult:
        """Export a study plan / SRS cards / review schedule as docx or pdf."""
        if self._export is None:
            return {"status": "error", "message": "Export service is not configured."}
        return self._export.export_document(learner_id, kind, fmt)