"""UC-05 Study Planner Agent — LangGraph implementation.

Flow::

    generate_plan ─▶ validate_plan ─┬─▶ END              (valid plan, or attempts exhausted)
                                    └─▶ regenerate_plan ─▶ validate_plan

* Context engineering: ``fit_context`` trims the long-term memory to what fits the
  prompt (top-5 required weaknesses first); the same trimmed request is used for
  prompting and validation.
* The time budget comes from ``compute_capacity`` (code, not LLM arithmetic).
* Validation is ``validate_llm_plan`` (extract -> shape -> build -> constraints).
* Prompt caching: calls use ``prompt_cache=True`` so the stable prefix (system +
  learner context) is reused by the regenerate step on providers that support it.
* ``plan_for_learner`` runs through the tool/skill layer (``StudyPlanGenerationSkill``).
"""
from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any, TypedDict

from langgraph.graph import END, StateGraph

from ielts_agent.infrastructure.llm.config import Settings
from ielts_agent.infrastructure.llm.llm import LLMClient
from ielts_agent.modules.study_planner.db.repositories import PostgresStudyPlannerRepository

from .capacity import compute_capacity
from .context import fit_context
from .models import ScheduleCapacity, StudyPlan, StudyPlanRequest
from .prompts import build_planner_messages
from .skills import MemoryUpdateSkill, PlanReplanningSkill, StudyPlanGenerationSkill
from .tools import ExportServiceLike, StudyPlannerTools
from .validators import validate_llm_plan

if TYPE_CHECKING:
    from .workflow import PlanApprovalWorkflow

logger = logging.getLogger(__name__)

_MAX_ATTEMPTS = 3  # 1 generate + up to 2 regenerations


class PlannerState(TypedDict):
    """Mutable state threaded through the LangGraph nodes."""

    request: StudyPlanRequest          # already context-trimmed
    capacity: ScheduleCapacity
    extra_instructions: str | None
    raw_llm_output: str
    plan: StudyPlan | None
    errors: list[str]                  # one multi-line, LLM-readable entry per failed attempt
    attempt: int


# ---------------------------------------------------------------------------
# Graph nodes
# ---------------------------------------------------------------------------

def _base_messages(state: PlannerState) -> list[dict]:
    return build_planner_messages(
        state["request"], state["capacity"], state["extra_instructions"]
    )


def _make_generate_node(llm: LLMClient):  # noqa: ANN202
    def generate_plan(state: PlannerState) -> PlannerState:
        learner_id = state["request"].learner_id
        logger.info("uc05.generate_plan learner=%s attempt=%d", learner_id, state["attempt"])
        result = llm.chat(
            operation="uc05.study_planner.generate",
            messages=_base_messages(state),
            user_id=learner_id,
            temperature=0.3,
            use_cache=False,      # response cache off: every plan must be fresh
            prompt_cache=True,    # provider prefix cache on: shared with regenerate
        )
        return {**state, "raw_llm_output": result.content, "attempt": state["attempt"] + 1}

    return generate_plan


def _validate_node(state: PlannerState) -> PlannerState:
    """Run all validation layers; ``plan`` is set only when every layer passes."""
    request = state["request"]
    plan, problems = validate_llm_plan(state["raw_llm_output"], request, fit_durations=True)
    errors = list(state.get("errors", []))

    if plan is not None:
        logger.info("uc05.validate_plan OK learner=%s items=%d", request.learner_id, len(plan.items))
    else:
        message = f"Attempt {state['attempt']}:\n" + "\n".join(f"- {p}" for p in problems)
        errors.append(message)
        logger.warning("uc05.validate_plan FAILED: %s", message)
    return {**state, "plan": plan, "errors": errors}


def _make_regenerate_node(llm: LLMClient):  # noqa: ANN202
    def regenerate_plan(state: PlannerState) -> PlannerState:
        learner_id = state["request"].learner_id
        logger.info("uc05.regenerate_plan learner=%s attempt=%d", learner_id, state["attempt"])
        last_error = state["errors"][-1] if state["errors"] else "Unknown error"
        # Identical prefix to the generate call (cache hit), then the failed output
        # and ONLY the latest problems (older attempts add noise, not signal).
        messages = _base_messages(state)
        messages.append({"role": "assistant", "content": state["raw_llm_output"]})
        messages.append({
            "role": "user",
            "content": (
                f"Your previous plan was rejected:\n{last_error}\n\n"
                "If the priority ratio is too low, REPLACE enough non-priority activities with "
                "genuine activities for the specified top-3 weaknesses; do not merely add "
                "unrelated keys. Aim for at least 4 priority activities per other activity "
                "in each week, while preserving coverage of all required weaknesses. "
                "Fix ALL of the problems above and return the complete corrected plan "
                "as ONLY a valid JSON object matching the schema above. "
                "No markdown fences, no explanation outside the JSON."
            ),
        })
        result = llm.chat(
            operation="uc05.study_planner.regenerate",
            messages=messages,
            user_id=learner_id,
            temperature=0.1,
            use_cache=False,
            prompt_cache=True,
        )
        return {**state, "raw_llm_output": result.content, "attempt": state["attempt"] + 1}

    return regenerate_plan


