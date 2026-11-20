"""UC-06 SRS Vocabulary Review Agent package."""
from .models import (
    CardGenerationRequest,
    NextReviewInfo,
    ReviewResult,
    ReviewSession,
    SRSCard,
)
from .sm2 import apply_review, cards_due
from .store import SRSCardStore
from .tools import SRSTools
from .skills import SRSReviewSkill, VocabularyCardGenerationSkill

__all__ = [
    "SRSAgent",
    "SRSCardStore",
    "SRSTools",
    "SRSReviewSkill",
    "VocabularyCardGenerationSkill",
    "apply_review",
    "cards_due",
    "SRSCard",
    "ReviewResult",
    "ReviewSession",
    "CardGenerationRequest",
    "NextReviewInfo",
]


def __getattr__(name: str):
    """Avoid a circular import when PostgreSQL repositories load SRS models."""
    if name == "SRSAgent":
        from .agent import SRSAgent
        return SRSAgent
    raise AttributeError(name)
