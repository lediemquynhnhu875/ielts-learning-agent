"""Precomputed time budget for UC-05 (so the LLM never does date/hour arithmetic).

Public API (used by prompts.py, validators.py and tools.py):

- ``DAY_NAMES``          Monday..Sunday, index = ``day - 1``
- ``weeks_until``        whole weeks between today and the exam
- ``plan_horizon``       how many weeks are planned in detail (1..MAX_PLAN_WEEKS)
- ``compute_capacity``   -> ``ScheduleCapacity``
"""
from __future__ import annotations

from datetime import date

from .models import LearnerGoal, ScheduleCapacity

DAY_NAMES: tuple[str, ...] = (
    "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday",
)

# Plan at most this many weeks in detail; the rest is planned on a later replan.
MAX_PLAN_WEEKS = 6


def weeks_until(exam_date: date, today: date | None = None) -> int:
    """Whole weeks left until *exam_date* (0 when the exam is < 7 days away or past)."""
    days = (exam_date - (today or date.today())).days
    return max(0, days // 7)


def plan_horizon(exam_date: date, today: date | None = None) -> int:
    """Number of weeks to plan in detail: at least 1, at most ``MAX_PLAN_WEEKS``."""
    return min(MAX_PLAN_WEEKS, max(1, weeks_until(exam_date, today)))


def compute_capacity(goal: LearnerGoal, today: date | None = None) -> ScheduleCapacity:
    """Derive weeks, weekly minutes and usable study days from the learner's goal."""
    rest = set(goal.rest_days)
    usable_idx = [i for i, name in enumerate(DAY_NAMES) if name not in rest]
    minutes_per_week = round(goal.hours_per_week * 60)
    weeks_left = weeks_until(goal.exam_date, today)
    plan_weeks = plan_horizon(goal.exam_date, today)

    return ScheduleCapacity(
        weeks_left=weeks_left,
        plan_weeks=plan_weeks,
        deferred_weeks=max(0, weeks_left - plan_weeks),
        minutes_per_week=minutes_per_week,
        usable_days=[i + 1 for i in usable_idx],
        usable_day_names=[DAY_NAMES[i] for i in usable_idx],
        rest_days=[n for n in DAY_NAMES if n in rest],
        avg_minutes_per_study_day=round(minutes_per_week / len(usable_idx)) if usable_idx else 0,
    )