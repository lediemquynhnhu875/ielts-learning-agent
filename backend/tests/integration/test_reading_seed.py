import json
from importlib.resources import files
from uuid import NAMESPACE_URL, UUID, uuid5

from fastapi.testclient import TestClient

from ielts_agent.api.main import create_app
from ielts_agent.core import config
from ielts_agent.core.config import Settings
from ielts_agent.infrastructure.db.seeds import loader as exercise_seed
from ielts_agent.infrastructure.db.seeds.loader import import_exercise_seed
from tests.integration.test_bank import _draft, _metadata, _request, _trace, bank
from tests.unit.exercise_bank.test_pipeline import FakeAgents


def _entry(key, draft, request=None):
    request = request or _request()
    return {"seed_key": key, "request": request.model_dump(mode="json"), "draft": draft.model_dump(mode="json"),
            "metadata": _metadata(), "verification": _trace(draft)["attempts"][-1]}


def test_seed_preserves_existing_items_and_can_be_repeated(bank, tmp_path):
    existing_draft = _draft("mangroves")
    existing = bank.save_verified(_request(), existing_draft, _metadata(), _trace(existing_draft))
    new = _draft("telescopes")
    path = tmp_path / "reading.json"
    path.write_text(json.dumps([_entry("reading-01-1", new), _entry("reading-01-2", existing_draft)]), encoding="utf-8")

    first, duplicate = import_exercise_seed(bank, path, "reading")
    assert first[:2] == ("reading-01-1", "inserted") and UUID(first[2]).version == 5
    assert first[2] == str(uuid5(NAMESPACE_URL, "ielts-agent/uc09/reading-seed/reading-01-1"))
    assert duplicate == ("reading-01-2", "duplicate_content", existing["id"])
    original_item = bank.get_item(first[2])
    original_answers = bank.get_answers(first[2])
    assert all(UUID(answer["question_id"]).version == 5 for answer in original_answers["answers"])

    assert import_exercise_seed(bank, path, "reading") == [("reading-01-1", "already_loaded", first[2]), duplicate]
    replacement = new.model_copy(update={"title": "Different content for the same seed key"})
    path.write_text(json.dumps([_entry("reading-01-1", replacement), _entry("reading-01-3", _draft("beetles"))]),
                    encoding="utf-8")
    conflict, inserted = import_exercise_seed(bank, path, "reading")
    assert conflict == ("reading-01-1", "conflicting_id", first[2])
    assert inserted[:2] == ("reading-01-3", "inserted")
    assert bank.get_item(first[2]) == original_item
    assert bank.get_answers(first[2]) == original_answers


def test_shipped_seed_assembles_two_disjoint_reading_sections(bank):
    path = files("ielts_agent.infrastructure.db.seeds").joinpath("exercise-bank/reading.json")
    outcomes = import_exercise_seed(bank, path, "reading")
    assert [status for _, status, _ in outcomes] == ["inserted"] * 6
    with bank._connection() as connection:
        rows = connection.execute(
            """SELECT s.number, c.slot, c.item_id::text,
                      jsonb_array_length(c.snapshot->'answer_key'->'answers') AS questions
               FROM mock_exam_component c JOIN mock_exam_set s USING (set_id)
               WHERE c.skill='reading' ORDER BY s.number, c.slot"""
        ).fetchall()
    assert [(row["number"], row["slot"], row["questions"]) for row in rows] == [
        (exam, slot, questions) for exam in (1, 2) for slot, questions in enumerate((13, 13, 14), 1)
    ]
    assert len({row["item_id"] for row in rows}) == 6
    assert [status for _, status, _ in import_exercise_seed(bank, path, "reading")] == ["already_loaded"] * 6


def test_startup_seed_is_optional_and_imports_new_entries_on_restart(bank, tmp_path, monkeypatch, caplog):
    monkeypatch.setattr(exercise_seed, "_BUNDLE_DIR", tmp_path)
    path = tmp_path / "reading.json"
    initial = _draft("mangroves")
    first = _entry("reading-01-1", initial)
    path.write_text(json.dumps([first]), encoding="utf-8")

    def start(enabled):
        app = create_app(settings=Settings(exercise_bank_auto_seed=enabled), bank=bank, agents=FakeAgents([]))
        with TestClient(app) as client:
            assert client.get("/health").status_code == 200
        with bank._connection() as connection:
            return {row["key"]: row["title"] for row in connection.execute(
                "SELECT body->>'seed_key' AS key, body->>'title' AS title FROM content_item"
            )}

    assert start(False) == {}
    assert start(True) == {"reading-01-1": initial.title}

    fresh = _draft("telescopes")
    change = initial.model_copy(update={"title": "Different title for the same UUID"})
    path.write_text(json.dumps([_entry("reading-01-1", change), _entry("reading-01-2", fresh)]), encoding="utf-8")
    assert start(True) == {"reading-01-1": initial.title, "reading-01-2": fresh.title}
    assert "seed conflicts" in caplog.text


def test_exercise_bank_seed_flag_takes_precedence_over_legacy_flag(monkeypatch):
    monkeypatch.setattr(config, "load_dotenv", lambda **_kwargs: None)
    monkeypatch.delenv("EXERCISE_BANK_AUTO_SEED", raising=False)
    monkeypatch.setenv("UC09_AUTO_SEED", "true")
    assert Settings.from_env().exercise_bank_auto_seed is True
    monkeypatch.setenv("EXERCISE_BANK_AUTO_SEED", "false")
    assert Settings.from_env().exercise_bank_auto_seed is False
