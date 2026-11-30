"""LangGraph workflow for grading one finished Speaking session.

    START -> grade -> route -+-> teacher_review (interrupt) -> publish -> END
                             +-------------------------------> publish -> END

``grade`` runs both examiners (each one its own tool loop) and reconciles them.
When the two disagree by one band or more, or their evidence fails validation,
``route`` sends the run to ``teacher_review``. That node calls ``interrupt()``:
the graph stops and its state is saved in a database checkpoint. It can wait for
a teacher across server restarts, and ``Command(resume=review)`` continues it
from exactly that point.

The workflow orchestrates and remembers; it does not decide grades itself.
``grader`` and ``resolver`` are injected, so the HTTP layer keeps one place for
grading rules and tests can swap in stubs.
"""

from datetime import datetime, timezone
from pathlib import Path
import sqlite3
import threading
from typing import Any, Callable, TypedDict
from uuid import uuid4

from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt


WORKFLOW_VERSION = "speaking-grading-graph-1.0"


class GradingState(TypedDict, total=False):
    session: dict[str, Any]
    answers: list[dict[str, Any]]
    result: dict[str, Any]
    assessment: dict[str, Any]
    review: dict[str, Any] | None
    events: list[dict[str, Any]]


def _now():
    return datetime.now(timezone.utc).isoformat()


def _event(state, node, **detail):
    return [*(state.get("events") or []), {"node": node, "at": _now(), **detail}]


def needs_teacher(result):
    """A run goes to a teacher only when it is a real disagreement, not an outage."""
    return (result.get("assessment", {}).get("status") == "pending_teacher"
            and bool(result.get("graders")) and not result.get("retryable"))


def build_graph(grader: Callable, resolver: Callable, checkpointer=None):
    def grade(state: GradingState):
        result = grader(state["session"], state["answers"])
        compression = result.get("context_compression") or {}
        return {"result": result, "assessment": result["assessment"],
                "events": _event(state, "grade", status=result["assessment"].get("status"),
                                 graders=len(result.get("graders") or []),
                                 context_tokens_before=compression.get("tokens_before"),
                                 context_tokens_after=compression.get("tokens_after"))}

    def route(state: GradingState):
        return "teacher_review" if needs_teacher(state["result"]) else "publish"

    def teacher_review(state: GradingState):
        assessment = state["assessment"]
        criteria = [{"criterion": row["criterion"], "grader_bands": row.get("grader_bands")}
                    for row in assessment.get("criteria", [])]
        # Everything before this line re-runs on resume, so it must stay pure.
        review = interrupt({"session_id": state["session"].get("session_id"),
                            "run_id": assessment.get("run_id"),
                            "reasons": assessment.get("grading_errors", []), "criteria": criteria})
        resolved = resolver(assessment, review)
        return {"review": review, "assessment": resolved,
                "events": _event(state, "teacher_review", action=review.get("action"),
                                 teacher_id=review.get("teacher_id"))}

    def publish(state: GradingState):
        return {"events": _event(state, "publish", status=state["assessment"].get("status"))}

    graph = StateGraph(GradingState)
    graph.add_node("grade", grade)
    graph.add_node("teacher_review", teacher_review)
    graph.add_node("publish", publish)
    graph.add_edge(START, "grade")
    graph.add_conditional_edges("grade", route, ["teacher_review", "publish"])
    graph.add_edge("teacher_review", "publish")
    graph.add_edge("publish", END)
    return graph.compile(checkpointer=checkpointer)


class GradingWorkflow:
    """Compiled graph plus its SQLite checkpointer, one per database file."""

    def __init__(self, path: Path, grader: Callable, resolver: Callable):
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.path = Path(path)
        # FastAPI runs sync routes in a thread pool; SqliteSaver serializes access
        # to the shared connection with its own lock.
        self.conn = sqlite3.connect(str(path), check_same_thread=False)
        self.graph = build_graph(grader, resolver, SqliteSaver(self.conn))

    def close(self):
        self.conn.close()

    @staticmethod
    def config(thread_id):
        return {"configurable": {"thread_id": thread_id}}

    def _summary(self, thread_id, values):
        snapshot = self.graph.get_state(self.config(thread_id))
        waiting = [i.value for task in snapshot.tasks for i in task.interrupts]
        return {"version": WORKFLOW_VERSION, "thread_id": thread_id,
                "status": "awaiting_teacher" if waiting else "completed",
                "next": list(snapshot.next), "interrupt": waiting[0] if waiting else None,
                "events": values.get("events", [])}

    def start(self, session_id, session, answers):
        """Run a new grading thread. Every run, including a regrade, gets its own."""
        thread_id = f"speaking-grading:{session_id}:{uuid4().hex}"
        values = self.graph.invoke({"session": session, "answers": answers, "events": []},
                                   self.config(thread_id))
        return values["result"], self._summary(thread_id, values)

    def pending(self, thread_id):
        if not thread_id:
            return False
        snapshot = self.graph.get_state(self.config(thread_id))
        return any(task.interrupts for task in snapshot.tasks)

    def resume(self, thread_id, review):
        values = self.graph.invoke(Command(resume=review), self.config(thread_id))
        return values["assessment"], self._summary(thread_id, values)

    def inspect(self, thread_id):
        snapshot = self.graph.get_state(self.config(thread_id))
        if not snapshot.values:
            return None
        history = [{"checkpoint_id": s.config["configurable"]["checkpoint_id"], "next": list(s.next),
                    "step": s.metadata.get("step"), "source": s.metadata.get("source")}
                   for s in self.graph.get_state_history(self.config(thread_id))]
        return {**self._summary(thread_id, snapshot.values), "checkpoints": list(reversed(history))}


_WORKFLOWS: dict[str | tuple, GradingWorkflow] = {}
_LOCK = threading.Lock()


class PostgresGradingWorkflow(GradingWorkflow):
    """Persistent LangGraph checkpoints in the shared PostgreSQL database.

    Numbered application migrations install PostgresSaver's tables. Never run
    saver.setup() here: request handling must not perform schema migrations.
    """

    def __init__(self, database_url, schema, grader, resolver):
        import psycopg
        from psycopg import sql
        from psycopg.rows import dict_row
        from langgraph.checkpoint.postgres import PostgresSaver

        self.conn = psycopg.connect(database_url, autocommit=True,
                                    prepare_threshold=0, row_factory=dict_row)
        try:
            self.conn.execute(sql.SQL("SET search_path TO {}, public").format(sql.Identifier(schema)))
            self.graph = build_graph(grader, resolver, PostgresSaver(self.conn))
        except Exception:
            self.conn.close()
            raise


def workflow_for(path, grader, resolver):
    key = path if isinstance(path, tuple) else str(path)
    with _LOCK:
        if key not in _WORKFLOWS:
            _WORKFLOWS[key] = (PostgresGradingWorkflow(path[0], path[1], grader, resolver)
                               if isinstance(path, tuple) else GradingWorkflow(path, grader, resolver))
        return _WORKFLOWS[key]


def close_workflow(target):
    key = target if isinstance(target, tuple) else str(target)
    with _LOCK:
        workflow = _WORKFLOWS.pop(key, None)
    if workflow is not None:
        workflow.close()
