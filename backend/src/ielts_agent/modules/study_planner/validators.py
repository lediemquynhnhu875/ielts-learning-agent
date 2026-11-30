"""Business-rule validation for UC-05 study plans.

All checks are plain Python (no LLM) and return a list of human-readable
problems (empty = OK).  The messages are written so they can be fed straight
back to the LLM in the regenerate step.

1. ``validate_raw_plan``      – shape/type checks on the parsed JSON, before any
   domain object is built (clear errors instead of ``KeyError: 'week'``).
2. ``build_plan_from_parsed`` – JSON -> ``StudyPlan``.
3. ``check_plan_constraints`` – rules the prompt promises but the schema cannot
   enforce: rest days, weekly time budget, planning window, every week used,
   target ids exist, item skill == target skill, top-N weakness coverage.

``validate_llm_plan`` chains all three and is the single entry point used by
the generation graph and by the ``check_plan_constraints`` tool.
"""
from __future__ import annotations

import math
import uuid
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from typing import Any

from ielts_agent.infrastructure.llm.json_utils import extract_json

from .capacity import DAY_NAMES, plan_horizon
from .models import (
    MemoryEntry,
    PlanItem,
    PlanItemTarget,
    PlanStatus,
    StudyPlan,
    StudyPlanRequest,
)

TOP_WEAKNESSES_REQUIRED = 5   # must match the prompt ("top-5 điểm yếu")
MAX_REPORTED = 15             # cap feedback size sent back to the LLM
TOP_PRIORITY_COUNT = 3        # "top-3 active weaknesses" of the acceptance criterion
MIN_PRIORITY_ACTIVITY_RATIO = 0.70   # >= 70% of activities must target them

KNOWN_SKILLS = ("Reading", "Writing", "Listening", "Speaking", "General")
_SKILL_CANON = {s.casefold(): s for s in KNOWN_SKILLS}


def canonical_skill(value: Any) -> str | None:
    """Normalise a skill label ('writing ' -> 'Writing'); ``None`` when blank."""
    if not isinstance(value, str) or not value.strip():
        return None
    text = value.strip()
    return _SKILL_CANON.get(text.casefold(), text)


def top_weaknesses(
    request: StudyPlanRequest, n: int = TOP_WEAKNESSES_REQUIRED
) -> list[MemoryEntry]:
    """Top-N weaknesses, ordered exactly as the prompt orders them."""
    return sorted(request.memory_entries, key=lambda e: (-e.count, e.mastery))[:n]


def priority_activity_ratio(
    plan: StudyPlan, request: StudyPlanRequest, n: int = TOP_PRIORITY_COUNT
) -> float:
    """Share of plan activities that target at least one of the learner's top-*n* weaknesses.

    Top-n = highest ``count`` (ties: lowest mastery) among the request's active weaknesses.
    Returns 1.0 when there is nothing to measure (no activities or no weaknesses).
    """
    top_ids = {e.id for e in top_weaknesses(request, n)}
    if not plan.items or not top_ids:
        return 1.0
    hits = sum(1 for item in plan.items if any(t.entry_id in top_ids for t in item.targets))
    return hits / len(plan.items)


def _as_int(value: Any) -> int | None:
    """Lenient int coercion (accepts 3, 3.0, '3'); rejects bool and junk."""
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float) and value.is_integer():
        return int(value)
    if isinstance(value, str):
        text = value.strip()
        if text.lstrip("-").isdigit():
            return int(text)
    return None


# ---------------------------------------------------------------------------
# Stage 1: raw JSON shape
# ---------------------------------------------------------------------------

def validate_raw_plan(parsed: dict[str, Any], request: StudyPlanRequest) -> list[str]:
    """Check field presence/types and weakness keys in the parsed LLM JSON."""
    problems: list[str] = []

    if _as_int(parsed.get("weeks")) is None:
        problems.append("'weeks' must be an integer")
    if not isinstance(parsed.get("rationale"), str) or not parsed["rationale"].strip():
        problems.append("'rationale' must be a non-empty string")

    items = parsed.get("items")
    if not isinstance(items, list) or not items:
        problems.append("'items' must be a non-empty JSON array")
        return problems[:MAX_REPORTED]

    known_keys = {e.weakness_key for e in request.memory_entries}
    unknown_keys: set[str] = set()

    for idx, raw in enumerate(items):
        label = f"items[{idx}]"
        if not isinstance(raw, dict):
            problems.append(f"{label} must be an object")
            continue

        week = _as_int(raw.get("week"))
        day = _as_int(raw.get("day"))
        duration = _as_int(raw.get("duration_min"))

        if week is None or week < 1:
            problems.append(f"{label}.week must be an integer >= 1")
        if day is None or not 1 <= day <= 7:
            problems.append(f"{label}.day must be an integer 1-7 (1=Monday)")
        if duration is None or duration <= 0:
            problems.append(f"{label}.duration_min must be a positive integer")
        if not isinstance(raw.get("activity"), str) or not raw["activity"].strip():
            problems.append(f"{label}.activity must be a non-empty string")
        if raw.get("skill") is not None and not isinstance(raw["skill"], str):
            problems.append(f"{label}.skill must be a string")

        keys = raw.get("target_weakness_keys", [])
        if not isinstance(keys, list) or not all(isinstance(k, str) for k in keys):
            problems.append(f"{label}.target_weakness_keys must be an array of strings")
            continue
        unknown_keys.update(k for k in keys if k not in known_keys)

    if unknown_keys:
        problems.append(
            f"Unknown weakness keys {sorted(unknown_keys)}. "
            f"Use only these keys: {sorted(known_keys)}"
        )
    return problems[:MAX_REPORTED]


