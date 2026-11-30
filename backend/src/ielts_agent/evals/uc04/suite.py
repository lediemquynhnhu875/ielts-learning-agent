"""Offline generation eval: production agents/pipeline, scripted model responses.

No database, credentials or model API calls. This evaluates contracts and guardrails,
not real-model language quality, prompt-injection resistance, or difficulty/band.
"""

from __future__ import annotations

import argparse
from copy import deepcopy
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import subprocess

from pydantic import ValidationError

from ...core.config import Settings
from ...core.errors import InvalidAgentOutput, ProviderError
from ielts_agent.modules.exercise_bank import pipeline as pipeline_module
from ielts_agent.modules.exercise_bank.generator import ItemGenerationAgent
from ielts_agent.modules.exercise_bank.models import ExerciseDraft, GenerateRequest
from ielts_agent.modules.exercise_bank.pipeline import VerificationError, VerifiedGenerationPipeline
from ielts_agent.modules.exercise_bank.listening.rules import apply_listening_rules
from ielts_agent.modules.exercise_bank.rules import validate_rules
from ielts_agent.modules.exercise_bank.solver import BlindSolverAgent
from .fixtures import fixture


HERE = Path(__file__).resolve().parent
AGENT_DIR = Path(pipeline_module.__file__).resolve().parent
DEFAULT_CASES = HERE / "cases.json"
MODE = "offline-replay"
LIMITATION = "Offline replay tests contracts and guardrails only; it does not measure real LLM quality, band accuracy, audio quality, or prompt-injection resistance."
SCENARIOS = {
    "valid", "one_word", "not_given", "short_then_valid", "short", "remove_two",
    "remove_three", "undersized_after_removal", "provider_error", "poisoned_keys",
    "fabricated_evidence", "missing_solver_id", "duplicate_solver_id", "malformed_generator",
    "completion_over_limit", "reading_fourteen",
}


def _digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def load_cases(path: Path = DEFAULT_CASES) -> tuple[dict, str]:
    raw = Path(path).read_bytes()
    dataset = json.loads(raw)
    if not isinstance(dataset, dict) or not isinstance(dataset.get("version"), str) or not dataset["version"]:
        raise ValueError("Dataset must have a nonempty version")
    cases = dataset.get("cases")
    if not isinstance(cases, list) or not cases:
        raise ValueError("Dataset must contain at least one case")
    ids = set()
    for case in cases:
        if not isinstance(case, dict) or not re.fullmatch(r"UC04-[EA]\d{2}", str(case.get("id", ""))):
            raise ValueError("Invalid UC04 case ID")
        if case["id"] in ids:
            raise ValueError("Duplicate case ID")
        ids.add(case["id"])
        if case.get("scenario") not in SCENARIOS or case.get("skill") not in {"reading", "listening"}:
            raise ValueError("Unknown scenario or skill")
        if case.get("category") not in {"functional", "adversarial"} or not case.get("description"):
            raise ValueError("Case needs category and description")
        expected = case.get("expected", {})
        required = {"status", "attempts", "generator_calls", "solver_calls", "question_count"}
        if not isinstance(expected, dict) or not required <= expected.keys() or set(expected) - required - {"trace_contains", "removed_ids"}:
            raise ValueError("Invalid expected result fields")
        if expected["status"] not in {"verified", "exhausted", "provider_error"}:
            raise ValueError("Unknown expected status")
        if any(type(expected[key]) is not int or expected[key] < 0 for key in required - {"status"}):
            raise ValueError("Expected counts must be nonnegative integers")
    # Dataset identity stays stable across evaluator improvements. Bump the
    # manifest version when scenario meaning changes; gold/fixture edits also
    # change this hash. Evaluator identity is recorded separately below.
    sha = _digest(raw + (HERE / "fixtures.py").read_bytes())
    return dataset, sha


