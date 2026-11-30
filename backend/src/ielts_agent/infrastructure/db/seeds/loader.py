"""Import Reading and Listening content previously accepted by UC-04."""

from collections import Counter
import gzip
import hashlib
import json
import logging
from pathlib import Path
import re
from uuid import uuid4

import psycopg

from ielts_agent.modules.exercise_bank.models import ExerciseDraft, GenerateRequest
from ielts_agent.core.errors import DuplicateError
from ielts_agent.modules.exercise_bank.listening.publication import _valid_manifest
from ielts_agent.modules.exercise_bank.repository import Bank, BankNotInitializedError, SeedItemExists
from ielts_agent.modules.exercise_bank.listening.repository import MAX_AUDIO_BYTES, ListeningAudioStore, config_hash, source_hash


logger = logging.getLogger(__name__)
_BUNDLE_DIR = Path(__file__).resolve().parent / "exercise-bank"


def audio_seed_binding(exercise: dict, answers: dict) -> str:
    """Exclude the timestamp and trace ID populated on each local import."""
    stable = {key: value for key, value in exercise.items() if key not in {"trace_id", "created_at"}}
    return source_hash(stable, answers)


def _read_audio(path: Path, key: str, preview: dict, script: str) -> bytes:
    if not isinstance(preview, dict):
        raise ValueError(f"Invalid audio record for {key}")
    report, manifest = preview.get("verification"), preview.get("manifest")
    if (not isinstance(report, dict) or not isinstance(manifest, dict)
            or not isinstance(manifest.get("configuration"), dict)
            or not isinstance(report.get("checks"), list)
            or any(not isinstance(check, dict) or check.get("status") != "passed"
                   or not isinstance(check.get("question_id"), str) for check in report["checks"])):
        raise ValueError(f"Audio seed for {key} is missing its verification data")
    try:
        with gzip.open(path.parent / "listening-audio" / f"{key}.wav.gz", "rb") as audio_file:
            audio = audio_file.read(MAX_AUDIO_BYTES + 1)
    except EOFError as error:
        raise ValueError(f"Audio seed for {key} is truncated") from error
    if (not 0 < len(audio) <= MAX_AUDIO_BYTES or hashlib.sha256(audio).hexdigest() != preview.get("sha256")
            or not _valid_manifest(audio, manifest, script) or report.get("delivery_allowed") is not True
            or report.get("manifest_sha256") != config_hash(manifest)):
        raise ValueError(f"Audio seed for {key} failed its verification checks")
    return audio


def _restore_audio(store: ListeningAudioStore, item_id: str, preview: dict, audio: bytes) -> bool:
    source = store.load_source(item_id)
    if source is None or audio_seed_binding(*source) != preview.get("source_binding"):
        raise ValueError(f"Seed audio does not match Listening item {item_id}")
    expected = {answer["question_id"] for answer in source[1]["answers"]}
    manifest, report = preview["manifest"], preview["verification"]
    checks = report["checks"]
    if len(checks) != len(expected) or {check.get("question_id") for check in checks} != expected:
        raise ValueError(f"Seed audio is missing answer checks for Listening item {item_id}")
    binding = source_hash(*source)
    existing = store.get(item_id)
    if existing and existing["status"] == "verified" and existing["source_hash"] == binding:
        return existing["audio_sha256"] == preview["sha256"]
    store.save(item_id, binding, config_hash(manifest["configuration"]), audio, manifest, report, "verified")
    return True


def import_exercise_seed(bank: Bank, path: Path, skill: str) -> list[tuple[str, str, str]]:
    raw = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(raw, list) or not raw:
        raise ValueError("Exercise seed must contain a nonempty list")
    keys, records = set(), []
    for record in raw:
        if not isinstance(record, dict):
            raise ValueError("Each seed entry must be an object")
        key = record.get("seed_key")
        if not isinstance(key, str) or not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,63}", key) or key in keys:
            raise ValueError("Each seed entry must have a unique, valid seed_key")
        keys.add(key)
        request = GenerateRequest.model_validate(record.get("request"))
        draft = ExerciseDraft.model_validate(record.get("draft"))
        metadata = record.get("metadata")
        trace = {"id": f"{skill}-seed-{uuid4()}", "request": request.model_dump(mode="json"),
                 "metadata": metadata, "attempts": [record.get("verification")]}
        if (request.skill != skill or len(draft.questions) != request.question_count or not isinstance(metadata, dict)
                or (skill == "listening" and request.listening_part is None)):
            raise ValueError(f"Invalid {skill} seed contract for {key}")
        Bank._require_verified(request, draft, metadata, trace)
        preview = record.get("audio") if skill == "listening" else None
        audio = _read_audio(path, key, preview, draft.text) if preview is not None else None
        records.append((key, request, draft, metadata, trace, preview, audio))

    outcomes = []
    store = ListeningAudioStore(bank)
    for key, request, draft, metadata, trace, preview, audio in records:
        try:
            item = bank.save_verified(request, draft, metadata, trace, seed_key=key, queue_audio=audio is None)
            status, item_id = "inserted", item["id"]
        except SeedItemExists as error:
            status, item_id = ("already_loaded" if error.same_content else "conflicting_id"), error.item_id
        except DuplicateError as error:
            status, item_id = "duplicate_content", error.item_id
        if (audio is not None and status in {"inserted", "already_loaded"}
                and not _restore_audio(store, item_id, preview, audio)):
            status = "conflicting_id"
        outcomes.append((key, status, item_id))
    return outcomes


def load_exercise_bank_seeds(bank: Bank) -> None:
    """Load the shared exercise bundles before the server begins handling requests."""
    from ielts_agent.modules.study_planner.db.demo_postgres import seed_personalization

    seed_personalization(bank.database_url)
    for skill in ("reading", "listening"):
        path = _BUNDLE_DIR / f"{skill}.json"
        if not path.is_file():
            logger.warning("Exercise bank seed file %s is missing; skipping %s seed", path.name, skill)
            continue
        try:
            outcomes = import_exercise_seed(bank, path, skill)
        except (OSError, ValueError, BankNotInitializedError, psycopg.Error) as error:
            logger.warning("Exercise bank %s seed import failed (%s); run the seed CLI for details",
                           skill, type(error).__name__)
            continue
        counts = Counter(status for _, status, _ in outcomes)
        for key, status, item_id in outcomes:
            if status == "conflicting_id":
                logger.warning("Exercise bank %s seed conflicts with item %s (%s)", skill, item_id, key)
        logger.info("Exercise bank %s seed: %s inserted, %s skipped, %s conflicts", skill, counts["inserted"],
                    counts["already_loaded"] + counts["duplicate_content"], counts["conflicting_id"])
