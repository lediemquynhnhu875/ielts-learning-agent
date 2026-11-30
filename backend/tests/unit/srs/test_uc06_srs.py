"""Unit tests for UC-06 SRS Vocabulary Review Agent.

Covers:
1. SM-2 apply_review — quality 5 (easy)
2. SM-2 apply_review — quality 2 (fail)
3. SM-2 apply_review — quality 3 then quality 4 (progression)
4. SRSCardStore.get_due_cards — filters by due_date
5. SRSCardStore.record_review — persists SM-2 update
6. SRSTools.generate_cards — mocked LLM returns valid JSON
7. SRSTools.record_review — returns correct next_due
"""
from __future__ import annotations

import json
import uuid
from datetime import date, timedelta
from unittest.mock import MagicMock

import pytest

from ielts_agent.modules.srs.models import CardGenerationRequest, SRSCard
from ielts_agent.modules.srs.sm2 import apply_review
from ielts_agent.modules.srs.store import SRSCardStore
from ielts_agent.modules.srs.tools import SRSTools


# ---------------------------------------------------------------------------
# Helper factory
# ---------------------------------------------------------------------------


def make_card(learner_id: str = "L001", word: str = "make", due_date: date | None = None) -> SRSCard:
    return SRSCard(
        id=str(uuid.uuid4()),
        learner_id=learner_id,
        entry_id=None,
        word=word,
        meaning="thực hiện/tạo ra",
        collocation="make a decision",
        example="I need to make a decision today.",
        due_date=due_date or date.today(),
    )


# ---------------------------------------------------------------------------
# 1. SM-2: quality 5 (easy recall)
# ---------------------------------------------------------------------------


class TestSM2Quality5:
    """Quality 5 = perfect recall on the first attempt."""

    def test_repetitions_incremented(self):
        card = make_card()
        updated = apply_review(card, quality=5)
        assert updated.repetitions == 1

    def test_interval_is_one_on_first_pass(self):
        card = make_card()
        updated = apply_review(card, quality=5)
        assert updated.interval_days == 1

    def test_interval_is_six_on_second_pass(self):
        card = make_card()
        after_first = apply_review(card, quality=5)
        after_second = apply_review(after_first, quality=5)
        assert after_second.interval_days == 6
        assert after_second.repetitions == 2

    def test_ease_increases_on_quality_5(self):
        card = make_card()
        updated = apply_review(card, quality=5)
        # ease += 0.1 - 0*(0.08 + 0*0.02) = 0.1 → new ease = 2.5 + 0.1 = 2.6
        assert updated.ease == pytest.approx(2.6, abs=1e-9)

    def test_ease_is_above_2_5_after_quality_5(self):
        card = make_card()
        updated = apply_review(card, quality=5)
        assert updated.ease > 2.5

    def test_due_date_advances(self):
        today = date.today()
        card = make_card(due_date=today)
        updated = apply_review(card, quality=5, today=today)
        assert updated.due_date == today + timedelta(days=updated.interval_days)


# ---------------------------------------------------------------------------
# 2. SM-2: quality 2 (failed recall)
# ---------------------------------------------------------------------------


class TestSM2Quality2:
    """Quality 2 = failed recall → reset repetitions and interval."""

    def test_repetitions_reset_to_zero(self):
        card = make_card()
        # Advance a bit first.
        advanced = apply_review(card, quality=5)
        advanced = apply_review(advanced, quality=5)  # rep=2, interval=6
        reset = apply_review(advanced, quality=2)
        assert reset.repetitions == 0

    def test_interval_reset_to_one(self):
        card = make_card()
        advanced = apply_review(apply_review(card, quality=5), quality=5)
        reset = apply_review(advanced, quality=2)
        assert reset.interval_days == 1

    def test_ease_unchanged_on_fail(self):
        """SM-2 does NOT modify ease on a failed review."""
        card = make_card()
        reset = apply_review(card, quality=2)
        assert reset.ease == pytest.approx(card.ease, abs=1e-9)

    def test_due_date_is_tomorrow_on_fail(self):
        today = date.today()
        card = make_card(due_date=today)
        reset = apply_review(card, quality=2, today=today)
        assert reset.due_date == today + timedelta(days=1)


# ---------------------------------------------------------------------------
# 3. SM-2: quality 3 then quality 4 (correct progression)
# ---------------------------------------------------------------------------


