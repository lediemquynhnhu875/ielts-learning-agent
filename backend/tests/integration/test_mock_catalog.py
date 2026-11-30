"""UC-09 assembly has fixed source snapshots and disjoint exam sections."""

from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import pytest

from ielts_agent.modules.exercise_bank.models import GenerateRequest
from ielts_agent.modules.exercise_bank.rules import validate_rules
from ielts_agent.modules.mock_exams import catalog_repository as mock_catalog
from ielts_agent.modules.exercise_bank.listening.repository import ListeningAudioStore, config_hash, source_hash
from ielts_agent.modules.mock_exams.catalog_repository import MockCatalog, _Component, _import_row, _reading_group
from tests.unit.exercise_bank.test_answer_checking import measured_turns
from tests.unit.exercise_bank.test_azure_speech import wav_audio
from tests.integration.test_bank import bank, _draft, _metadata, _trace


_VISUAL = {
    "text": "The chart compares 27 rail passengers in 2000 and 53 in 2010.",
    "image_url": ("data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQV"
                  "R42mP8/x8AAwMCAO+aZ0YAAAAASUVORK5CYII="),
}
_WRITING = [
    {"skill": "writing", "task": "task1", "topic": "Transport", "title": "Rail passengers",
     "prompt": "Summarise the changes in rail passenger numbers.", "visual": _VISUAL},
    {"skill": "writing", "task": "task2", "topic": "Education", "title": "School hours",
     "prompt": "Do the benefits of longer school hours outweigh the disadvantages?"},
]


def test_reading_selection_prefers_ascending_bands_and_requires_40_questions():
    pool = [_Component("a", {}, 13, 6), _Component("b", {}, 13, 6.5),
            _Component("c", {}, 14, 7.5), _Component("d", {}, 14, 5),
            _Component("e", {}, 10, 9)]
    assert _reading_group(pool[:2]) == []
    assert [item.item_id for item in _reading_group(pool)] == ["a", "b", "c"]


def test_task_1_rejects_mutable_chart_urls_and_imports_have_stable_identity():
    record = _WRITING[0]
    assert _import_row(record)[0] == _import_row({**record, "title": "Renamed"})[0]
    with pytest.raises(ValueError, match="inline PNG"):
        _import_row({**record, "visual": {**_VISUAL, "image_url": "https://example.com/chart.png"}})


def test_numbered_listening_parts_validate_the_speaker_shape():
    exercise = _draft()
    exercise.text = "Lecturer: " + exercise.text
    settings = {"skill": "listening", "topic": "Ecology", "target_band": 6.5}
    assert validate_rules(exercise, GenerateRequest(**settings, listening_part=4)).passed
    report = validate_rules(exercise, GenerateRequest(**settings, listening_part=3))
    assert "listening_part_requires_speakers:2" in report.exercise_errors


def _save_reading(bank, count, band, filler):
    exercise = _draft(filler)
    base_questions = exercise.questions.copy()
    while len(exercise.questions) < count:
        index = len(exercise.questions)
        exercise.questions.append(base_questions[index % len(base_questions)].model_copy(update={"id": f"q{index+1}"}))
    request = GenerateRequest(skill="reading", topic=f"Topic {filler}", target_band=band, question_count=count)
    return bank.save_verified(request, exercise, _metadata(), _trace(exercise))


def _save_listening(bank, part):
    exercise = _draft(f"speakertext{part}")
    header = "Tutor: Thanks for joining.\nStudent: " if part in {1, 3} else "Lecturer: "
    exercise.text = header + exercise.text
    request = GenerateRequest(skill="listening", topic=f"Listening topic {part}",
                              target_band=6.5, listening_part=part)
    return bank.save_verified(request, exercise, _metadata(), _trace(exercise))


def _save_audio(bank, exercise, *, verified=True):
    key = bank.get_answers(exercise["id"])
    turns = measured_turns(exercise["text"], seconds_per_turn=2)
    configuration = {"pipeline": "test-v1"}
    manifest = {"sample_rate": 24000, "turns": [turn.model_dump() for turn in turns],
                "configuration": configuration}
    report = {"delivery_allowed": verified, "manifest_sha256": config_hash(manifest),
              "checks": [{"status": "passed", "question_id": item["question_id"]} for item in key["answers"]]}
    audio = wav_audio(frames=turns[-1].end_frame)
    ListeningAudioStore(bank).save(exercise["id"], source_hash(exercise, key), config_hash(configuration),
                                   audio, manifest, report, "verified" if verified else "blocked")
    return audio


def test_catalog_requires_all_four_skills_and_freezes_the_completed_exam(bank):
    catalog = MockCatalog(bank)
    reading = [_save_reading(bank, count, band, filler) for count, band, filler in
               ((13, 6, "mangroves"), (13, 6.5, "telescopes"), (14, 7.5, "polymer"))]
    assert catalog.import_content(_WRITING) == (2, 1)
    assert catalog.list_sets() == []

    listening = [_save_listening(bank, part) for part in range(1, 5)]
    for item in listening[:3]:
        _save_audio(bank, item)
    _save_audio(bank, listening[-1], verified=False)
    assert catalog.list_sets() == []
    audio = _save_audio(bank, listening[-1])
    assert catalog.list_sets() == []
    speaking = [{"skill": "speaking", "title": "A useful skill", "topic_id": "part2-skill"}]
    assert catalog.import_content(speaking) == (1, 1)
    summary, = catalog.list_sets()
    assert summary["lrw_ready"] is True and summary["speaking_ready"] is True
    set_id = summary["id"]
    stored = catalog.get_set(set_id)
    assert [entry["exercise"]["id"] for entry in stored["sections"]["reading"]] == [r["id"] for r in reading]
    assert [entry["exercise"]["id"] for entry in stored["sections"]["listening"]] == [r["id"] for r in listening]
    assert catalog.audio(set_id, listening[-1]["id"]) == audio
    assert catalog.audio(str(uuid4()), listening[-1]["id"]) is None

    _save_audio(bank, listening[-1], verified=False)
    assert catalog.audio(set_id, listening[-1]["id"]) == audio
    assert catalog.get_set(set_id) == stored
    assert catalog.assemble() == 0
    assert catalog.import_content(_WRITING) == (0, 0)
    assert catalog.get_set(set_id)["sections"]["speaking"][0]["topic_id"] == "part2-skill"


def test_startup_backfill_is_concurrent_safe_and_never_reuses_passages(bank, monkeypatch):
    actual_assemble = mock_catalog.assemble_in_transaction
    monkeypatch.setattr(mock_catalog, "assemble_in_transaction", lambda _: 0)
    for counts, band, fillers in (
        ((13, 13, 14), (6, 6.5, 7.5), ("whales", "bridges", "phonetics")),
        ((13, 13, 14), (6.5, 7, 8), ("plants", "rivers", "materials")),
    ):
        for count, target_band, filler in zip(counts, band, fillers):
            _save_reading(bank, count, target_band, filler)
    monkeypatch.setattr(mock_catalog, "assemble_in_transaction", actual_assemble)
    with ThreadPoolExecutor(max_workers=2) as executor:
        assert sorted(executor.map(lambda _: MockCatalog(bank).assemble(), range(2))) == [0, 2]
    with bank._connection() as connection:
        rows = connection.execute("SELECT set_id,item_id FROM mock_exam_component").fetchall()
    assert len(rows) == len({row["item_id"] for row in rows}) == 6
    assert len({row["set_id"] for row in rows}) == 2
    assert MockCatalog(bank).list_sets() == []
