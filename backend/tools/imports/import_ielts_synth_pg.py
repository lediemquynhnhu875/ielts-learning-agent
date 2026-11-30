"""Import the repository's ielts_synth/data corpus into the UC-05/06 PostgreSQL schema.

Only answer rows with an actual text response are imported as attempts. Error
quotes are imported only when they occur verbatim in that response, so they can
be checked later by UC-05's evidence validation.
"""
from __future__ import annotations

import argparse
import json
import re
from datetime import date, datetime, timezone
from pathlib import Path
from uuid import UUID, uuid5

import psycopg

ROOT = Path(__file__).resolve().parents[3]
DATA = ROOT / "backend" / "tools" / "synthetic" / "data"
NAMESPACE = UUID("f326c3e1-7bf1-4f92-b363-15b2e6b6e9ac")
PREFIX = {"WRI": "WRT", "SPE": "SPK", "REA": "RDG", "LIS": "LST"}
SKILL = {"WRT": "Writing", "SPK": "Speaking", "RDG": "Reading", "LST": "Listening"}


def stable_id(*parts: str) -> str:
    return str(uuid5(NAMESPACE, ":".join(parts)))


def read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def read_jsonl(path: Path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def normalize_code(raw: str) -> str:
    prefix, *rest = raw.split(".")
    return ".".join([PREFIX.get(prefix, prefix), *rest])


def skill_for(answer: dict) -> str | None:
    """Map corpus skill labels such as ``writing`` to the DB enum names."""
    prefix = str(answer.get("skill", "")).strip()[:3].upper()
    return SKILL.get(PREFIX.get(prefix, prefix))


def response_text(answer: dict) -> str:
    if answer.get("text", "").strip():
        return answer["text"].strip()
    # Speaking responses are stored as answer-part arrays in this corpus.
    return "\n".join(
        item["text"].strip()
        for item in answer.get("answers", [])
        if isinstance(item, dict) and item.get("text", "").strip()
    )


def taxonomy_description(code: str) -> tuple[str, str]:
    parts = code.split(".")
    category = parts[1] if len(parts) > 1 else "Other"
    label = " ".join(re.sub(r"([a-z])([A-Z])", r"\1 \2", p).replace("_", " ").title() for p in parts[1:])
    description = f"Synthetic IELTS annotation: {label or code}. Source code: {code}."
    return category, description


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database-url", help="Defaults to DATABASE_URL from app settings")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    if args.database_url:
        database_url = args.database_url
    elif args.dry_run:
        database_url = None
    else:
        from ielts_agent.infrastructure.llm.config import Settings
        database_url = Settings.from_env().database_url
    if not database_url and not args.dry_run:
        parser.error("Set DATABASE_URL or pass --database-url")

    learners = read_json(DATA / "learners.json")
    answers = read_jsonl(DATA / "answers_full.json")
    # Writing uses `text`; Speaking has a structured `answers` list. Preserve
    # both source formats as text for exact evidence quote checks.
    answered = [a for a in answers if response_text(a) and a.get("learner_id")]
    attempts = [a for a in answered if skill_for(a) is not None]
    observations = []
    codes = {}
    source_error_annotations = 0
    verified_quotes = 0
    for answer in attempts:
        attempt_id = stable_id("attempt", answer["cell_id"])
        for index, error in enumerate(answer.get("errors", [])):
            quote = (error.get("snippet") or "").strip()
            code = normalize_code(error["code"])
            codes[code] = code
            source_error_annotations += 1
            quote_is_verifiable = bool(quote and quote.casefold() in response_text(answer).casefold())
            verified_quotes += int(quote_is_verifiable)
            observations.append((answer, index, quote if quote_is_verifiable else None, code, attempt_id))

    counts = {
        "learners": len(learners),
        "text_attempts": len(attempts),
        "unsupported_skill_attempts": len(answered) - len(attempts),
        "attempt_rows_with_errors": sum(bool(a.get("errors")) for a in attempts),
        "source_error_annotations": source_error_annotations,
        "verifiable_evidence_quotes": verified_quotes,
        "non_verbatim_or_empty_quotes": source_error_annotations - verified_quotes,
        "taxonomy_codes": len(codes),
    }
    print(json.dumps(counts, indent=2))
    if args.dry_run:
        return 0

    with psycopg.connect(database_url) as conn:
        with conn.cursor() as cur:
            for learner in learners:
                learner_id = stable_id("learner", learner["learner_id"])
                cur.execute(
                    """INSERT INTO learner (id, external_ref) VALUES (%s, %s)
                       ON CONFLICT (external_ref) DO NOTHING""",
                    (learner_id, learner["learner_id"]),
                )
                exam_date = date.fromisoformat(learner["exam_date"])
                cur.execute(
                    """INSERT INTO learner_goal (id, learner_id, target_band, exam_date, hours_per_week, rest_days)
                       VALUES (%s, %s, %s, %s, %s, %s)
                       ON CONFLICT (id) DO NOTHING""",
                    (stable_id("goal", learner["learner_id"]), learner_id, learner["target_band"],
                     exam_date, learner["hours_per_week"], []),
                )

            for code in codes:
                category, description = taxonomy_description(code)
                cur.execute(
                    """INSERT INTO taxonomy_error (code, node_code, taxonomy_version, label, description)
                       VALUES (%s, %s, 'ielts_synth-v1', %s, %s)
                       ON CONFLICT (code) DO NOTHING""",
                    (code, code, code, description),
                )

            for answer in attempts:
                source_id = answer["cell_id"]
                learner_id = stable_id("learner", answer["learner_id"])
                attempt_id = stable_id("attempt", source_id)
                skill = skill_for(answer)
                assert skill is not None  # attempts was filtered by this same mapper
                # The source does not carry per-attempt timestamps. Use import
                # time rather than presenting joined_at as a submission time.
                submitted = datetime.now(timezone.utc)
                item_id = stable_id("content", answer.get("task_id", source_id))
                cur.execute(
                    """INSERT INTO content_item (id, skill, title, source_ref) VALUES (%s, %s, %s, %s)
                       ON CONFLICT (id) DO NOTHING""",
                    (item_id, skill, f"{answer.get('task_type', 'IELTS')} {answer.get('task_id', '')}".strip(),
                     source_id),
                )
                cur.execute(
                    """INSERT INTO attempt (id, learner_id, item_id, skill, mode, text_or_transcript,
                                             submitted_at, raw_score)
                       VALUES (%s, %s, %s, %s, 'text', %s, %s, %s)
                       ON CONFLICT (id) DO NOTHING""",
                    (attempt_id, learner_id, item_id, skill, response_text(answer), submitted,
                     answer.get("learner_band")),
                )
            for answer, index, quote, code, attempt_id in observations:
                cur.execute(
                    """INSERT INTO error_observation (id, attempt_id, weakness_key, quote_or_item_id,
                                                        observed_at, severity)
                       VALUES (%s, %s, %s, %s, now(), 1.0) ON CONFLICT (id) DO NOTHING""",
                    (stable_id("error", answer["cell_id"], str(index)), attempt_id, code, quote),
                )
        conn.commit()
    print("Imported corpus. UC-05 `observe` can now use these attempt IDs and exact quotes.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
