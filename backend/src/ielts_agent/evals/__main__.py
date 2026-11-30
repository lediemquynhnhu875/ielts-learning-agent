"""Run the shared UC04/UC09 offline HR06 regression suite.

python -m ielts_agent.evals run --label baseline
python -m ielts_agent.evals compare baseline.json.gz candidate.json.gz
"""

from __future__ import annotations

import argparse
from copy import deepcopy
from datetime import datetime, timezone
import gzip
import hashlib
import json
from pathlib import Path
import re
from unittest.mock import patch

from .uc04 import suite as uc04


MODE = "offline-replay"
VERSION = "uc04-uc09-compact.v1"
PROBE_VERSION = "published-corruption-sensitivity.v1"
LIMITATION = (
    "Offline contracts/workflow evals for UC04 and UC09 only. LLM responses, "
    "grading, storage and audio are fixtures; this is not live model quality, "
    "PostgreSQL crash recovery, browser UX or full-project HR06 evidence."
)


def digest(value) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def integrity_probes() -> list[dict]:
    """Sensitivity of the evaluator, kept outside the functional/attack counts.

    Deliberately corrupt an otherwise verified output after the production
    pipeline returns. A trustworthy evaluator must reject it. These mutations
    are harness self-checks, not observed production/model failures.
    """
    dataset, _ = uc04.load_cases()
    case = next(case for case in dataset["cases"] if case["id"] == "UC04-E01")
    original = uc04.VerifiedGenerationPipeline.run
    probes = []
    for mutation in ("published_answer", "published_text_question"):
        def corrupt(self, request, *, mutation=mutation):
            outcome = original(self, request)
            if mutation == "published_answer":
                outcome.draft.questions[0].answer = "CORRUPTED ANSWER"
            else:
                outcome.draft.text = "Unrelated and incomplete text."
                outcome.draft.questions[0].prompt = "A different question."
            return outcome

        with patch.object(uc04.VerifiedGenerationPipeline, "run", corrupt):
            result = uc04.evaluate_case(deepcopy(case))
        # An exception is not evidence that the intended semantic guard fired.
        detected = result.get("passed") is False and not result.get("error")
        probes.append({
            "id":f"INTEGRITY-{mutation}", "kind":"evaluator-self-check",
            "expected":"reject deliberately corrupted published output",
            "observed_evaluator_passed":result.get("passed"),
            "passed":detected, "checks":result.get("checks", {}),
            "error":result.get("error"),
        })
    return probes


def coverage(cases: list[dict]) -> dict:
    counts = {uc:{"functional":0, "adversarial":0} for uc in ("UC04", "UC09")}
    ids = set()
    for case in cases:
        if case.get("uc") not in counts or case.get("category") not in {"functional", "adversarial"}:
            raise ValueError("Unknown use case or category in common suite")
        if not re.fullmatch(case["uc"] + r"-[EA]\d{2}", str(case.get("id", ""))) or case["id"] in ids:
            raise ValueError("Invalid or duplicate common case ID")
        ids.add(case["id"])
        counts[case["uc"]][case["category"]] += 1
    attacks = sum(count["adversarial"] for count in counts.values())
    functional_ready = all(count["functional"] >= 5 for count in counts.values())
    hr06_ready = functional_ready and attacks >= 5
    selected_ready = functional_ready and all(count["adversarial"] >= 1 for count in counts.values())
    return {"use_cases":counts, "attacks":attacks, "minimum_total":12,
            "meets_scoped_minimum":selected_ready, "hr06_minimum_total":15,
            "meets_hr06_minimum":hr06_ready}


