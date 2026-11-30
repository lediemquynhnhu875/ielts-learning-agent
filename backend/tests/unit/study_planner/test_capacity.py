"""Tests for UC-05 capacity and UC-06 quiz helpers."""
from datetime import date

from ielts_agent.modules.study_planner.capacity import (
    DAY_NAMES, MAX_PLAN_WEEKS, compute_capacity, plan_horizon, weeks_until,
)
from ielts_agent.modules.study_planner.models import LearnerGoal
from ielts_agent.modules.srs.quiz import (
    clean_quiz_question, fallback_question, heuristic_grade, parse_grade,
)

TODAY = date(2026, 10, 25)
CARD = {"word": "consume", "meaning": "use up energy or resources", "collocation": "consume energy"}


def goal(**kw):
    base = dict(target_band=6.5, exam_date=date(2027, 2, 24), hours_per_week=6.0, rest_days=["Sunday"])
    return LearnerGoal(**{**base, **kw})


def test_weeks_and_horizon():
    assert weeks_until(date(2027, 2, 24), TODAY) == 17
    assert plan_horizon(date(2027, 2, 24), TODAY) == MAX_PLAN_WEEKS
    assert plan_horizon(date(2026, 10, 27), TODAY) == 1   # exam in 2 days
    assert weeks_until(date(2026, 1, 1), TODAY) == 0      # past exam


def test_capacity_rest_days_and_budget():
    cap = compute_capacity(goal(), today=TODAY)
    assert cap.minutes_per_week == 360
    assert cap.usable_days == [1, 2, 3, 4, 5, 6]
    assert "Sunday" not in cap.usable_day_names and cap.rest_days == ["Sunday"]
    assert cap.avg_minutes_per_study_day == 60
    assert cap.deferred_weeks == 17 - MAX_PLAN_WEEKS
    assert DAY_NAMES[0] == "Monday"


def test_capacity_all_rest_days():
    cap = compute_capacity(goal(rest_days=list(DAY_NAMES)), today=TODAY)
    assert cap.usable_days == [] and cap.avg_minutes_per_study_day == 0


def test_clean_real_llm_outputs():
    raw = ('**Quiz:** Okay, here\'s a short quiz question designed to test recall of the word '
           '"attitude" based on the provided information:\n\n**Question:** According to the '
           'vocabulary card, what is one helpful thing a "positive attitude" can do? Briefly explain.')
    out = clean_quiz_question(raw, "attitude")
    assert out.startswith("According") and out.endswith("?") and "Okay" not in out

    raw = ('**Quiz:** Okay, here\'s a short quiz question:\n\n**Question:** What does "consume" mean '
           'in "consume energy"? Choose the best option: a) create b) use up c) save \n\n\n\n'
           "Let me know if you'd like another one! 😊")
    out = clean_quiz_question(raw, "consume")
    assert out == 'What does "consume" mean in "consume energy"?'


def test_clean_falls_back():
    assert clean_quiz_question("", "invest") == fallback_question("invest")
    assert clean_quiz_question("Tell me about your day?", "invest") == fallback_question("invest")


def test_parse_grade():
    assert parse_grade('```json\n{"quality": 4, "feedback": "Good."}\n```') == (4, "Good.")
    assert parse_grade('{"quality": "3", "feedback": ""}') == (3, "Review this word again.")
    assert parse_grade('{"quality": 9, "feedback": "x"}') is None
    assert parse_grade("not json") is None


def test_heuristic_grade():
    assert heuristic_grade("", CARD)[0] == 0
    assert heuristic_grade("to use up energy", CARD)[0] == 4
    assert heuristic_grade("banana", CARD)[0] == 1
    assert heuristic_grade("Factories consume a lot of power every day", CARD)[0] == 3