"""Prompt builders for UC-05 Study Planner Agent (English prompts, English JSON output)."""
from __future__ import annotations

from .capacity import compute_capacity
from .context import summarize_plan
from .capacity import weeks_until as _weeks_until  # noqa: F401  (kept for backward compatibility)
from .models import ScheduleCapacity, StudyPlanRequest
from .validators import TOP_PRIORITY_COUNT, top_weaknesses


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _format_placement(request: StudyPlanRequest) -> str:
    """Render a concise placement block, or a fallback when absent."""
    if request.placement is None:
        return "  No placement result yet."

    lines = [f"  Estimated overall band: {request.placement.overall_estimate:.1f}"]
    for sr in request.placement.skill_results:
        lines.append(
            f"  - {sr.skill}: {sr.band_estimate:.1f} "
            f"(range {sr.band_low:.1f}-{sr.band_high:.1f}, confidence {sr.confidence:.0%})"
        )
    if request.placement.recommended_focus:
        lines.append("  Recommended focus: " + ", ".join(request.placement.recommended_focus))
    return "\n".join(lines)


def _format_weaknesses(request: StudyPlanRequest) -> str:
    """Render weaknesses sorted by count desc, mastery asc."""
    entries = sorted(request.memory_entries, key=lambda e: (-e.count, e.mastery))
    if not entries:
        return "  No weaknesses recorded yet."

    return "\n".join(
        f"  {rank}. [{e.weakness_key}] {e.weakness} "
        f"(skill: {e.skill}, category: {e.category}, observed: {e.count}x, "
        f"mastery: {e.mastery:.0%}, status: {e.status.value})"
        for rank, e in enumerate(entries, start=1)
    )


def _format_replan_note(request: StudyPlanRequest) -> str:
    """Return a replanning note (with a compact digest) when a current_plan exists."""
    if request.current_plan is None:
        return ""
    plan = request.current_plan
    return (
        f"\n## Current plan (version {plan.version}, status: {plan.status.value})\n"
        "The learner asked for a new plan. Improve on the old one: fix what did not work "
        "and adapt to the mastery progress shown above.\n"
        f"{summarize_plan(plan, request.memory_entries)}\n"
    )


def _format_priority(request: StudyPlanRequest) -> str:
    """Name the top-3 weaknesses that at least 70% of the activities must target."""
    top = top_weaknesses(request, TOP_PRIORITY_COUNT)
    if not top:
        return ""
    keys = ", ".join(f"[{e.weakness_key}]" for e in top)
    skills = ", ".join(sorted({e.skill for e in top}))
    return (
        f"\n## Top-{len(top)} priority weaknesses\n"
        "At least 70% of ALL activities must list at least one of these keys in "
        f"target_weakness_keys: {keys}\n"
        f"Priority skill(s): {skills}. Plan 4 priority activities for every 1 other activity "
        "in EACH week (80%). Count activities, not minutes. Only attach a key when the "
        "activity actually practices that weakness and its skill matches. Cover other "
        "required weaknesses in the remaining activities.\n"
    )


def _format_capacity(cap: ScheduleCapacity) -> str:
    """Render the precomputed time budget (the LLM must not redo this arithmetic)."""
    days = ", ".join(f"{d} ({name})" for d, name in zip(cap.usable_days, cap.usable_day_names))
    lines = [
        f"- Weeks left until the exam: {cap.weeks_left}",
        f"- Plan ONLY weeks 1-{cap.plan_weeks} in detail.",
    ]
    if cap.deferred_weeks:
        lines.append(
            f"  The other {cap.deferred_weeks} week(s) will be planned later when the learner "
            "asks for a replan. Do NOT create items for them."
        )
    lines += [
        f"- Weekly budget: {cap.minutes_per_week} minutes (hours_per_week x 60). The total "
        "duration_min of EVERY week must be close to this number and must NOT exceed it.",
        f"- Allowed days: {days}.",
        "- Rest days (never schedule): " + (", ".join(cap.rest_days) if cap.rest_days else "none"),
        f"- Hint: about {cap.avg_minutes_per_study_day} minutes per study day.",
    ]
    return "\n".join(lines)