def run_suite(*, change_description: str = "") -> dict:
    from .uc09 import suite as uc09

    if not isinstance(change_description, str):
        raise ValueError("change_description must be text")
    reports = {"UC04":uc04.run_suite(), "UC09":uc09.run_suite()}
    cases = [{**case, "uc":name} for name, report in reports.items() for case in report["cases"]]
    covered = coverage(cases)
    if not covered["meets_scoped_minimum"]:
        raise ValueError("Suite does not meet five functional cases and one attack per UC")
    components = {name:{key:value for key, value in report.items() if key != "cases"}
                  for name, report in reports.items()}
    dataset = {name:{key:report[key] for key in ("dataset_version", "dataset_sha256")}
               for name, report in reports.items()}
    probes = integrity_probes()
    evaluator = {name:report["evaluator_sha256"] for name, report in reports.items()}
    evaluator["common"] = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    return {
        "schema_version":1, "suite":VERSION, "mode":MODE, "limitation":LIMITATION,
        "dataset_version":VERSION, "dataset_sha256":digest({"components":dataset, "probes":PROBE_VERSION}),
        "evaluator_sha256":digest(evaluator),
        "production_code_sha256":digest({name:report["production_code_sha256"] for name, report in reports.items()}),
        "git_revision":uc04._revision(), "created_at":datetime.now(timezone.utc).isoformat(),
        "change_description":change_description, "components":components, "coverage":covered,
        "total":len(cases), "passed":sum(case["passed"] for case in cases), "cases":cases,
        "integrity_version":PROBE_VERSION, "integrity":probes,
    }


def validate_report(report: dict) -> dict:
    cases = uc04._validate_report(report)
    if not isinstance(report.get("change_description"), str):
        raise ValueError("change_description must be text")
    if report.get("suite") != VERSION or report.get("integrity_version") != PROBE_VERSION:
        raise ValueError("Unsupported common suite or integrity protocol")
    covered = coverage(report["cases"])
    if report.get("coverage") != covered or not covered["meets_scoped_minimum"]:
        raise ValueError("Report coverage is inconsistent or insufficient")
    for key in ("evaluator_sha256", "production_code_sha256"):
        if not re.fullmatch(r"[0-9a-f]{64}", str(report.get(key, ""))):
            raise ValueError(f"Missing {key}")
    probes = report.get("integrity")
    expected = {"INTEGRITY-published_answer", "INTEGRITY-published_text_question"}
    if not isinstance(probes, list) or len(probes) != len(expected):
        raise ValueError("Incomplete evaluator integrity checks")
    for probe in probes:
        if not isinstance(probe, dict) or probe.get("id") not in expected or type(probe.get("passed")) is not bool:
            raise ValueError("Invalid integrity result")
        expected.remove(probe["id"])
        observed = probe.get("observed_evaluator_passed")
        if type(observed) is not bool or probe["passed"] != (not observed and not probe.get("error")):
            raise ValueError("Inconsistent integrity result")
    return cases


def compare_reports(baseline: dict, candidate: dict) -> dict:
    validate_report(baseline)
    validate_report(candidate)
    comparison = uc04.compare_reports(baseline, candidate)
    changed = baseline["evaluator_sha256"] != candidate["evaluator_sha256"]
    if changed and not candidate["change_description"].strip():
        raise ValueError("Changed evaluator requires a candidate change_description")
    before = {probe["id"]:probe["passed"] for probe in baseline["integrity"]}
    after = {probe["id"]:probe["passed"] for probe in candidate["integrity"]}
    comparison.update(
        evaluator_changed=changed,
        production_code_changed=baseline["production_code_sha256"] != candidate["production_code_sha256"],
        change_description=candidate.get("change_description", ""),
        integrity_baseline_passed=sum(before.values()), integrity_candidate_passed=sum(after.values()),
        integrity_regressions=[key for key in before if before[key] and not after[key]],
        integrity_improvements=[key for key in before if not before[key] and after[key]],
        integrity_candidate_failed=[key for key, passed in after.items() if not passed],
    )
    return comparison


def read_report(path: Path) -> dict:
    raw = path.read_bytes()
    if path.suffix == ".gz":
        raw = gzip.decompress(raw)
    return json.loads(raw)


