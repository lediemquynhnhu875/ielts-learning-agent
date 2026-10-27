"""Local REST entrypoint. Database schema initialization is an explicit command."""

from contextlib import asynccontextmanager
import secrets

from fastapi import Depends, FastAPI, HTTPException
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
import psycopg

from ..infrastructure.db.bank import Bank, BankNotInitializedError
from ..core.config import Settings
from ..bootstrap import build_uc04_agents
from ..agents.uc04.agent import GenerationError, UC04Agent
from .routes.uc04 import create_router


def create_app(*, settings: Settings | None = None, bank=None, agents=None) -> FastAPI:
    settings = settings or Settings.from_env()
    bank = bank if bank is not None else Bank(settings.database_url)
    agents = agents if agents is not None else build_uc04_agents(settings)
    agent = UC04Agent(bank, agents)

    @asynccontextmanager
    async def lifespan(app):
        yield
        if hasattr(agents, "close"):
            agents.close()

    app = FastAPI(title="IELTS Learning Agent — UC-04", version="0.1.0", lifespan=lifespan)
    bearer = HTTPBearer(auto_error=False)

    def authenticate(credentials: HTTPAuthorizationCredentials | None = Depends(bearer)):
        if settings.api_token and (credentials is None or not secrets.compare_digest(credentials.credentials, settings.api_token)):
            raise HTTPException(401, "Invalid bearer token", headers={"WWW-Authenticate": "Bearer"})

    @app.exception_handler(GenerationError)
    async def generation_error(_request, exc: GenerationError):
        return JSONResponse(status_code=exc.status_code, content={"error": exc.code, "message": str(exc), "trace_id": exc.trace_id})

    @app.exception_handler(BankNotInitializedError)
    @app.exception_handler(psycopg.Error)
    async def database_error(_request, _exc):
        return JSONResponse(status_code=503, content={"error": "database_unavailable", "message": "PostgreSQL chưa sẵn sàng hoặc schema UC-04 chưa được khởi tạo."})

    @app.get("/health")
    def health():
        return {"status": "ok"}

    app.include_router(create_router(agent, bank), dependencies=[Depends(authenticate)])
    return app


app = create_app()
