"""Pydantic data models for UC-06 SRS (Spaced Repetition) Vocabulary Agent."""
from __future__ import annotations

from datetime import date, datetime

from pydantic import BaseModel, Field


class SRSCard(BaseModel):
    """A spaced-repetition flashcard stored in the SRS_CARD table."""

    id: str
    learner_id: str
    entry_id: str | None = None  # nullable FK to MEMORY_ENTRY
    word: str
    meaning: str
    collocation: str
    example: str
    ease: float = 2.5
    repetitions: int = 0
    interval_days: int = 1
    due_date: date


class ReviewResult(BaseModel):
    """The result of a single card review session."""

    card_id: str
    quality: int = Field(..., ge=0, le=5, description="SM-2 quality rating 0-5")
    reviewed_at: datetime


class ReviewSession(BaseModel):
    """A collection of SRS cards due for review on a given date."""

    learner_id: str
    cards: list[SRSCard]
    session_date: date


class CardGenerationRequest(BaseModel):
    """Request payload for LLM-based SRS card generation."""

    learner_id: str
    # FK to MEMORY_ENTRY.id. This is deliberately not a taxonomy code.
    entry_id: str | None = None
    # Optional taxonomy tag retained for prompting, filtering and observability.
    weakness_key: str | None = None
    skill: str = Field(..., description="IELTS skill: Reading, Writing, Listening, Speaking")
    context: str = Field(
        ...,
        description="Natural-language description of the learner weakness, "
        'e.g. "learner makes collocation errors with make/do"',
    )
    topic: str | None = Field(
        default=None,
        description="Optional learner-selected IELTS topic, e.g. environment or education",
    )
    num_cards: int = Field(default=3, ge=1, le=10)


class NextReviewInfo(BaseModel):
    """Summary of the next scheduled review for a single card."""

    card_id: str
    word: str
    next_due: date
    interval_days: int
