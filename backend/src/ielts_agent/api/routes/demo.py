"""HTTP adapter over the imported synthetic dataset (schema ``synthetic_demo``): reads, plus the Settings write-back of a learner's goal and schedule."""

from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Path, Query, Response
from pydantic import BaseModel, ConfigDict, Field, field_validator

from ielts_agent.modules.learners.synthetic_repository import SyntheticDataUnavailable

LearnerId = Annotated[str, Path(pattern=r"^[A-Za-z0-9_-]{1,40}$")]


class ProfileUpdate(BaseModel):
    """Settings form: goal and weekly schedule. Bands move in half steps (IELTS scale)."""

    model_config = ConfigDict(extra="forbid")
    target_band: float = Field(ge=4, le=9)
    exam_date: date | None = None
    hours_per_week: float = Field(gt=0, le=80)
    rest_weekdays: list[int] = Field(max_length=6)

    @field_validator("target_band")
    @classmethod
    def half_band(cls, value: float) -> float:
        if (value * 2) != int(value * 2):
            raise ValueError("target_band must be a multiple of 0.5")
        return value

    @field_validator("rest_weekdays")
    @classmethod
    def weekdays(cls, value: list[int]) -> list[int]:
        if any(day < 0 or day > 6 for day in value) or len(set(value)) != len(value):
            raise ValueError("rest_weekdays must be distinct values 0..6")
        return value


def create_demo_router(store) -> APIRouter:
    router = APIRouter(prefix="/api/demo", tags=["Synthetic demo data"])

    def call(fn, *args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except SyntheticDataUnavailable:
            raise HTTPException(503, "synthetic_demo chưa được nhập; chạy python scripts/import_synthetic.py") from None

    def private(response: Response):
        # Learner profiles and answers are per-person data, even when simulated.
        response.headers["Cache-Control"] = "no-store"

    @router.get("/learners")
    def list_learners(response: Response, limit: Annotated[int, Query(ge=1, le=200)] = 50,
                      offset: Annotated[int, Query(ge=0)] = 0, with_answers: bool | None = None,
                      q: Annotated[str | None, Query(pattern=r"^[A-Za-z0-9_-]{1,40}$")] = None):
        private(response)
        return call(store.list_learners, limit, offset, with_answers=with_answers, q=q)

    @router.get("/stats")
    def stats(response: Response):
        private(response)
        return call(store.stats)

    @router.get("/learners/{learner_id}")
    def get_learner(learner_id: LearnerId, response: Response):
        private(response)
        learner = call(store.get_learner, learner_id)
        if learner is None:
            raise HTTPException(404, "Learner not found")
        return learner

    @router.patch("/learners/{learner_id}/profile")
    def update_profile(learner_id: LearnerId, body: ProfileUpdate, response: Response):
        private(response)
        learner = call(store.update_profile, learner_id, target_band=body.target_band, exam_date=body.exam_date,
                       hours_per_week=body.hours_per_week, rest_weekdays=body.rest_weekdays)
        if learner is None:
            raise HTTPException(404, "Learner not found")
        return learner

    @router.get("/answers")
    def list_answers(response: Response,
                     skill: Literal["writing", "speaking"] | None = None,
                     learner_id: Annotated[str | None, Query(pattern=r"^[A-Za-z0-9_-]{1,40}$")] = None,
                     review: bool | None = None,
                     limit: Annotated[int, Query(ge=1, le=200)] = 50,
                     offset: Annotated[int, Query(ge=0)] = 0):
        private(response)
        return call(store.list_answers, skill=skill, learner_id=learner_id, review=review, limit=limit, offset=offset)

    @router.get("/answers/{answer_id}")
    def get_answer(answer_id: Annotated[int, Path(ge=1)], response: Response):
        private(response)
        answer = call(store.get_answer, answer_id)
        if answer is None:
            raise HTTPException(404, "Answer not found")
        return answer

    return router