_SYSTEM_PROMPT = """\
You are an IELTS study-plan expert with over 10 years of experience. Build a realistic and \
effective study plan from the learner's verified history, placement result and goal. When no \
history exists, create an honest starter plan without claiming to know the learner's ability.

Planning rules:
1. Schedule only on the allowed days listed under "Planning limits". Never use a rest day.
2. When weaknesses are present, address the top 5. When no weakness history is present, make a \
balanced starter plan across Reading, Writing, Listening and Speaking, with short diagnostic \
activities in the first week. Do not invent weaknesses, scores, or a learner profile.
3. Every activity must be concrete: name the skill, the grammar/vocabulary topic and the task \
type. Good examples: 'Grammar drill: tense correction - Writing', \
'Practice True/False/Not Given - Reading', 'Vocabulary: collocations with make/do'.
4. Use nearly the whole weekly budget: each week's total duration_min must be close to \
hours_per_week x 60 minutes and must NOT exceed it. Every week from 1 to the last week of the \
planning window needs at least one activity.
5. Plan only the weeks inside the planning window.
6. The "skill" of an activity (Reading, Writing, Listening, Speaking or General) must equal the \
skill of EVERY weakness listed in its target_weakness_keys. An activity may target weaknesses \
of one skill only; split it if the weaknesses belong to different skills. An activity with no \
weakness (mock test, general review) uses target_weakness_keys = [] and a fitting skill or \
'General'.
7. When priority weaknesses are listed, at least 70% of activities must target one. When none \
are listed, leave target_weakness_keys empty and divide activity time across the four skills, \
guided by the learner's goal rather than unsupported assumptions.

OUTPUT: return ONLY one valid JSON object (no markdown, no text outside the JSON):
{
  "weeks": <int, number of weeks planned in detail>,
  "rationale": "<string - short English explanation of the plan>",
  "items": [
    {
      "week": <int>,
      "day": <int 1-7, where 1=Monday>,
      "skill": "<Reading|Writing|Listening|Speaking|General>",
      "activity": "<string>",
      "duration_min": <int>,
      "target_weakness_keys": ["<weakness_key>", ...]
    }
  ]
}
All string values in the JSON must be in English."""


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def build_planner_messages(
    request: StudyPlanRequest,
    capacity: ScheduleCapacity | None = None,
    extra_instructions: str | None = None,
) -> list[dict]:
    """Build the LLM messages list for the study-planner generation call.

    Args:
        request: Learner data.
        capacity: Precomputed time budget; computed from the goal when omitted.
        extra_instructions: Optional extra guidance from an orchestrating agent.
    """
    cap = capacity or compute_capacity(request.goal)
    rest_days_str = ", ".join(request.goal.rest_days) if request.goal.rest_days else "None"

    extra_block = ""
    if extra_instructions and extra_instructions.strip():
        extra_block = f"\n## Extra guidance from the orchestrator\n{extra_instructions.strip()}\n"

    user_content = (
        "## Learner\n\n"
        f"Learner ID: {request.learner_id}\n\n"
        "## Goal\n"
        f"- Target band: {request.goal.target_band}\n"
        f"- Exam date: {request.goal.exam_date.isoformat()}\n"
        f"- Study hours per week: {request.goal.hours_per_week:.1f}\n"
        f"- Rest days: {rest_days_str}\n\n"
        "## Planning limits\n"
        f"{_format_capacity(cap)}\n\n"
        "## Placement result\n"
        f"{_format_placement(request)}\n\n"
        "## Long-term weaknesses (from memory)\n"
        f"{_format_weaknesses(request)}\n"
        f"{_format_priority(request)}"
        f"{_format_replan_note(request)}"
        f"{extra_block}\n"
        f"Create a detailed schedule for weeks 1-{cap.plan_weeks}. "
        + (
            "Use at least 4 priority-targeting activities for every other activity in each week. "
            "Make sure each of the top-5 weaknesses appears in `target_weakness_keys` of at least "
            "one activity, and that each activity's `skill` matches the skill of its weaknesses. "
            if request.memory_entries else
            "Use a balanced starter schedule across the four skills, include short diagnostic "
            "tasks early, and keep every target_weakness_keys array empty. State in rationale "
            "that personalization will improve after real practice history is collected. "
        )
        + "Return the JSON now."
    )

    return [
        {"role": "system", "content": _SYSTEM_PROMPT},
        {"role": "user", "content": user_content},
    ]
