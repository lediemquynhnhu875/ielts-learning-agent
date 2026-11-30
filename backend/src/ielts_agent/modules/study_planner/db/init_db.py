"""Create or upgrade the local PostgreSQL schema used by the agents."""
from __future__ import annotations

from pathlib import Path

import psycopg

from ielts_agent.infrastructure.llm.config import Settings


def main() -> None:
    settings = Settings.from_env()
    if not settings.database_url:
        raise SystemExit("DATABASE_URL is required. Add it to .env first.")

    schema = Path(__file__).with_name("schema.sql").read_text(encoding="utf-8")
    with psycopg.connect(settings.database_url, autocommit=True) as connection:
        connection.execute(schema)
    print("PostgreSQL schema is ready.")


if __name__ == "__main__":
    main()
