"""Context engineering for the UC-05 planner.

The prompt must stay small, relevant and consistent with the validators:

- ``fit_context``     choose which long-term weaknesses go into the prompt
  (always the top-N required by the validators, then one per uncovered skill,
  then by rank), trim long texts, and respect a token budget.  The SAME trimmed
  request must be used for prompting and validation.
- ``summarize_plan``  compact digest of the previous plan for replanning, instead
  of only saying "improve the old plan".
"""
from __future__ import annotations

import logging
from collections import defaultdict
from dataclasses import dataclass

from .models import MemoryEntry, StudyPlan, StudyPlanRequest, WeaknessStatus
from .validators import TOP_WEAKNESSES_REQUIRED

logger = logging.getLogger(__name__)

MAX_WEAKNESSES = 8
WEAKNESS_TOKEN_BUDGET = 700
MAX_WEAKNESS_CHARS = 160
_ENTRY_OVERHEAD_TOKENS = 30   # rank, counts, mastery, status formatting


def estimate_tokens(text: str) -> int:
    """Cheap token estimate (~4 characters per token)."""
    return max(1, (len(text) + 3) // 4)


def _rank(e: MemoryEntry) -> tuple[int, float]:
    return (-e.count, e.mastery)   # same order as the prompt and the validators


def _cost(e: MemoryEntry) -> int:
    return _ENTRY_OVERHEAD_TOKENS + estimate_tokens(
        f"{e.weakness_key} {e.weakness} {e.skill} {e.category}"
    )


@dataclass(frozen=True)
class ContextReport:
    kept: int
    dropped_keys: tuple[str, ...]
    est_tokens: int


def select_weaknesses(
    entries: list[MemoryEntry],
    *,
    max_items: int = MAX_WEAKNESSES,
    token_budget: int = WEAKNESS_TOKEN_BUDGET,
) -> list[MemoryEntry]:
    seen: set[str] = set()
    pool: list[MemoryEntry] = []
    for e in sorted(entries, key=_rank):
        if e.status == WeaknessStatus.resolved or e.weakness_key in seen:
            continue
        seen.add(e.weakness_key)
        pool.append(e)

    must = pool[:TOP_WEAKNESSES_REQUIRED]
    rest = pool[TOP_WEAKNESSES_REQUIRED:]
    slots = max(0, max_items - len(must))

    extras: list[MemoryEntry] = []
    covered = {e.skill for e in must}
    for e in rest:                       # 1) one per skill not yet represented
        if len(extras) >= slots:
            break
        if e.skill not in covered:
            extras.append(e)
            covered.add(e.skill)
    for e in rest:                       # 2) then by rank
        if len(extras) >= slots:
            break
        if e not in extras:
            extras.append(e)

    chosen = must + sorted(extras, key=_rank)
    while len(chosen) > len(must) and sum(_cost(e) for e in chosen) > token_budget:
        chosen.pop()                     # drop the lowest-ranked optional entry
    return chosen


def fit_context(
    request: StudyPlanRequest,
    *,
    max_items: int = MAX_WEAKNESSES,
    token_budget: int = WEAKNESS_TOKEN_BUDGET,
) -> tuple[StudyPlanRequest, ContextReport]:
    """Return a request whose memory entries fit the prompt budget, plus a report."""
    chosen = select_weaknesses(
        request.memory_entries, max_items=max_items, token_budget=token_budget
    )
    trimmed = [
        e.model_copy(update={"weakness": e.weakness[:MAX_WEAKNESS_CHARS]}) for e in chosen
    ]
    kept_keys = {e.weakness_key for e in trimmed}
    report = ContextReport(
        kept=len(trimmed),
        dropped_keys=tuple(
            e.weakness_key for e in request.memory_entries if e.weakness_key not in kept_keys
        ),
        est_tokens=sum(_cost(e) for e in trimmed),
    )
    logger.info(
        "uc05.context learner=%s kept=%d dropped=%d est_tokens=%d",
        request.learner_id, report.kept, len(report.dropped_keys), report.est_tokens,
    )
    return request.model_copy(update={"memory_entries": trimmed}), report


def summarize_plan(plan: StudyPlan, entries: list[MemoryEntry]) -> str:
    """Compact digest of *plan* for the replanning prompt."""
    id_to_key = {e.id: e.weakness_key for e in entries}
    minutes_by_skill: dict[str, int] = defaultdict(int)
    covered: set[str] = set()
    gone: set[str] = set()
    for item in plan.items:
        minutes_by_skill[item.skill or "Unspecified"] += item.duration_min
        for t in item.targets:
            if t.entry_id in id_to_key:
                covered.add(id_to_key[t.entry_id])
            else:
                gone.add(t.entry_id)

    weeks = max((i.week for i in plan.items), default=0)
    total = sum(minutes_by_skill.values())
    lines = [
        f"- Previous plan: weeks 1-{weeks}, {len(plan.items)} activities, {total} min in total.",
        "- Minutes by skill: "
        + ", ".join(f"{s} {m}" for s, m in sorted(minutes_by_skill.items(), key=lambda x: -x[1])),
    ]
    if covered:
        lines.append("- Still-active weaknesses it targeted: " + ", ".join(sorted(covered)))
    if gone:
        lines.append(
            f"- {len(gone)} weakness(es) it targeted are resolved or no longer active: "
            "do not target them again."
        )
    top = [e.weakness_key for e in sorted(entries, key=_rank)[:TOP_WEAKNESSES_REQUIRED]]
    missed = [k for k in top if k not in covered]
    if missed:
        lines.append("- Top weaknesses the previous plan did NOT target: " + ", ".join(missed))
    return "\n".join(lines)