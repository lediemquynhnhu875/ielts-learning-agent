"""UC-05 Study Planner Agent — LangGraph implementation."""
from __future__ import annotations

import logging
import uuid
from datetime import datetime
from typing import Any, TypedDict

from langgraph.graph import END, StateGraph

from app.core.config import Settings
from app.core.json_utils import extract_json
from app.db.repositories import PostgresStudyPlannerRepository
from app.core.llm import LLMClient
from .models import (
    PlanItem,
    PlanItemTarget,
    PlanStatus,
    StudyPlan,
    StudyPlanRequest,
)
from .prompts import build_planner_messages
from .validators import check_plan_constraints, validate_raw_plan

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Graph state
# ---------------------------------------------------------------------------

class PlannerState(TypedDict):
    """Mutable state threaded through the LangGraph nodes."""

    request: StudyPlanRequest
    raw_llm_output: str
    plan: StudyPlan | None
    errors: list[str]   # one entry per failed attempt (multi-line, LLM-readable)
    attempt: int


# ---------------------------------------------------------------------------
# Helper utilities
# ---------------------------------------------------------------------------

def _build_plan_from_parsed(
    parsed: dict[str, Any],
    request: StudyPlanRequest,
) -> StudyPlan:
    """Convert already-validated LLM JSON into a ``StudyPlan`` domain object."""
    key_to_id: dict[str, str] = {e.weakness_key: e.id for e in request.memory_entries}
    plan_items: list[PlanItem] = []

    for raw in parsed["items"]:
        targets = [
            PlanItemTarget(entry_id=key_to_id[k])
            for k in raw.get("target_weakness_keys", [])
            if k in key_to_id
        ]
        plan_items.append(
            PlanItem(
                week=int(raw["week"]),
                day=int(raw["day"]),
                activity=str(raw["activity"]).strip(),
                duration_min=int(raw["duration_min"]),
                targets=targets,
            )
        )

    return StudyPlan(
        id=str(uuid.uuid4()),
        learner_id=request.learner_id,
        version=(
            request.current_plan.version + 1
            if request.current_plan is not None
            else 1
        ),
        status=PlanStatus.proposed,
        items=plan_items,
        generated_at=datetime.utcnow(),
        rationale=str(parsed.get("rationale", "")),
    )


# ---------------------------------------------------------------------------
# Graph nodes
# ---------------------------------------------------------------------------

def _make_generate_node(llm: LLMClient):  # noqa: ANN202
    """Return a ``generate_plan`` node bound to *llm*."""

    def generate_plan(state: PlannerState) -> PlannerState:
        logger.info(
            "uc05.generate_plan learner=%s attempt=%d",
            state["request"].learner_id,
            state["attempt"],
        )
        messages = build_planner_messages(state["request"])
        result = llm.chat(
            operation="uc05.study_planner.generate",
            messages=messages,
            temperature=0.3,
            use_cache=False,
        )
        return {
            **state,
            "raw_llm_output": result.content,
            "attempt": state["attempt"] + 1,
        }

    return generate_plan


def _make_validate_node():  # noqa: ANN202
    """Return a ``validate_plan`` node.

    Three layers: (1) JSON extraction, (2) shape/type check of the raw JSON,
    (3) business constraints on the built plan. ``state["plan"]`` is set only
    when all three pass; otherwise it is reset to ``None`` and the problems
    are appended to ``state["errors"]`` for the regenerate step.
    """

    def validate_plan(state: PlannerState) -> PlannerState:
        request = state["request"]
        errors: list[str] = list(state.get("errors", []))
        plan: StudyPlan | None = None
        problems: list[str] = []

        try:
            parsed = extract_json(state["raw_llm_output"], expect=dict)
            problems = validate_raw_plan(parsed, request)
            if not problems:
                candidate = _build_plan_from_parsed(parsed, request)
                problems = check_plan_constraints(candidate, request)
                if not problems:
                    plan = candidate
        except (ValueError, KeyError, TypeError) as exc:  # pydantic errors are ValueErrors
            problems = [f"{type(exc).__name__}: {exc}"]

        if plan is not None:
            logger.info(
                "uc05.validate_plan OK learner=%s items=%d",
                request.learner_id,
                len(plan.items),
            )
        else:
            error_msg = f"Attempt {state['attempt']}:\n" + "\n".join(
                f"- {p}" for p in problems
            )
            errors.append(error_msg)
            logger.warning("uc05.validate_plan FAILED: %s", error_msg)

        return {**state, "plan": plan, "errors": errors}

    return validate_plan


