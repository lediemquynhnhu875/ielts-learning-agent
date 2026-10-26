"""Provider-independent contracts for generation and independent solving."""

from typing import Protocol

from .models import ExerciseDraft, GenerateRequest, SolverOutput


class Generator(Protocol):
    metadata: dict

    def run(self, request: GenerateRequest, feedback: list[dict]) -> ExerciseDraft: ...


class Solver(Protocol):
    metadata: dict

    def run(self, draft: ExerciseDraft) -> SolverOutput: ...
