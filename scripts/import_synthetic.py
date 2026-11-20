"""Import the mixed JSON/JSONL dataset into a separate PostgreSQL schema.

Run from the repository: python scripts/import_synthetic.py --check
Then run without --check to import, using DATABASE_URL from the repo .env.
Synthetic answers are evaluation inputs, never verified exercise-bank items.
"""

import argparse
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FILES = {
    "learners": ("learners.json", "learner_id"),
    "grid_full": ("grid_full.json", "cell_id"),
    "gen_jobs": ("gen_jobs.json", "job_id"),
    "answer_full": ("answers_full.json", "cell_id"),
}


def read_records(path):
    text = path.read_text(encoding="utf-8-sig")
    if text.lstrip().startswith("["):
        records = json.loads(text)
    else:
        records = [json.loads(line) for line in text.splitlines() if line.strip()]
    if not isinstance(records, list) or not all(isinstance(r, dict) for r in records):
        raise ValueError(f"{path.name}: expected JSON objects")
    return records


def validate(dataset):
    for table, (_, key) in FILES.items():
        seen = set()
        for row in dataset[table]:
            identity = (row.get(key), row.get("job_id")) if table == "answer_full" else row.get(key)
            if table == "gen_jobs":
                identity = (row.get(key), row.get("attempt"))
                if not isinstance(row.get("attempt"), int) or row["attempt"] < 1:
                    raise ValueError("gen_jobs: expected positive integer attempt")
            if not row.get(key) or (table == "answer_full" and not row.get("job_id")):
                raise ValueError(f"{table}: missing identifier")
            if identity in seen:
                raise ValueError(f"{table}: duplicate identifier {identity}")
            seen.add(identity)
    learners = {r["learner_id"] for r in dataset["learners"]}
    cells = {r["cell_id"] for r in dataset["grid_full"]}
    jobs = {}
    for r in dataset["gen_jobs"]:
        if r["job_id"] in jobs and jobs[r["job_id"]] != r["cell_id"]:
            raise ValueError("gen_jobs: retries must refer to the same cell")
        jobs[r["job_id"]] = r["cell_id"]
    for table in ("grid_full", "answer_full"):
        for r in dataset[table]:
            if r.get("learner_id") and r["learner_id"] not in learners:
                raise ValueError(f"{table}: unknown learner {r['learner_id']}")
    for table in ("gen_jobs", "answer_full"):
        for r in dataset[table]:
            if r["cell_id"] not in cells:
                raise ValueError(f"{table}: unknown cell {r['cell_id']}")
            if table == "answer_full" and jobs.get(r["job_id"]) != r["cell_id"]:
                raise ValueError("answer_full: job and cell do not match")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=ROOT / "data")
    parser.add_argument("--check", action="store_true", help="validate files without connecting to PostgreSQL")
    args = parser.parse_args()
    dataset = {name: read_records(args.data_dir / filename) for name, (filename, _) in FILES.items()}
    validate(dataset)
    print(json.dumps({name: len(rows) for name, rows in dataset.items()}))
    if args.check:
        return

    import psycopg
    from psycopg import sql
    from psycopg.types.json import Jsonb
    from dotenv import load_dotenv
    import os

    load_dotenv(ROOT / ".env", override=False)
    from ielts_agent.core.config import Settings

    schema_sql = (ROOT / "scripts/synthetic/schema.sql").read_text()
    # One transaction covers schema creation, staging, and all normalized rows.
    schema_sql = schema_sql.replace("BEGIN;", "").replace("COMMIT;", "")
    ddl, inserts = schema_sql.split("-- After loading staging tables", 1)
    with psycopg.connect(os.getenv("DATABASE_URL") or Settings().database_url) as conn:
        conn.execute("SELECT pg_advisory_xact_lock(hashtext('ielts_synthetic_import'))")
        conn.execute("CREATE SCHEMA IF NOT EXISTS synthetic_demo")
        conn.execute("SET LOCAL search_path TO synthetic_demo, pg_catalog")
        conn.execute(ddl)
        for name, rows in dataset.items():
            table = sql.Identifier(name + "_raw")
            conn.execute(sql.SQL("TRUNCATE {}").format(table))
            with conn.cursor() as cursor:
                cursor.executemany(sql.SQL("INSERT INTO {} (doc) VALUES (%s)").format(table),
                                   [(Jsonb(row),) for row in rows])
        conn.execute("-- After loading staging tables" + inserts)
        conn.execute("""CREATE TABLE IF NOT EXISTS gen_job_attempts (
            job_id TEXT NOT NULL REFERENCES gen_jobs(job_id),
            attempt INTEGER NOT NULL CHECK (attempt > 0),
            raw JSONB NOT NULL,
            PRIMARY KEY (job_id, attempt)
        )""")
        conn.execute("""INSERT INTO gen_job_attempts (job_id, attempt, raw)
            SELECT doc->>'job_id', (doc->>'attempt')::integer, doc FROM gen_jobs_raw
            ON CONFLICT (job_id, attempt) DO UPDATE SET raw = EXCLUDED.raw""")
        counts = {}
        for table in ("learners", "grid_cells", "gen_jobs", "gen_job_attempts", "answers"):
            counts[table] = conn.execute(sql.SQL("SELECT count(*) FROM {}").format(sql.Identifier(table))).fetchone()[0]
    print("Committed synthetic_demo: " + json.dumps(counts))


if __name__ == "__main__":
    main()
