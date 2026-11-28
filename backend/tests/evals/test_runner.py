"""Shared HR06 runner must not hide missing coverage or evaluator failures."""

from copy import deepcopy
import gzip
import json

import pytest

from ielts_agent.evals import __main__ as common


@pytest.fixture(scope="module")
def report():
    result = common.run_suite()
    result["label"] = "test"
    return result


def test_common_suite_counts_real_cases_separately_from_integrity(report):
    assert common.validate_report(report)
    assert report["total"] == 12 and report["passed"] == 12
    assert report["coverage"]["use_cases"] == {
        "UC04":{"functional":5, "adversarial":1},
        "UC09":{"functional":5, "adversarial":1},
    }
    assert len(report["integrity"]) == 2
    assert all(probe["passed"] for probe in report["integrity"])
    assert report["coverage"]["meets_scoped_minimum"]
    assert not report["coverage"]["meets_hr06_minimum"]


def test_compare_distinguishes_eval_improvement_from_production_change(report):
    baseline, candidate = deepcopy(report), deepcopy(report)
    for probe in baseline["integrity"]:
        probe.update(passed=False, observed_evaluator_passed=True)
    baseline["evaluator_sha256"] = "0" * 64
    with pytest.raises(ValueError, match="change_description"):
        common.compare_reports(baseline, candidate)
    candidate["change_description"] = "Reject corrupted published keys and text"
    compared = common.compare_reports(baseline, candidate)
    assert compared["evaluator_changed"] and not compared["production_code_changed"]
    assert len(compared["integrity_improvements"]) == 2
    assert compared["integrity_candidate_failed"] == []


def test_case_and_integrity_regressions_are_reported(report):
    candidate = deepcopy(report)
    candidate["cases"][0]["passed"] = False
    candidate["cases"][0]["checks"]["deliberate_regression"] = False
    candidate["passed"] -= 1
    candidate["integrity"][0].update(passed=False, observed_evaluator_passed=True)
    comparison = common.compare_reports(report, candidate)
    assert comparison["regressions"] == ["UC04-E01"]
    assert comparison["candidate_failed"] == ["UC04-E01"]
    assert comparison["integrity_regressions"] == ["INTEGRITY-published_answer"]


@pytest.mark.parametrize("mutation", ["dataset", "coverage", "duplicate", "integrity", "integrity_lie", "mode"])
def test_incompatible_or_manipulated_reports_fail_closed(report, mutation):
    candidate = deepcopy(report)
    if mutation == "dataset":
        candidate["dataset_sha256"] = "0" * 64
    elif mutation == "coverage":
        candidate["coverage"]["use_cases"]["UC09"]["functional"] = 0
    elif mutation == "duplicate":
        candidate["cases"][1]["id"] = candidate["cases"][0]["id"]
    elif mutation == "integrity":
        candidate["integrity"] = []
    elif mutation == "integrity_lie":
        candidate["integrity"][0]["observed_evaluator_passed"] = True
    else:
        candidate["mode"] = "live"
    with pytest.raises(ValueError):
        common.compare_reports(report, candidate)


def test_cli_writes_portable_traces_and_prevents_overwrite(report, monkeypatch, tmp_path):
    monkeypatch.setattr(common, "run_suite", lambda **kwargs:deepcopy(report))
    run = ["run", "--label", "candidate", "--output-dir", str(tmp_path)]
    assert common.main(run) == 0
    stored = common.read_report(tmp_path / "candidate.json.gz")
    assert len(stored["cases"]) == 12
    assert "UC09-E01" in (tmp_path / "candidate.md").read_text(encoding="utf-8")
    assert common.main(run) == 2
    assert common.main(["run", "--label", "../unsafe", "--output-dir", str(tmp_path)]) == 2
    assert not (tmp_path.parent / "unsafe.json.gz").exists()
    path = str(tmp_path / "candidate.json.gz")
    assert common.main(["compare", path, path, "--output", str(tmp_path / "comparison.json")]) == 0
    assert common.main(["compare", path, path, "--output", str(tmp_path / "comparison.json")]) == 2


def test_cli_fails_if_integrity_check_fails_even_with_all_cases_green(report, monkeypatch, tmp_path):
    bad = deepcopy(report)
    bad["integrity"][0].update(passed=False, observed_evaluator_passed=True)
    monkeypatch.setattr(common, "run_suite", lambda **kwargs:deepcopy(bad))
    assert common.main(["run", "--label", "bad", "--output-dir", str(tmp_path)]) == 1
    path = str(tmp_path / "bad.json.gz")
    assert common.main(["compare", path, path]) == 1


def test_invalid_json_and_broken_compressed_inputs_are_errors(tmp_path):
    invalid = tmp_path / "invalid.json.gz"
    invalid.write_bytes(gzip.compress(json.dumps([]).encode(), mtime=0))
    assert common.main(["compare", str(invalid), str(invalid)]) == 2
    invalid.write_bytes(b"not gzip")
    assert common.main(["compare", str(invalid), str(invalid)]) == 2


def test_coverage_cannot_replace_functional_cases_with_attacks():
    cases = [{"uc":uc, "id":f"{uc}-A{index:02d}", "category":"adversarial"}
             for uc in ("UC04", "UC09") for index in range(1, 9)]
    assert not common.coverage(cases)["meets_scoped_minimum"]
