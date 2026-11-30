"""Unit tests for UC-05 Study Planner Agent.

Run with:
    pytest tests/test_uc05_study_planner.py -v
"""
from __future__ import annotations

import json
import uuid
from datetime import date, datetime
from unittest.mock import MagicMock, patch

import pytest

from ielts_agent.modules.study_planner import (
    StudyPlannerAgent,
    WeaknessMemoryStore,
)
from ielts_agent.modules.study_planner.models import (
    LearnerGoal,
    MemoryEntry,
    PlanStatus,
    PlacementSkillResult,
    PlacementSummary,
    StudyPlan,
    StudyPlanRequest,
    WeaknessStatus,
)
from ielts_agent.infrastructure.llm.llm import LLMResult

# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

LEARNER_ID = "learner-test-001"

VALID_JSON_RESPONSE = json.dumps(
    {
        "weeks": 8,
        "rationale": "Focus on writing grammar and speaking fluency as primary weaknesses.",
        "items": [
            {
                "week": 1,
                "day": 1,
                "activity": "Grammar drill: tense correction - Writing",
                "duration_min": 30,
                "target_weakness_keys": ["WRT.GRA.TENSE"],
            },
            {
                "week": 1,
                "day": 2,
                "activity": "Fluency practice: reducing fillers - Speaking",
                "duration_min": 25,
                "target_weakness_keys": ["SPK.FC.FILLER"],
            },
        ],
    }
)


def _make_memory_entry(
    weakness_key: str = "WRT.GRA.TENSE",
    skill: str = "Writing",
    category: str = "Grammar",
    weakness: str = "Incorrect tense usage",
    count: int = 1,
    mastery: float = 0.0,
    status: WeaknessStatus = WeaknessStatus.active,
) -> MemoryEntry:
    now = datetime.utcnow()
    return MemoryEntry(
        id=str(uuid.uuid4()),
        learner_id=LEARNER_ID,
        weakness_key=weakness_key,
        skill=skill,
        category=category,
        weakness=weakness,
        count=count,
        mastery=mastery,
        status=status,
        first_seen=now,
        last_seen=now,
    )


def _make_request(memory_entries: list[MemoryEntry] | None = None) -> StudyPlanRequest:
    return StudyPlanRequest(
        learner_id=LEARNER_ID,
        goal=LearnerGoal(
            target_band=7.0,
            exam_date=date(2027, 6, 1),
            hours_per_week=10.0,
            rest_days=["Saturday", "Sunday"],
        ),
        placement=PlacementSummary(
            overall_estimate=6.0,
            recommended_focus=["Writing", "Speaking"],
            skill_results=[
                PlacementSkillResult(
                    skill="Writing",
                    band_estimate=5.5,
                    band_low=5.0,
                    band_high=6.0,
                    confidence=0.8,
                ),
                PlacementSkillResult(
                    skill="Speaking",
                    band_estimate=6.0,
                    band_low=5.5,
                    band_high=6.5,
                    confidence=0.75,
                ),
            ],
        ),
        memory_entries=memory_entries or [
            _make_memory_entry("WRT.GRA.TENSE", count=5),
            _make_memory_entry("SPK.FC.FILLER", skill="Speaking", category="Fluency", weakness="Uses too many fillers", count=4),
        ],
    )


def _make_llm_result(content: str) -> LLMResult:
    return LLMResult(
        content=content,
        model="gpt-4o-mini",
        usage={"input_tokens": 100, "output_tokens": 200, "total_tokens": 300},
        cached=False,
    )


def _make_mock_settings() -> MagicMock:
    settings = MagicMock()
    settings.model = "gpt-4o-mini"
    settings.temperature = 0.3
    settings.max_tokens = 2048
    settings.api_base = None
    settings.timeout_seconds = 30
    settings.cache_enabled = False
    settings.cache_max_entries = 100
    settings.cache_ttl_seconds = 3600
    settings.langfuse_capture_inputs = False
    settings.langfuse_capture_outputs = False
    return settings


def _make_llm_client_with_mock_fn(settings: MagicMock, side_effect=None, return_value=None) -> MagicMock:
    """Return a MagicMock that looks like an LLMClient with a patched .chat()."""
    mock = MagicMock()
    if side_effect is not None:
        mock.chat.side_effect = side_effect
    elif return_value is not None:
        mock.chat.return_value = return_value
    return mock


# ---------------------------------------------------------------------------
# Tests: WeaknessMemoryStore
# ---------------------------------------------------------------------------

