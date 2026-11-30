"""FastAPI entrypoint: uvicorn ielts_agent.main:app."""

from .api.main import app, create_app

__all__ = ["app", "create_app"]
