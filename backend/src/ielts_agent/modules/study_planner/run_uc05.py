"""UC-05: lập kế hoạch học, người học duyệt (chấp nhận / từ chối) trước khi áp dụng.

    python run_uc05.py <learner_id>                       tạo đề xuất rồi hỏi duyệt ngay
    python run_uc05.py <learner_id> --no-prompt            chỉ tạo đề xuất, in thread_id + plan_id
    python run_uc05.py <learner_id> --pending              liệt kê đề xuất đang chờ duyệt
    python run_uc05.py <learner_id> --thread T --accept    duyệt tiếp phiên đã dừng
    python run_uc05.py <learner_id> --thread T --reject "lý do"
    python run_uc05.py <learner_id> --plan-id P --accept   cứu hộ: thread_id đã mất, duyệt theo plan_id
    python run_uc05.py <learner_id> --plan-id P --reject "lý do"

Phiên dừng chỉ sống qua lần khởi động lại khi checkpointer bền vững (mặc định Postgres, xem
CHECKPOINT_BACKEND trong app/core/checkpointing.py). Nếu thread_id mất, dùng --pending để lấy
plan_id rồi --plan-id.
Mã thoát: 0 thành công, 1 lỗi, 2 không tìm thấy phiên/đề xuất.
"""
from __future__ import annotations

import argparse
import sys
from typing import Any, Callable

DAY_NAMES_VI = ("Thứ hai", "Thứ ba", "Thứ tư", "Thứ năm", "Thứ sáu", "Thứ bảy", "Chủ nhật")


def load_settings():  # noqa: ANN201
    """Build Settings with whichever loader ielts_agent.infrastructure.llm.config provides."""
    from ielts_agent.infrastructure.llm import config

    for name in ("get_settings", "load_settings"):
        loader = getattr(config, name, None)
        if callable(loader):
            return loader()
    for name in ("from_env", "load"):
        loader = getattr(config.Settings, name, None)
        if callable(loader):
            return loader()
    return config.Settings()


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="UC-05: kế hoạch học có bước duyệt")
    p.add_argument("learner_id")
    p.add_argument("--no-prompt", action="store_true", help="chỉ tạo đề xuất, không hỏi duyệt")
    p.add_argument("--pending", action="store_true", help="liệt kê đề xuất đang chờ duyệt")
    p.add_argument("--thread", help="thread_id của phiên đã dừng")
    p.add_argument("--plan-id", help="plan_id của đề xuất (đường cứu hộ khi mất thread_id)")
    p.add_argument("--accept", action="store_true", help="chấp nhận (dùng với --thread/--plan-id)")
    p.add_argument("--reject", metavar="LÝ_DO", help="từ chối kèm lý do")
    p.add_argument("--note", help="ghi chú thêm cho bộ lập kế hoạch khi tạo đề xuất")
    return p


def print_plan(view: dict[str, Any], out: Callable[[str], None]) -> None:
    out(f"\n=== Kế hoạch đề xuất v{view['version']} ({view['status']}) ===")
    out(f"Lý do: {view['rationale']}")
    ratio = view.get("metrics", {}).get("priority_activity_ratio")
    if ratio is not None:
        out(f"Tỉ lệ hoạt động nhắm top-3 điểm yếu: {ratio:.0%} | Tổng thời lượng: {view['total_minutes']} phút")
    week = None
    for item in view["items"]:
        if item["week"] != week:
            week = item["week"]
            out(f"\nTuần {week}")
        day = DAY_NAMES_VI[item["day"] - 1]
        out(f"  {day:<9} [{item['skill'] or '-'}] {item['activity']} ({item['duration_min']} phút)")


def print_outcome(turn: dict[str, Any], out: Callable[[str], None]) -> int:
    result = turn.get("result") or {}
    status = turn.get("status")
    if status == "accepted":
        out(f"\nĐã áp dụng kế hoạch v{result.get('version')}. Kế hoạch cũ (nếu có) chuyển sang superseded.")
        return 0
    if status == "rejected":
        out(f"\nĐã từ chối. Kế hoạch đang dùng được giữ nguyên. Lý do: {result.get('reject_reason')}")
        return 0
    out(f"\nKhông thực hiện được: {turn.get('message') or result.get('message')} "
        f"({turn.get('code') or result.get('code')})")
    return 1


