"""LangGraph-compatible tool definitions for UC-06 SRS Vocabulary Agent.

Tools:
- get_due_cards: retrieves vocabulary cards due for review today
- record_review: records a learner's review result and updates SRS schedule
- generate_cards: uses LLM to generate new SRS cards from a weakness context
- get_review_schedule: shows upcoming review schedule
"""
from __future__ import annotations

import logging
import time
import uuid
from datetime import date, timedelta
from typing import Any, Callable

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from ielts_agent.infrastructure.llm.json_utils import extract_json
from ielts_agent.infrastructure.llm.llm import LLMClient
from .models import CardGenerationRequest, SRSCard
from .normalize import normalize_word
from .store import DuplicateCardError, SRSCardRepository
from .validators import example_contains_word

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Card generation: prompt, schema, parser
# ---------------------------------------------------------------------------

_MAX_GENERATION_ATTEMPTS = 2  # first try + one corrective retry
_MAX_EXCLUDED_WORDS = 50
STORE_RETRIES = 3          # attempts for a transient storage failure
STORE_BACKOFF_S = 0.2      # linear back-off between attempts
MATURE_INTERVAL_DAYS = 21  # Anki convention for a "mature" card


class StorageUnavailableError(RuntimeError):
    """The card store kept failing after all retries."""

_GENERATE_SYSTEM_PROMPT = (
    "You are an IELTS vocabulary expert who writes spaced-repetition flashcards.\n\n"
    "OUTPUT FORMAT (strict):\n"
    "- Return ONLY one valid JSON object. No markdown fences, no text before or after it.\n"
    '- Schema: {"cards": [{"word": str, "meaning": str, "collocation": str, "example": str}]}\n'
    "- Every value is a non-empty English string.\n\n"
    "CARD RULES:\n"
    "1. word: one headword or short phrase (max 4 words), in base form.\n"
    "2. meaning: a concise, learner-friendly definition (max 20 words).\n"
    "3. collocation: one natural collocation that contains the word.\n"
    "4. example: one IELTS-style sentence (10-25 words) that uses the word.\n"
    "5. Every card must help with the learner's stated weakness and IELTS skill.\n"
    "6. No duplicate words. Return exactly the number of cards requested.\n\n"
    "EXAMPLE OUTPUT:\n"
    '{"cards": [{"word": "mitigate", '
    '"meaning": "to make something less severe or harmful", '
    '"collocation": "mitigate the effects of", '
    '"example": "Governments should invest in public transport to mitigate the effects '
    'of urban air pollution."}]}'
)


class _GeneratedCard(BaseModel):
    """One card as returned by the LLM (validated before it becomes an SRSCard)."""

    model_config = ConfigDict(extra="ignore", str_strip_whitespace=True)

    word: str = Field(min_length=1, max_length=80)
    meaning: str = Field(min_length=1)
    collocation: str = Field(min_length=1)
    example: str = Field(min_length=1)


def _build_generation_user_prompt(
    request: CardGenerationRequest, exclude_words: set[str]
) -> str:
    lines = [
        f"Generate exactly {request.num_cards} vocabulary cards.",
        f"IELTS skill: {request.skill}",
        f"Learner weakness: {request.context}",
    ]
    if request.weakness_key:
        lines.append(f"Weakness code: {request.weakness_key}")
    if request.topic:
        lines.append(f"Learner-selected topic: {request.topic}")
    if exclude_words:
        shown = sorted(exclude_words)[:_MAX_EXCLUDED_WORDS]
        lines.append("Do NOT use these words (the learner already has them): " + ", ".join(shown))
    lines.append("Return the JSON object now.")
    return "\n".join(lines)


def _parse_generated_cards(raw: str) -> tuple[list[_GeneratedCard], list[str]]:
    """Parse raw LLM text into validated cards.

    Accepts ``{"cards": [...]}`` (preferred) or a bare ``[...]`` array.

    Returns:
        ``(valid_cards, problems)``; *problems* are LLM-readable strings.
    """
    try:
        payload = extract_json(raw, expect=(dict, list))
    except ValueError as exc:
        return [], [str(exc)]

    if isinstance(payload, dict):
        payload = payload.get("cards")
    if not isinstance(payload, list):
        return [], ['The top-level JSON must be {"cards": [ ... ]}']

    cards: list[_GeneratedCard] = []
    problems: list[str] = []
    for idx, item in enumerate(payload):
        try:
            card = _GeneratedCard.model_validate(item)
        except ValidationError as exc:
            fields = sorted({str(e["loc"][0]) if e["loc"] else "card" for e in exc.errors()})
            problems.append(f"cards[{idx}] has missing/empty/invalid fields: {', '.join(fields)}")
            continue
        if not example_contains_word(card.example, card.word):
            problems.append(
                f"cards[{idx}] example must contain the word '{card.word}' (or a valid inflection)"
            )
            continue
        cards.append(card)
    return cards, problems


