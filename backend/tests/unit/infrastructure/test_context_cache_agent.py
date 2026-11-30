"""Tests: context engineering, prompt caching, llm cached-token reporting, UC-05 agent."""
from __future__ import annotations

import json
from datetime import date, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from ielts_agent.modules.study_planner.context import fit_context, summarize_plan
from ielts_agent.modules.study_planner.models import (
    LearnerGoal, MemoryEntry, PlanItem, PlanItemTarget, StudyPlan, StudyPlanRequest,
    WeaknessStatus,
)
from ielts_agent.infrastructure.llm.prompt_cache import apply_prompt_cache, supports_cache_control

NOW = datetime(2026, 11, 6)


def entry(i: int, skill="Reading", count=1, mastery=0.0, status=WeaknessStatus.active, text="w"):
    return MemoryEntry(
        id=f"e{i}", learner_id="L", weakness_key=f"{skill[:3].upper()}.CAT.K{chr(65 + i)}",
        skill=skill, category="c", weakness=text, count=count, mastery=mastery,
        status=status, first_seen=NOW, last_seen=NOW,
    )


def request(entries, current_plan=None):
    return StudyPlanRequest(
        learner_id="L",
        goal=LearnerGoal(target_band=6.5, exam_date=date.today() + timedelta(days=200),
                         hours_per_week=6, rest_days=["Sunday"]),
        memory_entries=entries, current_plan=current_plan,
    )


# ---------------------------- context engineering ----------------------------

def test_fit_context_keeps_top5_and_limits_size():
    entries = [entry(i, count=20 - i, skill="Reading") for i in range(12)]
    fitted, report = fit_context(request(entries))
    keys = [e.weakness_key for e in fitted.memory_entries]
    assert keys[:5] == [e.weakness_key for e in entries[:5]]
    assert report.kept == len(keys) <= 8 and len(report.dropped_keys) == 12 - report.kept


def test_fit_context_prefers_uncovered_skills_and_drops_resolved():
    entries = [entry(i, count=30 - i, skill="Reading") for i in range(6)]
    entries.append(entry(6, skill="Listening", count=1))
    entries.append(entry(7, skill="Speaking", count=2, status=WeaknessStatus.resolved))
    fitted, _ = fit_context(request(entries), max_items=6)
    skills = {e.skill for e in fitted.memory_entries}
    assert "Listening" in skills and "Speaking" not in skills


def test_fit_context_respects_token_budget_but_never_drops_top5():
    entries = [entry(i, count=20 - i, text="x" * 300) for i in range(10)]
    fitted, _ = fit_context(request(entries), token_budget=1)
    assert len(fitted.memory_entries) == 5
    assert all(len(e.weakness) <= 160 for e in fitted.memory_entries)


def test_summarize_plan():
    es = [entry(0, count=5), entry(1, count=4)]
    plan = StudyPlan(
        id="p", learner_id="L", generated_at=NOW,
        items=[PlanItem(week=2, day=1, activity="a", duration_min=60, skill="Reading",
                        targets=[PlanItemTarget(entry_id="e0"), PlanItemTarget(entry_id="gone")])],
    )
    text = summarize_plan(plan, es)
    assert "weeks 1-2" in text and "Reading 60" in text
    assert es[0].weakness_key in text and "no longer active" in text
    assert f"did NOT target: {es[1].weakness_key}" in text


# ------------------------------- prompt caching -------------------------------

MSGS = [
    {"role": "system", "content": "sys"},
    {"role": "user", "content": "first"},
    {"role": "assistant", "content": "bad"},
    {"role": "user", "content": "fix"},
]


def test_prompt_cache_marks_stable_prefix_only():
    out = apply_prompt_cache(MSGS, "openrouter/anthropic/claude-sonnet-4")
    assert out[0]["content"][0]["cache_control"] == {"type": "ephemeral"}
    assert out[1]["content"][0]["cache_control"] == {"type": "ephemeral"}
    assert out[2]["content"] == "bad" and out[3]["content"] == "fix"
    assert MSGS[0]["content"] == "sys"          # input not mutated


def test_prompt_cache_noop_for_auto_cache_providers():
    out = apply_prompt_cache(MSGS, "openrouter/openai/gpt-4o-mini")
    assert out == MSGS and not supports_cache_control("deepseek/deepseek-chat")


def test_prompt_cache_is_idempotent():
    once = apply_prompt_cache(MSGS, "anthropic/claude-3-5-sonnet")
    twice = apply_prompt_cache(once, "anthropic/claude-3-5-sonnet")
    assert once == twice