class TestSM2Progression:
    def test_quality3_then_quality4(self):
        card = make_card()

        after_3 = apply_review(card, quality=3)
        assert after_3.repetitions == 1
        assert after_3.interval_days == 1
        # ease after q=3: 2.5 + (0.1 - 2*(0.08 + 2*0.02)) = 2.5 + (0.1 - 0.24) = 2.36
        assert after_3.ease == pytest.approx(2.36, abs=1e-9)

        after_4 = apply_review(after_3, quality=4)
        assert after_4.repetitions == 2
        assert after_4.interval_days == 6
        # ease after q=4: 2.36 + (0.1 - 1*(0.08 + 1*0.02)) = 2.36 + 0.0 = 2.36
        assert after_4.ease == pytest.approx(2.36, abs=1e-9)

    def test_third_review_uses_interval_times_ease(self):
        card = make_card()
        r1 = apply_review(card, quality=4)   # rep=1, interval=1
        r2 = apply_review(r1, quality=4)     # rep=2, interval=6
        r3 = apply_review(r2, quality=4)     # rep=3, interval = round(6 * ease)
        expected_interval = round(6 * r2.ease)
        assert r3.interval_days == expected_interval
        assert r3.repetitions == 3

    def test_invalid_quality_raises(self):
        card = make_card()
        with pytest.raises(ValueError, match="quality must be between 0 and 5"):
            apply_review(card, quality=6)

        with pytest.raises(ValueError):
            apply_review(card, quality=-1)


# ---------------------------------------------------------------------------
# 4. SRSCardStore.get_due_cards — filters by due_date
# ---------------------------------------------------------------------------


class TestSRSCardStoreGetDueCards:
    def _store_with_cards(self):
        store = SRSCardStore()
        today = date.today()
        past_card = make_card(word="past", due_date=today - timedelta(days=2))
        today_card = make_card(word="today", due_date=today)
        future_card = make_card(word="future", due_date=today + timedelta(days=3))
        for c in (past_card, today_card, future_card):
            store.add_card(c)
        return store, past_card, today_card, future_card

    def test_returns_past_and_today_cards(self):
        store, past_card, today_card, future_card = self._store_with_cards()
        due = store.get_due_cards("L001")
        words = {c.word for c in due}
        assert "past" in words
        assert "today" in words

    def test_excludes_future_cards(self):
        store, *_ = self._store_with_cards()
        due = store.get_due_cards("L001")
        words = {c.word for c in due}
        assert "future" not in words

    def test_sorted_by_due_date_ascending(self):
        store, *_ = self._store_with_cards()
        due = store.get_due_cards("L001")
        dates = [c.due_date for c in due]
        assert dates == sorted(dates)

    def test_filters_by_learner_id(self):
        store = SRSCardStore()
        today = date.today()
        card_l1 = make_card(learner_id="L001", due_date=today)
        card_l2 = make_card(learner_id="L002", due_date=today)
        store.add_card(card_l1)
        store.add_card(card_l2)

        due_l1 = store.get_due_cards("L001")
        assert all(c.learner_id == "L001" for c in due_l1)
        assert len(due_l1) == 1


# ---------------------------------------------------------------------------
# 5. SRSCardStore.record_review — updates card in store
# ---------------------------------------------------------------------------


class TestSRSCardStoreRecordReview:
    def test_card_updated_in_store(self):
        store = SRSCardStore()
        card = make_card()
        store.add_card(card)

        updated = store.record_review(card.id, quality=5)
        fetched = store.get_card(card.id)

        assert fetched is not None
        assert fetched.repetitions == updated.repetitions
        assert fetched.interval_days == updated.interval_days
        assert fetched.due_date == updated.due_date

    def test_raises_on_unknown_card(self):
        store = SRSCardStore()
        with pytest.raises(KeyError):
            store.record_review("nonexistent-id", quality=4)

    def test_quality_fail_resets_interval(self):
        store = SRSCardStore()
        card = make_card()
        store.add_card(card)
        updated = store.record_review(card.id, quality=1)
        assert updated.interval_days == 1
        assert updated.repetitions == 0


# ---------------------------------------------------------------------------
# 6. SRSTools.generate_cards — mock LLM returns valid JSON
# ---------------------------------------------------------------------------


