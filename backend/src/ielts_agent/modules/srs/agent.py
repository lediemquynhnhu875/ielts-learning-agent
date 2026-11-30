"""UC-06 SRS Vocabulary Review Agent — interactive LangGraph implementation.

Flow (human-in-the-loop, one card at a time)::

    start_session ─▶ ask_card ─▶ await_answer ─▶ grade_answer ─┬─▶ ask_card
          │                       (interrupt)                  └─▶ show_schedule ─▶ END
          └─(no due cards)───────────────────────────────────────▶ show_schedule

* ``ask_card``      LLM writes ONE question (tight prompt + post-processing).
* ``await_answer``  ``interrupt()`` pauses the graph until the learner answers.
* ``grade_answer``  LLM scores the answer 0-5 (heuristic fallback), then the
  ``record_review`` tool applies SM-2.

The interrupt lives in its own node because LangGraph re-runs a node from its
start on resume; keeping LLM calls and writes in other nodes avoids repeats.
The checkpointer is chosen by configuration (``ielts_agent.infrastructure.checkpoints.checkpointing``: ``CHECKPOINT_BACKEND``,
Postgres by default) so a paused session survives a restart; ``thread_id`` is returned in every
turn for the client to keep. ``MemorySaver`` is only the fallback for injected test doubles.
"""
from __future__ import annotations

import logging
import operator
import random
import uuid
from datetime import date
from typing import Annotated, Any, TypedDict

from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, StateGraph
from langgraph.types import Command, interrupt

from ielts_agent.infrastructure.checkpoints.checkpointing import make_checkpointer
from ielts_agent.infrastructure.llm.config import Settings
from ielts_agent.infrastructure.llm.llm import LLMClient
from ielts_agent.modules.study_planner.db.repositories import PostgresSRSCardStore

from .models import CardGenerationRequest
from .quiz import (
    MAX_ANSWER_CHARS,
    SKIP_ANSWERS,
    build_grade_messages,
    build_quiz_messages,
    clean_quiz_question,
    fallback_question,
    heuristic_grade,
    grade_fill_word,
    parse_grade,
)
from .skills import SRSReviewSkill, VocabularyCardGenerationSkill
from .store import SRSCardRepository
from .tools import SRSTools

logger = logging.getLogger(__name__)


class SRSAgentState(TypedDict):
    """State persisted by the checkpointer between answers."""

    learner_id: str
    selected_card_ids: list[str] | None
    review_mode: str
    choices: list[str]
    cards: list[dict]
    index: int
    current_question: str
    user_answer: str
    last_feedback: dict | None
    messages: Annotated[list[dict], operator.add]
    tool_calls: Annotated[list[dict], operator.add]
    skill_calls: Annotated[list[dict], operator.add]
    reviews: Annotated[list[dict], operator.add]
    session_complete: bool
    error: str | None


# ---------------------------------------------------------------------------
# Nodes
# ---------------------------------------------------------------------------

def _start_session(review_skill: SRSReviewSkill):
    def node(state: SRSAgentState) -> dict[str, Any]:
        learner_id = state["learner_id"]
        logger.info("SRSAgent: start_session learner=%s", learner_id)
        result = review_skill.open_session(learner_id)
        cards = result.get("cards", [])
        selected = state.get("selected_card_ids")
        if selected is not None:
            allowed = set(selected)
            cards = [card for card in cards if card["id"] in allowed]
        due_count = len(cards)
        session_date = result.get("session_date", str(date.today()))
        if due_count == 0:
            intro = (f"📚 SRS Review — {session_date}\n\nGreat news! You have **no cards due** "
                     "for review today. Keep it up! 🎉")
        else:
            intro = (f"📚 SRS Review — {session_date}\n\nYou have **{due_count} card(s)** due for "
                     "review today. Answer each question in your own words, or type `skip`.")
        return {
            "cards": cards, "index": 0,
            "messages": [{"role": "assistant", "content": intro}],
            "skill_calls": [{"skill": review_skill.name, "action": "open_session", "learner_id": learner_id}],
            "tool_calls": [{"tool": "get_due_cards", "due_count": due_count}],
        }
    return node


def _route_after_start(state: SRSAgentState) -> str:
    return "ask_card" if state["cards"] else "show_schedule"


