"""Pydantic data models for UC-05 Study Planner Agent."""
from __future__ import annotations

from datetime import date, datetime
from enum import Enum
from typing import Annotated, Literal

from pydantic import BaseModel, Field, field_validator, model_validator
import re


# ---------------------------------------------------------------------------
# Enumerations
# ---------------------------------------------------------------------------

class WeaknessStatus(str, Enum):
    """Lifecycle state of a tracked weakness in MEMORY_ENTRY."""

    active = "active"
    improving = "improving"
    resolved = "resolved"


class PlanStatus(str, Enum):
    """Lifecycle state of a STUDY_PLAN record."""

    proposed = "proposed"
    active = "active"
    rejected = "rejected"
    superseded = "superseded"


# ---------------------------------------------------------------------------
# Core domain models (mirror ERD-3 entities)
# ---------------------------------------------------------------------------

class MemoryEntry(BaseModel):
    """A single long-term weakness record stored in MEMORY_ENTRY.

    Maps directly to the ERD-3 table. ``weakness_key`` uses the taxonomy
    code format ``^[A-Z]{3}\\.[A-Z_]+\\.[A-Z_]+$``, e.g. ``WRT.GRA.TENSE``.
    """

    id: str
    learner_id: str
    weakness_key: str = Field(..., description="Taxonomy code, e.g. WRT.GRA.TENSE")
    skill: str = Field(..., description="IELTS skill: Reading, Writing, Listening, Speaking")
    category: str = Field(..., description="Sub-category within the skill")
    weakness: str = Field(..., description="Human-readable description of the weakness")
    count: int = Field(default=1, ge=1, description="Number of times this weakness was observed")
    mastery: float = Field(
        default=0.0,
        ge=0.0,
        le=1.0,
        description="Mastery level from 0.0 (no mastery) to 1.0 (fully mastered)",
    )
    status: WeaknessStatus = WeaknessStatus.active
    clean_streak: int = Field(
        default=0,
        ge=0,
        description="Consecutive relevant sessions with no repeat of this weakness",
    )
    first_seen: datetime
    last_seen: datetime

    @field_validator("weakness_key")
    @classmethod
    def validate_weakness_key(cls, v: str) -> str:
        pattern = r"^[A-Z]{3}\.[A-Z_]+\.[A-Z_]+$"
        if not re.match(pattern, v):
            raise ValueError(
                f"weakness_key '{v}' does not match expected format "
                "'^[A-Z]{3}\\.[A-Z_]+\\.[A-Z_]+$', e.g. 'WRT.GRA.TENSE'"
            )
        return v


class LearnerGoal(BaseModel):
    """Target band and scheduling preferences from the LEARNER_GOAL table."""

    target_band: float = Field(..., ge=1.0, le=9.0, description="IELTS target band score (1.0–9.0)")
    exam_date: date = Field(..., description="Planned exam date")
    hours_per_week: float = Field(..., gt=0, description="Study hours available per week")
    rest_days: list[str] = Field(
        default_factory=list,
        description="Day names on which the learner does not study, e.g. ['Saturday', 'Sunday']",
    )

    @field_validator("rest_days")
    @classmethod
    def validate_rest_days(cls, v: list[str]) -> list[str]:
        valid = {
            "Monday", "Tuesday", "Wednesday", "Thursday",
            "Friday", "Saturday", "Sunday",
        }
        for day in v:
            if day not in valid:
                raise ValueError(f"'{day}' is not a valid day name. Must be one of {sorted(valid)}")
        return v


class PlacementSkillResult(BaseModel):
    """Band estimate for a single IELTS skill from PLACEMENT_SKILL_RESULT."""

    skill: str = Field(..., description="IELTS skill name")
    band_estimate: float = Field(..., ge=0.0, le=9.0)
    band_low: float = Field(..., ge=0.0, le=9.0)
    band_high: float = Field(..., ge=0.0, le=9.0)
    confidence: float = Field(..., ge=0.0, le=1.0)


