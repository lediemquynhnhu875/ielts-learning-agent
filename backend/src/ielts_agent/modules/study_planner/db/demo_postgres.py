"""Transactional PostgreSQL persistence for the existing UC05/UC06 demo.

Domain objects are loaded as a request snapshot under a database advisory lock.
The snapshot and official LangGraph checkpoints commit on the same connection.
Only the explicitly injected local adapters in demo_uc05_uc06 use local files.
"""
from __future__ import annotations

from collections import defaultdict
from contextlib import contextmanager
from datetime import date, datetime, timedelta, timezone
from hashlib import sha256
from importlib.resources import files
import json
from pathlib import Path
import threading
from uuid import uuid4

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from langgraph.checkpoint.postgres import PostgresSaver

from ielts_agent.modules.study_planner.memory import WeaknessMemoryStore
from ielts_agent.modules.study_planner.models import MemoryEntry, PlanStatus, StudyPlan
from ielts_agent.modules.srs.models import SRSCard
from ielts_agent.modules.srs.store import SRSCardStore
from ielts_agent.modules.study_planner.demo_uc05_uc06 import DemoCardStore, DemoRepository, DemoRuntime, LEARNER_ID


LOCK_KEY = 0x554330353036


def seed_payload() -> dict:
    spec = json.loads(files("ielts_agent.infrastructure.db").joinpath("seeds/personalization.json").read_text(encoding="utf-8"))
    now = datetime.now(timezone.utc)
    memory = []
    for index, item in enumerate(spec["weaknesses"]):
        memory.append(MemoryEntry(
            id=f"weakness-{index}", learner_id=LEARNER_ID, weakness_key=item["key"],
            skill=item["skill"], category="demo",
            weakness=item["weakness"] + ". " + ("Evidence from a prior learner attempt. " * 6),
            count=20-index, mastery=round(index/20, 2), first_seen=now, last_seen=now,
        ).model_dump(mode="json"))
    baseline = spec["baseline_plan"]
    plan = StudyPlan(id=baseline["id"], learner_id=LEARNER_ID, version=1,
                     status=PlanStatus.active, generated_at=now,
                     rationale=baseline["rationale"], items=baseline["items"])
    cards = [SRSCard(id=str(uuid4()), learner_id=LEARNER_ID, word=item["word"],
                     meaning=item["meaning"], collocation=f'{item["word"]} resources',
                     example=item["example"], due_date=date.today()-timedelta(days=1)).model_dump(mode="json")
             for item in spec["cards"]]
    return {"domain": {"memory": memory, "plans": [plan.model_dump(mode="json")],
                       "evidence": [], "deleted": []},
            "cards": cards, "reviews": [], "threads": [], "modified": False}


class SnapshotRepository(DemoRepository):
    """Existing repository behavior over a transaction-local domain snapshot."""

    def __init__(self, payload):
        self.memory = WeaknessMemoryStore()
        for raw in payload["memory"]:
            entry = MemoryEntry.model_validate(raw)
            self.memory._store[entry.id] = entry
            self.memory._index[(entry.learner_id, entry.weakness_key)] = entry.id
        self.memory.evidence = payload.get("evidence", [])
        self.memory._deleted = {tuple(pair) for pair in payload.get("deleted", [])}
        self.plans = {raw["id"]: StudyPlan.model_validate(raw) for raw in payload["plans"]}

    def _save(self):
        # The enclosing request writes this snapshot atomically with checkpoints.
        pass


class SnapshotCardStore(DemoCardStore):
    def __init__(self, cards, reviews):
        SRSCardStore.__init__(self)
        self._cards = {raw["id"]: SRSCard.model_validate(raw) for raw in cards}
        self.history = reviews

    def _save(self):
        pass

    def record_review(self, card_id, quality, *, today=None):
        saved = SRSCardStore.record_review(self, card_id, quality, today=today)
        self.history.append({"card_id": card_id, "quality": quality, "date": str(today or date.today()),
                             "due_date": str(saved.due_date), "interval_days": saved.interval_days,
                             "ease": saved.ease})
        return saved


class TrackedPostgresSaver(PostgresSaver):
    """Use the official saver/serializer while retaining ownership for reset."""

    def __init__(self, connection, state):
        super().__init__(connection)
        self.state = state
        self._tracking_lock = threading.Lock()

    def put(self, config, checkpoint, metadata, new_versions):
        with self._tracking_lock:
            thread = str(config["configurable"]["thread_id"])
            if thread not in self.state.payload["threads"]:
                self.state.payload["threads"].append(thread)
        return super().put(config, checkpoint, metadata, new_versions)


