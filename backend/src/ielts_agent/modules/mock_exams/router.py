"""Learner routes for UC-09. Session credentials never appear in URLs."""

from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Header, Response
from pydantic import BaseModel, Field, StrictBool, field_validator

from ielts_agent.modules.practice.service import PracticeError


Token = Annotated[str | None, Header(alias="X-Mock-Session-Token", max_length=128)]
TimedSkill = Literal["listening", "reading", "writing"]


class StartRequest(BaseModel):
    skill: Literal["listening", "reading", "writing", "speaking"]


class CheckpointRequest(BaseModel):
    skill: TimedSkill
    answers: dict[str, Annotated[str, Field(max_length=20_000)]] = Field(default_factory=dict, max_length=40)
    part: int | None = Field(default=None, ge=0, le=3)
    question: str | None = Field(default=None, max_length=80)
    audio_offset: float | None = Field(default=None, ge=0, allow_inf_nan=False)
    audio_index: int | None = Field(default=None, ge=0, le=4)


class SubmitRequest(CheckpointRequest):
    confirmed: StrictBool


class AssistantRequest(BaseModel):
    message: str = Field(min_length=1, max_length=1200)

    @field_validator("message")
    @classmethod
    def nonblank_message(cls, value):
        if not value.strip() or "\0" in value:
            raise ValueError("Nhập câu hỏi hợp lệ.")
        return value


def create_mock_router(service):
    router = APIRouter(prefix="/api/mock-exams", tags=["mock exams"])

    @router.get("")
    def list_exams():
        return {"exams": service.catalog.list_sets()}

    @router.post("/{exam_id}/sessions", status_code=201)
    def create_session(exam_id: UUID, response: Response):
        response.headers["Cache-Control"] = "no-store"
        return service.create(str(exam_id))

    @router.get("/sessions/{session_id}")
    def get_session(session_id: UUID, response: Response, token: Token = None):
        response.headers["Cache-Control"] = "no-store"
        return service.get(str(session_id), token)

    @router.post("/sessions/{session_id}/start")
    def start(session_id: UUID, body: StartRequest, token: Token = None):
        return service.start(str(session_id), token, body.skill)

    @router.patch("/sessions/{session_id}/checkpoint")
    def checkpoint(session_id: UUID, body: CheckpointRequest, token: Token = None):
        return service.checkpoint(str(session_id), token, **body.model_dump())

    @router.post("/sessions/{session_id}/pause")
    def pause(session_id: UUID, body: CheckpointRequest, token: Token = None):
        return service.checkpoint(str(session_id), token, pause=True, **body.model_dump())

    @router.post("/sessions/{session_id}/submit")
    def submit(session_id: UUID, body: SubmitRequest, token: Token = None):
        if not body.confirmed:
            raise PracticeError("mock_confirmation_required", "Cần xác nhận trước khi nộp.", 422)
        return service.submit(str(session_id), token, **body.model_dump(exclude={"confirmed"}))

    @router.get("/sessions/{session_id}/audio/{part}")
    def audio(session_id: UUID, part: int, token: Token = None):
        payload = service.audio(str(session_id), token, part)
        return Response(payload, media_type="audio/wav", headers={"Cache-Control": "no-store"})

    @router.post("/sessions/{session_id}/audio/{part}/complete")
    def complete_audio(session_id: UUID, part: Annotated[int, Field(ge=0, le=3)], token: Token = None):
        return service.complete_audio(str(session_id), token, part)

    @router.post("/sessions/{session_id}/speaking/sync")
    def sync_speaking(session_id: UUID, token: Token = None):
        return service.sync_speaking(str(session_id), token)

    @router.post("/sessions/{session_id}/assistant")
    def assistant(session_id: UUID, body: AssistantRequest, token: Token = None):
        return service.assistant(str(session_id), token, body.message)

    return router
