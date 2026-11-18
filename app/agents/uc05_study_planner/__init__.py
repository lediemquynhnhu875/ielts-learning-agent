"""UC-05 Study Planner Agent package."""
from .memory import WeaknessMemoryStore
from .models import (
    LearnerGoal,
    MemoryEntry,
    PlacementSkillResult,
    PlacementSummary,
    PlanStatus,
    StudyPlan,
    StudyPlanRequest,
    WeaknessObservation,
    WeaknessStatus,
)

__all__ = [
    "StudyPlannerAgent",
    "WeaknessMemoryStore",
    "LearnerGoal",
    "MemoryEntry",
    "PlacementSummary",
    "PlacementSkillResult",
    "StudyPlan",
    "StudyPlanRequest",
    "WeaknessObservation",
    "WeaknessStatus",
    "PlanStatus",
]


def __getattr__(name: str):
    """Avoid importing the database-backed agent while models are imported."""
    if name == "StudyPlannerAgent":
        from .agent import StudyPlannerAgent
        return StudyPlannerAgent
    raise AttributeError(name)