class PostgresDemoState:
    def __init__(self, connection, payload):
        self.connection = connection
        self.payload = payload
        self.payload.setdefault("threads", [])
        self.saver = TrackedPostgresSaver(connection, self)

    @classmethod
    @contextmanager
    def transaction(cls, database_url):
        with psycopg.connect(database_url, autocommit=True, row_factory=dict_row,
                             prepare_threshold=0) as connection:
            with connection.transaction():
                connection.execute("SET LOCAL search_path TO personalization_workflow, public")
                connection.execute("SELECT pg_advisory_xact_lock(%s)", (LOCK_KEY,))
                row = connection.execute(
                    "SELECT payload FROM personalization.runtime_state WHERE learner_id=%s FOR UPDATE",
                    (LEARNER_ID,),
                ).fetchone()
                state = cls(connection, row["payload"] if row else seed_payload())
                if row is None:
                    state.save()
                yield state

    def runtime(self, directory, llm):
        runtime = DemoRuntime(directory, llm=llm,
                              repository=SnapshotRepository(self.payload["domain"]),
                              cards=SnapshotCardStore(self.payload["cards"], self.payload["reviews"]),
                              saver=self.saver)
        # Keep the existing JSON field name while identifying its actual storage.
        runtime.checkpoint_file = "postgresql:personalization_workflow"
        if getattr(llm, "_settings", None) is not None:
            runtime.model = llm._settings.model
        return runtime

    def capture(self, runtime):
        self.payload["domain"] = {
            "memory": [entry.model_dump(mode="json") for entry in runtime.repo.memory._store.values()],
            "plans": [plan.model_dump(mode="json") for plan in runtime.repo.plans.values()],
            "evidence": runtime.repo.memory.evidence,
            "deleted": list(runtime.repo.memory._deleted),
        }
        self.payload["cards"] = [card.model_dump(mode="json") for card in runtime.cards._cards.values()]
        self.payload["reviews"] = runtime.cards.history

    def track_threads(self, value):
        if isinstance(value, dict):
            thread = value.get("thread_id")
            if isinstance(thread, str) and thread not in self.payload["threads"]:
                self.payload["threads"].append(thread)
            for item in value.values():
                self.track_threads(item)
        elif isinstance(value, list):
            for item in value:
                self.track_threads(item)

    def save(self):
        self.connection.execute(
            """INSERT INTO personalization.runtime_state(learner_id,payload) VALUES (%s,%s)
               ON CONFLICT(learner_id) DO UPDATE SET payload=EXCLUDED.payload,updated_at=now()""",
            (LEARNER_ID, Jsonb(self.payload)),
        )

    def reset(self):
        for thread in self.payload["threads"]:
            self.saver.delete_thread(thread)
        self.payload = seed_payload()


def seed_personalization(database_url):
    """Insert demo fixtures only when absent; preserve existing learner state."""
    with PostgresDemoState.transaction(database_url):
        pass


def import_personalization_state(database_url, directory):
    """Explicitly import trusted local demo files, including paused checkpoints.

    The caller must authorize reading the existing local pickle. No local file
    is deleted. An existing non-pristine PostgreSQL state is never overwritten.
    """
    from ielts_agent.modules.study_planner.demo_uc05_uc06 import FileMemorySaver

    directory = Path(directory)
    domain_path = directory / "domain.json"
    if not domain_path.exists():
        return {"status": "absent", "threads": 0}
    marker = sha256(str(directory.resolve()).encode()).hexdigest()
    domain = json.loads(domain_path.read_text(encoding="utf-8"))
    cards = json.loads((directory / "cards.json").read_text(encoding="utf-8")) if (directory / "cards.json").exists() else []
    reviews = json.loads((directory / "reviews.json").read_text(encoding="utf-8")) if (directory / "reviews.json").exists() else []
    # Load and validate local domain files before opening any write transaction.
    repository = SnapshotRepository(domain)
    card_store = SnapshotCardStore(cards, reviews)
    source = FileMemorySaver(directory / "langgraph-checkpoints.pkl")
    checkpoints = list(source.list(None))
    with PostgresDemoState.transaction(database_url) as state:
        if state.payload.get("imported_from") == marker:
            return {"status": "already_imported", "threads": len(state.payload["threads"])}
        pristine = (state.payload.get("modified") is False
                    and not state.payload["threads"] and not state.payload["reviews"]
                    and {plan["id"] for plan in state.payload["domain"]["plans"]} == {"baseline-plan"}
                    and len(state.payload["cards"]) == 2)
        if not pristine:
            raise ValueError("PostgreSQL personalization state is not empty; refusing to overwrite it")
        state.payload = {"domain": domain, "cards": cards, "reviews": reviews,
                         "threads": [], "imported_from": marker, "modified": True}
        # Force domain validation to complete; avoid transferring unknown models.
        state.capture(type("Snapshot", (), {"repo": repository, "cards": card_store})())
        for item in sorted(checkpoints, key=lambda row: row.checkpoint["id"]):
            config = item.parent_config or {"configurable": {
                "thread_id": item.config["configurable"]["thread_id"],
                "checkpoint_ns": item.config["configurable"].get("checkpoint_ns", ""),
            }}
            state.saver.put(config, item.checkpoint, item.metadata or {}, item.checkpoint.get("channel_versions", {}))
            grouped = defaultdict(list)
            for task_id, channel, value in item.pending_writes or []:
                grouped[task_id].append((channel, value))
            for task_id, writes in grouped.items():
                state.saver.put_writes(item.config, writes, task_id)
        state.save()
        return {"status": "imported", "threads": len(state.payload["threads"])}
