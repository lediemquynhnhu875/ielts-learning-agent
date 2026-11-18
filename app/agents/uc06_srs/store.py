"""Repository contract plus an in-memory test double for UC-06.

Production agents instantiate ``PostgresSRSCardStore`` from ``app.db``.  The
small class below remains only to keep deterministic unit tests independent of
a database service.
"""
from __future__ import annotations

from datetime import date

from typing import Protocol

from .models import NextReviewInfo, SRSCard
from .normalize import normalize_word
from .sm2 import apply_review, cards_due, next_review_info


class DuplicateCardError(Exception):
    """The learner already has a card for this word (same ``normalize_word`` key)."""


class SRSCardRepository(Protocol):
    def add_card(self, card: SRSCard) -> SRSCard:
        """Persist *card*. Raises ``DuplicateCardError`` if the learner already has the word."""
        ...
    def get_card(self, card_id: str) -> SRSCard | None: ...
    def get_all_cards(self, learner_id: str) -> list[SRSCard]: ...
    def get_due_cards(self, learner_id: str, *, today: date | None = None) -> list[SRSCard]: ...
    def record_review(self, card_id: str, quality: int, *, today: date | None = None) -> SRSCard: ...
    def get_next_reviews(self, learner_id: str) -> list[NextReviewInfo]: ...


class SRSCardStore:
    """Deprecated in-memory test double; do not use from application code."""

    def __init__(self) -> None:
        self._cards: dict[str, SRSCard] = {}

    # ------------------------------------------------------------------
    # CRUD helpers
    # ------------------------------------------------------------------

    def add_card(self, card: SRSCard) -> SRSCard:
        """Persist *card* and return it.

        Raises:
            DuplicateCardError: the learner already has a card with the same word key.
        """
        key = normalize_word(card.word)
        for existing in self._cards.values():
            if (
                existing.learner_id == card.learner_id
                and existing.id != card.id
                and normalize_word(existing.word) == key
            ):
                raise DuplicateCardError(
                    f"'{card.word}' already exists for learner {card.learner_id}"
                )
        self._cards[card.id] = card
        return card

    def get_card(self, card_id: str) -> SRSCard | None:
        """Return the card with *card_id*, or ``None`` if not found."""
        return self._cards.get(card_id)

    def get_all_cards(self, learner_id: str) -> list[SRSCard]:
        """Return every card belonging to *learner_id*."""
        return [c for c in self._cards.values() if c.learner_id == learner_id]

    # ------------------------------------------------------------------
    # SRS-specific operations
    # ------------------------------------------------------------------

    def get_due_cards(self, learner_id: str, *, today: date | None = None) -> list[SRSCard]:
        """Return cards due for review, filtered by *learner_id* and sorted by due date.

        Args:
            learner_id: Learner whose cards to query.
            today:      Override today's date (useful for testing).

        Returns:
            Filtered, sorted list of due :class:`SRSCard` objects.
        """
        learner_cards = self.get_all_cards(learner_id)
        return cards_due(learner_cards, today=today)

    def record_review(
        self, card_id: str, quality: int, *, today: date | None = None
    ) -> SRSCard:
        """Apply SM-2 to the card identified by *card_id* and persist the update.

        Args:
            card_id: Primary key of the card to update.
            quality: SM-2 quality rating in [0, 5].
            today:   Override today's date (useful for testing).

        Returns:
            The updated :class:`SRSCard`.

        Raises:
            KeyError:   if *card_id* does not exist in the store.
            ValueError: if *quality* is out of range (propagated from :func:`apply_review`).
        """
        card = self._cards.get(card_id)
        if card is None:
            raise KeyError(f"Card '{card_id}' not found in store")
        updated = apply_review(card, quality, today=today)
        self._cards[card_id] = updated
        return updated

    def get_next_reviews(self, learner_id: str) -> list[NextReviewInfo]:
        """Return upcoming review schedule for all of *learner_id*'s cards.

        Returns:
            List of :class:`NextReviewInfo`, sorted by next due date ascending.
        """
        return next_review_info(self.get_all_cards(learner_id))