"""The run_uc05.py CLI: review step end to end, resume, and the plan_id rescue path."""
from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

try:
    from fakes_uc05 import make_workflow, repo_with_active_plan
except ModuleNotFoundError:
    from tests.fakes_uc05 import make_workflow, repo_with_active_plan

from ielts_agent.modules.study_planner.models import PlanStatus

_spec = importlib.util.spec_from_file_location(
    "run_uc05", Path(__file__).resolve().parents[1] / "run_uc05.py")
cli = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(cli)


def run(argv, workflow, answers=()):
    lines, replies = [], iter(answers)
    code = cli.main(argv, workflow=workflow, input_fn=lambda _p: next(replies), out=lines.append)
    return code, "\n".join(lines)


@pytest.fixture
def world():
    repo = repo_with_active_plan()
    return repo, make_workflow(repo)


def test_interactive_accept(world):
    repo, wf = world
    code, text = run(["L"], wf, ["y"])
    assert code == 0 and "Đã áp dụng kế hoạch v2" in text and "Tuần 1" in text
    assert repo.plans["old"].status == PlanStatus.superseded


def test_interactive_reject_asks_again_for_reason(world):
    repo, wf = world
    code, text = run(["L"], wf, ["n", "", "quá nhiều giờ"])
    assert code == 0 and "Cần nhập lý do" in text and "quá nhiều giờ" in text
    assert repo.plans["old"].status == PlanStatus.active


def test_quit_then_resume_with_thread_id(world):
    repo, wf = world
    code, text = run(["L"], wf, ["q"])
    assert code == 0 and "Giữ ở trạng thái chờ duyệt" in text
    thread = next(p["thread_id"] for p in wf.pending("L"))
    code, text = run(["L", "--thread", thread, "--accept"], wf)
    assert code == 0 and "Đã áp dụng" in text


def test_pending_and_rescue_by_plan_id_after_restart(world):
    repo, wf = world
    run(["L", "--no-prompt"], wf)
    restarted = make_workflow(repo)                              # thread is gone
    code, text = run(["L", "--thread", wf.pending("L")[0]["thread_id"], "--accept"], restarted)
    assert code == 2 and "--pending" in text
    code, text = run(["L", "--pending"], restarted)
    plan_id = restarted.pending("L")[0]["plan_id"]
    assert code == 0 and plan_id in text
    code, text = run(["L", "--plan-id", plan_id, "--reject", "không hợp lịch"], restarted)
    assert code == 0 and "Đã từ chối" in text and repo.plans["old"].status == PlanStatus.active


def test_thread_lost_falls_back_to_plan_id_when_both_given(world):
    repo, wf = world
    run(["L", "--no-prompt"], wf)
    plan_id = wf.pending("L")[0]["plan_id"]
    code, text = run(["L", "--thread", "gone", "--plan-id", plan_id, "--accept"], make_workflow(repo))
    assert code == 0 and "chuyển sang duyệt trực tiếp" in text
    assert repo.plans[plan_id].status == PlanStatus.active


def test_argument_errors(world):
    _, wf = world
    assert run(["L", "--accept", "--reject", "x"], wf)[0] == 1
    assert run(["L", "--reject", " "], wf)[0] == 1
    assert run(["L", "--plan-id", "p"], wf)[0] == 1                       # no decision given
    assert run(["L", "--plan-id", "missing", "--accept"], wf)[0] == 2     # unknown proposal
    assert run(["NOBODY"], wf, ["q"])[0] in (0, 1)
