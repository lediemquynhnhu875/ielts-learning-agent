"""Configuration-driven checkpointer selection."""
from __future__ import annotations

import os
from types import SimpleNamespace

import pytest
from langgraph.checkpoint.memory import MemorySaver

from ielts_agent.infrastructure.checkpoints.checkpointing import make_checkpointer


@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    for name in ("CHECKPOINT_BACKEND", "CHECKPOINT_DATABASE_URL", "CHECKPOINT_SQLITE_PATH", "DATABASE_URL"):
        monkeypatch.delenv(name, raising=False)


def test_memory_when_nothing_is_configured():
    assert isinstance(make_checkpointer(), MemorySaver)


def test_env_selects_backend(monkeypatch):
    monkeypatch.setenv("CHECKPOINT_BACKEND", "memory")
    monkeypatch.setenv("DATABASE_URL", "postgresql://ignored")
    assert isinstance(make_checkpointer(), MemorySaver)


def test_settings_attribute_wins_over_env(monkeypatch):
    monkeypatch.setenv("CHECKPOINT_BACKEND", "sqlite")
    assert isinstance(make_checkpointer(SimpleNamespace(checkpoint_backend="memory")), MemorySaver)


def test_unknown_backend_and_missing_url():
    with pytest.raises(ValueError, match="Unknown checkpoint backend"):
        make_checkpointer(backend="redis")
    with pytest.raises(ValueError, match="DATABASE_URL"):
        make_checkpointer(backend="postgres")


def test_sqlite_backend(tmp_path):
    pytest.importorskip("langgraph.checkpoint.sqlite")
    saver = make_checkpointer(backend="sqlite", sqlite_path=str(tmp_path / "c.sqlite"))
    assert type(saver).__name__ == "SqliteSaver"


@pytest.mark.skipif(not os.environ.get("TEST_DATABASE_URL"), reason="TEST_DATABASE_URL not set")
def test_postgres_is_the_default_when_a_database_url_exists(monkeypatch):
    pytest.importorskip("langgraph.checkpoint.postgres")
    monkeypatch.setenv("DATABASE_URL", os.environ["TEST_DATABASE_URL"])
    saver = make_checkpointer()
    assert type(saver).__name__ == "PostgresSaver"
