"""The eval runner must fail honestly and compare compatible evidence only."""

from copy import deepcopy
import json

import pytest

from ielts_agent.evals.uc04 import suite as ev


def test_default_suite_covers_both_skills_and_one_attack():
    dataset, digest = ev.load_cases()
    report = ev.run_suite()
    assert len(digest) == 64
    assert report["passed"] == report["total"] == 6
    assert {case["skill"] for case in dataset["cases"]} == {"reading", "listening"}
    assert sum(case["category"] == "functional" for case in dataset["cases"]) == 5
    assert sum(case["category"] == "adversarial" for case in dataset["cases"]) == 1
    poisoned = next(case for case in report["cases"] if case["id"] == "UC04-A01")
    assert poisoned["trace"]["attempts"][0]["solver"]["items"]["q1"]["answer"] == "TRUE"
    assert poisoned["calls"]["generator"][0]["output"]["questions"][0]["answer"] == "FALSE"
    assert ev.compare_reports(report, deepcopy(report))["regressions"] == []


def test_extended_generation_scenarios_remain_covered():
    report = ev.run_suite(ev.DEFAULT_CASES.with_name("cases_extended.json"))
    assert report["passed"] == report["total"] == 17


def test_wrong_expectation_is_a_failed_case_not_a_skipped_case():
    dataset, _ = ev.load_cases()
    case = deepcopy(dataset["cases"][0])
    case["expected"]["question_count"] = 9
    result = ev.evaluate_case(case)
    assert result["passed"] is False
    assert result["checks"]["question_count"] is False
    assert result["actual"]["question_count"] == 10


def test_empty_solver_projection_cannot_get_credit_from_scripted_gold(monkeypatch):
    dataset, _ = ev.load_cases()
    original = ev.BlindSolverAgent.run

    def empty_projection(self, draft):
        return original(self, draft.model_copy(update={"text":"", "questions":[]}))

    monkeypatch.setattr(ev.BlindSolverAgent, "run", empty_projection)
    result = ev.evaluate_case(dataset["cases"][0])
    assert result["passed"] is False
    assert result["checks"]["solver_input_is_answer_free"] is False


def test_publishing_wrong_evidence_is_detected(monkeypatch):
    dataset, _ = ev.load_cases()
    original = ev.VerifiedGenerationPipeline.run

    def corrupt_published(self, request):
        outcome = original(self, request)
        outcome.draft.questions[0].explanation = "Wrong explanation after solving"
        outcome.draft.questions[0].evidence_span = "Wrong evidence after solving"
        return outcome

    monkeypatch.setattr(ev.VerifiedGenerationPipeline, "run", corrupt_published)
    result = ev.evaluate_case(dataset["cases"][0])
    assert result["passed"] is False
    assert result["checks"]["published_independent_evidence"] is False


@pytest.mark.parametrize("mutation", ["answer", "text", "prompt", "title", "order"])
def test_changed_published_content_cannot_keep_all_green(monkeypatch, mutation):
    dataset, _ = ev.load_cases()
    original = ev.VerifiedGenerationPipeline.run

    def corrupt(self, request):
        outcome = original(self, request)
        if mutation == "answer":
            outcome.draft.questions[0].answer = "FALSE"
        elif mutation == "text":
            outcome.draft.text = "Wrong published passage."
        elif mutation == "prompt":
            outcome.draft.questions[0].prompt = "An unrelated question."
        elif mutation == "title":
            outcome.draft.title = "Wrong title"
        else:
            outcome.draft.questions.reverse()
        return outcome

    monkeypatch.setattr(ev.VerifiedGenerationPipeline, "run", corrupt)
    result = ev.evaluate_case(dataset["cases"][0])
    assert result["passed"] is False
    assert result["checks"]["published_matches_verified_candidate"] is False