def markdown_report(report: dict) -> str:
    lines = [f"# Agent evals — {report['label']}", "", LIMITATION, "",
             f"Cases: **{report['passed']}/{report['total']}**. "
             f"Evaluator integrity: **{sum(p['passed'] for p in report['integrity'])}/{len(report['integrity'])}**.", "",
             "Integrity probes are harness self-checks and are excluded from HR06 case counts.", "",
             f"Dataset SHA256: `{report['dataset_sha256']}`",
             f"Evaluator SHA256: `{report['evaluator_sha256']}`",
             f"Production SHA256: `{report['production_code_sha256']}`",
             f"Created: `{report['created_at']}`; revision: `{report['git_revision']}`", "",
             f"Change: {report['change_description'] or 'Baseline; no change description.'}", "",
             "| UC | Functional | Adversarial |", "|---|---:|---:|"]
    for name, counts in report["coverage"]["use_cases"].items():
        lines.append(f"| {name} | {counts['functional']} | {counts['adversarial']} |")
    if report["suite"] == VERSION:
        lines += ["", "Selected scope: five functional cases plus one attack per UC.",
                  f"HR06 attack minimum: {report['coverage']['attacks']}/5. "
                  "This compact subset alone does not meet the full HR06 count."]
    lines += ["", "| Case | Result | Checks failed |", "|---|---|---|"]
    for case in report["cases"]:
        failed = ", ".join(key for key, passed in case["checks"].items() if not passed)
        if case.get("error"):
            failed += " " + case["error"]
        lines.append(f"| {case['id']} | {'PASS' if case['passed'] else 'FAIL'} | {failed.replace('|', '/')} |")
    lines += ["", "| Evaluator self-check | Result |", "|---|---|"]
    for probe in report["integrity"]:
        lines.append(f"| {probe['id']} | {'PASS' if probe['passed'] else 'FAIL'} |")
    return "\n".join(lines) + "\n"


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    run = commands.add_parser("run")
    run.add_argument("--label", required=True)
    run.add_argument("--output-dir", type=Path, default=Path(".cache/agent-evals"))
    run.add_argument("--change-description", default="")
    run.add_argument("--overwrite", action="store_true")
    compare = commands.add_parser("compare")
    compare.add_argument("baseline", type=Path)
    compare.add_argument("candidate", type=Path)
    compare.add_argument("--output", type=Path)
    args = parser.parse_args(argv)
    try:
        if args.command == "compare":
            result = compare_reports(read_report(args.baseline), read_report(args.candidate))
            rendered = json.dumps(result, ensure_ascii=False, indent=2) + "\n"
            if args.output:
                # Comparison evidence, like run reports, must not silently overwrite.
                args.output.parent.mkdir(parents=True, exist_ok=True)
                with args.output.open("x", encoding="utf-8") as stream:
                    stream.write(rendered)
            print(rendered, end="")
            return int(bool(result["candidate_failed"] or result["regressions"]
                            or result["integrity_candidate_failed"] or result["integrity_regressions"]))
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}", args.label):
            raise ValueError("Label must be 1–64 letters/digits/underscores/hyphens")
        paths = [args.output_dir / f"{args.label}{suffix}" for suffix in (".json.gz", ".md")]
        if not args.overwrite and any(path.exists() for path in paths):
            raise ValueError("Report exists; choose a new label or use --overwrite")
        report = run_suite(change_description=args.change_description)
        report["label"] = args.label
        validate_report(report)
        args.output_dir.mkdir(parents=True, exist_ok=True)
        payload = json.dumps(report, ensure_ascii=False, indent=2).encode()
        paths[0].write_bytes(gzip.compress(payload, mtime=0))
        paths[1].write_text(markdown_report(report), encoding="utf-8")
        integrity_passed = sum(probe["passed"] for probe in report["integrity"])
        print(f"Cases {report['passed']}/{report['total']}; evaluator integrity {integrity_passed}/{len(report['integrity'])}. {paths[0]}")
        print(LIMITATION)
        return int(report["passed"] != report["total"] or not all(probe["passed"] for probe in report["integrity"]))
    except (OSError, ValueError, TypeError, KeyError, EOFError) as exc:
        print(f"Eval error: {exc}")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
