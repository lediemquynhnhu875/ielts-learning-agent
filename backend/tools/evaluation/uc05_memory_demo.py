"""Small PostgreSQL-backed UC-05 console for repeatable manual demonstrations."""
from __future__ import annotations

import argparse

import psycopg
from psycopg.rows import dict_row

from ielts_agent.infrastructure.llm.config import Settings
from ielts_agent.modules.study_planner.db.repositories import PostgresWeaknessMemoryStore


SKILLS = {"WRT": "Writing", "RDG": "Reading", "LST": "Listening", "SPK": "Speaking"}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    listing = sub.add_parser("list")
    listing.add_argument("learner_id")
    attempts_parser = sub.add_parser("attempts", help="list imported attempts by source cell ID")
    attempts_parser.add_argument("learner_id")
    observe = sub.add_parser("observe", help="record an error, requiring an owned attempt and exact quote")
    observe.add_argument("learner_id")
    observe.add_argument("weakness_key")
    observe.add_argument("attempt_id")
    observe.add_argument("quote")
    clean = sub.add_parser("clean", help="record a verified error-free owned attempt for one skill")
    clean.add_argument("learner_id")
    clean.add_argument("attempt_id")
    edit = sub.add_parser("edit")
    edit.add_argument("learner_id")
    edit.add_argument("entry_id")
    edit.add_argument("weakness")
    delete = sub.add_parser("delete")
    delete.add_argument("learner_id")
    delete.add_argument("entry_id")
    args = parser.parse_args()

    settings = Settings.from_env()
    if not settings.database_url:
        parser.error("DATABASE_URL is required")
    store = PostgresWeaknessMemoryStore(settings.database_url)
    with psycopg.connect(settings.database_url, row_factory=dict_row) as connection:
        learner = connection.execute(
            "SELECT id::text AS id FROM learner WHERE id::text = %s OR external_ref = %s",
            (args.learner_id, args.learner_id),
        ).fetchone()
    if learner is None:
        parser.error("Learner not found (pass UUID or ielts_synth external_ref such as L-0035)")
    learner_uuid = learner["id"]

    if args.action == "list":
        for entry in store.iter_all(learner_uuid):
            print(f"{entry.id} | {entry.weakness_key} | {entry.skill} | count={entry.count} "
                  f"| clean_streak={entry.clean_streak} | {entry.status.value} | {entry.weakness}")
        return 0

    if args.action == "attempts":
        with psycopg.connect(settings.database_url, row_factory=dict_row) as connection:
            rows = connection.execute(
                """SELECT a.id, ci.source_ref, a.skill, left(a.text_or_transcript, 110) AS excerpt
                   FROM attempt a LEFT JOIN content_item ci ON ci.id = a.item_id
                   WHERE a.learner_id = %s ORDER BY ci.source_ref""",
                (learner_uuid,),
            ).fetchall()
        for row in rows:
            print(f"{row['source_ref']} | {row['id']} | {row['skill']} | {row['excerpt']}")
        return 0

    if args.action == "observe":
        with psycopg.connect(settings.database_url, row_factory=dict_row) as connection:
            attempt_id = connection.execute(
                """SELECT a.id FROM attempt a LEFT JOIN content_item ci ON ci.id = a.item_id
                   WHERE a.learner_id = %s AND (a.id::text = %s OR ci.source_ref = %s)""",
                (learner_uuid, args.attempt_id, args.attempt_id),
            ).fetchone()
            taxonomy = connection.execute(
                "SELECT code, description FROM taxonomy_error WHERE code = %s AND deprecated = false",
                (args.weakness_key,),
            ).fetchone()
        if attempt_id is None:
            parser.error("Attempt not found for this learner (pass UUID or ielts_synth cell_id)")
        if taxonomy is None or args.weakness_key[:3] not in SKILLS:
            parser.error("Unknown or deprecated weakness key")
        entry = store.record_observation(
            learner_uuid, args.weakness_key, SKILLS[args.weakness_key[:3]],
            args.weakness_key.split(".")[1], taxonomy["description"],
            attempt_id=attempt_id["id"], quote_or_item_id=args.quote,
        )
        if entry is None:
            print("Not recorded: this learner deleted that weakness key (tombstone).")
            return 1
        print(f"Recorded evidence; entry={entry.id} count={entry.count} status={entry.status.value}")
        return 0

    if args.action == "clean":
        with psycopg.connect(settings.database_url, row_factory=dict_row) as connection:
            attempt = connection.execute(
                """SELECT a.id, a.skill FROM attempt a LEFT JOIN content_item ci ON ci.id = a.item_id
                   WHERE a.learner_id = %s AND (a.id::text = %s OR ci.source_ref = %s)""",
                (learner_uuid, args.attempt_id, args.attempt_id),
            ).fetchone()
            if attempt is None:
                parser.error("Attempt not found for this learner")
            observed = connection.execute(
                """SELECT DISTINCT weakness_key FROM error_observation WHERE attempt_id = %s""",
                (attempt["id"],),
            ).fetchall()
        keys = {row["weakness_key"] for row in observed}
        updated = store.record_clear_session(learner_uuid, attempt["skill"], keys)
        print(f"Verified attempt {attempt['id']} ({attempt['skill']}); observed errors={len(keys)}")
        for entry in updated:
            print(f"{entry.weakness_key}: clean streak {entry.clean_streak}, status {entry.status.value}")
        return 0

    if args.action == "edit":
        entry = store.edit_entry(learner_uuid, args.entry_id, weakness=args.weakness)
        if entry is None:
            parser.error("Entry not found for learner or replacement text is empty")
        print(f"Updated {entry.id}: {entry.weakness}")
        return 0

    if args.action == "delete":
        if not store.delete_entry(learner_uuid, args.entry_id):
            parser.error("Entry not found for learner")
        print(f"Deleted {args.entry_id}; future observations for this weakness key are blocked.")
        return 0
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
