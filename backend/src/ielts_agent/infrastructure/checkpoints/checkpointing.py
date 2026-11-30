"""Checkpointer factory: where LangGraph keeps a paused session (pending question/decision).

Pick the backend from configuration instead of hard-coding ``MemorySaver``:

    CHECKPOINT_BACKEND        postgres (default when a database URL exists) | sqlite | memory
    CHECKPOINT_DATABASE_URL   optional; defaults to DATABASE_URL
    CHECKPOINT_SQLITE_PATH    sqlite file, default ``checkpoints.sqlite``

Each value is also read from a ``Settings`` attribute of the same lower-case name
(``checkpoint_backend``, ``checkpoint_database_url``, ``checkpoint_sqlite_path``) when
present, so it can later be moved into ``app/core/config.py`` without touching callers.

``memory`` is process-local: a paused session is lost on restart. ``postgres`` creates the
checkpoint tables (``checkpoints``, ``checkpoint_blobs``, ``checkpoint_writes``,
``checkpoint_migrations``) on first use via ``setup()``; it needs
``pip install langgraph-checkpoint-postgres``.
"""
from __future__ import annotations

import logging
import os
import sqlite3
from typing import Any

from langgraph.checkpoint.memory import MemorySaver

logger = logging.getLogger(__name__)

BACKENDS = ("memory", "postgres", "sqlite")


def _option(settings: Any, name: str, env: str) -> str | None:
    value = getattr(settings, name, None) if settings is not None else None
    if not isinstance(value, str) or not value.strip():
        value = os.environ.get(env)
    return value.strip() if isinstance(value, str) and value.strip() else None


def make_checkpointer(
    settings: Any | None = None,
    *,
    backend: str | None = None,
    database_url: str | None = None,
    sqlite_path: str | None = None,
) -> Any:
    """Build the checkpointer selected by arguments, settings or environment.

    Raises:
        ValueError: unknown backend, or ``postgres`` without a database URL.
        RuntimeError: the optional package for the chosen backend is not installed.
    """
    url = (
        database_url
        or _option(settings, "checkpoint_database_url", "CHECKPOINT_DATABASE_URL")
        or _option(settings, "database_url", "DATABASE_URL")
    )
    chosen = (backend or _option(settings, "checkpoint_backend", "CHECKPOINT_BACKEND")
              or ("postgres" if url else "memory")).lower()
    if chosen not in BACKENDS:
        raise ValueError(f"Unknown checkpoint backend '{chosen}'. Use one of {BACKENDS}")

    if chosen == "memory":
        logger.warning("checkpointer=memory: paused sessions are lost when the process restarts")
        return MemorySaver()

    if chosen == "sqlite":
        try:
            from langgraph.checkpoint.sqlite import SqliteSaver
        except ImportError as exc:
            raise RuntimeError("Install it with: pip install langgraph-checkpoint-sqlite") from exc
        path = sqlite_path or _option(settings, "checkpoint_sqlite_path", "CHECKPOINT_SQLITE_PATH") \
            or "checkpoints.sqlite"
        logger.info("checkpointer=sqlite path=%s", path)
        return SqliteSaver(sqlite3.connect(path, check_same_thread=False))

    if not url:
        raise ValueError("The postgres checkpointer needs DATABASE_URL (or CHECKPOINT_DATABASE_URL)")
    try:
        import psycopg
        from langgraph.checkpoint.postgres import PostgresSaver
        from psycopg.rows import dict_row
    except ImportError as exc:
        raise RuntimeError(
            "Install it with: pip install langgraph-checkpoint-postgres \"psycopg[binary]\""
        ) from exc
    # autocommit + dict_row are required by PostgresSaver; prepare_threshold=0 keeps it
    # compatible with connection poolers.
    connection = psycopg.connect(url, autocommit=True, prepare_threshold=0, row_factory=dict_row)
    saver = PostgresSaver(connection)
    saver.setup()
    logger.info("checkpointer=postgres (tables ready)")
    return saver