class PlacementSummary(BaseModel):
    """Aggregated placement result from PLACEMENT_RESULT + PLACEMENT_SKILL_RESULT."""

    overall_estimate: float = Field(..., ge=0.0, le=9.0)
    recommended_focus: list[str] = Field(
        default_factory=list,
        description="Skills or topics recommended for focus based on placement",
    )
    skill_results: list[PlacementSkillResult] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Study plan models (mirror PLAN_ITEM, PLAN_ITEM_TARGET, STUDY_PLAN)
# ---------------------------------------------------------------------------

class PlanItemTarget(BaseModel):
    """Join between a plan item and a memory entry (PLAN_ITEM_TARGET table)."""

    entry_id: str = Field(..., description="FK to MEMORY_ENTRY.id — the weakness being targeted")


class PlanItem(BaseModel):
    """A single scheduled activity within a study plan (PLAN_ITEM table)."""

    week: int = Field(..., ge=1, description="Study week number (1-indexed)")
    day: int = Field(..., ge=1, le=7, description="Day of week (1=Monday … 7=Sunday)")
    activity: str = Field(..., description="Concrete description of the study activity")
    duration_min: int = Field(..., gt=0, description="Duration of the activity in minutes")
    skill: str | None = Field(
        default=None,
        description="Reading, Writing, Listening, Speaking or General (not persisted in PLAN_ITEM)",
    )
    item_id: str | None = Field(default=None, description="DB primary key; None before persistence")
    targets: list[PlanItemTarget] = Field(
        default_factory=list,
        description="Weaknesses this activity targets",
    )


class StudyPlan(BaseModel):
    """A full personalised study plan (STUDY_PLAN + PLAN_ITEM records)."""

    id: str = Field(..., description="UUID primary key")
    learner_id: str
    version: int = Field(default=1, ge=1)
    status: PlanStatus = PlanStatus.proposed
    items: list[PlanItem] = Field(default_factory=list)
    generated_at: datetime
    rationale: str = Field(
        default="",
        description="LLM-generated natural-language explanation of the plan",
    )
    reject_reason: str | None = Field(
        default=None, description="Why the learner rejected this plan (status=rejected)"
    )
    review_thread_id: str | None = Field(
        default=None, description="LangGraph thread waiting for the learner's decision (proposed plans)"
    )


# ---------------------------------------------------------------------------
# Request / input envelope
# ---------------------------------------------------------------------------

class StudyPlanRequest(BaseModel):
    """Input to the UC-05 planner agent."""

    learner_id: str
    goal: LearnerGoal
    placement: PlacementSummary | None = Field(
        default=None,
        description="Most recent placement result; None if learner has not taken placement yet",
    )
    memory_entries: list[MemoryEntry] = Field(
        default_factory=list,
        description="Active/improving weaknesses to be addressed by the new plan",
    )
    current_plan: StudyPlan | None = Field(
        default=None,
        description="Existing plan when replanning; None for a fresh plan",
    )


class WeaknessObservation(BaseModel):
    """A verified error signal that may be merged into learner memory.

    Observations are deliberately structured input from an assessment pipeline,
    not free-form learner chat.  The attempt and excerpt make the write
    auditable and prevent unsupported claims (for example, a claimed band) from
    becoming long-term memory.
    """

    weakness_key: str
    skill: str
    category: str
    weakness: str
    attempt_id: str
    quote_or_item_id: str = Field(min_length=1)


# ---------------------------------------------------------------------------
# Precomputed time budget (built by capacity.compute_capacity)
# ---------------------------------------------------------------------------

class ScheduleCapacity(BaseModel):
    """Weeks / minutes / usable days derived from the learner's goal."""

    weeks_left: int = Field(..., ge=0, description="Whole weeks until the exam")
    plan_weeks: int = Field(..., ge=1, description="Weeks planned in detail")
    deferred_weeks: int = Field(..., ge=0, description="Weeks left for a later replan")
    minutes_per_week: int = Field(..., ge=0)
    usable_days: list[int] = Field(default_factory=list, description="1=Monday .. 7=Sunday")
    usable_day_names: list[str] = Field(default_factory=list)
    rest_days: list[str] = Field(default_factory=list)
    avg_minutes_per_study_day: int = Field(default=0, ge=0)