class TestWeaknessMemoryStore:
    """Tests for the in-memory weakness memory store."""

    def test_upsert_creates_new_entry(self) -> None:
        store = WeaknessMemoryStore()
        entry = store.upsert(
            learner_id=LEARNER_ID,
            weakness_key="WRT.GRA.TENSE",
            skill="Writing",
            category="Grammar",
            weakness="Incorrect tense usage",
        )
        assert entry.learner_id == LEARNER_ID
        assert entry.weakness_key == "WRT.GRA.TENSE"
        assert entry.count == 1
        assert entry.mastery == 0.0
        assert entry.status == WeaknessStatus.active
        assert entry.id  # must have a non-empty ID

    def test_upsert_second_call_increments_count(self) -> None:
        store = WeaknessMemoryStore()
        store.upsert(
            learner_id=LEARNER_ID,
            weakness_key="WRT.GRA.TENSE",
            skill="Writing",
            category="Grammar",
            weakness="Incorrect tense usage",
        )
        entry2 = store.upsert(
            learner_id=LEARNER_ID,
            weakness_key="WRT.GRA.TENSE",
            skill="Writing",
            category="Grammar",
            weakness="Incorrect tense usage",
        )
        assert entry2.count == 2

    def test_upsert_multiple_times_increments_correctly(self) -> None:
        store = WeaknessMemoryStore()
        for _ in range(5):
            entry = store.upsert(
                learner_id=LEARNER_ID,
                weakness_key="RDG.PARA.PARAPHRASE",
                skill="Reading",
                category="Paraphrasing",
                weakness="Fails to detect paraphrase",
            )
        assert entry.count == 5

    def test_upsert_status_becomes_active_when_count_gt3_mastery_low(self) -> None:
        store = WeaknessMemoryStore()
        # Create entry, then increment to count=4 (> 3) with mastery staying 0
        for _ in range(4):
            entry = store.upsert(
                learner_id=LEARNER_ID,
                weakness_key="SPK.LR.COLLOC",
                skill="Speaking",
                category="Lexical Resource",
                weakness="Collocation errors",
            )
        assert entry.count == 4
        assert entry.status == WeaknessStatus.active  # mastery < 0.4

    def test_upsert_status_becomes_improving_when_count_gt3_mastery_ok(self) -> None:
        store = WeaknessMemoryStore()
        # Seed with a high-mastery entry
        seed = store.upsert(
            learner_id=LEARNER_ID,
            weakness_key="SPK.LR.COLLOC",
            skill="Speaking",
            category="Lexical Resource",
            weakness="Collocation errors",
        )
        store.update_mastery(seed.id, delta=0.6)  # mastery = 0.6 now

        # Keep upserting until count > 3
        for _ in range(3):
            entry = store.upsert(
                learner_id=LEARNER_ID,
                weakness_key="SPK.LR.COLLOC",
                skill="Speaking",
                category="Lexical Resource",
                weakness="Collocation errors",
            )
        assert entry.count == 4
        assert entry.status == WeaknessStatus.improving

    def test_update_mastery_clips_to_1(self) -> None:
        store = WeaknessMemoryStore()
        entry = store.upsert(
            learner_id=LEARNER_ID,
            weakness_key="WRT.GRA.TENSE",
            skill="Writing",
            category="Grammar",
            weakness="Tense errors",
        )
        updated = store.update_mastery(entry.id, delta=2.0)
        assert updated is not None
        assert updated.mastery == 1.0
        assert updated.status == WeaknessStatus.resolved

    def test_update_mastery_clips_to_0(self) -> None:
        store = WeaknessMemoryStore()
        entry = store.upsert(
            learner_id=LEARNER_ID,
            weakness_key="WRT.GRA.TENSE",
            skill="Writing",
            category="Grammar",
            weakness="Tense errors",
        )
        updated = store.update_mastery(entry.id, delta=-5.0)
        assert updated is not None
        assert updated.mastery == 0.0
        assert updated.status == WeaknessStatus.active

    def test_update_mastery_improving_threshold(self) -> None:
        store = WeaknessMemoryStore()
        entry = store.upsert(
            learner_id=LEARNER_ID,
            weakness_key="WRT.GRA.TENSE",
            skill="Writing",
            category="Grammar",
            weakness="Tense errors",
        )
        updated = store.update_mastery(entry.id, delta=0.6)
        assert updated is not None
        assert updated.status == WeaknessStatus.improving

    def test_update_mastery_resolved_threshold(self) -> None:
        store = WeaknessMemoryStore()
        entry = store.upsert(
            learner_id=LEARNER_ID,
            weakness_key="WRT.GRA.TENSE",
            skill="Writing",
            category="Grammar",
            weakness="Tense errors",
        )
        updated = store.update_mastery(entry.id, delta=0.9)
        assert updated is not None
        assert updated.status == WeaknessStatus.resolved

    def test_update_mastery_returns_none_for_missing_entry(self) -> None:
        store = WeaknessMemoryStore()
        result = store.update_mastery("nonexistent-id", delta=0.1)
        assert result is None

    def test_get_active_weaknesses_filters_resolved(self) -> None:
        store = WeaknessMemoryStore()
        e1 = store.upsert(LEARNER_ID, "WRT.GRA.TENSE", "Writing", "Grammar", "Tense errors")
        e2 = store.upsert(LEARNER_ID, "SPK.FC.FILLER", "Speaking", "Fluency", "Filler words")
        # Resolve e1
        store.update_mastery(e1.id, delta=0.9)

        active = store.get_active_weaknesses(LEARNER_ID)
        ids = [e.id for e in active]
        assert e1.id not in ids
        assert e2.id in ids

    def test_get_active_weaknesses_sorted_by_count_desc_mastery_asc(self) -> None:
        store = WeaknessMemoryStore()
        e1 = store.upsert(LEARNER_ID, "WRT.GRA.TENSE", "Writing", "Grammar", "Tense errors")
        e2 = store.upsert(LEARNER_ID, "SPK.FC.FILLER", "Speaking", "Fluency", "Filler words")
        # Give e2 a higher count
        for _ in range(3):
            store.upsert(LEARNER_ID, "SPK.FC.FILLER", "Speaking", "Fluency", "Filler words")

        active = store.get_active_weaknesses(LEARNER_ID)
        assert active[0].weakness_key == "SPK.FC.FILLER"

    def test_get_active_weaknesses_respects_limit(self) -> None:
        store = WeaknessMemoryStore()
        # Keys must match ^[A-Z]{3}\.[A-Z_]+\.[A-Z_]+$ — letters only, no digits
        alpha_suffixes = [
            "KEYA", "KEYB", "KEYC", "KEYD", "KEYE",
            "KEYF", "KEYG", "KEYH", "KEYI", "KEYJ",
        ]
        keys = [f"WRT.GRA.{suffix}" for suffix in alpha_suffixes]
        for i, key in enumerate(keys):
            store.upsert(LEARNER_ID, key, "Writing", "Grammar", f"Weakness {i}")
        result = store.get_active_weaknesses(LEARNER_ID, limit=5)
        assert len(result) == 5

    def test_iter_all_yields_all_entries_for_learner(self) -> None:
        store = WeaknessMemoryStore()
        store.upsert(LEARNER_ID, "WRT.GRA.TENSE", "Writing", "Grammar", "Tense errors")
        store.upsert(LEARNER_ID, "SPK.FC.FILLER", "Speaking", "Fluency", "Filler words")
        store.upsert("other-learner", "RDG.PARA.PARAPHRASE", "Reading", "Paraphrase", "Paraphrase errors")

        all_entries = list(store.iter_all(LEARNER_ID))
        assert len(all_entries) == 2
        other_entries = list(store.iter_all("other-learner"))
        assert len(other_entries) == 1