def _ask_decision(input_fn: Callable[[str], str], out: Callable[[str], None]) -> tuple[bool, str] | None:
    """Prompt the learner. Returns (accept, reason) or None to decide later."""
    while True:
        answer = input_fn("\nChấp nhận kế hoạch này? [y] chấp nhận / [n] từ chối / [q] để sau: ").strip().lower()
        if answer in ("y", "yes", "c", "có"):
            return True, ""
        if answer in ("q", "quit", ""):
            return None
        if answer in ("n", "no", "k", "không"):
            while True:
                reason = input_fn("Lý do từ chối (bắt buộc): ").strip()
                if reason:
                    return False, reason
                out("Cần nhập lý do.")
        out("Chỉ nhập y, n hoặc q.")


def main(
    argv: list[str] | None = None,
    *,
    workflow: Any | None = None,
    agent: Any | None = None,
    input_fn: Callable[[str], str] = input,
    out: Callable[[str], None] = print,
) -> int:
    args = build_parser().parse_args(argv)
    learner_id = args.learner_id
    decision_given = args.accept or args.reject is not None
    if args.accept and args.reject is not None:
        out("Chỉ chọn một trong --accept hoặc --reject.")
        return 1
    if args.reject is not None and not args.reject.strip():
        out("Từ chối cần có lý do.")
        return 1

    try:
        if workflow is None:
            if agent is None:
                from ielts_agent.modules.study_planner import StudyPlannerAgent

                agent = StudyPlannerAgent(load_settings())
            workflow = agent.create_approval_workflow()

        accept, reason = args.accept, args.reject

        if args.pending:
            plans = workflow.pending(learner_id)
            if not plans:
                out("Không có đề xuất nào đang chờ duyệt.")
            for p in plans:
                out(f"plan_id={p['plan_id']} v{p['version']} thread_id={p['thread_id'] or '(mất)'} "
                    f"{p['total_minutes']} phút")
            return 0

        if decision_given and (args.thread or args.plan_id):
            plan_id = args.plan_id
            if args.thread:
                try:
                    return print_outcome(
                        workflow.decide(args.thread, learner_id, accept=accept, reason=reason), out)
                except KeyError:
                    if not plan_id:
                        out(f"Không tìm thấy phiên '{args.thread}' (có thể đã mất sau khi khởi động lại).\n"
                            f"Dùng --pending để lấy plan_id rồi --plan-id <id> --accept|--reject.")
                        return 2
                    out("Phiên đã mất, chuyển sang duyệt trực tiếp theo plan_id.")
            turn = workflow.decide_by_plan(learner_id, plan_id, accept=accept, reason=reason)
            if turn.get("code") == "plan_not_found":
                out(f"Không tìm thấy đề xuất '{plan_id}' của người học này.")
                return 2
            return print_outcome({**turn, **turn.get("result", {}), "result": turn.get("result")}, out)

        if args.thread or args.plan_id:
            out("Cần thêm --accept hoặc --reject \"lý do\" khi dùng --thread/--plan-id.")
            return 1

        turn = workflow.start(learner_id, extra_instructions=args.note)
        print_plan(turn["plan"], out)
        out(f"\nthread_id={turn['thread_id']}  plan_id={turn['plan_id']}")
        if args.no_prompt:
            return 0
        decision = _ask_decision(input_fn, out)
        if decision is None:
            out("Giữ ở trạng thái chờ duyệt. Duyệt sau bằng:\n"
                f"  python run_uc05.py {learner_id} --thread {turn['thread_id']} --accept\n"
                f"  (nếu mất thread_id) python run_uc05.py {learner_id} --plan-id {turn['plan_id']} --accept")
            return 0
        accept, reason = decision
        return print_outcome(
            workflow.decide(turn["thread_id"], learner_id, accept=accept, reason=reason), out)
    except LookupError as exc:
        out(f"Không tìm thấy dữ liệu: {exc}")
        return 1
    except (ValueError, RuntimeError) as exc:
        out(f"Lỗi: {exc}")
        return 1


if __name__ == "__main__":
    sys.exit(main())