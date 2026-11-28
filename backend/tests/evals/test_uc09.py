"""UC09 eval scenarios must detect workflow regressions, not just execute."""

from copy import deepcopy
import json

import pytest

from ielts_agent.evals.uc09 import suite as uc09


def test_uc09_default_suite_has_five_functional_and_one_attack():
    report = uc09.run_suite()
    assert report["total"] == report["passed"] == 6, [(case["id"], case["checks"], case.get("error")) for case in report["cases"]]
    assert sum(case["category"] == "functional" for case in report["cases"]) == 5
    assert sum(case["category"] == "adversarial" for case in report["cases"]) == 1
    assert all(case["trace"] and case["checks"] for case in report["cases"])
    assert all(len(report[name]) == 64 for name in ("dataset_sha256", "evaluator_sha256", "production_code_sha256"))


def test_extended_uc09_scenarios_remain_covered():
    report = uc09.run_suite(uc09.DEFAULT_CASES.with_name("cases_extended.json"))
    assert report["passed"] == report["total"] == 13


@pytest.mark.parametrize("mutation", ["empty", "duplicate", "scenario", "expected", "root"])
def test_uc09_manifest_invalid_cases_fail_closed(tmp_path, mutation):
    dataset, _ = uc09.load_cases()
    if mutation == "empty":
        dataset["cases"] = []
    elif mutation == "duplicate":
        dataset["cases"].append(deepcopy(dataset["cases"][0]))
    elif mutation == "scenario":
        dataset["cases"][0]["scenario"] = "unknown"
    elif mutation == "expected":
        dataset["cases"][0]["expected"] = {}
    else:
        dataset = []
    path = tmp_path / "cases.json"
    path.write_text(json.dumps(dataset), encoding="utf-8")
    with pytest.raises(ValueError):
        uc09.load_cases(path)


def test_uc09_unexpected_error_fails_one_case_and_continues(monkeypatch):
    def broken(_exam):
        raise RuntimeError("Synthetic regression")

    monkeypatch.setitem(uc09.SCENARIOS, "reading_resume", broken)
    report = uc09.run_suite()
    assert report["total"] == 6 and report["passed"] == 5
    failed = next(case for case in report["cases"] if case["id"] == "UC09-E02")
    assert failed["checks"]["runtime_completed"] is False
    assert "Synthetic regression" in failed["error"]


def test_uc09_timer_regression_is_detected(monkeypatch):
    original = uc09.Exam.restart

    def reset_remaining(self):
        original(self)
        for row in self.store.rows.values():
            row["state"]["sections"]["reading"]["remaining"] = 3600

    monkeypatch.setattr(uc09.Exam, "restart", reset_remaining)
    dataset, _ = uc09.load_cases()
    result = uc09.evaluate_case(next(case for case in dataset["cases"] if case["id"] == "UC09-E02"))
    assert result["passed"] is False
    assert result["checks"]["remaining_within_five_seconds"] is False


def test_uc09_missing_expected_checks_cannot_pass():
    dataset, _ = uc09.load_cases()
    case = deepcopy(dataset["cases"][0])
    case["expected"].append("missing_check")
    result = uc09.evaluate_case(case)
    assert result["passed"] is False
    assert result["checks"]["expected_checks_complete"] is False


def test_uc09_reports_redact_runtime_session_credentials():
    dataset, _ = uc09.load_cases()
    result = uc09.evaluate_case(dataset["cases"][0])
    created = next(operation for operation in result["trace"] if operation["operation"] == "create")
    assert created["output"]["session_token"] == "<redacted>"
    assert all(operation["input"]["headers"].get("X-Mock-Session-Token") == "<redacted>"
               for operation in result["trace"] if "input" in operation and operation["input"]["headers"])