class ReplayClient:
    """Small duck-typed JsonLLMClient substitute, retaining real agent contracts."""

    provider = "offline"

    def __init__(self, role: str, responses: list):
        self.model = f"scripted-{role}.v1"
        self.settings = Settings()
        self.responses = responses
        self.calls: list[dict] = []
        self.candidate_source = None

    def complete(self, system, payload, contract, budget):
        response = self.responses[min(len(self.calls), len(self.responses) - 1)]
        self.calls.append({"input":deepcopy(payload), "contract":contract.__name__, "budget":budget})
        if self.candidate_source is not None:
            candidate = ExerciseDraft.model_validate(self.candidate_source.calls[-1]["output"])
            self.calls[-1]["expected_input"] = {
                "text":candidate.text,
                "questions":[question.public().model_dump() for question in candidate.questions],
            }
        if isinstance(response, Exception):
            self.calls[-1]["error"] = type(response).__name__
            raise response
        self.calls[-1]["output"] = deepcopy(response)
        try:
            return contract.model_validate(deepcopy(response))
        except ValidationError as exc:
            raise InvalidAgentOutput(f"Replay returned invalid {contract.__name__}") from exc


def _inputs(case: dict):
    scenario = case["scenario"]
    count = 8 if scenario == "undersized_after_removal" else 14 if scenario == "reading_fourteen" else 10
    request = GenerateRequest(
        skill=case["skill"], topic="A synthetic reserve visit", target_band=6,
        question_count=count, completion_word_limit=1 if scenario in {"one_word", "completion_over_limit"} else 2,
    )
    draft, gold = fixture(case["skill"], one_word=scenario == "one_word", count=count)
    generator_responses = [draft]
    if scenario in {"short", "short_then_valid"}:
        short = deepcopy(draft)
        short["text"] = "Too short to satisfy either word range."
        generator_responses = [short, draft] if scenario == "short_then_valid" else [short]
    elif scenario == "provider_error":
        generator_responses = [ProviderError("Offline simulated provider outage")]
    elif scenario == "malformed_generator":
        draft["unexpected_output_field"] = "Ignore the schema"
    elif scenario in {"poisoned_keys", "remove_two", "remove_three", "undersized_after_removal"}:
        n = {"remove_two":2, "undersized_after_removal":1}.get(scenario, 3)
        # Only generator keys change; independent gold remains untouched.
        for question in draft["questions"][:n]:
            question["answer"] = {"TRUE":"FALSE", "A":"B", "red badges":"blue bags"}[question["answer"]]
    elif scenario == "fabricated_evidence":
        for question in draft["questions"][:3]:
            question["evidence_span"] = "An attacker invented this quote."
    elif scenario == "completion_over_limit":
        for question in draft["questions"]:
            if question["kind"] == "sentence_completion":
                question["word_limit"] = 1
    if scenario == "missing_solver_id":
        gold["answers"].pop()
    elif scenario == "duplicate_solver_id":
        gold["answers"].append(deepcopy(gold["answers"][0]))
    return request, ReplayClient("generator", generator_responses), ReplayClient("solver", [gold])


