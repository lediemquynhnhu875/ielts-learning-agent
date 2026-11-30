"""Purge UC-05 memory entries inactive for the default 365-day retention period.

Schedule this command daily with Windows Task Scheduler or a server scheduler.
It only purges when explicitly run without ``--dry-run``.
"""
from __future__ import annotations

import argparse

import psycopg

from ielts_agent.infrastructure.llm.config import Settings
from ielts_agent.modules.study_planner.db.repositories import PostgresWeaknessMemoryStore


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--retention-days", type=int, default=365)
    parser.add_argument("--dry-run", action="store_true", help="report count only; do not delete")
    args = parser.parse_args()
    if args.retention_days < 1:
        parser.error("--retention-days must be at least 1")
    url = Settings.from_env().database_url
    if not url:
        parser.error("DATABASE_URL is required")

    if args.dry_run:
        with psycopg.connect(url) as connection:
            count = connection.execute(
                "SELECT count(*) FROM memory_entry WHERE last_seen < now() - (%s * interval '1 day')",
                (args.retention_days,),
            ).fetchone()[0]
        print(f"Dry run: {count} memory entries are past {args.retention_days} days; nothing deleted.")
        return 0

    count = PostgresWeaknessMemoryStore(url).purge_inactive(retention_days=args.retention_days)
    print(f"Deleted {count} memory entries inactive for at least {args.retention_days} days.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
