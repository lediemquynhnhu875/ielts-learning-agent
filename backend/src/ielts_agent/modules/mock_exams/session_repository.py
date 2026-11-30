"""Transaction boundaries for mock sessions and grading leases."""

from contextlib import contextmanager
from copy import deepcopy
from uuid import uuid4

from psycopg.types.json import Jsonb


class PostgresMockSessions:
    def __init__(self, bank):
        self.bank = bank

    def create(self, session):
        with self.bank._connection() as db:
            db.execute(
                "INSERT INTO uc09_session(id,token_hash,state) VALUES (%s,%s,%s)",
                (session["id"], session["token_hash"], Jsonb(session["state"])),
            )

    @contextmanager
    def edit(self, session_id):
        with self.bank._connection() as db:
            row = db.execute(
                "SELECT id::text,token_hash,state FROM uc09_session WHERE id=%s FOR UPDATE", (session_id,)
            ).fetchone()
            original = deepcopy(row["state"]) if row is not None else None
            jobs = set()
            yield row, jobs
            if row is None:
                return
            if row["state"] != original:
                db.execute("UPDATE uc09_session SET state=%s WHERE id=%s", (Jsonb(row["state"]), session_id))
            for skill in jobs:
                db.execute(
                    "INSERT INTO uc09_grading_job(session_id,skill) VALUES (%s,%s) ON CONFLICT DO NOTHING",
                    (session_id, skill),
                )

    def claim(self):
        lease_id = uuid4()
        with self.bank._connection() as db:
            return db.execute(
                """WITH due AS (
                    SELECT session_id,skill FROM uc09_grading_job
                    WHERE available_at <= CURRENT_TIMESTAMP ORDER BY available_at,session_id,skill
                    LIMIT 1 FOR UPDATE SKIP LOCKED
                ), claimed AS (
                    UPDATE uc09_grading_job j
                    SET available_at=CURRENT_TIMESTAMP + INTERVAL '10 minutes',
                        lease_id=%s, attempts=j.attempts+1
                    FROM due WHERE (j.session_id,j.skill)=(due.session_id,due.skill)
                    RETURNING j.session_id,j.skill,j.attempts,j.lease_id
                )
                SELECT c.session_id::text,c.skill,c.attempts,c.lease_id,s.state
                FROM claimed c JOIN uc09_session s ON s.id=c.session_id
                """,
                (lease_id,),
            ).fetchone()

    def finish(self, job, result, delay, *, submitted):
        with self.bank._connection() as db:
            session = db.execute("SELECT state FROM uc09_session WHERE id=%s FOR UPDATE",
                                 (job["session_id"],)).fetchone()
            params = (job["session_id"], job["skill"], job["lease_id"])
            if result is None:
                postponed = db.execute(
                    """UPDATE uc09_grading_job SET available_at=CURRENT_TIMESTAMP + %s * INTERVAL '1 second',
                       lease_id=NULL WHERE session_id=%s AND skill=%s AND lease_id=%s""", (delay, *params),
                )
                changed = postponed.rowcount and submitted
            else:
                deleted = db.execute("DELETE FROM uc09_grading_job WHERE session_id=%s AND skill=%s AND lease_id=%s",
                                     params)
                changed = deleted.rowcount
            if changed and session:
                section = session["state"]["sections"][job["skill"]]
                if section["grading"] != "graded":
                    section.update(status="submitted", grading="graded" if result else "pending", result=result)
                    db.execute("UPDATE uc09_session SET state=%s WHERE id=%s",
                               (Jsonb(session["state"]), job["session_id"]))
