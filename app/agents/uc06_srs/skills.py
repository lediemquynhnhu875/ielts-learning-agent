"""Reusable UC-06 skills built from the SRS tool layer.

Skills express user-level capabilities; tools remain the observable operations
that fetch/update external state. This makes the UC-06 graph demonstrably use
both tools and reusable skills.
"""
from __future__ import annotations

from typing import Any

from .models import CardGenerationRequest
from .tools import SRSTools


class VocabularyCardGenerationSkill:
    """Create vocabulary cards associated with a learner weakness."""

    name = "vocabulary_card_generation"

    def __init__(self, tools: SRSTools) -> None:
        self._tools = tools

    def execute(self, request: CardGenerationRequest) -> dict[str, Any]:
        return self._tools.generate_cards(request)

    def add_card(self, learner_id: str, word: str, meaning: str, **fields: Any) -> dict[str, Any]:
        return self._tools.add_card(learner_id, word, meaning, **fields)


class SRSReviewSkill:
    """Run the scheduling portion of a spaced-repetition review."""

    name = "spaced_repetition_review"

    def __init__(self, tools: SRSTools) -> None:
        self._tools = tools

    def open_session(self, learner_id: str) -> dict[str, Any]:
        return self._tools.get_due_cards(learner_id)

    def review_card(self, learner_id: str, card_id: str, quality: int) -> dict[str, Any]:
        return self._tools.record_review(learner_id, card_id, quality)

    def schedule(self, learner_id: str) -> dict[str, Any]:
        return self._tools.get_review_schedule(learner_id)

    def stats(self, learner_id: str) -> dict[str, Any]:
        return self._tools.get_stats(learner_id)