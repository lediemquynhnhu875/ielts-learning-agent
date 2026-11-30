"""In-memory UC-05 test double.

Production code uses ``ielts_agent.modules.study_planner.db.repositories.PostgresWeaknessMemoryStore``.
This class remains for deterministic unit tests only.
"""
from __future__ import annotations

from datetime import datetime
from typing import Iterator
import uuid

from .models import MemoryEntry, WeaknessStatus


class WeaknessMemoryStore:
    """Deprecated in-memory implementation of the MEMORY_ENTRY repository.

    All methods are synchronous and thread-safe for single-threaded use.
    The store is keyed by ``MemoryEntry.id``; lookup by
    ``(learner_id, weakness_key)`` is performed via a secondary index
    maintained in ``self._index``.

    It must not be constructed by the application entry point.
    """

    def __init__(self, known_attempts: set[str] | dict[str, str] | None = None) -> None:
        # When given, record_observation only accepts evidence pointing to these attempts.
        self._known_attempts = known_attempts
        self._deleted: set[tuple[str, str]] = set()      # tombstones (learner_id, weakness_key)
        self.evidence: list[dict] = []
        # Primary store: entry_id -> MemoryEntry
        self._store: dict[str, MemoryEntry] = {}
        # Secondary index: (learner_id, weakness_key) -> entry_id
        self._index: dict[tuple[str, str], str] = {}

    # ------------------------------------------------------------------
    # Write operations
    # ------------------------------------------------------------------

    def upsert(
        self,
        learner_id: str,
        weakness_key: str,
        skill: str,
        category: str,
        weakness: str,
    ) -> MemoryEntry | None:
        """Insert a new weakness entry or increment the count of an existing one.

        Business rules applied on update:
        - ``count`` is incremented by 1.
        - ``last_seen`` is refreshed to now.
        - Status is re-evaluated when ``count > 3``:
          - If ``mastery < 0.4`` → keep / set ``active``.
          - If ``mastery >= 0.4`` → set ``improving``.
        - For new entries: ``count=1``, ``mastery=0.0``, ``status=active``.

        Args:
            learner_id: Identifier of the learner.
            weakness_key: Taxonomy code, e.g. ``WRT.GRA.TENSE``.
            skill: IELTS skill name.
            category: Sub-category within the skill.
            weakness: Human-readable weakness description.

        Returns:
            The created or updated ``MemoryEntry``, or ``None`` if the learner deleted this
            weakness (tombstone).
        """
        index_key = (learner_id, weakness_key)
        if index_key in self._deleted:
            return None
        now = datetime.utcnow()

        if index_key in self._index:
            # --- Update existing entry ---
            existing = self._store[self._index[index_key]]
            new_count = existing.count + 1

            # Re-evaluate status based on count and mastery
            if new_count > 3:
                if existing.mastery < 0.4:
                    new_status = WeaknessStatus.active
                else:
                    new_status = WeaknessStatus.improving
            else:
                new_status = existing.status

            updated = existing.model_copy(
                update={
                    "count": new_count,
                    "last_seen": now,
                    "status": new_status,
                    "clean_streak": 0,
                }
            )
            self._store[updated.id] = updated
            return updated

        # --- Create new entry ---
        entry_id = str(uuid.uuid4())
        new_entry = MemoryEntry(
            id=entry_id,
            learner_id=learner_id,
            weakness_key=weakness_key,
            skill=skill,
            category=category,
            weakness=weakness,
            count=1,
            mastery=0.0,
            status=WeaknessStatus.active,
            first_seen=now,
            last_seen=now,
        )
        self._store[entry_id] = new_entry
        self._index[index_key] = entry_id
        return new_entry

    def update_mastery(self, entry_id: str, delta: float) -> MemoryEntry | None:
        """Adjust the mastery score of an entry and re-derive its status.

        Mastery is clipped to ``[0.0, 1.0]``. Status thresholds:
        - ``mastery >= 0.85`` → ``resolved``
        - ``mastery >= 0.5``  → ``improving``
        - otherwise           → ``active``

        Args:
            entry_id: Primary key of the ``MemoryEntry`` to update.
            delta: Amount to add to the current mastery (can be negative).

        Returns:
            The updated entry, or ``None`` if *entry_id* does not exist.
        """
        entry = self._store.get(entry_id)
        if entry is None:
            return None

        new_mastery = max(0.0, min(1.0, entry.mastery + delta))

        if new_mastery >= 0.85:
            new_status = WeaknessStatus.resolved
        elif new_mastery >= 0.5:
            new_status = WeaknessStatus.improving
        else:
            new_status = WeaknessStatus.active

        updated = entry.model_copy(
            update={"mastery": new_mastery, "status": new_status}
        )
        self._store[entry_id] = updated
        return updated

    # ------------------------------------------------------------------
    # Read operations
    # ------------------------------------------------------------------

    def get_active_weaknesses(
        self,
        learner_id: str,
        *,
        limit: int = 10,
    ) -> list[MemoryEntry]:
        """Return the learner's actionable (active or improving) weaknesses.

        Results are sorted by ``(count DESC, mastery ASC)`` so the most
        frequent and least-mastered weaknesses appear first.

        Args:
            learner_id: Identifier of the learner.
            limit: Maximum number of entries to return.

        Returns:
            A list of ``MemoryEntry`` objects (at most *limit* items).
        """
        candidates = [
            e
            for e in self._store.values()
            if e.learner_id == learner_id
            and e.status in (WeaknessStatus.active, WeaknessStatus.improving)
        ]
        candidates.sort(key=lambda e: (-e.count, e.mastery))
        return candidates[:limit]

    def iter_all(self, learner_id: str) -> Iterator[MemoryEntry]:
        """Yield every ``MemoryEntry`` for *learner_id*, regardless of status.

        Args:
            learner_id: Identifier of the learner.

        Yields:
            ``MemoryEntry`` objects in insertion order.
        """
        for entry in self._store.values():
            if entry.learner_id == learner_id:
                yield entry

    # ------------------------------------------------------------------
    # Evidence, deletion, retention (mirror PostgresWeaknessMemoryStore)
    # ------------------------------------------------------------------

    def record_observation(
        self,
        learner_id: str,
        weakness_key: str,
        skill: str,
        category: str,
        weakness: str,
        *,
        attempt_id: str,
        quote_or_item_id: str | None = None,
    ) -> MemoryEntry | None:
        """Merge an observation and store its evidence. ``ValueError`` without valid evidence."""
        if not attempt_id or not (quote_or_item_id or "").strip():
            raise ValueError(
                "evidence is required: attempt_id and quote_or_item_id must identify a real learner attempt"
            )
        if self._known_attempts is not None and attempt_id not in self._known_attempts:
            raise ValueError(f"attempt '{attempt_id}' does not exist for this learner")
        if isinstance(self._known_attempts, dict) and quote_or_item_id not in self._known_attempts[attempt_id]:
            raise ValueError("evidence quote does not occur in the learner attempt")
        entry = self.upsert(learner_id, weakness_key, skill, category, weakness)
        if entry is not None:
            self.evidence.append(
                {"entry_id": entry.id, "attempt_id": attempt_id, "quote_or_item_id": quote_or_item_id}
            )
        return entry

    def record_clear_session(self, learner_id: str, skill: str, observed_keys: set[str]) -> list[MemoryEntry]:
        """Record one verified error-free session for *skill*.

        A weakness becomes ``resolved`` only after it is absent from two
        consecutive relevant sessions.  Any observation of it resets the
        streak; the caller must first persist those observations.
        """
        updated: list[MemoryEntry] = []
        for entry in list(self._store.values()):
            if entry.learner_id != learner_id or entry.skill != skill:
                continue
            if entry.weakness_key in observed_keys:
                continue
            streak = entry.clean_streak + 1
            status = WeaknessStatus.resolved if streak >= 2 else entry.status
            changed = entry.model_copy(update={"clean_streak": streak, "status": status})
            self._store[entry.id] = changed
            updated.append(changed)
        return updated

    def delete_entry(self, learner_id: str, entry_id: str) -> bool:
        entry = self._store.get(entry_id)
        if entry is None or entry.learner_id != learner_id:
            return False
        del self._store[entry_id]
        self._index.pop((learner_id, entry.weakness_key), None)
        self._deleted.add((learner_id, entry.weakness_key))
        self.evidence = [e for e in self.evidence if e["entry_id"] != entry_id]
        return True

    def edit_entry(self, learner_id: str, entry_id: str, *, weakness: str) -> MemoryEntry | None:
        """Edit the learner-facing description of one owned memory entry."""
        entry = self._store.get(entry_id)
        text = weakness.strip()
        if entry is None or entry.learner_id != learner_id or not text:
            return None
        updated = entry.model_copy(update={"weakness": text})
        self._store[entry_id] = updated
        return updated

    def list_deleted_keys(self, learner_id: str) -> list[str]:
        return sorted(k for lid, k in self._deleted if lid == learner_id)

    def purge_inactive(self, *, retention_days: int = 365, now: datetime | None = None) -> int:
        cutoff = (now or datetime.utcnow()).timestamp() - retention_days * 86400
        stale = [e for e in self._store.values() if e.last_seen.timestamp() < cutoff]
        for e in stale:
            del self._store[e.id]
            self._index.pop((e.learner_id, e.weakness_key), None)
        return len(stale)