# ---------------------------------------------------------------------------
# Tests: StudyPlannerAgent — happy path
# ---------------------------------------------------------------------------

class TestStudyPlannerAgentHappyPath:
    """Tests for the LangGraph planner agent with a cooperative mock LLM."""

    def _make_agent_with_mock_llm(self, llm_content: str) -> tuple[StudyPlannerAgent, MagicMock]:
        """Return an agent whose LLMClient always returns *llm_content*.

        We pass a dummy ``completion_fn`` to ``LLMClient`` so that the
        constructor never tries to import the optional ``litellm`` package,
        then immediately replace ``agent._llm`` with a MagicMock whose
        ``.chat()`` returns the desired content.
        """
        from ielts_agent.infrastructure.llm.llm import LLMClient

        settings = _make_mock_settings()
        dummy_completion = MagicMock()  # never actually called
        llm = LLMClient(settings, completion_fn=dummy_completion)
        agent = StudyPlannerAgent.__new__(StudyPlannerAgent)
        agent._llm = llm
        agent._graph = None  # placeholder

        mock_llm = MagicMock()
        mock_llm.chat.return_value = _make_llm_result(llm_content)
        agent._llm = mock_llm
        agent._graph = agent._build_graph()

        return agent, mock_llm

    def test_plan_returns_study_plan_on_valid_json(self) -> None:
        agent, mock_llm = self._make_agent_with_mock_llm(VALID_JSON_RESPONSE)
        request = _make_request()
        plan = agent.plan(request)

        assert isinstance(plan, StudyPlan)
        assert plan.learner_id == LEARNER_ID
        assert plan.status == PlanStatus.proposed
        assert len(plan.items) == 2
        assert plan.rationale == "Focus on writing grammar and speaking fluency as primary weaknesses."

    def test_plan_items_have_correct_activities(self) -> None:
        agent, _ = self._make_agent_with_mock_llm(VALID_JSON_RESPONSE)
        request = _make_request()
        plan = agent.plan(request)

        activities = [item.activity for item in plan.items]
        assert "Grammar drill: tense correction - Writing" in activities
        assert "Fluency practice: reducing fillers - Speaking" in activities

    def test_plan_items_targets_are_linked_to_memory_entries(self) -> None:
        agent, _ = self._make_agent_with_mock_llm(VALID_JSON_RESPONSE)
        request = _make_request()
        plan = agent.plan(request)

        # At least one item should have a target linked to the WRT.GRA.TENSE entry
        tense_entry_id = next(
            e.id for e in request.memory_entries if e.weakness_key == "WRT.GRA.TENSE"
        )
        all_target_ids = {
            t.entry_id for item in plan.items for t in item.targets
        }
        assert tense_entry_id in all_target_ids

    def test_plan_version_is_1_for_fresh_plan(self) -> None:
        agent, _ = self._make_agent_with_mock_llm(VALID_JSON_RESPONSE)
        request = _make_request()
        plan = agent.plan(request)
        assert plan.version == 1

    def test_plan_version_increments_on_replan(self) -> None:
        agent, _ = self._make_agent_with_mock_llm(VALID_JSON_RESPONSE)
        now = datetime.utcnow()
        existing_plan = StudyPlan(
            id=str(uuid.uuid4()),
            learner_id=LEARNER_ID,
            version=3,
            status=PlanStatus.active,
            items=[],
            generated_at=now,
        )
        request = _make_request()
        request = request.model_copy(update={"current_plan": existing_plan})
        plan = agent.plan(request)
        assert plan.version == 4

    def test_plan_generated_at_is_set(self) -> None:
        agent, _ = self._make_agent_with_mock_llm(VALID_JSON_RESPONSE)
        request = _make_request()
        plan = agent.plan(request)
        assert isinstance(plan.generated_at, datetime)


