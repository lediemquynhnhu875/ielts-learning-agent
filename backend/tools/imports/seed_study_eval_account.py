"""Attach a login to the most populated imported learner for StudyFlow evaluation.

Run after importing the synthetic corpus and applying the schema:
    python scripts/seed_study_eval_account.py
The generated password is printed once; only its PBKDF2 hash is stored.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import secrets
import uuid

import psycopg
from psycopg.rows import dict_row

from ielts_agent.infrastructure.llm.config import Settings


def password_hash(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 310_000)
    return f"{base64.urlsafe_b64encode(salt).decode()}${base64.urlsafe_b64encode(digest).decode()}"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--email", default="eval@studyflow.local")
    parser.add_argument("--password", help="Optional password; otherwise generate a one-time password")
    args = parser.parse_args()
    settings = Settings.from_env()
    if not settings.database_url:
        parser.error("DATABASE_URL must point to the imported PostgreSQL database")
    email = args.email.strip().casefold()
    password = args.password or secrets.token_urlsafe(15)

    with psycopg.connect(settings.database_url, row_factory=dict_row) as connection:
        if connection.execute("SELECT 1 FROM demo_account WHERE email = %s", (email,)).fetchone():
            parser.error(f"Account {email!r} already exists; refusing to reset its password.")
        learner = connection.execute(
            """WITH history AS (
                   SELECT l.id, l.external_ref,
                          count(DISTINCT a.id)::int AS attempts,
                          count(DISTINCT eo.id)::int AS observations
                   FROM learner l
                   JOIN learner_goal g ON g.learner_id = l.id
                   LEFT JOIN attempt a ON a.learner_id = l.id
                   LEFT JOIN error_observation eo ON eo.attempt_id = a.id
                   WHERE NOT EXISTS (SELECT 1 FROM demo_account da WHERE da.learner_id = l.id)
                   GROUP BY l.id, l.external_ref
               )
               SELECT l.id, h.external_ref, h.attempts, h.observations
               FROM history h JOIN learner l ON l.id = h.id
               ORDER BY h.observations DESC, h.attempts DESC, h.external_ref NULLS LAST
               LIMIT 1 FOR UPDATE OF l"""
        ).fetchone()
        if learner is None or (learner["attempts"] == 0 and learner["observations"] == 0):
            parser.error("No imported learner with history is available; import the corpus first.")
        connection.execute(
            """INSERT INTO demo_account (id, email, display_name, password_hash, learner_id)
               VALUES (%s, %s, %s, %s, %s)""",
            (str(uuid.uuid4()), email, "StudyFlow Eval", password_hash(password), learner["id"]),
        )

    print("StudyFlow evaluation account created.")
    print(f"Email: {email}")
    print(f"Password: {password}")
    print(f"Learner: {learner['external_ref'] or learner['id']}")
    print(f"Imported attempts: {learner['attempts']}; error observations: {learner['observations']}")
    print("Save the password now; it is not stored in plaintext.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