# ---------------------------------------------------------------------------
# Stage 2: JSON -> StudyPlan
# ---------------------------------------------------------------------------

def build_plan_from_parsed(parsed: dict[str, Any], request: StudyPlanRequest) -> StudyPlan:
    """Convert already-shape-checked LLM JSON into a ``StudyPlan`` domain object."""
    key_to_id = {e.weakness_key: e.id for e in request.memory_entries}
    items: list[PlanItem] = []

    for raw in parsed["items"]:
        targets = [
            PlanItemTarget(entry_id=key_to_id[k])
            for k in raw.get("target_weakness_keys", [])
            if k in key_to_id
        ]
        items.append(
            PlanItem(
                week=_as_int(raw["week"]),  # type: ignore[arg-type]
                day=_as_int(raw["day"]),  # type: ignore[arg-type]
                activity=str(raw["activity"]).strip(),
                duration_min=_as_int(raw["duration_min"]),  # type: ignore[arg-type]
                skill=canonical_skill(raw.get("skill")),
                targets=targets,
            )
        )

    return StudyPlan(
        id=str(uuid.uuid4()),
        learner_id=request.learner_id,
        version=request.current_plan.version + 1 if request.current_plan is not None else 1,
        status=PlanStatus.proposed,
        items=items,
        generated_at=datetime.now(timezone.utc),
        rationale=str(parsed.get("rationale", "")),
    )


# ---------------------------------------------------------------------------
# Stage 3: business constraints on the built StudyPlan
# ---------------------------------------------------------------------------

def check_plan_constraints(
    plan: StudyPlan, request: StudyPlanRequest, *, today: date | None = None,
) -> list[str]:
    """Enforce the rules promised in the prompt against the built plan."""
    goal = request.goal
    problems: list[str] = []

    reference_day = today or date.today()
    horizon = plan_horizon(goal.exam_date, reference_day)
    budget_min = goal.hours_per_week * 60
    limit_min = budget_min
    rest_days = set(goal.rest_days)

    minutes_by_week: dict[int, int] = defaultdict(int)
    rest_violations: list[tuple[int, int]] = []
    weeks_beyond_horizon: set[int] = set()
    after_exam: list[tuple[int, int, date]] = []
    week_one_monday = reference_day - timedelta(days=reference_day.weekday())

    for item in plan.items:
        minutes_by_week[item.week] += item.duration_min
        if item.week > horizon:
            weeks_beyond_horizon.add(item.week)
        scheduled_on = week_one_monday + timedelta(days=(item.week - 1) * 7 + item.day - 1)
        if scheduled_on > goal.exam_date:
            after_exam.append((item.week, item.day, scheduled_on))
        if DAY_NAMES[item.day - 1] in rest_days:
            rest_violations.append((item.week, item.day))

    if rest_violations:
        examples = ", ".join(
            f"week {w} day {d} ({DAY_NAMES[d - 1]})" for w, d in rest_violations[:3]
        )
        problems.append(
            f"{len(rest_violations)} item(s) are scheduled on rest days "
            f"{sorted(rest_days)} (e.g. {examples}). Move them to a non-rest day."
        )

    if weeks_beyond_horizon:
        problems.append(
            f"Weeks {sorted(weeks_beyond_horizon)} are outside the planning window: "
            f"plan only weeks 1-{horizon}."
        )
    if after_exam:
        examples = ", ".join(f"week {w} day {d} ({when.isoformat()})" for w, d, when in after_exam[:3])
        problems.append(
            f"{len(after_exam)} item(s) are scheduled after the exam date {goal.exam_date.isoformat()} "
            f"(e.g. {examples})."
        )

    missing_weeks = [w for w in range(1, horizon + 1) if w not in minutes_by_week]
    if missing_weeks:
        problems.append(
            f"Weeks {missing_weeks} have no activities: every week from 1 to {horizon} "
            "needs at least one item."
        )

    for week in sorted(minutes_by_week):
        total = minutes_by_week[week]
        if total > limit_min:
            problems.append(
                f"Week {week} totals {total} min but the limit is "
                f"{round(budget_min)} min ({goal.hours_per_week:g} h/week). "
                f"Remove or shorten at least {round(total - budget_min)} min."
            )

    # --- targets must exist, and item skill must match the targeted weakness skill ---
    entries_by_id = {e.id: e for e in request.memory_entries}
    unknown_ids: set[str] = set()
    missing_skill: list[PlanItem] = []
    mismatches: list[tuple[PlanItem, MemoryEntry]] = []

    for item in plan.items:
        item_skill = canonical_skill(item.skill)
        reported_missing = False
        for target in item.targets:
            entry = entries_by_id.get(target.entry_id)
            if entry is None:
                unknown_ids.add(target.entry_id)
            elif item_skill is None:
                if not reported_missing:
                    missing_skill.append(item)
                    reported_missing = True
            elif item_skill.casefold() != entry.skill.strip().casefold():
                mismatches.append((item, entry))

    if unknown_ids:
        problems.append(
            f"Targets reference unknown weakness ids {sorted(unknown_ids)}; "
            "only use weakness keys from the provided list."
        )
    if missing_skill:
        ex = missing_skill[0]
        problems.append(
            f"{len(missing_skill)} item(s) target weaknesses but have no 'skill' "
            f"(e.g. week {ex.week} day {ex.day}). Set 'skill' to the skill of the targeted weaknesses."
        )
    if mismatches:
        examples = "; ".join(
            f"week {i.week} day {i.day} has skill '{canonical_skill(i.skill)}' but targets "
            f"{e.weakness_key} ({e.skill})"
            for i, e in mismatches[:3]
        )
        problems.append(
            f"{len(mismatches)} target(s) belong to a different skill than their item "
            f"(e.g. {examples}). An item may only target weaknesses of its own skill: "
            "fix 'skill' or split the activity."
        )

    covered = {t.entry_id for item in plan.items for t in item.targets}
    missing = [e for e in top_weaknesses(request) if e.id not in covered]
    if missing:
        problems.append(
            "These top weaknesses are not targeted by any item: "
            + ", ".join(e.weakness_key for e in missing)
            + ". Add each key to target_weakness_keys of at least one relevant activity."
        )

    top = top_weaknesses(request, TOP_PRIORITY_COUNT)
    if top and plan.items:
        ratio = priority_activity_ratio(plan, request)
        if ratio + 1e-9 < MIN_PRIORITY_ACTIVITY_RATIO:
            top_ids = {e.id for e in top}
            hits = sum(1 for i in plan.items if any(t.entry_id in top_ids for t in i.targets))
            needed = math.ceil(MIN_PRIORITY_ACTIVITY_RATIO * len(plan.items) - 1e-9) - hits
            problems.append(
                f"Only {ratio:.0%} of activities target the top-{len(top)} weaknesses "
                f"({', '.join(e.weakness_key for e in top)}); at least "
                f"{MIN_PRIORITY_ACTIVITY_RATIO:.0%} must. Add at least one of these keys to "
                f"target_weakness_keys of {needed} more activit{'y' if needed == 1 else 'ies'}."
            )

    return problems[:MAX_REPORTED]


