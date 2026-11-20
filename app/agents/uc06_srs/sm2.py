"""SM-2 spaced repetition algorithm implementation.

Reference: SuperMemo SM-2 algorithm
https://www.supermemo.com/en/blog/application-of-a-computer-to-improve-the-results-obtained-in-working-with-the-supermemo-method
"""
from __future__ import annotations

from datetime import date, timedelta

from .models import NextReviewInfo, SRSCard


def apply_review(card: SRSCard, quality: int, *, today: date | None = None) -> SRSCard:
    """Apply a single SM-2 review to *card* and return an updated copy.

    Args:
        card:    The card being reviewed.
        quality: Recall quality in the range [0, 5].
                 0-2 → failed recall; 3-5 → successful recall.
        today:   Override today's date (useful for testing).

    Returns:
        A new :class:`SRSCard` with updated SM-2 fields.

    Raises:
        ValueError: if *quality* is outside [0, 5].
    """
    if not (0 <= quality <= 5):
        raise ValueError(f"quality must be between 0 and 5, got {quality!r}")

    review_date: date = today or date.today()

    # Work on mutable copies of the mutable fields.
    ease = card.ease
    repetitions = card.repetitions
    interval_days = card.interval_days

    if quality < 3:
        # Failed recall → reset to beginning.
        repetitions = 0
        interval_days = 1
    else:
        # Successful recall → advance the schedule.
        repetitions += 1
        if repetitions == 1:
            interval_days = 1
        elif repetitions == 2:
            interval_days = 6
        else:
            interval_days = round(interval_days * ease)

        # Update ease factor (SM-2 formula).
        ease = ease + (0.1 - (5 - quality) * (0.08 + (5 - quality) * 0.02))
        ease = max(1.3, ease)

    due_date = review_date + timedelta(days=interval_days)

    return card.model_copy(
        update={
            "ease": ease,
            "repetitions": repetitions,
            "interval_days": interval_days,
            "due_date": due_date,
        }
    )


def cards_due(cards: list[SRSCard], *, today: date | None = None) -> list[SRSCard]:
    """Return cards whose ``due_date`` is on or before *today*, sorted ascending.

    Args:
        cards: Pool of cards to filter.
        today: Override today's date (useful for testing).

    Returns:
        Filtered and sorted list of due cards.
    """
    cutoff: date = today or date.today()
    return sorted(
        (c for c in cards if c.due_date <= cutoff),
        key=lambda c: c.due_date,
    )


def next_review_info(cards: list[SRSCard]) -> list[NextReviewInfo]:
    """Return :class:`NextReviewInfo` for every card in *cards*, sorted by due date.

    Args:
        cards: All cards belonging to the learner.

    Returns:
        List of :class:`NextReviewInfo` objects sorted by ``next_due`` ascending.
    """
    infos = [
        NextReviewInfo(
            card_id=c.id,
            word=c.word,
            next_due=c.due_date,
            interval_days=c.interval_days,
        )
        for c in cards
    ]
    return sorted(infos, key=lambda i: i.next_due)