def _ask_card(llm: LLMClient, store: SRSCardRepository):
    def node(state: SRSAgentState) -> dict[str, Any]:
        card = state["cards"][state["index"]]
        mode = state.get("review_mode", "recall")
        if mode == "flashcard":
            return {"current_question": card["word"], "choices": []}
        if mode == "fill_word":
            return {"current_question": f"Viết từ hoặc cụm từ tiếng Anh có nghĩa: {card['meaning']}", "choices": []}
        if mode == "multiple_choice":
            distractors = list(dict.fromkeys(c.meaning for c in store.get_all_cards(state["learner_id"])
                                             if c.id != card["id"] and c.meaning.strip()
                                             and c.meaning.casefold().strip() != card["meaning"].casefold().strip()))
            choices = [card["meaning"], *random.sample(distractors, min(3, len(distractors)))]
            random.shuffle(choices)
            return {"current_question": f"Chọn nghĩa đúng của ‘{card['word']}’", "choices": choices}
        try:
            result = llm.chat(
                operation="uc06_quiz_prompt",
                messages=build_quiz_messages(card),  # type: ignore[arg-type]
                user_id=state["learner_id"],
                metadata={"card_id": card["id"]},
                temperature=0.4,
                max_tokens=100,
            )
            question = clean_quiz_question(result.content, card["word"])
        except Exception as exc:  # noqa: BLE001
            logger.warning("SRSAgent: quiz generation failed for card %s: %s", card["id"], exc)
            question = fallback_question(card["word"])
        return {
            "current_question": question,
            "messages": [{"role": "assistant", "content": question, "card_id": card["id"]}],
        }
    return node


def _await_answer(state: SRSAgentState) -> dict[str, Any]:
    card = state["cards"][state["index"]]
    answer = interrupt({
        "type": "answer_required",
        "card_id": card["id"],
        "question": state["current_question"],
        "progress": {"current": state["index"] + 1, "total": len(state["cards"])},
    })
    return {"user_answer": str(answer or "")}


def _grade_answer(review_skill: SRSReviewSkill, llm: LLMClient):
    def node(state: SRSAgentState) -> dict[str, Any]:
        learner_id = state["learner_id"]
        card = state["cards"][state["index"]]
        answer = state["user_answer"].strip()[:MAX_ANSWER_CHARS]

        if answer.lower() in SKIP_ANSWERS:
            quality, feedback = 0, f"{card['word']}: {card.get('meaning', '')}"[:300]
        elif state.get("review_mode") == "flashcard":
            quality = int(answer.removeprefix("rating:"))
            feedback = f"Tự đánh giá: {card['word']} — {card.get('meaning', '')}"
        elif state.get("review_mode") == "multiple_choice":
            index = int(answer.removeprefix("choice:"))
            correct = state["choices"][index] == card["meaning"]
            quality = 5 if correct else 1
            feedback = ("Chính xác! " if correct else "Chưa đúng. ") + f"{card['word']}: {card['meaning']}"
        elif state.get("review_mode") == "fill_word":
            quality, feedback = grade_fill_word(answer, card)
        else:
            graded = None
            try:
                result = llm.chat(
                    operation="uc06_grade_answer",
                    messages=build_grade_messages(card, state["current_question"], answer),  # type: ignore[arg-type]
                    user_id=learner_id,
                    metadata={"card_id": card["id"]},
                    temperature=0.0,
                    max_tokens=150,
                    use_cache=False,
                )
                graded = parse_grade(result.content)
            except Exception as exc:  # noqa: BLE001
                logger.warning("SRSAgent: grading failed for card %s: %s", card["id"], exc)
            quality, feedback = graded or heuristic_grade(answer, card)

        review = review_skill.review_card(learner_id, card["id"], quality)
        ok = review.get("status") == "ok"
        last = {
            "card_id": card["id"], "word": card["word"], "quality": quality, "feedback": feedback,
            "next_due": review.get("next_due"), "interval_days": review.get("interval_days"),
            "recorded": ok,
        }
        if state.get("review_mode") == "fill_word":
            last["answer"] = answer
            last["outcome"] = ("skipped" if answer.lower() in SKIP_ANSWERS else
                               "correct" if quality == 5 else
                               "typo" if quality == 3 else "incorrect")
        text = f"{'✅' if quality >= 3 else '🔁'} {feedback}"
        if ok:
            text += f" (score {quality}/5 — next review in {review['interval_days']} day(s))"
        else:
            text += f" (could not save review: {review.get('message')})"
        return {
            "last_feedback": last, "index": state["index"] + 1,
            "messages": [{"role": "assistant", "content": text}],
            "skill_calls": [{"skill": review_skill.name, "action": "review_card",
                             "card_id": card["id"], "quality": quality}],
            "tool_calls": [{"tool": "record_review", "status": review.get("status")}],
            "reviews": [last],
        }
    return node