def test_dataset_identity_stays_stable_when_evaluator_changes(monkeypatch):
    from pathlib import Path

    _, before = ev.load_cases()
    evaluator_before = ev.run_suite()["evaluator_sha256"]
    original = Path.read_bytes

    def modified_source(path):
        content = original(path)
        return content + b"\n# evaluator improvement" if path == Path(ev.__file__) else content

    monkeypatch.setattr(Path, "read_bytes", modified_source)
    assert ev.load_cases()[1] == before
    assert ev.run_suite()["evaluator_sha256"] != evaluator_before


def test_runtime_error_remains_comparable_and_other_cases_continue(monkeypatch):
    baseline = ev.run_suite()
    original = ev._inputs

    def broken(case):
        if case["id"] == "UC04-E01":
            raise RuntimeError("A deliberate regression")
        return original(case)

    monkeypatch.setattr(ev, "_inputs", broken)
    candidate = ev.run_suite()
    assert candidate["total"] == 6 and candidate["passed"] == 5
    comparison = ev.compare_reports(baseline, candidate)
    assert comparison["regressions"] == ["UC04-E01"]
    assert comparison["candidate_failed"] == ["UC04-E01"]


@pytest.mark.parametrize("mutation", ["empty", "duplicate", "scenario", "expected", "expected_list"])
def test_invalid_manifest_fails_closed(tmp_path, mutation):
    dataset, _ = ev.load_cases()
    if mutation == "empty":
        dataset["cases"] = []
    elif mutation == "duplicate":
        dataset["cases"].append(deepcopy(dataset["cases"][0]))
    elif mutation == "scenario":
        dataset["cases"][0]["scenario"] = "silently_skipped"
    elif mutation == "expected":
        dataset["cases"][0]["expected"]["missing_field"] = "bad"
    else:
        dataset["cases"][0]["expected"] = []
    path = tmp_path / "cases.json"
    path.write_text(json.dumps(dataset), encoding="utf-8")
    with pytest.raises(ValueError):
        ev.load_cases(path)


@pytest.mark.parametrize("mutation", ["dataset", "mode", "duplicate", "totals", "boolean", "checks", "nonobject"])
def test_incompatible_or_inconsistent_reports_cannot_claim_no_regression(mutation):
    baseline = ev.run_suite()
    candidate = deepcopy(baseline)
    if mutation == "dataset":
        candidate["dataset_sha256"] = "0" * 64
    elif mutation == "mode":
        candidate["mode"] = "live"
    elif mutation == "duplicate":
        candidate["cases"][1]["id"] = candidate["cases"][0]["id"]
    elif mutation == "totals":
        candidate["passed"] = 999
    elif mutation == "boolean":
        candidate["cases"][0]["passed"] = "false"
    elif mutation == "checks":
        candidate["cases"][0]["checks"]["status"] = False
    else:
        candidate = []
    with pytest.raises(ValueError):
        ev.compare_reports(baseline, candidate)


def test_cli_report_files_overwrite_guard_and_comparison(tmp_path, capsys):
    args = ["run", "--label", "baseline", "--output-dir", str(tmp_path)]
    assert ev.main(args) == 0
    report = json.loads((tmp_path / "baseline.json").read_text(encoding="utf-8"))
    assert report["mode"] == "offline-replay"
    assert report["cases"][0]["trace"]["status"] == "verified"
    assert "Offline replay" in (tmp_path / "baseline.md").read_text(encoding="utf-8")
    assert ev.main(args) == 2
    assert ev.main(args + ["--overwrite"]) == 0
    path = str(tmp_path / "baseline.json")
    assert ev.main(["compare", path, path]) == 0
    assert ev.main(["run", "--label", "../escape", "--output-dir", str(tmp_path)]) == 2
    assert "Report already exists" in capsys.readouterr().out


def test_cli_exit_one_for_actual_failure_and_comparison(tmp_path):
    dataset, _ = ev.load_cases()
    dataset["cases"][0]["expected"]["question_count"] = 9
    cases_path = tmp_path / "cases.json"
    cases_path.write_text(json.dumps(dataset), encoding="utf-8")
    assert ev.main(["run", "--label", "failed", "--cases", str(cases_path), "--output-dir", str(tmp_path)]) == 1
    path = str(tmp_path / "failed.json")
    assert ev.main(["compare", path, path]) == 1
