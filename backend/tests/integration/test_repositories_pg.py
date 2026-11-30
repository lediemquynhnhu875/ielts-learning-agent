"""Integration tests against a REAL PostgreSQL (skipped unless TEST_DATABASE_URL is set).

Use a throwaway database: the fixture applies app/db/schema.sql and TRUNCATEs learner data.

    $env:TEST_DATABASE_URL = "postgresql://user:pass@localhost:5432/ielts_test"
    python -m pytest tests/test_repositories_pg.py -q
"""
from __future__ import annotations

import os
import uuid
from datetime import date, datetime, timezone
from pathlib import Path

import pytest

URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not URL, reason="TEST_DATABASE_URL not set")

if URL:
    import psycopg

    from ielts_agent.modules.study_planner.models import PlanItem, PlanItemTarget, PlanStatus, StudyPlan
    from ielts_agent.modules.srs.models import SRSCard
    from ielts_agent.modules.srs.store import DuplicateCardError
    from ielts_agent.modules.study_planner.db.repositories import (
        PostgresSRSCardStore, PostgresStudyPlannerRepository, PostgresWeaknessMemoryStore,
    )

SCHEMA = Path(__file__).resolve().parents[1] / "app" / "db" / "schema.sql"
KEY = "WRT.GRA.TENSE"


def uid() -> str:
    return str(uuid.uuid4())


@pytest.fixture(scope="module", autouse=True)
def schema():
    with psycopg.connect(URL, autocommit=True) as c:
        c.execute(SCHEMA.read_text(encoding="utf-8"))


@pytest.fixture
def world():
    """A clean DB with two learners, a taxonomy code and one attempt per learner."""
    with psycopg.connect(URL, autocommit=True) as c:
        c.execute("TRUNCATE learner, taxonomy_error CASCADE")
        l1, l2, a1, a2 = uid(), uid(), uid(), uid()
        for lid in (l1, l2):
            c.execute("INSERT INTO learner (id) VALUES (%s)", (lid,))
        for code in (KEY, "WRT.GRA.ARTICLE"):
            c.execute("INSERT INTO taxonomy_error (code, label, description) VALUES (%s, 'l', 'd')", (code,))
        for aid, lid in ((a1, l1), (a2, l2)):
            c.execute("""INSERT INTO attempt (id, learner_id, skill, mode, text_or_transcript, submitted_at)
                         VALUES (%s, %s, 'Writing', 'text', 'q', now())""", (aid, lid))
    return SimpleNamespace_(l1=l1, l2=l2, a1=a1, a2=a2)


class SimpleNamespace_:
    def __init__(self, **kw):
        self.__dict__.update(kw)


def obs(store, w, attempt, key=KEY, learner=None):
    return store.record_observation(learner or w.l1, key, "Writing", "Grammar", "tense errors",
                                    attempt_id=attempt, quote_or_item_id="q")


def count(sql, *params):
    with psycopg.connect(URL) as c:
        return c.execute(sql, params).fetchone()[0]


# --------------------------------------- memory ---------------------------------------

def test_observation_merges_and_stores_evidence(world):
    store = PostgresWeaknessMemoryStore(URL)
    first = obs(store, world, world.a1)
    again = obs(store, world, world.a1)
    assert again.id == first.id and again.count == 2
    assert count("SELECT count(*) FROM memory_entry") == 1
    assert count("SELECT count(*) FROM memory_evidence WHERE entry_id = %s", first.id) == 2


def test_evidence_must_be_a_real_attempt_of_the_learner_and_is_atomic(world):
    store = PostgresWeaknessMemoryStore(URL)
    with pytest.raises(ValueError):
        obs(store, world, world.a2)                      # attempt of another learner
    with pytest.raises(ValueError):
        obs(store, world, uid())                         # unknown attempt
    with pytest.raises(ValueError):
        obs(store, world, "not-a-uuid")                  # malformed id
    with pytest.raises(ValueError):
        obs(store, world, world.a1, key="NOT.IN.TAXONOMY")
    assert count("SELECT count(*) FROM memory_entry") == 0   # nothing half-written


