"""PostgreSQL persistence for Writing, with connection-local tuple rows."""

from contextlib import contextmanager
import hashlib
import json

import psycopg
from psycopg.rows import tuple_row


class WritingStorageError(RuntimeError):
    """A sanitized persistence failure safe to return through the HTTP adapter."""


class PostgresWritingStore:
    def __init__(self, database_url):
        if not database_url:
            raise ValueError("DATABASE_URL is required for Writing PostgreSQL storage")
        self.database_url = database_url

    @contextmanager
    def connection(self):
        try:
            with psycopg.connect(self.database_url, row_factory=tuple_row, connect_timeout=30) as connection:
                yield connection
        except psycopg.Error:
            raise WritingStorageError("Writing PostgreSQL storage is unavailable.") from None

    def save_run(self, run_id, payload):
        with self.connection() as connection:
            connection.execute("INSERT INTO writing.runs (run_id, payload) VALUES (%s,%s)",
                               (run_id, payload))

    def save_errors(self, rows):
        with self.connection() as connection:
            for row in rows:
                connection.execute(
                    """INSERT INTO writing.errors (attempt_id, code, quote, payload)
                       VALUES (%s,%s,%s,%s) ON CONFLICT (attempt_id,code,quote) DO NOTHING""", row)

    def ensure_rubric_vectors(self, data, task, embed):
        indexed_count = 0
        with self.connection() as connection:
            for chunk_id, chunk in data["chunks"].items():
                test_part = str(chunk.get("test_part") or chunk.get("task_type") or data.get("test_part") or task)
                criterion = chunk["criterion"]
                band = str(chunk.get("band") or "all")
                version = str(chunk.get("version") or data["version"])
                content_hash = hashlib.sha256(chunk["text"].encode("utf-8")).hexdigest()
                previous = connection.execute(
                    """SELECT content_hash,test_part,criterion,band,version
                       FROM writing.rubric_vectors WHERE chunk_id=%s""", (chunk_id,)).fetchone()
                if previous == (content_hash, test_part, criterion, band, version):
                    continue
                vector = json.dumps(embed(chunk["text"]), separators=(",", ":"))
                connection.execute(
                    """INSERT INTO writing.rubric_vectors
                       (chunk_id,test_part,criterion,band,version,content_hash,vector)
                       VALUES (%s,%s,%s,%s,%s,%s,%s) ON CONFLICT (chunk_id) DO UPDATE SET
                       test_part=EXCLUDED.test_part,criterion=EXCLUDED.criterion,
                       band=EXCLUDED.band,version=EXCLUDED.version,
                       content_hash=EXCLUDED.content_hash,vector=EXCLUDED.vector""",
                    (chunk_id, test_part, criterion, band, version, content_hash, vector))
                indexed_count += 1
            rows = connection.execute(
                """SELECT chunk_id,test_part,criterion,band,version,vector
                   FROM writing.rubric_vectors WHERE test_part=%s""", (task,)).fetchall()
        return ({row[0]: {"test_part": row[1], "criterion": row[2], "band": row[3],
                          "version": row[4], "vector": json.loads(row[5])} for row in rows}, indexed_count)
