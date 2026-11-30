"""Expose the existing local UC05/UC06 demo in the shared FastAPI process."""

from contextlib import asynccontextmanager
import json
from pathlib import Path
import threading
from typing import Any, TYPE_CHECKING

from fastapi import APIRouter, Body
from fastapi.responses import FileResponse, Response
from starlette.concurrency import run_in_threadpool

if TYPE_CHECKING:
    from ielts_agent.modules.study_planner.demo_uc05_uc06 import DemoService


POST_PATHS = (
    "/api/uc05/start", "/api/uc05/decide", "/api/uc05/state",
    "/api/uc06/start", "/api/uc06/answer", "/api/chat",
    "/api/attempts/suggest", "/api/cards/generate", "/api/cards/add",
    "/api/sentence/grade", "/api/restart", "/api/reset",
)


def create_personalization_router(service: "DemoService | None" = None, *, database_url: str | None = None) -> APIRouter:
    """Install the local demo without initializing its runtime until requested.

    The demo intentionally retains its single simulated learner and local state;
    this adapter does not turn those fixtures into real learner records.
    """
    current = service
    creation_lock = threading.Lock()

    def get_service():
        nonlocal current
        with creation_lock:
            if current is None:
                # Import after startup: agents and their optional clients should
                # not run initialization while unrelated modules are starting.
                from ielts_agent.modules.study_planner.demo_uc05_uc06 import DemoService

                current = DemoService(database_url=database_url) if database_url else DemoService()
            return current

    @asynccontextmanager
    async def lifespan(_app):
        try:
            yield
        finally:
            if current is not None:
                await run_in_threadpool(current.close)

    router = APIRouter(tags=["Personalization — UC05 / UC06 demo"], lifespan=lifespan)

    @router.get("/learning", response_class=FileResponse, include_in_schema=False)
    @router.get("/learning/", response_class=FileResponse, include_in_schema=False)
    def learning_page():
        # The app package includes this HTML beside its demo module. Resolving
        # the package directory does not import agents or create any state.
        import ielts_agent.modules.study_planner as study_planner

        return FileResponse(Path(study_planner.__file__).parent / "demo_dashboard.html",
                            media_type="text/html", headers={"Cache-Control": "no-cache"})

    def response(method: str, path: str, body: dict[str, Any] | None = None):
        status, data = get_service().request(method, path, body)
        return Response(json.dumps(data, ensure_ascii=False, default=str), status_code=status,
                        media_type="application/json", headers={"Cache-Control": "no-store"})

    def get_endpoint(path):
        def endpoint():
            return response("GET", path)
        return endpoint

    def post_endpoint(path):
        def endpoint(body: dict[str, Any] = Body(default_factory=dict)):
            return response("POST", path, body)
        return endpoint

    for path in ("/api/overview", "/api/dashboard"):
        router.add_api_route(path, get_endpoint(path), methods=["GET"],
                             name="personalization_" + path.removeprefix("/api/").replace("/", "_"))
    for path in POST_PATHS:
        router.add_api_route(path, post_endpoint(path), methods=["POST"],
                             name="personalization_" + path.removeprefix("/api/").replace("/", "_"))
    return router
