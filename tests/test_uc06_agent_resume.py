"""UC-06 review agent: pause on each question, resume with the answer, survive a restart."""
from __future__ import annotations

import os
import re
import sqlite3
import uuid
from datetime import date, timedelta
from types import SimpleNamespace

import pytest

from app.agents.uc06_srs.agent import SRSAgent
from app.agents.uc06_srs.models import SRSCard
from app.agents.uc06_srs.store import SRSCardStore

SETTINGS = SimpleNamespace(database_url="x")


class FakeLLM:
    def chat(self, *, operation, messages, **_):
        if operation == "uc06_quiz_prompt":
            word = re.search(r"Target word: (.+)", messages[-1]["content"]).group(1)
            return SimpleNamespace(content=f'What does "{word}" mean?')
        return SimpleNamespace(content='{"quality": 4, "feedback": "Good."}')


def store_with_two_due_cards():
    store = SRSCardStore()
    for word in ("mitigate", "allocate"):
        store.add_card(SRSCard(id=str(uuid.uuid4()), learner_id="L", word=word, meaning="m",
                               collocation="c", example=f"We {word} it.",
                               due_date=date.today() - timedelta(days=1)))
    return store


def make_agent(store, checkpointer=None):
    return SRSAgent(SETTINGS, store=store, llm=FakeLLM(), checkpointer=checkpointer)


def due_count(store):
    return len(store.get_due_cards("L"))


def test_pause_and_resume_in_process():
    store = store_with_two_due_cards()
    agent = make_agent(store)
    turn = agent.start_session("L")
    assert turn["status"] == "awaiting_answer" and turn["progress"] == {"current": 1, "total": 2}
    assert due_count(store) == 2                               # nothing reviewed yet

    turn = agent.submit_answer(turn["thread_id"], "L", "to reduce harm")
    assert turn["status"] == "awaiting_answer" and turn["progress"]["current"] == 2
    assert due_count(store) == 1                               # first review already saved

    turn = agent.submit_answer(turn["thread_id"], "L", "to share out")
    assert turn["status"] == "complete" and turn["summary"]["reviewed"] == 2
    assert due_count(store) == 0


def test_flashcard_self_rating_updates_schedule_and_resumes():
    store = store_with_two_due_cards()
    agent = make_agent(store)
    turn = agent.start_session("L", mode="flashcard")
    assert turn["flashcard"]["word"] in {"mitigate", "allocate"}
    with pytest.raises(ValueError):
        agent.submit_answer(turn["thread_id"], "L", "rating:999")
    turn = agent.submit_answer(turn["thread_id"], "L", "rating:4")
    assert turn["feedback"]["quality"] == 4 and turn["progress"]["current"] == 2
    turn = agent.submit_answer(turn["thread_id"], "L", "skip")
    assert turn["summary"]["correct"] == 1 and turn["summary"]["incorrect"] == 1


def test_multiple_choice_grade_uses_actual_answer():
    store = store_with_two_due_cards()
    for card in list(store._cards.values()):
        store._cards[card.id] = card.model_copy(update={"meaning": card.word + " meaning"})
    agent = make_agent(store)
    turn = agent.start_session("L", mode="multiple_choice")
    assert len(turn["choices"]) == 2
    correct = store.get_card(turn["card_id"]).meaning
    wrong = next(i for i, choice in enumerate(turn["choices"]) if choice != correct)
    turn = agent.submit_answer(turn["thread_id"], "L", f"choice:{wrong}")
    assert turn["feedback"]["quality"] == 1


def test_guards():
    agent = make_agent(store_with_two_due_cards())
    turn = agent.start_session("L")
    with pytest.raises(KeyError):
        agent.submit_answer("nope", "L", "x")
    with pytest.raises(PermissionError):
        agent.submit_answer(turn["thread_id"], "OTHER", "x")


def test_memory_saver_session_is_lost_on_restart_but_reviews_are_kept():
    store = store_with_two_due_cards()
    turn = make_agent(store).start_session("L")
    turn2 = make_agent(store).start_session("L")                 # "restart": a new session...
    assert turn2["progress"]["total"] == 2                       # ...over the same due cards
    with pytest.raises(KeyError):
        make_agent(store).submit_answer(turn["thread_id"], "L", "x")


def test_sqlite_checkpointer_resumes_after_restart(tmp_path):
    pytest.importorskip("langgraph.checkpoint.sqlite")
    from langgraph.checkpoint.sqlite import SqliteSaver

    store = store_with_two_due_cards()
    db = tmp_path / "checkpoints.sqlite"
    first = make_agent(store, SqliteSaver(sqlite3.connect(db, check_same_thread=False)))
    turn = first.start_session("L")

    second = make_agent(store, SqliteSaver(sqlite3.connect(db, check_same_thread=False)))
    turn = second.submit_answer(turn["thread_id"], "L", "to reduce harm")
    assert turn["status"] == "awaiting_answer" and turn["progress"]["current"] == 2
    turn = second.submit_answer(turn["thread_id"], "L", "to share out")
    assert turn["status"] == "complete"


@pytest.mark.skipif(not os.environ.get("TEST_DATABASE_URL"), reason="TEST_DATABASE_URL not set")
def test_postgres_checkpointer_resumes_after_restart():
    pytest.importorskip("langgraph.checkpoint.postgres")
    from app.core.checkpointing import make_checkpointer

    url = os.environ["TEST_DATABASE_URL"]
    store = store_with_two_due_cards()
    first = make_agent(store, make_checkpointer(backend="postgres", database_url=url))
    turn = first.start_session("L")

    second = make_agent(store, make_checkpointer(backend="postgres", database_url=url))
    turn = second.submit_answer(turn["thread_id"], "L", "to reduce harm")
    assert turn["status"] == "awaiting_answer" and turn["progress"]["current"] == 2
    assert second.submit_answer(turn["thread_id"], "L", "to share out")["status"] == "complete"