def test_deleted_entry_never_reappears(world):
    store = PostgresWeaknessMemoryStore(URL)
    entry = obs(store, world, world.a1)
    assert store.delete_entry(world.l2, entry.id) is False   # another learner cannot delete it
    assert store.delete_entry(world.l1, entry.id) is True
    assert obs(store, world, world.a1) is None
    assert store.upsert(world.l1, KEY, "Writing", "Grammar", "tense") is None
    assert list(store.iter_all(world.l1)) == []
    assert store.list_deleted_keys(world.l1) == [KEY]
    assert count("SELECT count(*) FROM memory_evidence") == 0     # evidence removed with the entry
    assert obs(store, world, world.a2, learner=world.l2) is not None   # other learner unaffected


def test_purge_inactive(world):
    store = PostgresWeaknessMemoryStore(URL)
    entry = obs(store, world, world.a1)
    assert store.purge_inactive(retention_days=365) == 0
    with psycopg.connect(URL, autocommit=True) as c:
        c.execute("UPDATE memory_entry SET last_seen = now() - interval '400 days'")
    assert store.purge_inactive(retention_days=365) == 1
    assert count("SELECT count(*) FROM memory_entry WHERE id = %s", entry.id) == 0


# ---------------------------------------- plans ----------------------------------------

def make_plan(learner, entry_id):
    return StudyPlan(
        id=uid(), learner_id=learner, rationale="r", generated_at=datetime.now(timezone.utc),
        items=[PlanItem(week=1, day=1, activity="drill", duration_min=60, skill="Writing",
                        targets=[PlanItemTarget(entry_id=entry_id)])],
    )


def test_plan_lifecycle(world):
    memory = PostgresWeaknessMemoryStore(URL)
    repo = PostgresStudyPlannerRepository(URL)
    entry = obs(memory, world, world.a1)

    p1 = repo.save_plan(make_plan(world.l1, entry.id))
    assert (p1.version, p1.status) == (1, PlanStatus.proposed)
    assert repo.load_current_plan(world.l1).id == p1.id          # pending proposal is the only plan
    assert repo.accept_plan(p1.id).status == PlanStatus.active

    p2 = repo.save_plan(make_plan(world.l1, entry.id))           # a new proposal...
    assert (p2.version, p2.status) == (2, PlanStatus.proposed)
    assert repo.get_plan(p1.id).status == PlanStatus.active      # ...does not touch the active plan
    assert repo.load_current_plan(world.l1).id == p1.id          # plan in force = the active one

    with pytest.raises(ValueError):
        repo.reject_plan(p2.id, "   ")
    rejected = repo.reject_plan(p2.id, "too many hours")
    assert rejected.status == PlanStatus.rejected and rejected.reject_reason == "too many hours"
    assert repo.get_plan(p1.id).status == PlanStatus.active      # old plan kept after rejection
    with pytest.raises(ValueError):
        repo.accept_plan(p2.id)                                  # a rejected plan cannot be accepted

    p3 = repo.save_plan(make_plan(world.l1, entry.id))
    repo.accept_plan(p3.id)
    assert repo.get_plan(p1.id).status == PlanStatus.superseded
    assert repo.load_current_plan(world.l1).id == p3.id
    assert repo.get_plan(p3.id).items[0].skill == "Writing"      # skill is persisted
    assert repo.get_plan(uid()) is None and repo.get_plan("garbage") is None
    with pytest.raises(LookupError):
        repo.accept_plan(uid())


def test_new_proposal_supersedes_older_proposal(world):
    memory = PostgresWeaknessMemoryStore(URL)
    repo = PostgresStudyPlannerRepository(URL)
    entry = obs(memory, world, world.a1)
    first = repo.save_plan(make_plan(world.l1, entry.id))
    repo.save_plan(make_plan(world.l1, entry.id))
    assert repo.get_plan(first.id).status == PlanStatus.superseded


# ----------------------------------------- SRS -----------------------------------------

def card(learner, word):
    return SRSCard(id=uid(), learner_id=learner, word=word, meaning="m", collocation="c",
                   example="e", due_date=date.today())


def test_srs_duplicates_and_audit(world):
    store = PostgresSRSCardStore(URL)
    first = store.add_card(card(world.l1, "Undertake"))
    with pytest.raises(DuplicateCardError):
        store.add_card(card(world.l1, "  undertake "))
    store.add_card(card(world.l2, "undertake"))                  # other learner is fine
    updated = store.record_review(first.id, 5)
    assert updated.repetitions == 1
    assert count("SELECT count(*) FROM srs_review WHERE card_id = %s", first.id) == 1
