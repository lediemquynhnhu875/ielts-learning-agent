"""In-memory UC-05 test double.

Production code uses ``app.db.repositories.PostgresWeaknessMemoryStore``.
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

    def __init__(self) -> None:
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
    ) -> MemoryEntry:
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
            The created or updated ``MemoryEntry``.
        """
        index_key = (learner_id, weakness_key)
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