class TestSRSToolsGenerateCards:
    def _make_tools(self, llm_response_content: str) -> tuple[SRSTools, SRSCardStore]:
        store = SRSCardStore()
        mock_llm = MagicMock()
        mock_result = MagicMock()
        mock_result.content = llm_response_content
        mock_llm.chat.return_value = mock_result
        tools = SRSTools(store, mock_llm)
        return tools, store

    def _valid_json_response(self, n: int = 2) -> str:
        cards = [
            {
                "word": f"word_{i}",
                "meaning": f"meaning_{i}",
                "collocation": f"collocation_{i}",
                "example": f"This sentence uses word_{i} correctly.",
            }
            for i in range(n)
        ]
        return json.dumps(cards)

    def test_cards_created_in_store(self):
        tools, store = self._make_tools(self._valid_json_response(2))
        req = CardGenerationRequest(
            learner_id="L001",
            skill="Writing",
            context="Learner confuses make/do collocations",
            num_cards=2,
        )
        result = tools.generate_cards(req)
        assert result["status"] == "ok"
        assert result["generated_count"] == 2
        assert len(store.get_all_cards("L001")) == 2

    def test_returned_cards_match_llm_output(self):
        tools, store = self._make_tools(self._valid_json_response(3))
        req = CardGenerationRequest(
            learner_id="L001",
            skill="Reading",
            context="Vocabulary gaps in academic texts",
            num_cards=3,
        )
        result = tools.generate_cards(req)
        assert result["generated_count"] == 3
        words = {c["word"] for c in result["cards"]}
        assert words == {"word_0", "word_1", "word_2"}

    def test_markdown_fenced_json_is_parsed(self):
        fenced = "```json\n" + self._valid_json_response(1) + "\n```"
        tools, store = self._make_tools(fenced)
        req = CardGenerationRequest(
            learner_id="L001",
            skill="Listening",
            context="Academic vocabulary",
            num_cards=1,
        )
        result = tools.generate_cards(req)
        assert result["status"] == "ok"
        assert result["generated_count"] == 1

    def test_invalid_json_returns_error_status(self):
        tools, _ = self._make_tools("not valid JSON at all")
        req = CardGenerationRequest(
            learner_id="L001",
            skill="Speaking",
            context="Pronunciation gaps",
            num_cards=1,
        )
        result = tools.generate_cards(req)
        assert result["status"] == "error"


# ---------------------------------------------------------------------------
# 7. SRSTools.record_review — returns correct next_due
# ---------------------------------------------------------------------------


class TestSRSToolsRecordReview:
    def _make_tools_with_card(self) -> tuple[SRSTools, SRSCard]:
        store = SRSCardStore()
        mock_llm = MagicMock()
        tools = SRSTools(store, mock_llm)
        card = make_card()
        store.add_card(card)
        return tools, card

    def test_returns_ok_status(self):
        tools, card = self._make_tools_with_card()
        result = tools.record_review("L001", card.id, quality=4)
        assert result["status"] == "ok"

    def test_next_due_is_string_date(self):
        tools, card = self._make_tools_with_card()
        result = tools.record_review("L001", card.id, quality=4)
        # Should be parseable as a date string.
        parsed = date.fromisoformat(result["next_due"])
        assert parsed >= date.today()

    def test_interval_days_matches_sm2(self):
        tools, card = self._make_tools_with_card()
        result = tools.record_review("L001", card.id, quality=5)
        # First pass with quality=5 → interval=1 day.
        assert result["interval_days"] == 1

    def test_message_contains_word(self):
        tools, card = self._make_tools_with_card()
        result = tools.record_review("L001", card.id, quality=4)
        assert card.word in result["message"]

    def test_invalid_quality_returns_error(self):
        tools, card = self._make_tools_with_card()
        result = tools.record_review("L001", card.id, quality=99)
        assert result["status"] == "error"

    def test_unknown_card_returns_error(self):
        store = SRSCardStore()
        tools = SRSTools(store, MagicMock())
        result = tools.record_review("L001", "nonexistent-card-id", quality=4)
        assert result["status"] == "error"
# Canonical SM-2 transition vector: a card with two successful repetitions
# (interval 6) is reviewed at each possible quality value.
@pytest.mark.parametrize(("quality", "repetitions", "interval", "ease"), [
    (0, 0, 1, 2.5), (1, 0, 1, 2.5), (2, 0, 1, 2.5),
    (3, 3, 15, 2.36), (4, 3, 15, 2.5), (5, 3, 15, 2.6),
])
def test_sm2_reference_vector_all_quality_values(quality, repetitions, interval, ease):
    card = SRSCard(id="vector", learner_id="L", word="test", meaning="m", collocation="c",
                   example="A test sentence.", repetitions=2, interval_days=6, ease=2.5,
                   due_date=date(2026, 1, 1))
    updated = apply_review(card, quality, today=date(2026, 1, 10))
    assert (updated.repetitions, updated.interval_days, updated.ease) == (repetitions, interval, ease)
    assert updated.due_date == date(2026, 1, 10) + timedelta(days=interval)
