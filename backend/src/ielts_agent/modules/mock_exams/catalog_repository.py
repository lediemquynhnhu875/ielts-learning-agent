"""Assemble complete mock exam sections and freeze their source content."""

import base64
from dataclasses import dataclass
import hashlib
import logging
from uuid import NAMESPACE_URL, uuid4, uuid5

from psycopg.types.json import Jsonb

from ielts_agent.modules.speaking.questions import CUE_CARDS
from ielts_agent.modules.exercise_bank.listening.turns import part_speaker_count, split_script
from ielts_agent.modules.practice.grading import validate_exercise
from ielts_agent.modules.practice.service import _public_exercise
from ielts_agent.modules.exercise_bank.repository import Bank


_LOCK_KEY = 0x55433039
_SPEAKING_TOPICS = {card["id"]: card for card in CUE_CARDS}
_READING_BANDS = (6.25, 6.75, 7.5)
logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class _Component:
    item_id: str
    snapshot: dict
    question_count: int = 0
    band: float = 0
    slot: int = 0
    audio: bytes | None = None


def _reading_group(pool: list[_Component]) -> list[_Component]:
    """Find the closest ascending-band group of three totaling 40 questions."""
    best = {(0, 0): (0, [])}
    for item in sorted(pool, key=lambda candidate: candidate.band):
        for (size, count), (distance, group) in list(best.items()):
            total = count + item.question_count
            if size == 3 or total > 40:
                continue
            key = (size + 1, total)
            score = distance + abs(item.band - _READING_BANDS[size])
            if key not in best or score < best[key][0]:
                best[key] = (score, [*group, item])
    return best.get((3, 40), (0, []))[1]


def _group_for_slots(pool: list[_Component], count: int) -> list[_Component]:
    by_slot = {}
    for item in pool:
        by_slot.setdefault(item.slot, item)
    if any(slot not in by_slot for slot in range(1, count + 1)):
        return []
    return [by_slot[slot] for slot in range(1, count + 1)]


def _writing_visual(value: object) -> dict:
    if not isinstance(value, dict):
        raise ValueError("Task 1 requires chart data and a raster image")
    text = _required_text(value, "text", 12000)
    image_url = value.get("image_url")
    if not isinstance(image_url, str):
        raise ValueError("Task 1 requires an inline raster image")
    header, separator, encoded = image_url.partition(",")
    signatures = {
        "data:image/png;base64": b"\x89PNG\r\n\x1a\n",
        "data:image/jpeg;base64": b"\xff\xd8\xff",
        "data:image/webp;base64": b"RIFF",
    }
    if not separator or header not in signatures or len(encoded) > 700000:
        raise ValueError("Task 1 image must be an inline PNG, JPEG or WebP up to 512 KiB")
    try:
        binary = base64.b64decode(encoded, validate=True)
    except ValueError as error:
        raise ValueError("Task 1 image has invalid base64 encoding") from error
    if (len(binary) > 524288 or not binary.startswith(signatures[header])
            or (header == "data:image/webp;base64" and binary[8:12] != b"WEBP")):
        raise ValueError("Task 1 image format or size is invalid")
    return {"text": text, "image_url": image_url}


def _required_text(record: dict, field: str, limit: int) -> str:
    value = record.get(field)
    if not isinstance(value, str) or not 1 <= len(value.strip()) <= limit:
        raise ValueError(f"{field} must contain 1–{limit} characters")
    return value.strip()


def _authored_snapshot(row: dict) -> _Component:
    body = row["body"]
    item_id = str(row["item_id"])
    title = _required_text(body, "title", 200)
    if row["skill"] == "Speaking":
        topic_id = _required_text(body, "topic_id", 100)
        if topic_id not in _SPEAKING_TOPICS:
            raise ValueError("Speaking topic_id must reference a configured cue card")
        return _Component(item_id, {"id": item_id, "title": title, "topic": row["topic"],
                                    "topic_id": topic_id}, slot=1)
    task = row["question_type"]
    if task not in {"task1", "task2"}:
        raise ValueError("Writing content must be Task 1 or Task 2")
    snapshot = {"id": item_id, "title": title, "prompt": _required_text(body, "text", 12000),
                "task": task}
    if task == "task1":
        snapshot["visual"] = _writing_visual(body.get("visual"))
    return _Component(item_id, snapshot, slot=1 if task == "task1" else 2)


