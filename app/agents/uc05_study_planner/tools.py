"""Tool layer for UC-05 (Study Planner).

Tools are the observable, individually testable operations:

- get_learner_context       load goal, placement, active weaknesses, current plan
- compute_schedule_capacity precompute weeks / minutes-per-week / usable days
- check_plan_constraints    code-only validation (no LLM) of a plan
- save_plan                 persist the plan as a PROPOSAL (the active plan is kept)
- accept_plan / reject_plan the learner's decision (reject needs a reason)
- plan_metrics              priority-weakness ratio, minutes per week
- memory_read / memory_write / memory_delete   the learner's long-term memory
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
from .validators import TOP_PRIORITY_COUNT, priority_activity_ratio, top_weaknesses, validate_llm_plan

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
    def plan_metrics(self, plan: StudyPlan, request: StudyPlanRequest) -> ToolResult:
        """Automatic acceptance check: share of activities that target the top-3 weaknesses."""
        minutes: dict[int, int] = {}
        for item in plan.items:
            minutes[item.week] = minutes.get(item.week, 0) + item.duration_min
        ratio = priority_activity_ratio(plan, request)
        data = {
            "items": len(plan.items),
            "weeks": max(minutes, default=0),
            "minutes_by_week": dict(sorted(minutes.items())),
            "top_weakness_keys": [e.weakness_key for e in top_weaknesses(request, TOP_PRIORITY_COUNT)],
            "priority_activity_ratio": round(ratio, 3),
        }
        return {"status": "ok", "data": data}

    # ------------------------------------------------------------------
    def _owned_plan(self, learner_id: str, plan_id: str) -> StudyPlan | None:
        plan = self._repo.get_plan(plan_id)
        return plan if plan is not None and str(plan.learner_id) == str(learner_id) else None

    def accept_plan(self, learner_id: str, plan_id: str) -> ToolResult:
        """The learner confirms a proposed plan: it becomes active, the old one superseded."""
        if self._owned_plan(learner_id, plan_id) is None:
            return {"status": "error", "code": "plan_not_found", "message": "Plan not found for this learner"}
        try:
            plan = self._repo.accept_plan(plan_id)
        except ValueError as exc:
            return {"status": "error", "code": "invalid_state", "message": str(exc)}
        logger.info("accept_plan learner=%s plan=%s version=%d", learner_id, plan_id, plan.version)
        return {"status": "ok", "data": {"plan_id": plan.id, "version": plan.version,
                                         "status": plan.status.value}, "payload": plan}

    def reject_plan(self, learner_id: str, plan_id: str, reason: str) -> ToolResult:
        """The learner rejects a proposed plan; the reason is stored, the active plan is kept."""
        if not (reason or "").strip():
            return {"status": "error", "code": "reason_required",
                    "message": "A reason is required to reject a plan"}
        if self._owned_plan(learner_id, plan_id) is None:
            return {"status": "error", "code": "plan_not_found", "message": "Plan not found for this learner"}
        try:
            plan = self._repo.reject_plan(plan_id, reason)
        except ValueError as exc:
            return {"status": "error", "code": "invalid_state", "message": str(exc)}
        logger.info("reject_plan learner=%s plan=%s", learner_id, plan_id)
        return {"status": "ok", "data": {"plan_id": plan.id, "version": plan.version,
                                         "status": plan.status.value,
                                         "reject_reason": plan.reject_reason}, "payload": plan}

    # ------------------------------------------------------------------
    def get_pending_plans(self, learner_id: str) -> ToolResult:
        """Proposals waiting for the learner's decision (with the thread to resume, if known)."""
        plans = self._repo.list_pending_plans(learner_id)
        data = {"count": len(plans), "plans": [
            {"plan_id": p.id, "version": p.version, "review_thread_id": p.review_thread_id}
            for p in plans]}
        return {"status": "ok", "data": data, "payload": plans}

    def link_review_thread(self, plan_id: str, thread_id: str) -> ToolResult:
        """Store the paused session's thread_id on the proposal (best effort)."""
        link = getattr(self._repo, "set_review_thread", None)
        if link is None:
            return {"status": "error", "message": "Repository cannot store review threads"}
        try:
            link(plan_id, thread_id)
        except Exception as exc:  # noqa: BLE001  (never block the review on bookkeeping)
            logger.warning("link_review_thread failed: %s", exc)
            return {"status": "error", "message": str(exc)}
        return {"status": "ok", "data": {"plan_id": plan_id, "thread_id": thread_id}}

    # ------------------------------------------------------------------
    def memory_read(self, learner_id: str, *, include_resolved: bool = True) -> ToolResult:
        """List the learner's own memory entries."""
        entries = list(self._repo.memory.iter_all(learner_id))
        if not include_resolved:
            entries = [e for e in entries if e.status.value != "resolved"]
        return {"status": "ok", "data": {"count": len(entries), "entries": [
            {"id": e.id, "key": e.weakness_key, "skill": e.skill, "weakness": e.weakness,
             "count": e.count, "mastery": round(e.mastery, 2), "status": e.status.value,
             "clean_streak": e.clean_streak,
             "first_seen": e.first_seen.isoformat(), "last_seen": e.last_seen.isoformat()}
            for e in entries]}}

    def memory_write(
        self, learner_id: str, weakness_key: str, skill: str, category: str, weakness: str,
        *, attempt_id: str, quote_or_item_id: str,
    ) -> ToolResult:
        """Record one observation. Evidence (a real attempt of this learner) is mandatory."""
        try:
            entry = self._repo.memory.record_observation(
                learner_id, weakness_key, skill, category, weakness,
                attempt_id=attempt_id, quote_or_item_id=quote_or_item_id,
            )
        except ValueError as exc:
            return {"status": "error", "code": "invalid_evidence", "message": str(exc)}
        if entry is None:
            return {"status": "error", "code": "deleted_by_learner",
                    "message": f"'{weakness_key}' was deleted by the learner and is not re-recorded"}
        return {"status": "ok", "data": {"id": entry.id, "key": entry.weakness_key,
                                         "count": entry.count, "status": entry.status.value}}

    def memory_record_clear_session(
        self, learner_id: str, skill: str, observed_keys: set[str],
    ) -> ToolResult:
        """Apply the two-clean-sessions resolution policy to verified results."""
        record = getattr(self._repo.memory, "record_clear_session", None)
        if record is None:
            return {"status": "error", "code": "unsupported", "message": "Memory store cannot record clear sessions"}
        entries = record(learner_id, skill, observed_keys)
        return {"status": "ok", "data": {"updated": [
            {"id": e.id, "key": e.weakness_key, "clean_streak": e.clean_streak, "status": e.status.value}
            for e in entries
        ]}}

    def memory_delete(self, learner_id: str, entry_id: str) -> ToolResult:
        """Delete one of the learner's entries (a tombstone stops it from coming back)."""
        if not self._repo.memory.delete_entry(learner_id, entry_id):
            return {"status": "error", "code": "not_found", "message": "Memory entry not found for this learner"}
        return {"status": "ok", "data": {"deleted": entry_id}}

    def memory_edit(self, learner_id: str, entry_id: str, weakness: str) -> ToolResult:
        """Edit one owned memory description; leave evidence and occurrence count intact."""
        edit = getattr(self._repo.memory, "edit_entry", None)
        if edit is None:
            return {"status": "error", "code": "unsupported", "message": "Memory store cannot edit entries"}
        entry = edit(learner_id, entry_id, weakness=weakness)
        if entry is None:
            return {"status": "error", "code": "not_found_or_invalid", "message": "Memory entry not found or text is empty"}
        return {"status": "ok", "data": {"id": entry.id, "weakness": entry.weakness}}

    # ------------------------------------------------------------------
    def export_document(self, learner_id: str, kind: str, fmt: str) -> ToolResult:
        """Export a study plan / SRS cards / review schedule as docx or pdf."""
        if self._export is None:
            return {"status": "error", "message": "Export service is not configured."}
        return self._export.export_document(learner_id, kind, fmt)
