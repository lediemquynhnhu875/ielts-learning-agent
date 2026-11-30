"""Generate and persist UC-06 cards from one active UC-05 weakness.

Usage: python run_uc06_add_from_memory.py <learner_id> <weakness_key> [--count 3]
"""
from __future__ import annotations

import argparse
import json

import psycopg

from ielts_agent.modules.study_planner.models import WeaknessStatus
from ielts_agent.modules.srs.models import CardGenerationRequest
from ielts_agent.modules.srs.tools import SRSTools
from ielts_agent.infrastructure.llm.config import Settings
from ielts_agent.infrastructure.llm.llm import LLMClient
from ielts_agent.modules.study_planner.db.repositories import PostgresSRSCardStore, PostgresStudyPlannerRepository


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("learner_id")
    parser.add_argument("weakness_key")
    parser.add_argument("--count", type=int, default=3)
    args = parser.parse_args()
    if not 1 <= args.count <= 10:
        parser.error("--count must be between 1 and 10")
    settings = Settings.from_env()
    if not settings.database_url:
        parser.error("DATABASE_URL is required")
    with psycopg.connect(settings.database_url) as connection:
        learner_row = connection.execute(
            "SELECT id::text FROM learner WHERE id::text = %s OR external_ref = %s",
            (args.learner_id, args.learner_id),
        ).fetchone()
    if learner_row is None:
        parser.error("Learner not found (pass UUID or ielts_synth external_ref such as L-0035)")
    learner_id = learner_row[0]

    entries = PostgresStudyPlannerRepository(settings.database_url).memory.iter_all(learner_id)
    entry = next((e for e in entries if e.weakness_key == args.weakness_key), None)
    if entry is None or entry.status == WeaknessStatus.resolved:
        parser.error("No actionable weakness with that key belongs to this learner")

    tools = SRSTools(PostgresSRSCardStore(settings.database_url), LLMClient(settings))
    result = tools.generate_cards(CardGenerationRequest(
        learner_id=learner_id,
        skill=entry.skill,
        context=entry.weakness,
        entry_id=entry.id,
        weakness_key=entry.weakness_key,
        num_cards=args.count,
    ))
    print(json.dumps(result, ensure_ascii=False, indent=2, default=str))
    return 0 if result.get("status") == "ok" else 1


if __name__ == "__main__":
    raise SystemExit(main())
