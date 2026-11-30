"""Real PostgreSQL demo state/checkpoint compatibility; no model calls."""

from concurrent.futures import ThreadPoolExecutor
import os
from uuid import uuid4

import psycopg
from psycopg.types.json import Jsonb
import pytest

from ielts_agent.modules.study_planner.db.demo_postgres import (
    PostgresDemoState, import_personalization_state, seed_personalization,
)
from ielts_agent.modules.study_planner.demo_uc05_uc06 import DemoLLM, DemoRuntime, DemoService, LEARNER_ID
from ielts_agent.modules.exercise_bank.repository import Bank


def payload(url):
    with psycopg.connect(url) as connection:
        row = connection.execute(
            "SELECT payload FROM personalization.runtime_state WHERE learner_id=%s", (LEARNER_ID,),
        ).fetchone()
    return row[0] if row else None


def threads(url):
    with psycopg.connect(url) as connection:
        return {row[0] for row in connection.execute(
            "SELECT DISTINCT thread_id FROM personalization_workflow.checkpoints",
        )}


@pytest.fixture
def pg_demo():
    url = os.getenv("TEST_DATABASE_URL")
    if not url:
        pytest.skip("Set TEST_DATABASE_URL for personalization PostgreSQL integration tests")
    Bank(url).initialize()
    previous = payload(url)
    previous_threads = threads(url)
    with psycopg.connect(url) as connection:
        connection.execute("DELETE FROM personalization.runtime_state WHERE learner_id=%s", (LEARNER_ID,))
    try:
        yield url
    finally:
        created = threads(url) - previous_threads
        with psycopg.connect(url) as connection:
            for table in ("checkpoints", "checkpoint_blobs", "checkpoint_writes"):
                # Table names are a fixed allowlist; only newly-created thread IDs are removed.
                connection.execute(f"DELETE FROM personalization_workflow.{table} WHERE thread_id=ANY(%s)", (list(created),))
            connection.execute("DELETE FROM personalization.runtime_state WHERE learner_id=%s", (LEARNER_ID,))
            if previous is not None:
                connection.execute(
                    "INSERT INTO personalization.runtime_state(learner_id,payload) VALUES (%s,%s)",
                    (LEARNER_ID, Jsonb(previous)),
                )


def request(service, path, body=None, method="POST"):
    code, result = service.request(method, path, body)
    assert code == 200, result
    return result


def service(url, directory):
    return DemoService(directory=directory, database_url=url, llm=DemoLLM())


def test_postgres_seed_is_idempotent_and_does_not_reset_progress(pg_demo, tmp_path):
    seed_personalization(pg_demo)
    seeded = payload(pg_demo)
    assert len(seeded["domain"]["memory"]) == 10
    assert len(seeded["cards"]) == 2
    seed_personalization(pg_demo)
    assert payload(pg_demo) == seeded
    runtime = service(pg_demo, tmp_path / "never-created")
    proposal = request(runtime, "/api/uc05/start", {})
    assert proposal["status"] == "awaiting_decision"
    progressed = payload(pg_demo)
    seed_personalization(pg_demo)
    assert payload(pg_demo) == progressed
    assert not (tmp_path / "never-created").exists()


def test_postgres_instances_resume_plans_and_srs_from_shared_checkpoints(pg_demo, tmp_path):
    first = service(pg_demo, tmp_path / "first-no-files")
    second = service(pg_demo, tmp_path / "second-no-files")
    proposal = request(first, "/api/uc05/start", {})
    assert payload(pg_demo)["domain"]["plans"][0]["status"] == "active"
    restored = request(second, "/api/restart", {"kind": "uc05", "thread_id": proposal["thread_id"]})
    assert restored["plan_id"] == proposal["plan_id"]
    approved = request(second, "/api/uc05/decide", {"thread_id": proposal["thread_id"], "accept": True})
    assert approved["status"] == "accepted"
    plans = {p["id"]: p for p in payload(pg_demo)["domain"]["plans"]}
    assert plans[proposal["plan_id"]]["status"] == "active"
    assert plans["baseline-plan"]["status"] == "superseded"
    declined = request(first, "/api/uc05/start", {})
    assert request(second, "/api/uc05/decide", {
        "thread_id": declined["thread_id"], "accept": False, "reason": "Shorter sessions please",
    })["status"] == "rejected"
    review = request(first, "/api/uc06/start", {})
    next_card = request(second, "/api/uc06/answer", {
        "thread_id": review["thread_id"], "answer": "to make less severe",
    })
    assert next_card["progress"] == {"current": 2, "total": 2}
    resumed = request(first, "/api/restart", {"kind": "uc06", "thread_id": review["thread_id"]})
    assert resumed["card_id"] == next_card["card_id"]
    assert request(first, "/api/uc06/answer", {
        "thread_id": review["thread_id"], "answer": "to distribute resources",
    })["status"] == "complete"
    assert len(request(second, "/api/dashboard", method="GET")["reviews"]) == 2
    assert {proposal["thread_id"], review["thread_id"]}.issubset(threads(pg_demo))
    assert not (tmp_path / "first-no-files").exists() and not (tmp_path / "second-no-files").exists()


