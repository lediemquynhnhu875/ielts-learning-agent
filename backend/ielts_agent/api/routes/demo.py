"""Read-only HTTP adapter over the imported synthetic dataset (schema ``synthetic_demo``)."""

from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Path, Query, Response

from ...infrastructure.db.synthetic import SyntheticDataUnavailable

LearnerId = Annotated[str, Path(pattern=r"^[A-Za-z0-9_-]{1,40}$")]


def create_demo_router(store) -> APIRouter:
    router = APIRouter(prefix="/api/demo", tags=["Synthetic demo data (read-only)"])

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
                      offset: Annotated[int, Query(ge=0)] = 0):
        private(response)
        return call(store.list_learners, limit, offset)

    @router.get("/learners/{learner_id}")
    def get_learner(learner_id: LearnerId, response: Response):
        private(response)
        learner = call(store.get_learner, learner_id)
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