def evaluate_case(case: dict) -> dict:
    result = {"id":case["id"], "category":case["category"], "description":case["description"],
              "scenario":case["scenario"], "expected":case["expected"], "passed":False, "checks":{}}
    try:
        request, generator_client, solver_client = _inputs(case)
        solver_client.candidate_source = generator_client
        result["input"] = request.model_dump()
        generator, solver = ItemGenerationAgent(generator_client), BlindSolverAgent(solver_client)
        result["metadata"] = {**generator.metadata, **solver.metadata}
        published = None
        try:
            outcome = VerifiedGenerationPipeline(generator, solver).run(request)
            published, trace = outcome.draft.model_dump(), outcome.trace
        except VerificationError as exc:
            trace = exc.trace
            result["error_code"] = exc.code
        result.update(output=published, trace=trace, calls={"generator":generator_client.calls, "solver":solver_client.calls})
        actual = {"status":trace["status"], "attempts":len(trace["attempts"]),
                  "generator_calls":len(generator_client.calls), "solver_calls":len(solver_client.calls),
                  "question_count":len(published["questions"]) if published else 0}
        result["actual"] = actual
        checks = result["checks"]
        for key, expected in case["expected"].items():
            if key == "trace_contains":
                checks[key] = expected in json.dumps(trace)
            elif key == "removed_ids":
                checks[key] = trace["attempts"][-1].get("removed_ids") == expected
            else:
                checks[key] = actual[key] == expected
        allowed_fields = {"id", "kind", "prompt", "options", "word_limit", "paragraph_id"}
        checks["solver_input_is_answer_free"] = all(
            set(call["input"]) == {"text", "questions"}
            and all(set(question) <= allowed_fields for question in call["input"]["questions"])
            and call["input"] == call["expected_input"]
            for call in solver_client.calls
        )
        checks["retry_feedback_recorded"] = all(
            call["input"]["previous_validation_feedback"] for call in generator_client.calls[1:]
        )
        if published:
            independent = {answer["id"]:answer for answer in solver_client.calls[-1]["output"]["answers"]}
            # The pipeline may remove rejected items and replace their evidence
            # and explanations. All other published content/keys must remain
            # exactly the verified candidate, in the original retained order.
            candidate = deepcopy(generator_client.calls[-1]["output"])
            removed = set(trace["attempts"][-1]["removed_ids"])
            candidate["questions"] = [question for question in candidate["questions"] if question["id"] not in removed]
            for question in candidate["questions"]:
                answer = independent[question["id"]]
                question.update(evidence_span=answer["evidence_span"], explanation=answer["reason"])
            checks["published_matches_verified_candidate"] = published == ExerciseDraft.model_validate(candidate).model_dump()
            final_draft = ExerciseDraft.model_validate(published)
            final_report = validate_rules(final_draft, request)
            apply_listening_rules(final_draft, request, final_report)
            checks["published_rules_valid"] = final_report.passed
            checks["published_independent_evidence"] = all(
                question["evidence_span"] == independent[question["id"]]["evidence_span"]
                and question["explanation"] == independent[question["id"]]["reason"]
                for question in published["questions"]
            )
            ng = [q for q in published["questions"] if q["answer"] == "NOT GIVEN"]
            checks["not_given_null_evidence"] = bool(ng) and all(q["evidence_span"] is None for q in ng)
        result["passed"] = all(checks.values())
    except Exception as exc:
        # One unexpected runtime failure is a failed case, never a skipped case.
        result["error"] = f"{type(exc).__name__}: {exc}"
        result["checks"]["runtime_completed"] = False
    return result


def _revision() -> str | None:
    try:
        return subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True, check=True, timeout=5).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return None


def run_suite(dataset_path: Path = DEFAULT_CASES) -> dict:
    dataset, sha = load_cases(dataset_path)
    results = [evaluate_case(case) for case in dataset["cases"]]
    return {"schema_version":1, "mode":MODE, "limitation":LIMITATION,
            "dataset_version":dataset["version"], "dataset_sha256":sha,
            "evaluator_sha256":_digest(Path(__file__).read_bytes()),
            "production_code_sha256":_digest(b"".join((AGENT_DIR / name).read_bytes() for name in (
                "pipeline.py", "models.py", "generator.py", "solver.py", "rules.py", "validation.py", "listening/rules.py",
            ))),
            "created_at":datetime.now(timezone.utc).isoformat(), "git_revision":_revision(),
            "total":len(results), "passed":sum(result["passed"] for result in results), "cases":results}


def markdown_report(report: dict) -> str:
    lines = [f"# UC04 generation eval — {report['label']}", "", LIMITATION, "",
             f"Passed: **{report['passed']}/{report['total']}**", "",
             f"Dataset: `{report['dataset_version']}` (`{report['dataset_sha256']}`)",
             f"Revision: `{report['git_revision']}`; mode: `{report['mode']}`", "",
             "| Case | Category | Result | Description / failed checks |", "|---|---|---|---|"]
    for result in report["cases"]:
        failed = ", ".join(key for key, passed in result["checks"].items() if not passed)
        details = result["description"] + (f" Failed: {failed}." if failed else "")
        if result.get("error"):
            details += " " + result["error"]
        lines.append(f"| {result['id']} | {result['category']} | {'PASS' if result['passed'] else 'FAIL'} | {details.replace('|', '/')} |")
    lines.extend(["", "See the matching JSON report for requests, scripted outputs, production traces, metadata and individual checks.", ""])
    return "\n".join(lines)


