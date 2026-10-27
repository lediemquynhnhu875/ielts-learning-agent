"""UC-04 HTTP adapter; generation decisions belong to the agent."""

from uuid import UUID
from fastapi import APIRouter, HTTPException
from ...agents.uc04.agent import UC04Agent
from ...agents.uc04.models import GenerateRequest


def create_router(agent: UC04Agent, bank) -> APIRouter:
    router = APIRouter(prefix="/api", tags=["UC-04"])

    @router.post("/exercises", status_code=201)
    def generate(request: GenerateRequest):
        return agent.run(request)

    @router.get("/exercises/{item_id}")
    def get_item(item_id: UUID):
        item = bank.get_item(str(item_id))
        if item is None:
            raise HTTPException(404, "Exercise not found")
        return item

    @router.get("/exercises/{item_id}/answers")
    def get_answers(item_id: UUID):
        answers = bank.get_answers(str(item_id))
        if answers is None:
            raise HTTPException(404, "Exercise not found")
        return answers

    @router.get("/traces/{trace_id}")
    def get_trace(trace_id: UUID):
        trace = bank.get_trace(str(trace_id))
        if trace is None:
            raise HTTPException(404, "Trace not found")
        return trace

    return router
