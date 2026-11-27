import json
from pathlib import Path

from scripts.import_ielts_synth_pg import DATA, normalize_code, read_jsonl, response_text


def test_ielts_synth_is_the_demo_data_source_and_quotes_are_verifiable():
    learners = json.loads((DATA / "learners.json").read_text(encoding="utf-8"))
    answers = read_jsonl(DATA / "answers_full.json")
    text_answers = [row for row in answers if response_text(row) and row.get("learner_id")]

    assert len(learners) == 200
    assert len(answers) == 87
    assert len(text_answers) == 69
    assert normalize_code("WRI.GRA.TENSE") == "WRT.GRA.TENSE"

    annotations = [error for answer in text_answers for error in answer.get("errors", [])]
    verified = [
        error for answer in text_answers for error in answer.get("errors", [])
        if error.get("snippet", "").strip()
        and error["snippet"].strip().casefold() in response_text(answer).casefold()
    ]
    assert len(annotations) == 1125
    assert len(verified) == 1059

    for answer in text_answers:
        for error in answer.get("errors", []):
            quote = error.get("snippet", "").strip()
            if quote and quote.casefold() in answer["text"].casefold():
                assert answer["cell_id"].startswith("W-")

    speaking = next(row for row in answers if row["skill"] == "speaking")
    assert response_text(speaking)
    assert speaking.get("learner_id") is None


def test_three_repeated_writing_errors_have_source_quotes():
    answers = {row["cell_id"]: row for row in read_jsonl(DATA / "answers_full.json")}
    cases = {
        "W-F-0001": "teenagers spend",
        "W-F-0016": "group is",
        "W-F-0031": "home had",
    }
    for cell_id, quote in cases.items():
        answer = answers[cell_id]
        assert answer["learner_id"] == "L-0035"
        assert any(
            error["code"] == "WRI.GRA.TENSE" and error["snippet"] == quote
            for error in answer["errors"]
        )
        assert quote in answer["text"]
