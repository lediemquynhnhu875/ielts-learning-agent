"""UC-05 human-in-the-loop workflow: the learner confirms a new plan before it applies.

Flow (same pattern as the UC-06 review agent)::

    propose ─▶ await_decision (interrupt) ─▶ apply ─▶ END

* ``propose``         generate a plan (skill + LLM + validators) and save it as a PROPOSAL.
                      The learner's active plan is not touched.
* ``await_decision``  ``interrupt()`` pauses the graph until the learner decides.
* ``apply``           ``accept_plan`` (proposal becomes active, the old plan is superseded) or
                      ``reject_plan`` (reason stored, the old plan stays active).

The interrupt lives in its own node because LangGraph re-runs a node from its start on
resume; keeping the LLM call and the writes in other nodes avoids repeating them.
The checkpointer comes from configuration (``ielts_agent.infrastructure.checkpoints.checkpointing.make_checkpointer``:
Postgres by default). With the in-memory fallback a paused session is lost on restart, but the
proposal itself is already stored in ``study_plan`` with status ``proposed`` together with its
``review_thread_id``. If the thread is gone, ``decide_by_plan`` decides directly by ``plan_id``.
"""
from __future__ import annotations

import logging
import uuid
from typing import TYPE_CHECKING, Any, TypedDict

from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, StateGraph
from langgraph.types import Command, interrupt

from .models import StudyPlan, WeaknessObservation

if TYPE_CHECKING:
    from .agent import StudyPlannerAgent

logger = logging.getLogger(__name__)


class ApprovalState(TypedDict):
    learner_id: str
    extra_instructions: str | None
    observations: list[dict]
    clear_skills: list[str]
    plan: dict | None        # JSON-safe view of the proposal shown to the learner
    plan_id: str | None
    decision: dict | None    # {"accept": bool, "reason": str}
    result: dict | None


def plan_view(plan: StudyPlan, metrics: dict[str, Any] | None = None) -> dict[str, Any]:
    """What the learner sees when asked to confirm a plan."""
    return {
        "plan_id": plan.id,
        "version": plan.version,
        "status": plan.status.value,
        "rationale": plan.rationale,
        "total_minutes": sum(i.duration_min for i in plan.items),
        "metrics": metrics or {},
        "items": [
            {"week": i.week, "day": i.day, "skill": i.skill, "activity": i.activity,
             "duration_min": i.duration_min}
            for i in plan.items
        ],
    }


def _merge_memory(agent: "StudyPlannerAgent"):  # noqa: ANN202
    def node(state: ApprovalState) -> dict[str, Any]:
        observations = [WeaknessObservation.model_validate(item) for item in state["observations"]]
        result = agent.memory_update_skill.apply(state["learner_id"], observations)
        if result["status"] != "ok":
            raise ValueError(result.get("message", "Could not update learner memory"))
        observed_by_skill: dict[str, set[str]] = {}
        for observation in observations:
            observed_by_skill.setdefault(observation.skill, set()).add(observation.weakness_key)
        for skill in state["clear_skills"]:
            if skill not in observed_by_skill:
                agent.tools.memory_record_clear_session(state["learner_id"], skill, set())
        return {}
    return node


def _propose(agent: "StudyPlannerAgent"):  # noqa: ANN202
    def node(state: ApprovalState) -> dict[str, Any]:
        tools = agent.tools
        ctx = tools.get_learner_context(state["learner_id"])
        if ctx["status"] != "ok":
            raise LookupError(ctx["message"])
        request = ctx["payload"]
        plan = agent.generation_skill.generate(
            request, extra_instructions=state["extra_instructions"]
        )
        saved = tools.save_plan(plan)
        if saved["status"] != "ok":
            raise RuntimeError(saved["message"])
        proposal: StudyPlan = saved["payload"]
        metrics = tools.plan_metrics(proposal, request).get("data", {})
        logger.info("uc05.workflow proposed learner=%s plan=%s", state["learner_id"], proposal.id)
        return {"plan": plan_view(proposal, metrics), "plan_id": proposal.id}

    return node


def _await_decision(state: ApprovalState) -> dict[str, Any]:
    decision = interrupt({
        "type": "plan_confirmation_required",
        "plan_id": state["plan_id"],
        "plan": state["plan"],
    })
    return {"decision": dict(decision)}


def _apply(agent: "StudyPlannerAgent"):  # noqa: ANN202
    def node(state: ApprovalState) -> dict[str, Any]:
        decision = state["decision"] or {}
        learner_id, plan_id = state["learner_id"], state["plan_id"]
        if decision.get("accept"):
            outcome, res = "accepted", agent.tools.accept_plan(learner_id, plan_id)
        else:
            outcome = "rejected"
            res = agent.tools.reject_plan(learner_id, plan_id, decision.get("reason", ""))
        if res["status"] != "ok":
            return {"result": {"status": "error", "code": res.get("code"), "message": res["message"]}}
        data = dict(res["data"])
        return {"result": {**data, "status": outcome, "plan_status": data["status"]}}

    return node


