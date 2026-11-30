"""Evaluate UC-06 grading on a labeled CSV stored under ielts_synth/data.

The repository corpus currently has no labeled SRS answers, so the default
input is intentionally absent until the team curates it from that source.
"""
from __future__ import annotations

import argparse
import csv
from collections import Counter
from pathlib import Path

from ielts_agent.modules.srs.quiz import build_grade_messages, heuristic_grade, parse_grade


ROOT = Path(__file__).resolve().parents[3]
DEFAULT_DATA = ROOT / "backend" / "tools" / "synthetic" / "data" / "uc06_answer_grading.csv"


def evaluate(data_path: Path, mode: str) -> tuple[list[dict[str, str]], int, Counter[str], int]:
    rows = list(csv.DictReader(data_path.open(encoding="utf-8-sig", newline="")))
    llm = None
    if mode == "llm":
        from ielts_agent.infrastructure.llm.config import Settings
        from ielts_agent.infrastructure.llm.llm import LLMClient
        llm = LLMClient(Settings.from_env())

    results: list[dict[str, str]] = []
    by_label: Counter[str] = Counter()
    passed = 0
    for row in rows:
        answer = row["learner_answer"]
        card = {"word": row["word"], "meaning": row["meaning"], "collocation": "",
                "example": row["prompt"]}
        if llm is None:
            quality, feedback = heuristic_grade(answer, card)
        else:
            result = llm.chat(
                operation="uc06_grade_answer.eval",
                messages=build_grade_messages(card, f"Fill in the blank: {row['prompt']}", answer),
                user_id="uc06-grader-eval", temperature=0, max_tokens=150, use_cache=False,
            )
            parsed = parse_grade(result.content)
            quality, feedback = parsed if parsed else (-1, "unparseable model output")

        low, high = (int(v) for v in row["expected_quality_range"].split("-"))
        ok = low <= quality <= high
        passed += int(ok)
        by_label[row["label"]] += int(ok)
        results.append({**row, "predicted_quality": str(quality), "in_expected_range": str(ok).lower(),
                        "feedback": feedback})
    return results, passed, by_label, len(rows)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=DEFAULT_DATA)
    parser.add_argument("--mode", choices=("heuristic", "llm"), default="heuristic")
    parser.add_argument("--threshold", type=float, default=0.85)
    parser.add_argument("--output", type=Path, default=ROOT / "artifacts" / "uc06_grader_eval_results.csv")
    args = parser.parse_args()

    allowed_root = (ROOT / "backend" / "tools" / "synthetic" / "data").resolve()
    data_path = args.data.resolve()
    if not data_path.is_relative_to(allowed_root):
        parser.error("Eval input must be inside ielts_synth/data")
    if not data_path.is_file():
        parser.error(
            f"Labeled SRS answers are not prepared yet: {data_path}. "
            "Create/review the CSV from ielts_synth/data before measuring grader accuracy."
        )

    rows, passed, by_label, total = evaluate(data_path, args.mode)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    accuracy = passed / total if total else 0
    print(f"Mode: {args.mode}; accepted quality range: {passed}/{total} = {accuracy:.1%}; target: {args.threshold:.0%}")
    for label, count in sorted(by_label.items()):
        n = sum(r["label"] == label for r in rows)
        print(f"  {label}: {count}/{n} = {count / n:.1%}")
    print(f"Rows saved to: {args.output.resolve()}")
    print("Label provenance: constructed_by_rule. Human verification is still required for an acceptance claim.")
    return 0 if total and accuracy >= args.threshold else 1


if __name__ == "__main__":
    raise SystemExit(main())
