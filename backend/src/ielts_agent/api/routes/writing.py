"""Host the existing Writing prototype on the shared FastAPI server."""

import json
from pathlib import Path

from fastapi import APIRouter, Request
from fastapi.responses import FileResponse, JSONResponse
from starlette.concurrency import run_in_threadpool
from ielts_agent.modules.writing.repository import WritingStorageError


MAX_REQUEST_BYTES = 4_500_000
JSON_BODY = {"requestBody": {"required": True, "content": {
    "application/json": {"schema": {"type": "object"}},
}}}


def _status():
    # Import on a worker, only when Writing is used. The prototype intentionally
    # preserves its existing local .env model selection and persistence rules.
    from ielts_agent.modules.writing.app import writing_status

    return writing_status()


def _dispatch(operation: str, data: dict):
    from ielts_agent.modules.writing import app

    if operation == "suggested-answer":
        result = app.generate_suggested_answer(data)
        return (200 if result["status"] == "success" else 502), result
    return 200, app.assess(data)


async def _read_json(request: Request) -> dict:
    declared = request.headers.get("content-length")
    if declared is not None and (not declared.isdecimal() or not 0 < int(declared) <= MAX_REQUEST_BYTES):
        raise ValueError("Request quá lớn hoặc rỗng")
    content = bytearray()
    async for chunk in request.stream():
        if len(content) + len(chunk) > MAX_REQUEST_BYTES:
            raise ValueError("Request quá lớn hoặc rỗng")
        content.extend(chunk)
    if not content:
        raise ValueError("Request quá lớn hoặc rỗng")
    data = json.loads(content)
    if not isinstance(data, dict):
        raise ValueError("JSON phải là object")
    return data


def create_writing_router(*, database_url: str | None = None) -> APIRouter:
    router = APIRouter(tags=["Writing"])

    def storage_call(function, *args):
        if database_url is None:
            # Explicit offline factory injection, never used by the real Bank.
            return function(*args)
        from ielts_agent.modules.writing.app import database_context
        with database_context(database_url):
            return function(*args)

    @router.get("/writing", response_class=FileResponse, include_in_schema=False)
    @router.get("/writing/", response_class=FileResponse, include_in_schema=False)
    def writing_page():
        import ielts_agent.modules.writing

        return FileResponse(Path(ielts_agent.modules.writing.__file__).parent / "index.html",
                            media_type="text/html", headers={"Cache-Control": "no-cache"})

    @router.get("/api/status")
    async def status():
        try:
            result = await run_in_threadpool(storage_call, _status)
        except WritingStorageError:
            return JSONResponse({"error": "database_unavailable", "message": "Writing PostgreSQL storage is unavailable."}, status_code=503)
        return JSONResponse(result, headers={"Cache-Control": "no-store"})

    async def handle(request: Request, operation: str):
        # Keep the prototype's same-origin protection before importing its
        # configuration, parsing the body, or performing any model/DB work.
        origin = request.headers.get("origin")
        if origin and origin != f"{request.url.scheme}://{request.headers.get('host', '')}":
            return JSONResponse({"error": "Origin rejected"}, status_code=403)
        try:
            data = await _read_json(request)
            code, result = await run_in_threadpool(storage_call, _dispatch, operation, data)
        except (ValueError, TypeError) as exc:
            return JSONResponse({"error": str(exc)}, status_code=400)
        except WritingStorageError:
            return JSONResponse({"error": "database_unavailable", "message": "Writing PostgreSQL storage is unavailable."}, status_code=503)
        return JSONResponse(result, status_code=code, headers={"Cache-Control": "no-store"})

    @router.post("/api/assess", openapi_extra=JSON_BODY)
    async def assess(request: Request):
        return await handle(request, "assess")

    @router.post("/api/suggested-answer", openapi_extra=JSON_BODY)
    async def suggested_answer(request: Request):
        return await handle(request, "suggested-answer")

    return router
