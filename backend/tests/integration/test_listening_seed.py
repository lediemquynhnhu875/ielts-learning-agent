import json
from importlib.resources import files

from ielts_agent.infrastructure.db.seeds import loader as exercise_seed

from ielts_agent.infrastructure.db.seeds.loader import _restore_audio, import_exercise_seed
from ielts_agent.modules.exercise_bank.listening.repository import ListeningAudioStore, source_hash
from ielts_agent.modules.mock_exams.catalog_repository import MockCatalog
from tests.integration.test_bank import bank


def test_listening_seed_loads_eight_numbered_parts_and_restores_verified_audio(bank):
    path = files("ielts_agent.infrastructure.db.seeds").joinpath("exercise-bank/listening.json")
    entries = json.loads(path.read_text(encoding="utf-8"))
    assert [entry["request"]["listening_part"] for entry in entries] == [1, 2, 3, 4] * 2
    assert all(len(entry["draft"]["questions"]) == 10 for entry in entries)

    reading = import_exercise_seed(bank, path.with_name("reading.json"), "reading")
    assert [status for _, status, _ in reading] == ["inserted"] * 6
    outcomes = import_exercise_seed(bank, path, "listening")
    assert [status for _, status, _ in outcomes] == ["inserted"] * 8
    assert len({item_id for _, _, item_id in outcomes}) == 8
    with bank._connection() as connection:
        parts = {str(row["item_id"]): row["part"] for row in connection.execute(
            "SELECT item_id, (body->>'listening_part')::integer AS part FROM content_item WHERE skill='Listening'"
        )}
    store = ListeningAudioStore(bank)
    for entry, (_, _, item_id) in zip(entries, outcomes, strict=True):
        assert parts[item_id] == entry["request"]["listening_part"]
        audio = store.get(item_id)
        assert audio["status"] == "verified"
        assert audio["audio_sha256"] == entry["audio"]["sha256"]
        assert audio["source_hash"] == source_hash(*store.load_source(item_id))

    with bank._connection() as connection:
        assert connection.execute("SELECT count(*) AS n FROM listening_audio_job").fetchone()["n"] == 0
        sets = connection.execute(
            """SELECT count(*) FILTER (WHERE c.skill='reading') AS reading,
                      count(*) FILTER (WHERE c.skill='listening') AS listening
               FROM mock_exam_component c JOIN mock_exam_set s USING (set_id)
               GROUP BY s.number ORDER BY s.number"""
        ).fetchall()
    assert [row["reading"] for row in sets] == [3, 3]
    assert [row["listening"] for row in sets] == [4, 4]
    assert MockCatalog(bank).list_sets() == []
    assert [status for _, status, _ in import_exercise_seed(bank, path, "listening")] == ["already_loaded"] * 8

    _, _, item_id = outcomes[0]
    original = store.get(item_id)
    wav = original["audio"]
    alternative = wav[:-1] + bytes([wav[-1] ^ 1])
    local = store.save(item_id, original["source_hash"], original["config_hash"], alternative,
                       original["manifest"], original["verification"], "verified")
    assert not _restore_audio(store, item_id, entries[0]["audio"], wav)
    assert store.get(item_id)["audio_sha256"] == local["audio_sha256"] != original["audio_sha256"]
