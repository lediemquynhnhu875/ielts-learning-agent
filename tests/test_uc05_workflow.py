"""UC-05 human-in-the-loop: propose -> learner accepts/rejects -> apply, plus recovery paths."""
from __future__ import annotations

import os
import sqlite3

import pytest

try:
    from fakes_uc05 import make_workflow, repo_with_active_plan
except ModuleNotFoundError:                      # tests/ is a package in this checkout
    from tests.fakes_uc05 import make_workflow, repo_with_active_plan

from app.agents.uc05_study_planner.models import PlanStatus


@pytest.fixture
def setup():
    repo = repo_with_active_plan()
    return repo, make_workflow(repo)


def test_start_stores_a_proposal_and_keeps_active_plan(setup):
    repo, wf = setup
    turn = wf.start("L")
    assert turn["status"] == "awaiting_decision"
    assert turn["plan"]["status"] == "proposed" and turn["plan"]["metrics"]["priority_activity_ratio"] == 1.0
    assert repo.plans["old"].status == PlanStatus.active          # untouched until confirmed
    assert repo.plans[turn["plan_id"]].status == PlanStatus.proposed


def test_start_links_the_thread_to_the_proposal(setup):
    repo, wf = setup
    turn = wf.start("L")
    assert repo.plans[turn["plan_id"]].review_thread_id == turn["thread_id"]
    assert wf.pending("L") == [{**wf.pending("L")[0], "plan_id": turn["plan_id"],
                                "thread_id": turn["thread_id"]}]


def test_accept_activates_new_and_supersedes_old(setup):
    repo, wf = setup
    turn = wf.start("L")
    done = wf.decide(turn["thread_id"], "L", accept=True)
    assert done["status"] == "accepted" and done["result"]["plan_status"] == "active"
    assert repo.plans["old"].status == PlanStatus.superseded
    assert repo.plans[turn["plan_id"]].status == PlanStatus.active
    assert wf.pending("L") == []


def test_reject_requires_reason_then_keeps_old_plan(setup):
    repo, wf = setup
    turn = wf.start("L")
    with pytest.raises(ValueError):
        wf.decide(turn["thread_id"], "L", accept=False, reason="  ")
    done = wf.decide(turn["thread_id"], "L", accept=False, reason="too many hours")   # still pending
    assert done["status"] == "rejected"
    new = repo.plans[turn["plan_id"]]
    assert new.status == PlanStatus.rejected and new.reject_reason == "too many hours"
    assert repo.plans["old"].status == PlanStatus.active          # old plan kept


def test_guards(setup):
    _, wf = setup
    turn = wf.start("L")
    with pytest.raises(KeyError):
        wf.decide("nope", "L", accept=True)
    with pytest.raises(PermissionError):
        wf.decide(turn["thread_id"], "OTHER", accept=True)
    wf.decide(turn["thread_id"], "L", accept=True)
    with pytest.raises(ValueError):
        wf.decide(turn["thread_id"], "L", accept=True)            # already decided


def test_new_proposal_supersedes_older_unconfirmed_one(setup):
    repo, wf = setup
    first = wf.start("L")
    second = wf.start("L")
    assert repo.plans[first["plan_id"]].status == PlanStatus.superseded
    assert repo.plans[second["plan_id"]].status == PlanStatus.proposed
    assert repo.plans["old"].status == PlanStatus.active


# ------------------------------ rescue: thread_id is lost ------------------------------

def test_decide_by_plan_when_thread_is_lost():
    repo = repo_with_active_plan()
    turn = make_workflow(repo).start("L")
    restarted = make_workflow(repo)                       # new process, new in-memory checkpointer
    with pytest.raises(KeyError):
        restarted.decide(turn["thread_id"], "L", accept=True)

    pending = restarted.pending("L")                      # the proposal is still in the database
    assert [p["plan_id"] for p in pending] == [turn["plan_id"]]

    done = restarted.decide_by_plan("L", pending[0]["plan_id"], accept=True)
    assert done["status"] == "accepted" and done["result"]["plan_status"] == "active"
    assert repo.plans["old"].status == PlanStatus.superseded


def test_decide_by_plan_reject_and_guards():
    repo = repo_with_active_plan()
    wf = make_workflow(repo)
    plan_id = wf.start("L")["plan_id"]
    with pytest.raises(ValueError):
        wf.decide_by_plan("L", plan_id, accept=False, reason="")
    assert wf.decide_by_plan("OTHER", plan_id, accept=True)["code"] == "plan_not_found"
    assert wf.decide_by_plan("L", "no-such-plan", accept=True)["code"] == "plan_not_found"
    done = wf.decide_by_plan("L", plan_id, accept=False, reason="no")
    assert done["status"] == "rejected" and repo.plans["old"].status == PlanStatus.active
    assert wf.decide_by_plan("L", plan_id, accept=True)["code"] == "invalid_state"   # already decided


def test_stale_thread_after_rescue_is_harmless():
    repo = repo_with_active_plan()
    wf = make_workflow(repo)
    turn = wf.start("L")
    wf.decide_by_plan("L", turn["plan_id"], accept=True)
    late = wf.decide(turn["thread_id"], "L", accept=True)         # the paused session resumes
    assert late["status"] == "error" and late["result"]["code"] == "invalid_state"
    assert repo.plans[turn["plan_id"]].status == PlanStatus.active


# --------------------------- pause / resume across a restart ---------------------------

def test_default_checkpointer_is_lost_on_restart():
    """Documents the limitation of the in-memory fallback (the proposal itself is in the DB)."""
    repo = repo_with_active_plan()
    turn = make_workflow(repo).start("L")
    with pytest.raises(KeyError):
        make_workflow(repo).decide(turn["thread_id"], "L", accept=True)
    assert repo.plans[turn["plan_id"]].status == PlanStatus.proposed


def test_sqlite_checkpointer_resumes_after_restart(tmp_path):
    pytest.importorskip("langgraph.checkpoint.sqlite")
    from langgraph.checkpoint.sqlite import SqliteSaver

    repo = repo_with_active_plan()
    db = tmp_path / "checkpoints.sqlite"
    first = make_workflow(repo, SqliteSaver(sqlite3.connect(db, check_same_thread=False)))
    turn = first.start("L")
    second = make_workflow(repo, SqliteSaver(sqlite3.connect(db, check_same_thread=False)))
    assert second.decide(turn["thread_id"], "L", accept=True)["status"] == "accepted"
    assert repo.plans[turn["plan_id"]].status == PlanStatus.active


@pytest.mark.skipif(not os.environ.get("TEST_DATABASE_URL"), reason="TEST_DATABASE_URL not set")
def test_postgres_checkpointer_resumes_after_restart():
    pytest.importorskip("langgraph.checkpoint.postgres")
    from app.core.checkpointing import make_checkpointer

    url = os.environ["TEST_DATABASE_URL"]
    repo = repo_with_active_plan()
    first = make_workflow(repo, make_checkpointer(backend="postgres", database_url=url))
    turn = first.start("L")
    second = make_workflow(repo, make_checkpointer(backend="postgres", database_url=url))
    done = second.decide(turn["thread_id"], "L", accept=False, reason="too many hours")
    assert done["status"] == "rejected"
    assert repo.plans["old"].status == PlanStatus.active