def test_postgres_domain_and_checkpoints_roll_back_together(pg_demo, tmp_path):
    seed_personalization(pg_demo)
    before, prior_threads = payload(pg_demo), threads(pg_demo)
    with pytest.raises(RuntimeError, match="rollback requested"):
        with PostgresDemoState.transaction(pg_demo) as state:
            runtime = state.runtime(tmp_path / "no-files", DemoLLM())
            runtime.uc05.start(LEARNER_ID)
            state.capture(runtime)
            state.save()
            raise RuntimeError("rollback requested")
    assert payload(pg_demo) == before
    assert threads(pg_demo) == prior_threads
    assert not (tmp_path / "no-files").exists()


def test_postgres_concurrent_services_keep_both_domain_mutations(pg_demo, tmp_path):
    seed_personalization(pg_demo)
    first, second = service(pg_demo, tmp_path / "one"), service(pg_demo, tmp_path / "two")
    words = ["word" + uuid4().hex[:8], "term" + uuid4().hex[:8]]
    def add(index):
        return request((first, second)[index], "/api/cards/add", {
            "word": words[index], "meaning": "a definition", "collocation": words[index] + " resources",
            "example": "We use " + words[index] + " today.",
        })
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(add, range(2)))
    assert all(result["status"] == "ok" for result in results)
    assert set(words).issubset({card["word"] for card in payload(pg_demo)["cards"]})


def test_local_import_preserves_pending_planner_and_review_ids(pg_demo, tmp_path):
    directory = tmp_path / "trusted-local"
    local = DemoRuntime(directory, llm=DemoLLM())
    proposal = local.uc05.start(LEARNER_ID)
    review = local.uc06.start_session(LEARNER_ID)
    next_card = local.uc06.submit_answer(review["thread_id"], LEARNER_ID, "to make less severe")
    original_cards = {card.id for card in local.cards.get_all_cards(LEARNER_ID)}
    local_files = {path.name: path.read_bytes() for path in directory.iterdir()}
    imported = import_personalization_state(pg_demo, directory)
    assert imported == {"status": "imported", "threads": 2}
    assert original_cards == {card["id"] for card in payload(pg_demo)["cards"]}
    pg = service(pg_demo, tmp_path / "no-production-files")
    restored = request(pg, "/api/restart", {"kind": "uc05", "thread_id": proposal["thread_id"]})
    assert restored["plan_id"] == proposal["plan_id"] and restored["status"] == "awaiting_decision"
    assert request(pg, "/api/uc05/decide", {
        "thread_id": proposal["thread_id"], "accept": True,
    })["status"] == "accepted"
    restored_review = request(pg, "/api/restart", {"kind": "uc06", "thread_id": review["thread_id"]})
    assert restored_review["card_id"] == next_card["card_id"]
    assert restored_review["progress"] == {"current": 2, "total": 2}
    assert request(pg, "/api/uc06/answer", {
        "thread_id": review["thread_id"], "answer": "to distribute resources",
    })["status"] == "complete"
    progressed = payload(pg_demo)
    assert import_personalization_state(pg_demo, directory)["status"] == "already_imported"
    assert payload(pg_demo) == progressed
    assert {path.name: path.read_bytes() for path in directory.iterdir()} == local_files


def test_local_import_refuses_overwriting_mutated_postgres(pg_demo, tmp_path):
    directory = tmp_path / "trusted-local"
    DemoRuntime(directory, llm=DemoLLM())
    pg = service(pg_demo, tmp_path / "no-production-files")
    request(pg, "/api/uc05/start", {})
    before, before_threads = payload(pg_demo), threads(pg_demo)
    with pytest.raises(ValueError, match="refusing to overwrite"):
        import_personalization_state(pg_demo, directory)
    assert payload(pg_demo) == before and threads(pg_demo) == before_threads
