from datetime import date, timedelta

from ielts_agent.modules.study_planner.models import LearnerGoal, StudyPlanRequest
from ielts_agent.modules.study_planner.validators import validate_llm_plan


def request(hours=7.5, rest_days=None):
    return StudyPlanRequest(learner_id="learner", goal=LearnerGoal(
        target_band=7, exam_date=date.today() + timedelta(days=1),
        hours_per_week=hours, rest_days=rest_days or [],
    ))


def raw_plan(durations, day=1):
    return {"weeks": 1, "rationale": "Practice", "items": [
        {"week": 1, "day": day, "activity": "Practice", "duration_min": duration}
        for duration in durations
    ]}


def test_generation_fits_over_budget_and_keeps_all_activities():
    raw = raw_plan([90] * 6)
    plan, errors = validate_llm_plan(raw, request(), fit_durations=True)
    assert not errors
    assert plan is not None
    assert [item.duration_min for item in plan.items] == [75] * 6
    assert "điều chỉnh" in plan.rationale
    assert raw["items"][0]["duration_min"] == 90
    assert validate_llm_plan(raw, request())[0] is None


def test_duration_fitting_preserves_other_constraints():
    plan, errors = validate_llm_plan(raw_plan([300, 300]), request(rest_days=["Monday"]), fit_durations=True)
    assert plan is None
    assert any("rest days" in error for error in errors)


def test_cannot_fit_when_minimum_activity_durations_exceed_budget():
    plan, errors = validate_llm_plan(raw_plan([10, 10]), request(hours=0.1), fit_durations=True)
    assert plan is None
    assert any("limit" in error for error in errors)
