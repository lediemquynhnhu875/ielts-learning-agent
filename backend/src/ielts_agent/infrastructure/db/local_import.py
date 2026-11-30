"""Non-destructive, idempotent import of the former local persistence stores."""

from collections import defaultdict
from contextlib import closing, contextmanager
from pathlib import Path
import sqlite3

import psycopg
from psycopg import sql
from psycopg.rows import dict_row


SPEAKING = {
    "sessions": ("id", "state"),
    "answers": ("id", "session_id", "request_id", "content", "audio", "mime"),
    "grading": ("session_id", "content"),
    "reviews": ("session_id", "content"),
    "uc09_links": ("mock_session_id", "session_id"),
    "grading_history": ("id", "session_id", "content", "created_at"),
}
WRITING = {"runs": ("run_id", "payload"), "errors": ("attempt_id", "code", "quote", "payload")}
VECTORS = {"rubric_vectors": ("chunk_id", "test_part", "criterion", "band", "version", "content_hash", "vector")}
KEYS = {"errors": ("attempt_id", "code", "quote"), "grading": ("session_id",),
        "reviews": ("session_id",), "uc09_links": ("mock_session_id",),
        "rubric_vectors": ("chunk_id",), "runs": ("run_id",)}


@contextmanager
def _source(path):
    path = Path(path).resolve(strict=True)
    connection = sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)
    try:
        yield connection
    finally:
        connection.close()


def import_sqlite(connection, path, schema, tables):
    """Compare complete rows before inserting; an existing conflict rolls back."""
    counts = {}
    with _source(path) as source:
        available = {r[0] for r in source.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        for table, columns in tables.items():
            if table not in available:
                continue
            rows = source.execute(f"SELECT {','.join(columns)} FROM {table} ORDER BY rowid").fetchall()
            inserted = 0
            keys = KEYS.get(table, ("id",))
            target = sql.Identifier(schema, table)
            select = sql.SQL("SELECT {} FROM {} WHERE {}").format(
                sql.SQL(",").join(map(sql.Identifier, columns)), target,
                sql.SQL(" AND ").join(sql.SQL("{}=%s").format(sql.Identifier(k)) for k in keys))
            insert = sql.SQL("INSERT INTO {} ({}) VALUES ({})").format(
                target, sql.SQL(",").join(map(sql.Identifier, columns)),
                sql.SQL(",").join(sql.Placeholder() for _ in columns))
            for row in rows:
                existing = connection.execute(select, tuple(row[columns.index(k)] for k in keys)).fetchone()
                if existing is not None:
                    if tuple(existing) != tuple(row):
                        raise ValueError(f"Existing PostgreSQL {schema}.{table} conflicts with local data; nothing was overwritten")
                    continue
                connection.execute(insert, row)
                inserted += 1
            counts[f"{schema}.{table}"] = inserted
    return counts


def copy_checkpoints(source, destination):
    """Convert using official saver serializers, preserving IDs and pending writes."""
    from langgraph.checkpoint.base import get_serializable_checkpoint_metadata

    def pending(item):
        # Savers may order different tasks differently. Preserve the order of
        # repeated writes by a single task/channel, where sequence is meaningful.
        return sorted(item.pending_writes or [], key=lambda row: (row[0], row[1]))

    items = list(source.list(None))
    for item in sorted(items, key=lambda entry: entry.checkpoint["id"]):
        existing = destination.get_tuple(item.config)
        if existing is not None:
            # PostgreSQL's official saver removes the legacy metadata `writes`
            # field. Normalize metadata using that same public conversion.
            if (existing.checkpoint != item.checkpoint
                    or existing.metadata != get_serializable_checkpoint_metadata(item.config, item.metadata or {})
                    or existing.parent_config != item.parent_config
                    or pending(existing) != pending(item)):
                raise ValueError("Existing PostgreSQL checkpoint conflicts with local data")
            continue
        config = item.parent_config or {"configurable": {
            "thread_id": item.config["configurable"]["thread_id"],
            "checkpoint_ns": item.config["configurable"].get("checkpoint_ns", ""),
        }}
        destination.put(config, item.checkpoint, item.metadata or {}, item.checkpoint.get("channel_versions", {}))
        grouped = defaultdict(list)
        for task_id, channel, value in item.pending_writes or []:
            grouped[task_id].append((channel, value))
        for task_id, writes in grouped.items():
            destination.put_writes(item.config, writes, task_id)
    return len(items)


def import_local(database_url, *, speaking_db=None, speaking_checkpoints=None,
                 writing_db=None, writing_vectors=None, personalization_dir=None,
                 trust_local_checkpoints=False):
    if (speaking_checkpoints or personalization_dir) and not trust_local_checkpoints:
        raise ValueError("Checkpoint import requires --trust-local-checkpoints for files created by this application")
    if not any((speaking_db, speaking_checkpoints, writing_db, writing_vectors, personalization_dir)):
        raise ValueError("Provide at least one local data source")
    counts = {}
    # Rows and Speaking checkpoints use one transaction; files remain unchanged.
    with psycopg.connect(database_url, autocommit=True, prepare_threshold=0) as connection:
        with connection.transaction():
            connection.execute("SELECT pg_advisory_xact_lock(%s)", (0x535045414B,))
            connection.execute("SELECT pg_advisory_xact_lock(%s)", (0x494D504F5254,))
            for path, schema, tables in ((speaking_db, "speaking", SPEAKING),
                                        (writing_db, "writing", WRITING),
                                        (writing_vectors, "writing", VECTORS)):
                if path is not None:
                    counts.update(import_sqlite(connection, path, schema, tables))
            if speaking_checkpoints:
                from langgraph.checkpoint.sqlite import SqliteSaver
                from langgraph.checkpoint.postgres import PostgresSaver
                connection.execute("SET LOCAL search_path TO speaking_workflow, public")
                connection.row_factory = dict_row
                with _source(speaking_checkpoints) as source, closing(sqlite3.connect(":memory:")) as snapshot:
                    # SqliteSaver.setup may issue WAL/schema migrations. Work
                    # on a private backup so trusted source files stay read-only,
                    # including older checkpoint files with a different schema.
                    source.backup(snapshot)
                    counts["speaking.checkpoints"] = copy_checkpoints(SqliteSaver(snapshot), PostgresSaver(connection))
    if personalization_dir:
        from ielts_agent.modules.study_planner.db.demo_postgres import import_personalization_state
        counts["personalization"] = import_personalization_state(database_url, personalization_dir)
    return counts
