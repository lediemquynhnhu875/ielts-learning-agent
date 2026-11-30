"""Local REST entrypoint; apply pending database migrations before serving."""

from contextlib import asynccontextmanager
import asyncio
import logging
import secrets

from fastapi import Depends, FastAPI, HTTPException
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from starlette.concurrency import run_in_threadpool
import psycopg

from ielts_agent.modules.exercise_bank.repository import Bank, BankNotInitializedError
from ielts_agent.modules.speaking.repository import PostgresSessionStore
from ielts_agent.modules.practice.repository import PostgresAttemptStore
from ..infrastructure.db.migrations import MigrationError
from ..infrastructure.azure_speech import AzureSpeech
from ..infrastructure.azure_stt import AzureSTT
from ielts_agent.modules.exercise_bank.listening.verification import ListeningAudioVerifier
from ielts_agent.modules.exercise_bank.listening.publication import AudioPublicationService
from ielts_agent.modules.exercise_bank.listening.repository import ListeningAudioStore
from ielts_agent.modules.exercise_bank.listening.jobs import ListeningAudioJobs
from ielts_agent.infrastructure.db.seeds.loader import load_exercise_bank_seeds
from ielts_agent.modules.mock_exams.catalog_repository import MockCatalog
from ielts_agent.modules.mock_exams.session_repository import PostgresMockSessions
from ..core.config import Settings
from ..bootstrap import build_uc04_agents
from ielts_agent.modules.exercise_bank.agent import GenerationError, UC04Agent
from ..modules.speaking.server import install_speaking
from ielts_agent.modules.exercise_bank.router import create_router
from ielts_agent.modules.practice.router import create_practice_router
from ielts_agent.modules.exercise_bank.listening.router import create_listening_router
from ielts_agent.modules.mock_exams.router import create_mock_router
from .routes.demo import create_demo_router
from ielts_agent.modules.learners.synthetic_repository import SyntheticStore
from .routes.personalization import create_personalization_router
from .routes.writing import create_writing_router
from ielts_agent.modules.practice.service import PracticeError, PracticeService
from ielts_agent.modules.mock_exams.service import MockExamService
from ielts_agent.modules.mock_exams.grading import MockGraders


logger = logging.getLogger(__name__)


def create_app(*, settings: Settings | None = None, bank=None, agents=None, attempt_store=None, speech=None,
               audio_verifier=None, audio_publication=None, mock_exam=None, synthetic_store=None,
               personalization_service=None) -> FastAPI:
    settings = settings or Settings.from_env()
    bank = bank if bank is not None else Bank(settings.database_url)
    agents = agents if agents is not None else build_uc04_agents(settings)
    agent = UC04Agent(bank, agents)
    attempt_store = attempt_store if attempt_store is not None else PostgresAttemptStore(bank)
    speech_service = speech if speech is not None else AzureSpeech(settings)
    transcriber = AzureSTT(settings)
    verifier = audio_verifier if audio_verifier is not None else ListeningAudioVerifier(speech_service, transcriber)
    publication = audio_publication if audio_publication is not None else AudioPublicationService(ListeningAudioStore(bank), speech_service, transcriber)
    jobs = ListeningAudioJobs(bank, publication) if isinstance(bank, Bank) else None
    shared_database_url = settings.database_url if isinstance(bank, Bank) else None
    speaking_store = PostgresSessionStore(shared_database_url) if shared_database_url else None
    if mock_exam is None and isinstance(bank, Bank):
        mock_exam = MockExamService(MockCatalog(bank), PostgresMockSessions(bank), MockGraders())

    async def process_audio_jobs():
        while True:
            try:
                if await run_in_threadpool(jobs.run_one):
                    continue
            except (psycopg.Error, BankNotInitializedError, OSError):
                logger.exception("Listening audio queue is unavailable")
                await asyncio.sleep(10)
            await asyncio.sleep(2)

    async def process_mock_jobs():
        while True:
            try:
                if await run_in_threadpool(mock_exam.grade_one):
                    continue
            except (psycopg.Error, BankNotInitializedError, OSError):
                logger.exception("Mock exam grading queue is unavailable")
                await asyncio.sleep(10)
            await asyncio.sleep(2)

    @asynccontextmanager
    async def lifespan(app):
        workers = []
        try:
            if settings.database_auto_migrate:
                try:
                    await run_in_threadpool(bank.initialize)
                except (psycopg.Error, BankNotInitializedError, MigrationError, OSError):
                    raise RuntimeError(
                        "Automatic PostgreSQL migration failed. Check database availability and migration files; "
                        "run python -m ielts_agent.infrastructure.db.cli init for details."
                    ) from None
            if settings.exercise_bank_auto_seed:
                await run_in_threadpool(load_exercise_bank_seeds, bank)
            if mock_exam is not None:
                try:
                    await run_in_threadpool(mock_exam.catalog.assemble)
                except (psycopg.Error, BankNotInitializedError, OSError):
                    logger.exception("Could not assemble mock exams at startup")
                workers.append(asyncio.create_task(process_mock_jobs()))
            if jobs is not None:
                workers.append(asyncio.create_task(process_audio_jobs()))
            yield
        finally:
            if speaking_store is not None:
                speaking_store.close()
            for worker in workers:
                worker.cancel()
            await asyncio.gather(*workers, return_exceptions=True)
            if hasattr(agents, "close"):
                agents.close()

    app = FastAPI(title="IELTS Learning Agent", version="0.1.0", lifespan=lifespan)
    bearer = HTTPBearer(auto_error=False)

    def authenticate(credentials: HTTPAuthorizationCredentials | None = Depends(bearer)):
        if settings.api_token and (credentials is None or not secrets.compare_digest(credentials.credentials, settings.api_token)):
            raise HTTPException(401, "Invalid bearer token", headers={"WWW-Authenticate": "Bearer"})

    @app.exception_handler(GenerationError)
    async def generation_error(_request, exc: GenerationError):
        return JSONResponse(status_code=exc.status_code, content={"error": exc.code, "message": str(exc), "trace_id": exc.trace_id})

    @app.exception_handler(PracticeError)
    async def practice_error(_request, exc: PracticeError):
        return JSONResponse(status_code=exc.status_code, content={"error": exc.code, "message": str(exc)},
                            headers={"Cache-Control": "no-store"})

    @app.exception_handler(BankNotInitializedError)
    @app.exception_handler(psycopg.Error)
    async def database_error(_request, _exc):
        return JSONResponse(status_code=503, content={"error": "database_unavailable", "message": "PostgreSQL chưa sẵn sàng hoặc schema UC-04 chưa được khởi tạo."})

    @app.get("/health")
    def health():
        return {"status": "ok"}

    app.include_router(create_practice_router(PracticeService(attempt_store)), dependencies=[Depends(authenticate)])
    app.include_router(create_router(agent, bank), dependencies=[Depends(authenticate)])
    app.include_router(create_listening_router(bank, speech_service, verifier, publication, jobs=jobs,
                                              authoring_enabled=bool(settings.api_token)),
                       dependencies=[Depends(authenticate)])
    if mock_exam is not None:
        app.include_router(create_mock_router(mock_exam), dependencies=[Depends(authenticate)])
    store = synthetic_store if synthetic_store is not None else SyntheticStore(bank)
    app.include_router(create_demo_router(store), dependencies=[Depends(authenticate)])
    install_speaking(app, session_store=speaking_store)
    app.include_router(create_personalization_router(personalization_service, database_url=shared_database_url))
    app.include_router(create_writing_router(database_url=shared_database_url))
    return app


app = create_app()
