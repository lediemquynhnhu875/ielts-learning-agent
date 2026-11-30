"""Add a single UC-06 card through the SRS tool (handy for duplicate demos)."""
from __future__ import annotations

import argparse

from ielts_agent.infrastructure.llm.config import Settings
from ielts_agent.infrastructure.llm.llm import LLMClient
from ielts_agent.modules.srs.tools import SRSTools
from ielts_agent.modules.study_planner.db.repositories import PostgresSRSCardStore


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("learner_id")
    parser.add_argument("word")
    parser.add_argument("meaning")
    parser.add_argument("example", help="must contain the target word or a valid inflection")
    parser.add_argument("--collocation", default="")
    args = parser.parse_args()
    settings = Settings.from_env()
    if not settings.database_url:
        parser.error("DATABASE_URL is required")
    tools = SRSTools(PostgresSRSCardStore(settings.database_url), LLMClient(settings))
    result = tools.srs_add_card(args.learner_id, args.word, args.meaning,
                                args.collocation, args.example)
    print(result)
    return 0 if result.get("status") == "ok" else 1


if __name__ == "__main__":
    raise SystemExit(main())