def _audio_snapshot(connection, item_id: str, source: dict, key: dict) -> tuple[bytes, float] | None:
    from ielts_agent.modules.exercise_bank.listening.publication import _valid_manifest
    from ielts_agent.modules.exercise_bank.listening.repository import config_hash, source_hash

    row = connection.execute(
        "SELECT * FROM listening_audio WHERE item_id=%s AND status='verified'", (item_id,)
    ).fetchone()
    if row is None:
        return None
    try:
        audio = bytes(row["audio"])
        manifest = row["manifest"]
        verification = row["verification"]
        expected_ids = {answer["question_id"] for answer in key["answers"]}
        checks = verification["checks"]
        if not (
            verification.get("delivery_allowed") is True
            and len(checks) == len(expected_ids)
            and {check["question_id"] for check in checks} == expected_ids
            and all(check["status"] == "passed" for check in checks)
            and row["source_hash"] == source_hash(source, key)
            and row["audio_sha256"] == hashlib.sha256(audio).hexdigest()
            and row["config_hash"] == config_hash(manifest["configuration"])
            and verification["manifest_sha256"] == config_hash(manifest)
            and _valid_manifest(audio, manifest, source["text"])
        ):
            return None
        return audio, manifest["turns"][-1]["end_seconds"]
    except (IndexError, KeyError, TypeError, ValueError):
        return None


def _objective_snapshot(connection, row: dict) -> _Component | None:
    from ielts_agent.modules.practice.repository import PostgresAttemptStore

    item_id = str(row["item_id"])
    loaded = PostgresAttemptStore._load_source(connection, item_id)
    if loaded is None:
        return None
    source, key = loaded
    exercise = _public_exercise(source)
    validate_exercise(exercise, key)
    snapshot = {"exercise": exercise, "answer_key": key}
    count = len(key["answers"])
    if row["skill"] == "Reading":
        return _Component(item_id, snapshot, count, source["target_band"])
    slot = row["body"].get("listening_part")
    if (type(slot) is not int or slot not in range(1, 5) or count != 10
            or len(split_script(source["text"]).speakers) != part_speaker_count(slot)):
        return None
    result = _audio_snapshot(connection, item_id, source, key)
    if result is None:
        return None
    audio, seconds = result
    snapshot["audio_seconds"] = seconds
    return _Component(item_id, snapshot, count, slot=slot, audio=audio)


_CANDIDATES = """
    SELECT ci.item_id, ci.skill, ci.topic, ci.body, ci.question_type
    FROM content_item ci
    WHERE ci.status='verified'
      AND NOT EXISTS (SELECT 1 FROM mock_exam_component mc WHERE mc.item_id=ci.item_id)
      AND (ci.skill != 'Listening' OR
           (ci.body ? 'listening_part' AND EXISTS (
               SELECT 1 FROM listening_audio la WHERE la.item_id=ci.item_id AND la.status='verified')))
    ORDER BY ci.created_at, ci.item_id
"""


def _store_section(connection, skill: str, group: list[_Component]) -> None:
    row = connection.execute(
        """SELECT s.set_id FROM mock_exam_set s
           WHERE NOT EXISTS (
               SELECT 1 FROM mock_exam_component c WHERE c.set_id=s.set_id AND c.skill=%s
           )
           ORDER BY s.number LIMIT 1""",
        (skill,),
    ).fetchone()
    set_id = row["set_id"] if row is not None else uuid4()
    if row is None:
        connection.execute("INSERT INTO mock_exam_set(set_id) VALUES (%s)", (set_id,))
    for slot, item in enumerate(group, start=1):
        connection.execute(
            """INSERT INTO mock_exam_component(set_id,skill,slot,item_id,snapshot,audio)
               VALUES (%s,%s,%s,%s,%s,%s)""",
            (set_id, skill, slot, item.item_id, Jsonb(item.snapshot), item.audio),
        )