def _route_after_grade(state: SRSAgentState) -> str:
    return "ask_card" if state["index"] < len(state["cards"]) else "show_schedule"


def _show_schedule(review_skill: SRSReviewSkill):
    def node(state: SRSAgentState) -> dict[str, Any]:
        learner_id = state["learner_id"]
        result = review_skill.schedule(learner_id)
        schedule = result.get("schedule", [])
        if not schedule:
            msg = "📅 No upcoming reviews scheduled yet."
        else:
            lines = ["📅 **Upcoming Review Schedule:**\n"]
            lines += [f"- **{i['word']}** — due {i['next_due']} (interval: {i['interval_days']} day(s))"
                      for i in schedule]
            msg = "\n".join(lines)
        return {
            "messages": [{"role": "assistant", "content": msg}],
            "skill_calls": [{"skill": review_skill.name, "action": "schedule", "learner_id": learner_id}],
            "tool_calls": [{"tool": "get_review_schedule", "count": len(schedule)}],
            "session_complete": True,
        }
    return node


# ---------------------------------------------------------------------------
# Agent class
# ---------------------------------------------------------------------------

class SRSAgent:
    """UC-06 interactive spaced-repetition review agent.

    Usage::

        turn = agent.start_session("learner-1")          # status == "awaiting_answer"
        turn = agent.submit_answer(turn["thread_id"], "learner-1", "to reduce harm")
        # ... until turn["status"] == "complete"
    """

    def __init__(
        self,
        settings: Settings,
        store: SRSCardRepository | None = None,
        *,
        llm: LLMClient | None = None,
        checkpointer: Any | None = None,
    ) -> None:
        if store is None and not settings.database_url:
            raise ValueError("DATABASE_URL is required to run UC-06")
        self._store: SRSCardRepository = store or PostgresSRSCardStore(settings.database_url or "")
        self._llm = llm or LLMClient(settings)
        self._tools = SRSTools(self._store, self._llm)
        self._review_skill = SRSReviewSkill(self._tools)
        self._generation_skill = VocabularyCardGenerationSkill(self._tools)
        if checkpointer is None:
            # Real deployment: backend chosen by configuration (Postgres by default).
            # Injected test doubles keep the in-memory checkpointer.
            checkpointer = make_checkpointer(settings) if store is None else MemorySaver()
        self._checkpointer = checkpointer
        self._graph = self._build_graph()

    @property
    def store(self) -> SRSCardRepository:
        return self._store

    @property
    def tools(self) -> SRSTools:
        return self._tools

    @property
    def card_generation_skill(self) -> VocabularyCardGenerationSkill:
        return self._generation_skill

    def _build_graph(self):
        g: StateGraph = StateGraph(SRSAgentState)
        g.add_node("start_session", _start_session(self._review_skill))
        g.add_node("ask_card", _ask_card(self._llm, self._store))
        g.add_node("await_answer", _await_answer)
        g.add_node("grade_answer", _grade_answer(self._review_skill, self._llm))
        g.add_node("show_schedule", _show_schedule(self._review_skill))

        g.set_entry_point("start_session")
        g.add_conditional_edges("start_session", _route_after_start,
                                {"ask_card": "ask_card", "show_schedule": "show_schedule"})
        g.add_edge("ask_card", "await_answer")
        g.add_edge("await_answer", "grade_answer")
        g.add_conditional_edges("grade_answer", _route_after_grade,
                                {"ask_card": "ask_card", "show_schedule": "show_schedule"})
        g.add_edge("show_schedule", END)
        return g.compile(checkpointer=self._checkpointer)

    # ------------------------------------------------------------------ API
    @staticmethod
    def _config(thread_id: str) -> dict[str, Any]:
        return {"configurable": {"thread_id": thread_id}}

    def _turn(self, thread_id: str) -> dict[str, Any]:
        snapshot = self._graph.get_state(self._config(thread_id))
        values = snapshot.values
        awaiting = bool(snapshot.next)
        turn: dict[str, Any] = {
            "thread_id": thread_id,
            "status": "awaiting_answer" if awaiting else "complete",
            "feedback": values.get("last_feedback"),
            "messages": values.get("messages", []),
        }
        if awaiting:
            card = values["cards"][values["index"]]
            turn.update(
                card_id=card["id"], question=values["current_question"],
                progress={"current": values["index"] + 1, "total": len(values["cards"])},
                mode=values.get("review_mode", "recall"),
            )
            if values.get("review_mode") == "flashcard":
                turn["flashcard"] = {k: card.get(k, "") for k in ("word", "meaning", "collocation", "example")}
            elif values.get("review_mode") == "multiple_choice":
                turn["choices"] = values.get("choices", [])
        else:
            reviews = values.get("reviews", [])
            turn["summary"] = {
                "reviewed": len(reviews),
                "average_quality": round(sum(r["quality"] for r in reviews) / len(reviews), 2) if reviews else None,
                "correct": sum(r["quality"] >= 3 for r in reviews),
                "incorrect": sum(r["quality"] < 3 for r in reviews),
                "difficult": [{"word": r["word"], "quality": r["quality"]}
                              for r in reviews if r["quality"] < 3],
            }
            if values.get("review_mode") == "fill_word":
                turn["summary"]["fill_results"] = [
                    {"card_id": r["card_id"], "word": r["word"], "answer": r.get("answer"),
                     "outcome": r.get("outcome") or ("skipped" if r["quality"] == 0 else
                                                        "correct" if r["quality"] == 5 else
                                                        "typo" if r["quality"] == 3 else "incorrect"),
                     "recorded": r.get("recorded", False)}
                    for r in reviews
                ]
        return turn

    def start_session(self, learner_id: str, *, card_ids: list[str] | None = None, mode: str = "recall") -> dict[str, Any]:
        """Open a session; returns the first question (or ``complete`` if nothing is due)."""
        thread_id = str(uuid.uuid4())
        if mode not in {"recall", "flashcard", "multiple_choice", "fill_word"}:
            raise ValueError("Unknown review mode")
        if mode == "multiple_choice" and len({c.meaning.strip().casefold() for c in self._store.get_all_cards(learner_id) if c.meaning.strip()}) < 2:
            raise ValueError("Cần ít nhất hai thẻ có nghĩa khác nhau để ôn trắc nghiệm.")
        initial: SRSAgentState = {
            "learner_id": learner_id, "selected_card_ids": card_ids, "review_mode": mode, "choices": [], "cards": [], "index": 0, "current_question": "",
            "user_answer": "", "last_feedback": None, "messages": [], "tool_calls": [],
            "skill_calls": [], "reviews": [], "session_complete": False, "error": None,
        }
        logger.info("SRSAgent.start_session learner=%s thread=%s", learner_id, thread_id)
        self._graph.invoke(initial, self._config(thread_id))
        return self._turn(thread_id)

    def submit_answer(self, thread_id: str, learner_id: str, answer: str) -> dict[str, Any]:
        """Resume the paused session with the learner's answer to the current card.

        Raises:
            KeyError: unknown *thread_id*.
            PermissionError: the session belongs to another learner.
            ValueError: the session is already complete.
        """
        snapshot = self._graph.get_state(self._config(thread_id))
        if not snapshot.values:
            raise KeyError(f"Unknown session '{thread_id}'")
        if snapshot.values.get("learner_id") != learner_id:
            raise PermissionError("This session belongs to a different learner")
        if not snapshot.next:
            raise ValueError("Session is already complete")
        mode = snapshot.values.get("review_mode", "recall")
        answer = str(answer)
        if answer.strip().lower() not in SKIP_ANSWERS:
            if mode == "fill_word" and not answer.strip():
                raise ValueError("Hãy nhập đáp án hoặc bỏ qua thẻ.")
            if mode == "flashcard" and answer not in {"rating:0", "rating:3", "rating:4", "rating:5"}:
                raise ValueError("Hãy chọn mức độ ghi nhớ.")
            if mode == "multiple_choice":
                choices = snapshot.values.get("choices", [])
                if not answer.startswith("choice:") or not answer[7:].isdigit() or int(answer[7:]) >= len(choices):
                    raise ValueError("Hãy chọn một đáp án hợp lệ.")
        self._graph.invoke(Command(resume=str(answer)[:MAX_ANSWER_CHARS]), self._config(thread_id))
        return self._turn(thread_id)