def _route_after_validate(state: PlannerState) -> str:
    """Retry only while there is no valid plan and attempts remain."""
    if state["plan"] is None and state["attempt"] < _MAX_ATTEMPTS:
        logger.info(
            "uc05.routing -> regenerate (attempt=%d, failed_attempts=%d)",
            state["attempt"], len(state["errors"]),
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
        plan = agent.plan(request)                 # pure generation, nothing saved
        saved = agent.plan_for_learner("learner")  # load -> generate -> save
    """

    def __init__(
        self,
        settings: Settings,
        repository: PostgresStudyPlannerRepository | None = None,
        *,
        llm: LLMClient | None = None,
        export_service: ExportServiceLike | None = None,
    ) -> None:
        if repository is None and not settings.database_url:
            raise ValueError("DATABASE_URL is required to run UC-05")
        self._settings = settings
        self._owns_db = repository is None     # real deployment (not an injected test double)
        self._llm = llm or LLMClient(settings)
        self._repository = repository or PostgresStudyPlannerRepository(settings.database_url or "")
        self._tools = StudyPlannerTools(self._repository, export_service)
        self._generation_skill = StudyPlanGenerationSkill(self._tools, self.plan)
        self._replanning_skill = PlanReplanningSkill()
        self._memory_update_skill = MemoryUpdateSkill(self._tools)
        self._graph = self._build_graph()

    @property
    def tools(self) -> StudyPlannerTools:
        return self._tools

    @property
    def generation_skill(self) -> StudyPlanGenerationSkill:
        return self._generation_skill

    @property
    def replanning_skill(self) -> PlanReplanningSkill:
        return self._replanning_skill

    @property
    def memory_update_skill(self) -> MemoryUpdateSkill:
        return self._memory_update_skill

    def _build_graph(self):
        builder: StateGraph = StateGraph(PlannerState)
        builder.add_node("generate_plan", _make_generate_node(self._llm))
        builder.add_node("validate_plan", _validate_node)
        builder.add_node("regenerate_plan", _make_regenerate_node(self._llm))

        builder.set_entry_point("generate_plan")
        builder.add_edge("generate_plan", "validate_plan")
        builder.add_conditional_edges(
            "validate_plan",
            _route_after_validate,
            {"regenerate_plan": "regenerate_plan", END: END},
        )
        builder.add_edge("regenerate_plan", "validate_plan")
        return builder.compile()

    def plan(
        self, request: StudyPlanRequest, extra_instructions: str | None = None
    ) -> StudyPlan:
        """Generate a personalised study plan for *request* (not saved).

        Raises:
            ValueError: every day is a rest day, so nothing can be scheduled.
            RuntimeError: the LLM produced no valid plan within the allowed attempts.
        """
        capacity = compute_capacity(request.goal)
        if not capacity.usable_days:
            raise ValueError("Every day is a rest day; no study days available.")
        fitted, _report = fit_context(request)

        initial_state: PlannerState = {
            "request": fitted,
            "capacity": capacity,
            "extra_instructions": extra_instructions,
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
        """Load persistent learner history, generate a plan and save it.

        Runs through the skill/tool layer: get_learner_context -> compute capacity ->
        generate (this agent) -> check_plan_constraints -> save_plan. The saved plan is only a
        PROPOSAL: it is applied when the learner accepts it (``create_approval_workflow``).
        Raises ``LookupError`` if the learner has no goal.
        """
        return self._generation_skill.run(learner_id)

    def create_approval_workflow(self, checkpointer: Any | None = None) -> "PlanApprovalWorkflow":
        """Human-in-the-loop flow: propose -> learner accepts/rejects -> apply (see workflow.py).

        Without an explicit *checkpointer* a deployment (real database) uses the one selected by
        configuration (``CHECKPOINT_BACKEND``); injected test doubles fall back to memory.
        """
        from .workflow import PlanApprovalWorkflow

        if checkpointer is None and self._owns_db:
            from ielts_agent.infrastructure.checkpoints.checkpointing import make_checkpointer   # Postgres by default

            checkpointer = make_checkpointer(self._settings)
        return PlanApprovalWorkflow(self, checkpointer=checkpointer)

    def assess_replan(self, learner_id: str) -> dict[str, Any]:
        """Should the learner's current plan be replaced? (mastery progress, plan age)."""
        ctx = self._tools.get_learner_context(learner_id)
        if ctx["status"] != "ok":
            raise LookupError(ctx["message"])
        return self._replanning_skill.assess(ctx["payload"])