class PlanApprovalWorkflow:
    """Propose a plan, wait for the learner, then accept or reject it.

    Usage::

        workflow = agent.create_approval_workflow()
        turn = workflow.start("learner-1")            # status == "awaiting_decision"
        turn = workflow.decide(turn["thread_id"], "learner-1", accept=True)
        # or: workflow.decide(thread_id, "learner-1", accept=False, reason="too many hours")
    """

    def __init__(self, agent: "StudyPlannerAgent", *, checkpointer: Any | None = None) -> None:
        self._agent = agent
        self._checkpointer = checkpointer or MemorySaver()
        self._graph = self._build_graph()

    def _build_graph(self):
        g: StateGraph = StateGraph(ApprovalState)
        g.add_node("merge_memory", _merge_memory(self._agent))
        g.add_node("propose", _propose(self._agent))
        g.add_node("await_decision", _await_decision)
        g.add_node("apply", _apply(self._agent))
        g.set_entry_point("merge_memory")
        g.add_edge("merge_memory", "propose")
        g.add_edge("propose", "await_decision")
        g.add_edge("await_decision", "apply")
        g.add_edge("apply", END)
        return g.compile(checkpointer=self._checkpointer)

    @staticmethod
    def _config(thread_id: str) -> dict[str, Any]:
        return {"configurable": {"thread_id": thread_id}}

    def _turn(self, thread_id: str) -> dict[str, Any]:
        snapshot = self._graph.get_state(self._config(thread_id))
        values = snapshot.values
        plan_id = values.get("plan_id")
        if snapshot.next:
            return {"thread_id": thread_id, "plan_id": plan_id, "status": "awaiting_decision",
                    "plan": values.get("plan")}
        result = values.get("result") or {}
        return {"thread_id": thread_id, "plan_id": plan_id, "status": result.get("status", "error"),
                "plan": values.get("plan"), "result": result}

    def start(
        self, learner_id: str, extra_instructions: str | None = None,
        *, observations: list[WeaknessObservation | dict[str, Any]] | None = None,
        clear_skills: list[str] | None = None,
    ) -> dict[str, Any]:
        """Generate and store a proposal, then wait for the learner's decision.

        Raises:
            LookupError: the learner has no goal.
            RuntimeError: no valid plan could be generated.
        """
        thread_id = str(uuid.uuid4())
        initial: ApprovalState = {
            "learner_id": learner_id, "extra_instructions": extra_instructions,
            "observations": [
                item.model_dump() if isinstance(item, WeaknessObservation) else item
                for item in (observations or [])
            ],
            "clear_skills": list(clear_skills or []),
            "plan": None, "plan_id": None, "decision": None, "result": None,
        }
        self._graph.invoke(initial, self._config(thread_id))
        turn = self._turn(thread_id)
        if turn["plan_id"]:
            # Store the thread on the proposal so a UI can find and resume it later.
            self._agent.tools.link_review_thread(turn["plan_id"], thread_id)
        return turn

    def decide(
        self, thread_id: str, learner_id: str, *, accept: bool, reason: str | None = None
    ) -> dict[str, Any]:
        """Resume with the learner's decision.

        Raises:
            KeyError: unknown *thread_id*.
            PermissionError: the proposal belongs to another learner.
            ValueError: already decided, or a rejection without a reason (still pending).
        """
        snapshot = self._graph.get_state(self._config(thread_id))
        if not snapshot.values:
            raise KeyError(f"Unknown session '{thread_id}'")
        if snapshot.values.get("learner_id") != learner_id:
            raise PermissionError("This proposal belongs to a different learner")
        if not snapshot.next:
            raise ValueError("This proposal was already decided")
        if not accept and not (reason or "").strip():
            raise ValueError("A reason is required to reject a plan")
        self._graph.invoke(
            Command(resume={"accept": bool(accept), "reason": (reason or "").strip()}),
            self._config(thread_id),
        )
        return self._turn(thread_id)

    # ------------------------------------------------------------------
    # Recovery: find pending proposals and decide without a thread_id
    # ------------------------------------------------------------------

    def pending(self, learner_id: str) -> list[dict[str, Any]]:
        """Proposals waiting for this learner, each with its ``thread_id`` (may be ``None``)."""
        res = self._agent.tools.get_pending_plans(learner_id)
        return [{**plan_view(p), "thread_id": p.review_thread_id} for p in res.get("payload", [])]

    def decide_by_plan(
        self, learner_id: str, plan_id: str, *, accept: bool, reason: str | None = None
    ) -> dict[str, Any]:
        """Rescue path when the ``thread_id`` is lost: accept/reject the stored proposal directly.

        The paused session (if it still exists) becomes harmless: deciding it later reports an
        ``invalid_state`` error because the plan is no longer ``proposed``.

        Raises:
            ValueError: a rejection without a reason.
        """
        if not accept and not (reason or "").strip():
            raise ValueError("A reason is required to reject a plan")
        tools = self._agent.tools
        if accept:
            outcome, res = "accepted", tools.accept_plan(learner_id, plan_id)
        else:
            outcome, res = "rejected", tools.reject_plan(learner_id, plan_id, reason or "")
        if res["status"] != "ok":
            return {"status": "error", "plan_id": plan_id, "code": res.get("code"),
                    "message": res["message"]}
        data = dict(res["data"])
        return {"status": outcome, "plan_id": plan_id, "result": {**data, "status": outcome,
                                                                    "plan_status": data["status"]}}