# ---------------------------------------------------------------------------
# Single entry point
# ---------------------------------------------------------------------------

def fit_weekly_durations(plan: StudyPlan, request: StudyPlanRequest) -> list[int]:
    """Shorten over-budget weeks proportionally while retaining each activity."""
    budget = math.floor(request.goal.hours_per_week * 60)
    weeks: dict[int, list[PlanItem]] = defaultdict(list)
    for item in plan.items:
        weeks[item.week].append(item)
    adjusted = []
    for week, items in weeks.items():
        total = sum(item.duration_min for item in items)
        minimums = [min(5, item.duration_min) for item in items]
        if total <= budget or sum(minimums) > budget:
            continue
        remaining = budget - sum(minimums)
        weights = [item.duration_min - minimum for item, minimum in zip(items, minimums)]
        weight_total = sum(weights)
        shares = [remaining * weight / weight_total for weight in weights]
        durations = [minimum + math.floor(share) for minimum, share in zip(minimums, shares)]
        left = budget - sum(durations)
        order = sorted(range(len(items)), key=lambda i: shares[i] % 1, reverse=True)
        for index in order[:left]:
            durations[index] += 1
        for item, duration in zip(items, durations):
            item.duration_min = duration
        adjusted.append(week)
    return sorted(adjusted)


def validate_llm_plan(
    raw: str | dict[str, Any], request: StudyPlanRequest, *, fit_durations: bool = False
) -> tuple[StudyPlan | None, list[str]]:
    """Extract -> shape-check -> build -> constraint-check.

    Returns ``(plan, [])`` on success or ``(None, problems)`` on failure.
    """
    try:
        parsed = raw if isinstance(raw, dict) else extract_json(raw, expect=dict)
        problems = validate_raw_plan(parsed, request)
        if problems:
            return None, problems
        candidate = build_plan_from_parsed(parsed, request)
        if fit_durations:
            adjusted = fit_weekly_durations(candidate, request)
            if adjusted:
                candidate.rationale += " Thời lượng các hoạt động ở tuần " + ", ".join(map(str, adjusted)) + " đã được điều chỉnh để phù hợp với thời gian học mỗi tuần."
        problems = check_plan_constraints(candidate, request)
        return (None, problems) if problems else (candidate, [])
    except (ValueError, KeyError, TypeError) as exc:  # pydantic errors are ValueErrors
        return None, [f"{type(exc).__name__}: {exc}"]
