"""UC-06: duplicate cards, example validator, add_card/stats tools, storage retry."""
from __future__ import annotations

import json
import uuid
from datetime import date, timedelta
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from ielts_agent.modules.srs.models import CardGenerationRequest, SRSCard
from ielts_agent.modules.srs.store import DuplicateCardError, SRSCardStore
from ielts_agent.modules.srs.tools import STORE_RETRIES, SRSTools
from ielts_agent.modules.srs.validators import example_contains_word


def card(word="make", learner="L1", **kw):
    return SRSCard(id=str(uuid.uuid4()), learner_id=learner, word=word, meaning="m",
                   collocation="c", example="e", due_date=kw.pop("due_date", date.today()), **kw)


# ----------------------------- duplicate detection -----------------------------

def test_store_rejects_duplicate_word_per_learner():
    store = SRSCardStore()
    first = card("Undertake")
    store.add_card(first)
    with pytest.raises(DuplicateCardError):
        store.add_card(card("  undertake "))
    store.add_card(card("undertake", learner="L2"))      # other learner is fine
    store.add_card(first)                                 # same id: idempotent
    assert len(store.get_all_cards("L1")) == 1


# ------------------------------- example validator -------------------------------

@pytest.mark.parametrize("example, word", [
    ("She made a difficult decision.", "make a decision"),
    ("Pollution was reduced last year.", "reduce"),
    ("He studies hard every night.", "study"),
    ("Investors prefer stable markets.", "invest"),
    ("The council will allocate funds.", "allocate"),
    ("Governments encourage students to read.", "encourage"),
])
def test_example_contains_word_accepts_variants(example, word):
    assert example_contains_word(example, word)


@pytest.mark.parametrize("example, word", [
    ("Teachers ask many questions.", "encourage"),
    ("I like it very much.", "make a decision"),
    ("", "invest"),
])
def test_example_contains_word_rejects(example, word):
    assert not example_contains_word(example, word)


# ------------------------------------ tools ------------------------------------

def tools(store=None, llm=None, **kw):
    return SRSTools(store or SRSCardStore(), llm or MagicMock(), sleep=lambda _s: None, **kw)


def test_add_card_ok_duplicate_and_invalid_example():
    t = tools()
    ok = t.add_card("L1", "mitigate", "to reduce harm", example="Trees mitigate heat.")
    assert ok["status"] == "ok"
    dup = t.add_card("L1", "Mitigate", "again", example="We must mitigate risk.")
    assert dup["status"] == "error" and dup["code"] == "duplicate_card"
    bad = t.add_card("L1", "allocate", "to share out", example="Nothing relevant here.")
    assert bad["code"] == "invalid_example"
    assert t.add_card("L1", "", "x")["code"] == "invalid_card"


def _llm(*outputs):
    llm = MagicMock()
    llm.chat.side_effect = [SimpleNamespace(content=o) for o in outputs]
    return llm


def _req(n=1):
    return CardGenerationRequest(learner_id="L1", skill="Writing", context="collocations", num_cards=n)


def test_generate_cards_retries_when_example_lacks_word():
    bad = json.dumps({"cards": [{"word": "mitigate", "meaning": "m", "collocation": "c",
                                 "example": "A sentence without it."}]})
    good = json.dumps({"cards": [{"word": "mitigate", "meaning": "m", "collocation": "c",
                                  "example": "Trees mitigate urban heat."}]})
    llm = _llm(bad, good)
    result = tools(llm=llm).generate_cards(_req())
    assert result["status"] == "ok" and result["generated_count"] == 1 and llm.chat.call_count == 2
    assert "must contain the word" in llm.chat.call_args.kwargs["messages"][-1]["content"]


def test_generate_cards_accepts_a_learner_selected_topic():
    good = json.dumps({"cards": [{"word": "mitigate", "meaning": "m", "collocation": "c",
                                   "example": "Trees mitigate urban heat."}]})
    req = _req().model_copy(update={"topic": "environment"})
    llm = _llm(good)
    assert tools(llm=llm).generate_cards(req)["status"] == "ok"
    assert "Learner-selected topic: environment" in llm.chat.call_args.kwargs["messages"][-1]["content"]


def test_generate_cards_existing_word_is_not_duplicated():
    store = SRSCardStore()
    store.add_card(card("mitigate"))
    only_dup = json.dumps({"cards": [{"word": "Mitigate", "meaning": "m", "collocation": "c",
                                      "example": "Trees mitigate heat."}]})
    result = tools(store=store, llm=_llm(only_dup, only_dup)).generate_cards(_req())
    assert result["status"] == "error"
    assert len(store.get_all_cards("L1")) == 1


def test_generate_cards_reports_duplicates_saved_race():
    """A duplicate detected only at save time (race) is reported, not hidden."""
    class RacyStore(SRSCardStore):
        def add_card(self, c):
            raise DuplicateCardError("race")
    good = json.dumps({"cards": [{"word": "mitigate", "meaning": "m", "collocation": "c",
                                  "example": "Trees mitigate heat."}]})
    result = tools(store=RacyStore(), llm=_llm(good)).generate_cards(_req())
    assert result["status"] == "error" and result["code"] == "duplicate_card"


# --------------------------- transient storage failures ---------------------------

class FlakyStore(SRSCardStore):
    def __init__(self, failures):
        super().__init__()
        self.failures, self.calls = failures, 0

    def add_card(self, c):
        self.calls += 1
        if self.calls <= self.failures:
            raise ConnectionError("db down")
        return super().add_card(c)


def test_add_card_retries_transient_errors():
    store = FlakyStore(failures=2)
    sleeps = []
    t = SRSTools(store, MagicMock(), sleep=sleeps.append)
    assert t.add_card("L1", "mitigate", "m", example="Trees mitigate heat.")["status"] == "ok"
    assert store.calls == 3 and len(sleeps) == 2


def test_add_card_reports_storage_unavailable():
    store = FlakyStore(failures=99)
    result = tools(store=store).add_card("L1", "mitigate", "m", example="Trees mitigate heat.")
    assert result["code"] == "storage_unavailable" and store.calls == STORE_RETRIES


def test_record_review_storage_unavailable():
    class Broken(SRSCardStore):
        def record_review(self, *a, **k):
            raise ConnectionError("db down")
    store = Broken()
    c = card()
    store.add_card(c)
    result = tools(store=store).record_review("L1", c.id, 4)
    assert result["status"] == "error" and result["code"] == "storage_unavailable"


# ------------------------------------- stats -------------------------------------

def test_stats():
    store = SRSCardStore()
    today = date.today()
    store.add_card(card("a", due_date=today - timedelta(days=1)))
    store.add_card(card("b", due_date=today + timedelta(days=3), repetitions=3, interval_days=30))
    store.add_card(card("c", due_date=today + timedelta(days=20), repetitions=1))
    s = tools(store=store).get_stats("L1")
    assert (s["total"], s["due_today"], s["due_next_7_days"], s["new"], s["mature"]) == (3, 1, 1, 1, 1)
    assert tools().get_stats("nobody")["average_ease"] is None