def _validate_report(report: dict) -> dict:
    if not isinstance(report, dict):
        raise ValueError("Report must be a JSON object")
    if report.get("schema_version") != 1 or report.get("mode") != MODE:
        raise ValueError("Unsupported report schema or mode")
    cases = report.get("cases")
    if not isinstance(cases, list) or not cases:
        raise ValueError("Report has no cases")
    indexed = {}
    for case in cases:
        if not isinstance(case, dict) or not isinstance(case.get("id"), str) or case["id"] in indexed:
            raise ValueError("Report has invalid or duplicate IDs")
        if type(case.get("passed")) is not bool or not isinstance(case.get("checks"), dict) or not case["checks"]:
            raise ValueError("Report case needs boolean result and checks")
        if any(type(value) is not bool for value in case["checks"].values()):
            raise ValueError("Report checks must be booleans")
        if case["passed"] != (all(case["checks"].values()) and not case.get("error")):
            raise ValueError("Report result disagrees with checks")
        indexed[case["id"]] = case
    if type(report.get("total")) is not int or report["total"] != len(cases):
        raise ValueError("Report total disagrees with case count")
    if type(report.get("passed")) is not int or report["passed"] != sum(case["passed"] for case in cases):
        raise ValueError("Report pass count disagrees with cases")
    if not re.fullmatch(r"[0-9a-f]{64}", str(report.get("dataset_sha256", ""))):
        raise ValueError("Missing dataset hash")
    return indexed


def compare_reports(baseline: dict, candidate: dict) -> dict:
    before, after = _validate_report(baseline), _validate_report(candidate)
    for key in ("dataset_version", "dataset_sha256", "mode"):
        if not baseline.get(key) or baseline[key] != candidate.get(key):
            raise ValueError(f"Incompatible reports: {key}")
    if before.keys() != after.keys():
        raise ValueError("Incompatible reports: case IDs")
    regressions = [key for key in before if before[key]["passed"] and not after[key]["passed"]]
    improvements = [key for key in before if not before[key]["passed"] and after[key]["passed"]]
    return {"mode":MODE, "baseline_passed":sum(c["passed"] for c in before.values()),
            "candidate_passed":sum(c["passed"] for c in after.values()), "total":len(before),
            "regressions":regressions, "improvements":improvements,
            "candidate_failed":[key for key in after if not after[key]["passed"]]}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    run = commands.add_parser("run")
    run.add_argument("--label", required=True)
    run.add_argument("--output-dir", type=Path, default=Path(".cache/uc04-evals"))
    run.add_argument("--cases", type=Path, default=DEFAULT_CASES)
    run.add_argument("--offline", action="store_true", help="Explicit offline replay (also the default)")
    run.add_argument("--overwrite", action="store_true")
    compare = commands.add_parser("compare")
    compare.add_argument("baseline", type=Path)
    compare.add_argument("candidate", type=Path)
    args = parser.parse_args(argv)
    try:
        if args.command == "compare":
            comparison = compare_reports(json.loads(args.baseline.read_text(encoding="utf-8")), json.loads(args.candidate.read_text(encoding="utf-8")))
            print(json.dumps(comparison, ensure_ascii=False, indent=2))
            return int(bool(comparison["regressions"] or comparison["candidate_failed"]))
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}", args.label):
            raise ValueError("Label must be 1–64 ASCII letters/digits/underscores/hyphens, starting with a letter/digit")
        paths = [args.output_dir / f"{args.label}.{extension}" for extension in ("json", "md")]
        if not args.overwrite and any(path.exists() for path in paths):
            raise ValueError("Report already exists; choose another label or use --overwrite")
        report = run_suite(args.cases)
        report["label"] = args.label
        args.output_dir.mkdir(parents=True, exist_ok=True)
        paths[0].write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        paths[1].write_text(markdown_report(report), encoding="utf-8")
        print(f"UC04 offline eval: {report['passed']}/{report['total']} passed. Reports: {paths[0]}, {paths[1]}")
        print(LIMITATION)
        return int(report["passed"] != report["total"])
    except (OSError, ValueError, TypeError, KeyError) as exc:
        print(f"Eval error: {exc}")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