def _make_regenerate_node(llm: LLMClient):  # noqa: ANN202
    """Return a ``regenerate_plan`` node that appends an error-correction message."""

    def regenerate_plan(state: PlannerState) -> PlannerState:
        logger.info(
            "uc05.regenerate_plan learner=%s attempt=%d",
            state["request"].learner_id,
            state["attempt"],
        )
        last_error = state["errors"][-1] if state["errors"] else "Unknown error"
        messages = build_planner_messages(state["request"])
        # Append the previous failed output and an explicit correction request
        messages.append({"role": "assistant", "content": state["raw_llm_output"]})
        messages.append(
            {
                "role": "user",
                "content": (
                    f"Your previous plan was rejected:\n{last_error}\n\n"
                    "Fix ALL of the problems above and return the complete corrected plan "
                    "as ONLY a valid JSON object matching the schema above. "
                    "No markdown fences, no explanation outside the JSON."
                ),
            }
        )
        result = llm.chat(
            operation="uc05.study_planner.regenerate",
            messages=messages,
            temperature=0.1,
            use_cache=False,
        )
        return {
            **state,
            "raw_llm_output": result.content,
            "attempt": state["attempt"] + 1,
        }

    return regenerate_plan


# ---------------------------------------------------------------------------
# Routing
# ---------------------------------------------------------------------------

_MAX_ATTEMPTS = 3  # 1 generate + up to 2 regenerations


def _route_after_validate(state: PlannerState) -> str:
    """Retry only while there is no valid plan and attempts remain."""
    if state["plan"] is None and state["attempt"] < _MAX_ATTEMPTS:
        logger.info(
            "uc05.routing -> regenerate (attempt=%d, failed_attempts=%d)",
            state["attempt"],
            len(state["errors"]),
        )
        return "regenerate_plan"
    return END


# ---------------------------------------------------------------------------
# Agent class
# ---------------------------------------------------------------------------

class StudyPlannerAgent:
    """LangGraph-powered agent that generates a personalised IELTS study plan.

    Usage::

        agent = StudyPlannerAgent(settings)
        plan = agent.plan(request)
    """

    def __init__(
        self, settings: Settings, repository: PostgresStudyPlannerRepository | None = None
    ) -> None:
        if repository is None and not settings.database_url:
            raise ValueError("DATABASE_URL is required to run UC-05")
        self._llm = LLMClient(settings)
        self._repository = repository or PostgresStudyPlannerRepository(settings.database_url or "")
        self._graph = self._build_graph()

    def _build_graph(self):
        """Construct and compile the 3-node LangGraph workflow."""
        builder: StateGraph = StateGraph(PlannerState)
        builder.add_node("generate_plan", _make_generate_node(self._llm))
        builder.add_node("validate_plan", _make_validate_node())
        builder.add_node("regenerate_plan", _make_regenerate_node(self._llm))

        builder.set_entry_point("generate_plan")
        builder.add_edge("generate_plan", "validate_plan")
        builder.add_conditional_edges(
            "validate_plan",
            _route_after_validate,
            {
                "regenerate_plan": "regenerate_plan",
                END: END,
            },
        )
        builder.add_edge("regenerate_plan", "validate_plan")

        return builder.compile()

    def plan(self, request: StudyPlanRequest) -> StudyPlan:
        """Generate a personalised study plan for *request*.

        Raises:
            RuntimeError: If the LLM fails to produce a valid plan after the
                maximum number of allowed attempts.
        """
        initial_state: PlannerState = {
            "request": request,
            "raw_llm_output": "",
            "plan": None,
            "errors": [],
            "attempt": 0,
        }
        final_state: PlannerState = self._graph.invoke(initial_state)

        if final_state["plan"] is None:
            errors_summary = "\n".join(final_state.get("errors", []))
            raise RuntimeError(
                f"StudyPlannerAgent failed to produce a valid plan after "
                f"{final_state['attempt']} attempt(s).\n{errors_summary}"
            )

        return final_state["plan"]

    def plan_for_learner(self, learner_id: str) -> StudyPlan:
        """Load persistent learner history, generate a plan, and save it.

        This is the UC-05 application entry point.  It removes the need for an
        API/UI caller to assemble long-term memory manually.
        """
        request = StudyPlanRequest(
            learner_id=learner_id,
            goal=self._repository.load_goal(learner_id),
            placement=self._repository.load_latest_placement(learner_id),
            memory_entries=self._repository.memory.get_active_weaknesses(learner_id),
            current_plan=self._repository.load_current_plan(learner_id),
        )
        return self._repository.save_plan(self.plan(request))