# ------------------------- llm.py: hook + cached tokens -------------------------

def _llm(model):
    from ielts_agent.infrastructure.llm.llm import LLMClient
    seen = {}

    def completion(**kw):
        seen.update(kw)
        usage = SimpleNamespace(prompt_tokens=1500, completion_tokens=10, total_tokens=1510,
                                prompt_tokens_details=SimpleNamespace(cached_tokens=1200))
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content="hi"))],
                               usage=usage, model=model)

    settings = SimpleNamespace(
        model=model, temperature=0.2, max_tokens=100, cache_enabled=False, cache_max_entries=4,
        cache_ttl_seconds=1, api_base=None, timeout_seconds=5, langfuse_capture_inputs=False,
        langfuse_capture_outputs=False, openrouter_api_keys=(),
    )
    return LLMClient(settings, completion_fn=completion, tracer=_NullTracer()), seen


class _NullTracer:
    from contextlib import contextmanager

    @contextmanager
    def request(self, **_):
        yield None

    @contextmanager
    def generation(self, **_):
        yield None

    def cache_event(self, **_): ...
    def flush(self): ...


def test_llm_prompt_cache_flag_and_cached_tokens():
    llm, seen = _llm("openrouter/anthropic/claude-sonnet-4")
    result = llm.chat(operation="t", messages=MSGS, prompt_cache=True)
    assert result.prompt_cached_tokens == 1200
    assert isinstance(seen["messages"][0]["content"], list)

    llm.chat(operation="t", messages=MSGS)                       # default: untouched
    assert seen["messages"][0]["content"] == "sys"


# ------------------------------- UC-05 agent -------------------------------

def _valid_json(es, weeks=6):
    keys = [e.weakness_key for e in es]
    items = [{"week": w, "day": 1, "skill": es[0].skill, "activity": "Drill", "duration_min": 360,
              "target_weakness_keys": keys} for w in range(1, weeks + 1)]
    return json.dumps({"weeks": weeks, "rationale": "r", "items": items})


def _agent(outputs):
    from ielts_agent.modules.study_planner.agent import StudyPlannerAgent
    llm = MagicMock()
    llm.chat.side_effect = [SimpleNamespace(content=o) for o in outputs]
    agent = StudyPlannerAgent(SimpleNamespace(database_url="x"), repository=MagicMock(), llm=llm)
    return agent, llm


def test_agent_first_try_passes_capacity_and_extra_instructions():
    es = [entry(i, count=9 - i) for i in range(3)]
    agent, llm = _agent([_valid_json(es)])
    plan = agent.plan(request(es), extra_instructions="focus on timing")
    assert len(plan.items) == 6 and plan.items[0].skill == "Reading"
    kwargs = llm.chat.call_args.kwargs
    assert kwargs["prompt_cache"] is True and kwargs["use_cache"] is False
    user = kwargs["messages"][1]["content"]
    assert "focus on timing" in user and "Weekly budget: 360 minutes" in user


def test_agent_retries_with_feedback_then_succeeds():
    es = [entry(i, count=9 - i) for i in range(3)]
    agent, llm = _agent(["not json", _valid_json(es)])
    plan = agent.plan(request(es))
    assert plan is not None and llm.chat.call_count == 2
    retry = llm.chat.call_args.kwargs["messages"]
    assert retry[-2] == {"role": "assistant", "content": "not json"}
    assert "rejected" in retry[-1]["content"]
    assert retry[:2] == llm.chat.call_args_list[0].kwargs["messages"][:2]   # stable prefix


def test_agent_gives_up_after_three_attempts():
    agent, llm = _agent(["bad", "bad", "bad"])
    with pytest.raises(RuntimeError, match="3 attempt"):
        agent.plan(request([entry(0)]))
    assert llm.chat.call_count == 3


def test_agent_all_rest_days():
    agent, _ = _agent([])
    req = request([entry(0)])
    req.goal.rest_days = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
    with pytest.raises(ValueError):
        agent.plan(req)


def test_plan_skill_extra_instructions_signature():
    """StudyPlanGenerationSkill calls generator(request, extra_instructions=...)."""
    es = [entry(i, count=9 - i) for i in range(3)]
    agent, _ = _agent([_valid_json(es)])
    plan = agent.generation_skill.generate(request(es), extra_instructions="x")
    assert plan.items