def assemble_in_transaction(connection) -> int:
    """Serialize section assignment across workers; roll back with the caller."""
    connection.execute("SELECT pg_advisory_xact_lock(%s)", (_LOCK_KEY,))
    pools = {skill: [] for skill in ("listening", "reading", "writing", "speaking")}
    for row in connection.execute(_CANDIDATES).fetchall():
        skill = row["skill"].lower()
        try:
            item = (_objective_snapshot(connection, row) if skill in {"reading", "listening"}
                    else _authored_snapshot(row))
        except (KeyError, TypeError, ValueError):
            logger.warning("Skipping invalid mock exam source %s", row["item_id"])
            continue
        if item is not None:
            pools[skill].append(item)
    assembled = 0
    for skill, pool in pools.items():
        slots = {"listening": 4, "writing": 2, "speaking": 1}.get(skill)
        while group := (_reading_group(pool) if slots is None else _group_for_slots(pool, slots)):
            _store_section(connection, skill, group)
            consumed = {item.item_id for item in group}
            pool = [item for item in pool if item.item_id not in consumed]
            assembled += 1
    return assembled


_READY_SETS = """
    SELECT s.set_id, s.number,
           (count(*) FILTER (WHERE c.skill='listening')=4
            AND count(*) FILTER (WHERE c.skill='reading')=3
            AND count(*) FILTER (WHERE c.skill='writing')=2) AS lrw_ready,
           (count(*) FILTER (WHERE c.skill='speaking')=1) AS speaking_ready
    FROM mock_exam_set s JOIN mock_exam_component c USING (set_id)
"""


