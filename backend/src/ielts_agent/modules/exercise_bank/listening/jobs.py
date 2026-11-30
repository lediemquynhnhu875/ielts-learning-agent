"""Durable Listening audio queue shared by API workers."""

import logging

from ielts_agent.infrastructure.azure_speech import SpeechError


logger = logging.getLogger(__name__)


class ListeningAudioJobs:
    def __init__(self, bank, publication):
        self.bank = bank
        self.publication = publication

    def enqueue(self, item_id: str) -> str:
        with self.bank._connection() as connection:
            row = connection.execute(
                "SELECT status FROM listening_audio_job WHERE item_id = %s", (item_id,),
            ).fetchone()
            if row is None:
                connection.execute(
                    """INSERT INTO listening_audio_job (item_id)
                       SELECT item_id FROM content_item
                       WHERE item_id = %s AND skill = 'Listening' AND status = 'verified'
                       ON CONFLICT DO NOTHING""",
                    (item_id,),
                )
                row = connection.execute(
                    "SELECT status FROM listening_audio_job WHERE item_id = %s", (item_id,),
                ).fetchone()
        if row is None:
            raise SpeechError(404, "exercise_not_found", "Listening exercise is unavailable")
        return row["status"]

    def run_one(self) -> bool:
        # Keep the row lock until completion. PostgreSQL releases it if the
        # worker exits, making the job available again without a lease timeout.
        with self.bank._connection() as connection:
            job = connection.execute(
                """SELECT item_id, attempts FROM listening_audio_job
                   WHERE status = 'pending' AND available_at <= now()
                   ORDER BY available_at, item_id LIMIT 1 FOR NO KEY UPDATE SKIP LOCKED"""
            ).fetchone()
            if job is None:
                return False
            item_id = str(job["item_id"])
            attempts = job["attempts"] + 1
            try:
                self.publication.get_or_build(item_id)
                status = "finished"
            except SpeechError as error:
                if error.code in {"audio_not_verified", "exercise_not_found"}:
                    status = "finished"
                else:
                    logger.warning("Listening audio job failed for %s (%s)", item_id, error.code)
                    status = "pending" if attempts < 3 else "failed"
            except Exception:
                logger.exception("Listening audio job failed for %s", item_id)
                status = "pending" if attempts < 3 else "failed"
            connection.execute(
                """UPDATE listening_audio_job SET status = %s, attempts = %s,
                   available_at = clock_timestamp() + %s * interval '1 second'
                   WHERE item_id = %s""",
                (status, attempts, 5 * attempts, item_id),
            )
        return True