def _dedupe(
    cards: list[_GeneratedCard], known_words: set[str], limit: int
) -> tuple[list[_GeneratedCard], list[str]]:
    """Drop words the learner already has (or repeated in this batch); cap at *limit*."""
    seen = set(known_words)
    unique: list[_GeneratedCard] = []
    problems: list[str] = []
    for card in cards:
        key = normalize_word(card.word)
        if key in seen:
            problems.append(f"'{card.word}' is a duplicate or already exists; use a different word")
            continue
        seen.add(key)
        unique.append(card)
    return unique[:limit], problems


class SRSTools:
    """Callable tool methods exposed to the UC-06 LangGraph agent."""

    def __init__(
        self,
        store: SRSCardRepository,
        llm: LLMClient,
        *,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._store = store
        self._llm = llm
        self._sleep = sleep

    def _retry(self, operation: Callable[..., Any], *args: Any, **kwargs: Any) -> Any:
        """Run a store operation, retrying transient failures (not logical errors)."""
        last: Exception | None = None
        for attempt in range(1, STORE_RETRIES + 1):
            try:
                return operation(*args, **kwargs)
            except (DuplicateCardError, KeyError, ValueError):
                raise
            except Exception as exc:  # noqa: BLE001  (connection drops, timeouts...)
                last = exc
                logger.warning("store retry %d/%d: %s", attempt, STORE_RETRIES, exc)
                if attempt < STORE_RETRIES:
                    self._sleep(STORE_BACKOFF_S * attempt)
        raise StorageUnavailableError(f"Card store unavailable after {STORE_RETRIES} attempts: {last}")

    # ------------------------------------------------------------------
    # Tool: get_due_cards
    # ------------------------------------------------------------------

    def get_due_cards(self, learner_id: str, on_date: date | None = None) -> dict[str, Any]:
        """Retrieve vocabulary cards that are due for review today.

        Args:
            learner_id: The learner whose due cards to fetch.

        Returns:
            A tool-response dict with ``status``, ``due_count``, ``cards``,
            and ``session_date``.
        """
        today = on_date or date.today()
        due_cards = self._store.get_due_cards(learner_id, today=today)
        logger.info(
            "get_due_cards: learner=%s due_count=%d date=%s",
            learner_id,
            len(due_cards),
            today,
        )
        return {
            "status": "ok",
            "due_count": len(due_cards),
            "cards": [card.model_dump(mode="json") for card in due_cards],
            "session_date": str(today),
        }

    # ------------------------------------------------------------------
    # Tool: record_review
    # ------------------------------------------------------------------

    def record_review(
        self, learner_id: str, card_id: str, quality: int
    ) -> dict[str, Any]:
        """Record a learner's recall quality for a card and update SRS schedule.

        Args:
            learner_id: The learner performing the review (used for logging).
            card_id:    ID of the card reviewed.
            quality:    SM-2 quality rating in [0, 5].

        Returns:
            A tool-response dict with updated schedule information.
        """
        if not (0 <= quality <= 5):
            return {
                "status": "error",
                "message": f"quality must be 0-5, got {quality!r}",
            }

        card = self._store.get_card(card_id)
        if card is None or card.learner_id != learner_id:
            return {"status": "error", "message": "Card not found for this learner"}

        try:
            updated = self._retry(self._store.record_review, card_id, quality)
        except KeyError as exc:
            logger.warning("record_review: %s", exc)
            return {"status": "error", "message": str(exc)}
        except StorageUnavailableError as exc:
            logger.error("record_review: %s", exc)
            return {"status": "error", "code": "storage_unavailable",
                    "message": f"Could not save the review, please try again later. ({exc})"}

        logger.info(
            "record_review: learner=%s card=%s quality=%d next_due=%s interval=%d",
            learner_id,
            card_id,
            quality,
            updated.due_date,
            updated.interval_days,
        )
        return {
            "status": "ok",
            "card_id": card_id,
            "next_due": str(updated.due_date),
            "interval_days": updated.interval_days,
            "message": (
                f"Reviewed '{updated.word}'. "
                f"Next review in {updated.interval_days} day(s)."
            ),
        }

    # ------------------------------------------------------------------
    # Tool: generate_cards
    # ------------------------------------------------------------------

    def generate_cards(self, request: CardGenerationRequest) -> dict[str, Any]:
        """Use the LLM to generate new SRS flashcards from a weakness context.

        The LLM is asked for ``{"cards": [{word, meaning, collocation, example}]}``.
        The response is parsed leniently (fences / surrounding prose / bare
        array), validated per card, de-duplicated against the learner's
        existing words, and retried once with explicit feedback when it is
        short or malformed.  If the retry still yields fewer cards than
        requested, the best valid batch is saved and ``warnings`` explains why.

        Args:
            request: Card generation parameters.

        Returns:
            A tool-response dict with ``status``, ``generated_count``, the list
            of newly created card dicts and ``warnings``; or ``status="error"``
            with ``message`` (and ``raw_response`` when parsing failed).
        """
        known_words = {normalize_word(c.word) for c in self._store.get_all_cards(request.learner_id)}
        base_messages: list[dict[str, str]] = [
            {"role": "system", "content": _GENERATE_SYSTEM_PROMPT},
            {"role": "user", "content": _build_generation_user_prompt(request, known_words)},
        ]
        max_tokens = min(4096, 150 * request.num_cards + 300)

        messages = base_messages
        best: list[_GeneratedCard] = []
        last_raw = ""
        problems: list[str] = []

        for attempt in range(1, _MAX_GENERATION_ATTEMPTS + 1):
            try:
                result = self._llm.chat(
                    operation="uc06_generate_cards" if attempt == 1 else "uc06_generate_cards_retry",
                    messages=messages,  # type: ignore[arg-type]
                    user_id=request.learner_id,
                    metadata={
                        "skill": request.skill,
                        "weakness_key": request.weakness_key,
                        "attempt": attempt,
                    },
                    temperature=0.4 if attempt == 1 else 0.1,
                    max_tokens=max_tokens,
                    use_cache=False,
                )
            except Exception as exc:  # noqa: BLE001
                logger.exception("generate_cards: LLM call failed")
                return {"status": "error", "message": f"LLM error: {exc}"}

            last_raw = result.content
            parsed, parse_problems = _parse_generated_cards(last_raw)
            unique, dup_problems = _dedupe(parsed, known_words, request.num_cards)
            problems = parse_problems + dup_problems
            if len(unique) < request.num_cards:
                problems.append(f"Expected {request.num_cards} valid cards but got {len(unique)}")

            if len(unique) > len(best):
                best = unique
            if len(unique) >= request.num_cards:
                problems = []
                break

            logger.warning(
                "generate_cards: attempt %d/%d problems=%s",
                attempt, _MAX_GENERATION_ATTEMPTS, problems,
            )
            messages = [
                *base_messages,
                {"role": "assistant", "content": last_raw},
                {
                    "role": "user",
                    "content": (
                        "Your previous response had these problems:\n"
                        + "\n".join(f"- {p}" for p in problems)
                        + f"\n\nReturn ONLY the corrected JSON object with exactly "
                        f"{request.num_cards} valid cards. No markdown, no commentary."
                    ),
                },
            ]

        if not best:
            logger.error("generate_cards: no valid cards after retries: %s", problems)
            return {
                "status": "error",
                "message": "Failed to get valid cards from the LLM: " + "; ".join(problems),
                "raw_response": last_raw,
            }

        today = date.today()
        new_cards: list[SRSCard] = []
        duplicates: list[str] = []
        for item in best:
            try:
                card = SRSCard(
                    id=str(uuid.uuid4()),
                    learner_id=request.learner_id,
                    entry_id=request.entry_id,
                    word=item.word,
                    meaning=item.meaning,
                    collocation=item.collocation,
                    example=item.example,
                    due_date=today,
                )
                self._retry(self._store.add_card, card)
                new_cards.append(card)
            except DuplicateCardError:
                duplicates.append(item.word)
            except Exception as exc:  # noqa: BLE001
                logger.warning("generate_cards: could not save card %r: %s", item.word, exc)

        logger.info(
            "generate_cards: learner=%s requested=%d generated=%d",
            request.learner_id,
            request.num_cards,
            len(new_cards),
        )
        if not new_cards and duplicates:
            return {
                "status": "error",
                "code": "duplicate_card",
                "message": "All generated words already exist for this learner: " + ", ".join(duplicates),
                "duplicates": duplicates,
            }
        warnings = problems + [f"'{w}' already exists; skipped" for w in duplicates]
        return {
            "status": "ok",
            "generated_count": len(new_cards),
            "cards": [card.model_dump(mode="json") for card in new_cards],
            "duplicates": duplicates,
            "warnings": warnings,
        }

    # ------------------------------------------------------------------
    # Tool: get_review_schedule
    # ------------------------------------------------------------------

    def get_review_schedule(self, learner_id: str) -> dict[str, Any]:
        """Return the upcoming review schedule for all of a learner's cards.

        Args:
            learner_id: The learner whose schedule to retrieve.

        Returns:
            A tool-response dict with ``status`` and ``schedule`` list.
        """
        schedule = self._store.get_next_reviews(learner_id)
        logger.info(
            "get_review_schedule: learner=%s total_cards=%d",
            learner_id,
            len(schedule),
        )
        return {
            "status": "ok",
            "schedule": [info.model_dump(mode="json") for info in schedule],
        }

    # ------------------------------------------------------------------
    # Tool: add_card  (srs_add_card)
    # ------------------------------------------------------------------

    def add_card(
        self,
        learner_id: str,
        word: str,
        meaning: str,
        collocation: str = "",
        example: str = "",
        entry_id: str | None = None,
    ) -> dict[str, Any]:
        """Add ONE card. Errors carry a ``code`` the agent can act on.

        Codes: ``invalid_card`` (empty word/meaning), ``invalid_example`` (example does not
        contain the word), ``duplicate_card`` (learner already has this word),
        ``storage_unavailable`` (store failed after retries).
        """
        word, meaning = word.strip(), meaning.strip()
        if not word or not meaning:
            return {"status": "error", "code": "invalid_card",
                    "message": "word and meaning are required"}
        if example and not example_contains_word(example, word):
            return {"status": "error", "code": "invalid_example",
                    "message": f"The example sentence must contain '{word}' or a valid inflection"}
        card = SRSCard(
            id=str(uuid.uuid4()), learner_id=learner_id, entry_id=entry_id, word=word,
            meaning=meaning, collocation=collocation.strip(), example=example.strip(),
            due_date=date.today(),
        )
        try:
            self._retry(self._store.add_card, card)
        except DuplicateCardError as exc:
            return {"status": "error", "code": "duplicate_card", "message": str(exc)}
        except StorageUnavailableError as exc:
            return {"status": "error", "code": "storage_unavailable", "message": str(exc)}
        logger.info("add_card: learner=%s word=%s", learner_id, word)
        return {"status": "ok", "card": card.model_dump(mode="json")}

    # ------------------------------------------------------------------
    # Tool: get_stats  (srs_stats)
    # ------------------------------------------------------------------

    def get_stats(self, learner_id: str) -> dict[str, Any]:
        """Summary of a learner's deck: totals, due counts and card maturity."""
        cards = self._store.get_all_cards(learner_id)
        today = date.today()
        week_end = today + timedelta(days=7)
        return {
            "status": "ok",
            "total": len(cards),
            "due_today": sum(c.due_date <= today for c in cards),
            "due_next_7_days": sum(today < c.due_date <= week_end for c in cards),
            "new": sum(c.repetitions == 0 for c in cards),
            "mature": sum(c.interval_days >= MATURE_INTERVAL_DAYS for c in cards),
            "average_ease": round(sum(c.ease for c in cards) / len(cards), 2) if cards else None,
        }

    # ------------------------------------------------------------------
    # Standard tool names required by the course (thin aliases)
    # ------------------------------------------------------------------

    def srs_add_card(self, learner_id: str, word: str, meaning: str, collocation: str = "",
                     example: str = "", entry_id: str | None = None) -> dict[str, Any]:
        return self.add_card(learner_id, word, meaning, collocation, example, entry_id)

    def srs_get_due(self, learner_id: str, on_date: date | None = None) -> dict[str, Any]:
        return self.get_due_cards(learner_id, on_date)

    def srs_review(self, learner_id: str, card_id: str, grade: int) -> dict[str, Any]:
        return self.record_review(learner_id, card_id, grade)

    def srs_stats(self, learner_id: str) -> dict[str, Any]:
        return self.get_stats(learner_id)