class MockCatalog:
    def __init__(self, bank: Bank):
        self.bank = bank

    def assemble(self) -> int:
        with self.bank._connection() as connection:
            return assemble_in_transaction(connection)

    @staticmethod
    def _summary(row: dict) -> dict:
        return {"id": str(row["set_id"]), "title": f"IELTS Mock Test {row['number']:02d}",
                "lrw_ready": row["lrw_ready"], "speaking_ready": row["speaking_ready"]}

    def list_sets(self) -> list[dict]:
        with self.bank._connection() as connection:
            rows = connection.execute(_READY_SETS + " GROUP BY s.set_id ORDER BY s.number").fetchall()
        return [self._summary(row) for row in rows if row["lrw_ready"] and row["speaking_ready"]]

    def get_set(self, set_id: str) -> dict | None:
        with self.bank._connection() as connection:
            connection.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
            row = connection.execute(_READY_SETS + " WHERE s.set_id=%s GROUP BY s.set_id", (set_id,)).fetchone()
            if row is None or not (row["lrw_ready"] and row["speaking_ready"]):
                return None
            sections = {}
            for component in connection.execute(
                "SELECT skill,snapshot FROM mock_exam_component WHERE set_id=%s ORDER BY slot", (set_id,)
            ):
                sections.setdefault(component["skill"], []).append(component["snapshot"])
            return {**self._summary(row), "sections": sections}

    def audio(self, set_id: str, item_id: str) -> bytes | None:
        with self.bank._connection() as connection:
            row = connection.execute(
                """SELECT audio FROM mock_exam_component
                   WHERE set_id=%s AND item_id=%s AND skill='listening'""", (set_id, item_id),
            ).fetchone()
            return bytes(row["audio"]) if row else None

    def import_content(self, records: list[dict]) -> tuple[int, int]:
        """Register operator-reviewed Writing/Speaking sources, then assemble."""
        if not isinstance(records, list) or not records:
            raise ValueError("Mock content file must contain a nonempty list of records")
        rows = [_import_row(record) for record in records]
        with self.bank._connection() as connection:
            connection.execute("SELECT pg_advisory_xact_lock(%s)", (_LOCK_KEY,))
            inserted = 0
            for row in rows:
                inserted += connection.execute(
                    """INSERT INTO content_item(item_id,skill,topic,target_band,source,model,
                       prompt_version,status,body,question_type,position)
                       VALUES (%s,%s,%s,%s,%s,'human','uc09-content-v1','verified',%s,%s,1)
                       ON CONFLICT (item_id) DO NOTHING""", row
                ).rowcount
            return inserted, assemble_in_transaction(connection)

    def tag_listening_part(self, item_id: str, part: int) -> int:
        """Assign operator-reviewed part metadata to verified legacy content."""
        from ielts_agent.modules.practice.repository import PostgresAttemptStore

        if part not in range(1, 5):
            raise ValueError("Listening part must be 1, 2, 3, or 4")
        with self.bank._connection() as connection:
            connection.execute("SELECT pg_advisory_xact_lock(%s)", (_LOCK_KEY,))
            source = PostgresAttemptStore._load_source(connection, item_id)
            if source is None or source[0]["skill"] != "listening" or len(source[1]["answers"]) != 10:
                raise ValueError("A Listening part requires a verified source with exactly 10 questions")
            if len(split_script(source[0]["text"]).speakers) != part_speaker_count(part):
                raise ValueError("The source does not have the required number of speakers for this part")
            claimed = connection.execute("SELECT slot FROM mock_exam_component WHERE item_id=%s", (item_id,)).fetchone()
            if claimed is not None and claimed["slot"] != part:
                raise ValueError("This Listening source is already assigned to a mock exam part")
            connection.execute(
                """UPDATE content_item SET body=body || %s WHERE item_id=%s""",
                (Jsonb({"listening_part": part}), item_id),
            )
            return assemble_in_transaction(connection)


def _import_row(record: dict) -> tuple:
    if not isinstance(record, dict):
        raise ValueError("Each mock source must be an object")
    skill = record.get("skill")
    if skill not in ("writing", "speaking"):
        raise ValueError("Mock content import supports Writing and Speaking sources")
    title = _required_text(record, "title", 200)
    source = record.get("source", "self_written")
    if source not in ("self_written", "open_license"):
        raise ValueError("Source must be self_written or open_license")
    band = record.get("target_band", 6.5)
    if type(band) not in (int, float) or not 1 <= band <= 9 or band * 2 % 1:
        raise ValueError("target_band must be a number 1–9 in half-band steps")
    body = {"title": title, "metadata": {"reviewed_for_mock": True}}
    if skill == "writing":
        task = record.get("task")
        if task not in ("task1", "task2"):
            raise ValueError("Writing content task must be task1 or task2")
        prompt = _required_text(record, "prompt", 12000)
        topic = _required_text(record, "topic", 200)
        body["text"] = prompt
        if task == "task1":
            body["visual"] = _writing_visual(record.get("visual"))
        # Stable identity prevents duplicate prompts through repeated imports.
        identity = f"{task}/{' '.join(prompt.casefold().split())}"
        if task == "task1":
            identity += f"/{' '.join(body['visual']['text'].casefold().split())}"
    else:
        task = None
        topic_id = _required_text(record, "topic_id", 100)
        if topic_id not in _SPEAKING_TOPICS:
            raise ValueError("Speaking topic_id must reference a configured cue card")
        card = _SPEAKING_TOPICS[topic_id]
        topic = card["title"]
        body.update(text=card["text"], topic_id=topic_id)
        identity = topic_id
    item_id = uuid5(NAMESPACE_URL, f"ielts-agent/uc09/{skill}/{identity}")
    return item_id, skill.title(), topic, band, source, Jsonb(body), task