# ---------------------------------------------------------------------------
# Tests: StudyPlannerAgent — regeneration path
# ---------------------------------------------------------------------------

class TestStudyPlannerAgentRegeneration:
    """Tests for the retry / regeneration path in the LangGraph workflow."""

    def _make_agent(self) -> StudyPlannerAgent:
        """Create a StudyPlannerAgent with a no-op completion_fn so litellm is not needed."""
        from ielts_agent.infrastructure.llm.llm import LLMClient

        settings = _make_mock_settings()
        dummy_completion = MagicMock()
        agent = StudyPlannerAgent.__new__(StudyPlannerAgent)
        agent._llm = LLMClient(settings, completion_fn=dummy_completion)
        agent._graph = None
        return agent

    def test_plan_retries_on_malformed_json_then_succeeds(self) -> None:
        """LLM returns malformed JSON on attempt 1, valid JSON on attempt 2."""
        agent = self._make_agent()

        malformed = "Sorry, here is the plan: {invalid json!!!"
        valid = VALID_JSON_RESPONSE

        mock_llm = MagicMock()
        # First call → malformed, second call → valid
        mock_llm.chat.side_effect = [
            _make_llm_result(malformed),
            _make_llm_result(valid),
        ]
        agent._llm = mock_llm
        agent._graph = agent._build_graph()

        request = _make_request()
        plan = agent.plan(request)

        assert isinstance(plan, StudyPlan)
        # LLM should have been called twice: once to generate, once to regenerate
        assert mock_llm.chat.call_count == 2

    def test_plan_raises_after_max_failed_attempts(self) -> None:
        """LLM always returns malformed JSON → RuntimeError after max attempts."""
        agent = self._make_agent()

        mock_llm = MagicMock()
        mock_llm.chat.return_value = _make_llm_result("Not JSON at all")
        agent._llm = mock_llm
        agent._graph = agent._build_graph()

        request = _make_request()
        with pytest.raises(RuntimeError, match="failed to produce a valid plan"):
            agent.plan(request)

    def test_regenerate_appends_error_context_to_messages(self) -> None:
        """Verify the regeneration call passes more messages than the initial call."""
        agent = self._make_agent()

        call_messages: list[list] = []

        def capture_chat(**kwargs):  # noqa: ANN202
            call_messages.append(list(kwargs["messages"]))
            if len(call_messages) == 1:
                return _make_llm_result("bad json {")
            return _make_llm_result(VALID_JSON_RESPONSE)

        mock_llm = MagicMock()
        mock_llm.chat.side_effect = capture_chat
        agent._llm = mock_llm
        agent._graph = agent._build_graph()

        request = _make_request()
        agent.plan(request)

        # Regeneration messages should be longer than initial messages
        assert len(call_messages) == 2
        assert len(call_messages[1]) > len(call_messages[0])
