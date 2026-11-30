"""PostgreSQL repositories used by UC-05 and UC-06.

The repositories deliberately return the Pydantic domain models, keeping SQL
and connection details outside the LangGraph nodes.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from typing import Iterator
from uuid import uuid4

import psycopg
from psycopg.rows import dict_row

from psycopg.types.string import TextLoader

from ielts_agent.modules.study_planner.models import (
    LearnerGoal,
    MemoryEntry,
    PlacementSkillResult,
    PlacementSummary,
    PlanItem,
    PlanItemTarget,
    PlanStatus,
    StudyPlan,
    WeaknessStatus,
)
from ielts_agent.modules.srs.models import NextReviewInfo, SRSCard
from ielts_agent.modules.srs.normalize import normalize_word
from ielts_agent.modules.srs.sm2 import apply_review
from ielts_agent.modules.srs.store import DuplicateCardError


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class PostgresWeaknessMemoryStore:
    """Persistent long-term weakness memory backed by ``memory_entry``.

    Learner rights: entries can be listed (``iter_all``) and deleted (``delete_entry``).
    A deletion leaves a tombstone in ``deleted_memory_key`` so later observations of the same
    weakness are NOT silently re-created. Every new observation must carry evidence that
    points to a real attempt of the same learner (``record_observation``).
    """

    _UPSERT_SQL = """
        INSERT INTO memory_entry (
            id, learner_id, weakness_key, skill, category, weakness,
            count, mastery, status, first_seen, last_seen
        ) VALUES (%s, %s, %s, %s, %s, %s, 1, 0, 'active', %s, %s)
        ON CONFLICT (learner_id, weakness_key) DO UPDATE SET
            count = memory_entry.count + 1,
            last_seen = EXCLUDED.last_seen,
            clean_streak = 0,
            status = CASE
                WHEN memory_entry.count + 1 > 3 AND memory_entry.mastery < 0.4
                    THEN 'active'
                WHEN memory_entry.count + 1 > 3 AND memory_entry.mastery >= 0.4
                    THEN 'improving'
                ELSE memory_entry.status
            END
        RETURNING *
    """

    def __init__(self, database_url: str) -> None:
        if not database_url:
            raise ValueError("DATABASE_URL is required for PostgreSQL persistence")
        self._database_url = database_url

    def _connect(self):  # noqa: ANN202
        connection = psycopg.connect(self._database_url, row_factory=dict_row)
        connection.adapters.register_loader("uuid", TextLoader)
        return connection

    @staticmethod
    def _entry(row: dict) -> MemoryEntry:
        return MemoryEntry.model_validate(row)

    @staticmethod
    def _is_deleted(connection, learner_id: str, weakness_key: str) -> bool:  # noqa: ANN001
        return connection.execute(
            "SELECT 1 FROM deleted_memory_key WHERE learner_id = %s AND weakness_key = %s",
            (learner_id, weakness_key),
        ).fetchone() is not None

    def _upsert(
        self, connection, learner_id: str, weakness_key: str, skill: str, category: str,  # noqa: ANN001
        weakness: str,
    ) -> MemoryEntry | None:
        if self._is_deleted(connection, learner_id, weakness_key):
            return None
        now = _utcnow()
        row = connection.execute(
            self._UPSERT_SQL,
            (str(uuid4()), learner_id, weakness_key, skill, category, weakness, now, now),
        ).fetchone()
        return self._entry(row)

    def upsert(
        self,
        learner_id: str,
        weakness_key: str,
        skill: str,
        category: str,
        weakness: str,
    ) -> MemoryEntry | None:
        """Insert or merge a weakness; ``None`` when the learner deleted this weakness."""
        with self._connect() as connection:
            return self._upsert(connection, learner_id, weakness_key, skill, category, weakness)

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
        """Merge an observation AND store its evidence in one transaction.

        Raises:
            ValueError: no evidence, the attempt does not exist for this learner, or the
                weakness_key is not in the taxonomy. Nothing is written in that case.
        Returns ``None`` when the learner deleted this weakness (nothing is written).
        """
        if not attempt_id or not (quote_or_item_id or "").strip():
            raise ValueError(
                "evidence is required: attempt_id and quote_or_item_id must identify a real learner attempt"
            )
        try:
            with self._connect() as connection:
                owned = connection.execute(
                    "SELECT text_or_transcript FROM attempt WHERE id = %s AND learner_id = %s",
                    (attempt_id, learner_id),
                ).fetchone()
                if owned is None:
                    raise ValueError(f"attempt '{attempt_id}' does not exist for this learner")
                attempt_text = owned["text_or_transcript"] or ""
                if quote_or_item_id not in attempt_text:
                    raise ValueError("evidence quote does not occur in the learner attempt")
                entry = self._upsert(connection, learner_id, weakness_key, skill, category, weakness)
                if entry is None:
                    return None
                connection.execute(
                    """INSERT INTO memory_evidence (id, entry_id, attempt_id, quote_or_item_id, recorded_at)
                       VALUES (%s, %s, %s, %s, %s)""",
                    (str(uuid4()), entry.id, attempt_id, quote_or_item_id, _utcnow()),
                )
                return entry
        except psycopg.errors.DataError as exc:
            raise ValueError(f"invalid identifier: {exc}") from exc
        except psycopg.errors.ForeignKeyViolation as exc:
            raise ValueError(f"unknown weakness_key '{weakness_key}'") from exc

    def delete_entry(self, learner_id: str, entry_id: str) -> bool:
        """Delete one entry of this learner and remember its key. ``False`` if not found."""
        try:
            with self._connect() as connection, connection.transaction():
                row = connection.execute(
                    "SELECT weakness_key FROM memory_entry WHERE id = %s AND learner_id = %s FOR UPDATE",
                    (entry_id, learner_id),
                ).fetchone()
                if row is None:
                    return False
                connection.execute(
                    """INSERT INTO deleted_memory_key (learner_id, weakness_key, deleted_at)
                       VALUES (%s, %s, %s) ON CONFLICT DO NOTHING""",
                    (learner_id, row["weakness_key"], _utcnow()),
                )
                connection.execute("DELETE FROM memory_entry WHERE id = %s", (entry_id,))
                return True
        except psycopg.errors.DataError:
            return False

    def edit_entry(self, learner_id: str, entry_id: str, *, weakness: str) -> MemoryEntry | None:
        """Edit the learner-facing weakness text without changing evidence/history."""
        text = weakness.strip()
        if not text:
            return None
        with self._connect() as connection:
            row = connection.execute(
                """UPDATE memory_entry SET weakness = %s
                   WHERE id = %s AND learner_id = %s RETURNING *""",
                (text, entry_id, learner_id),
            ).fetchone()
        return self._entry(row) if row else None

    def list_deleted_keys(self, learner_id: str) -> list[str]:
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT weakness_key FROM deleted_memory_key WHERE learner_id = %s ORDER BY deleted_at",
                (learner_id,),
            ).fetchall()
        return [r["weakness_key"] for r in rows]

    def purge_inactive(self, *, retention_days: int = 365) -> int:
        """Retention policy: delete entries not seen for *retention_days*. Returns the count.

        No tombstone is written: the weakness may legitimately appear again later.
        Run it from a scheduled job.
        """
        cutoff = _utcnow() - timedelta(days=retention_days)
        with self._connect() as connection:
            rows = connection.execute(
                "DELETE FROM memory_entry WHERE last_seen < %s RETURNING id", (cutoff,)
            ).fetchall()
        return len(rows)

    def update_mastery(self, entry_id: str, delta: float) -> MemoryEntry | None:
        sql = """
            UPDATE memory_entry
            SET mastery = LEAST(1.0, GREATEST(0.0, mastery + %s)),
                status = CASE
                    WHEN LEAST(1.0, GREATEST(0.0, mastery + %s)) >= 0.85 THEN 'resolved'
                    WHEN LEAST(1.0, GREATEST(0.0, mastery + %s)) >= 0.5 THEN 'improving'
                    ELSE 'active'
                END
            WHERE id = %s
            RETURNING *
        """
        with self._connect() as connection:
            row = connection.execute(sql, (delta, delta, delta, entry_id)).fetchone()
        return self._entry(row) if row else None

    def record_clear_session(self, learner_id: str, skill: str, observed_keys: set[str]) -> list[MemoryEntry]:
        """Advance clean-session streaks for one verified skill attempt.

        Two consecutive relevant sessions without a repeated weakness resolve
        it.  The observation upsert resets a repeated weakness to zero before
        this method is invoked.
        """
        with self._connect() as connection:
            rows = connection.execute(
                """UPDATE memory_entry
                   SET clean_streak = clean_streak + 1,
                       status = CASE WHEN clean_streak + 1 >= 2 THEN 'resolved' ELSE status END
                   WHERE learner_id = %s AND skill = %s
                     AND weakness_key <> ALL(%s)
                     AND status IN ('active', 'improving')
                   RETURNING *""",
                (learner_id, skill, list(observed_keys) or ["__no_observation__"]),
            ).fetchall()
        return [self._entry(row) for row in rows]

    def get_active_weaknesses(self, learner_id: str, *, limit: int = 10) -> list[MemoryEntry]:
        sql = """
            SELECT * FROM memory_entry
            WHERE learner_id = %s AND status IN ('active', 'improving')
            ORDER BY count DESC, mastery ASC
            LIMIT %s
        """
        with self._connect() as connection:
            rows = connection.execute(sql, (learner_id, limit)).fetchall()
        return [self._entry(row) for row in rows]

    def iter_all(self, learner_id: str) -> Iterator[MemoryEntry]:
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT * FROM memory_entry WHERE learner_id = %s ORDER BY first_seen", (learner_id,)
            ).fetchall()
        yield from (self._entry(row) for row in rows)

    def add_evidence(
        self, entry_id: str, attempt_id: str | None, quote_or_item_id: str | None
    ) -> None:
        with self._connect() as connection:
            connection.execute(
                """INSERT INTO memory_evidence (id, entry_id, attempt_id, quote_or_item_id, recorded_at)
                   VALUES (%s, %s, %s, %s, %s)""",
                (str(uuid4()), entry_id, attempt_id, quote_or_item_id, _utcnow()),
            )


class PostgresSRSCardStore:
    """Persistent SRS store. A review updates the card and inserts its audit row atomically."""

    def __init__(self, database_url: str) -> None:
        if not database_url:
            raise ValueError("DATABASE_URL is required for PostgreSQL persistence")
        self._database_url = database_url

    def _connect(self):  # noqa: ANN202
        connection = psycopg.connect(self._database_url, row_factory=dict_row)
        connection.adapters.register_loader("uuid", TextLoader)
        return connection

    @staticmethod
    def _card(row: dict) -> SRSCard:
        return SRSCard.model_validate(row)

    def add_card(self, card: SRSCard) -> SRSCard:
        sql = """
            INSERT INTO srs_card (
                id, learner_id, entry_id, word, meaning, collocation, example,
                ease, repetitions, interval_days, due_date, word_key
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (learner_id, word_key) DO NOTHING
            RETURNING *
        """
        with self._connect() as connection:
            row = connection.execute(
                sql,
                (
                    card.id, card.learner_id, card.entry_id, card.word, card.meaning,
                    card.collocation, card.example, card.ease, card.repetitions,
                    card.interval_days, card.due_date, normalize_word(card.word),
                ),
            ).fetchone()
        if row is None:  # unique (learner_id, word_key) already taken
            raise DuplicateCardError(f"'{card.word}' already exists for learner {card.learner_id}")
        return self._card(row)

    def get_card(self, card_id: str) -> SRSCard | None:
        with self._connect() as connection:
            row = connection.execute("SELECT * FROM srs_card WHERE id = %s", (card_id,)).fetchone()
        return self._card(row) if row else None

    def get_all_cards(self, learner_id: str) -> list[SRSCard]:
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT * FROM srs_card WHERE learner_id = %s ORDER BY due_date, word", (learner_id,)
            ).fetchall()
        return [self._card(row) for row in rows]

    def get_due_cards(self, learner_id: str, *, today: date | None = None) -> list[SRSCard]:
        with self._connect() as connection:
            rows = connection.execute(
                """SELECT * FROM srs_card WHERE learner_id = %s AND due_date <= %s
                   ORDER BY due_date, word""",
                (learner_id, today or date.today()),
            ).fetchall()
        return [self._card(row) for row in rows]

    def record_review(
        self, card_id: str, quality: int, *, today: date | None = None
    ) -> SRSCard:
        with self._connect() as connection, connection.transaction():
            row = connection.execute(
                "SELECT * FROM srs_card WHERE id = %s FOR UPDATE", (card_id,)
            ).fetchone()
            if row is None:
                raise KeyError(f"Card '{card_id}' not found")
            before = self._card(row)
            updated = apply_review(before, quality, today=today)
            saved = connection.execute(
                """UPDATE srs_card
                   SET ease = %s, repetitions = %s, interval_days = %s, due_date = %s,
                       updated_at = %s
                   WHERE id = %s RETURNING *""",
                (
                    updated.ease, updated.repetitions, updated.interval_days,
                    updated.due_date, _utcnow(), card_id,
                ),
            ).fetchone()
            connection.execute(
                """INSERT INTO srs_review (
                    id, card_id, learner_id, quality, reviewed_at,
                    ease_before, ease_after, repetitions_before, repetitions_after,
                    interval_before, interval_after, due_date_before, due_date_after
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)""",
                (
                    str(uuid4()), card_id, before.learner_id, quality, _utcnow(),
                    before.ease, updated.ease, before.repetitions, updated.repetitions,
                    before.interval_days, updated.interval_days, before.due_date, updated.due_date,
                ),
            )
        return self._card(saved)

    def get_next_reviews(self, learner_id: str) -> list[NextReviewInfo]:
        return [
            NextReviewInfo(card_id=card.id, word=card.word, next_due=card.due_date,
                           interval_days=card.interval_days)
            for card in self.get_all_cards(learner_id)
        ]


class PostgresStudyPlannerRepository:
    """Loads a UC-05 request from PostgreSQL and persists generated plans."""

    def __init__(self, database_url: str) -> None:
        self._database_url = database_url
        self.memory = PostgresWeaknessMemoryStore(database_url)

    def _connect(self):  # noqa: ANN202
        connection = psycopg.connect(self._database_url, row_factory=dict_row)
        connection.adapters.register_loader("uuid", TextLoader)
        return connection

    def load_goal(self, learner_id: str) -> LearnerGoal:
        with self._connect() as connection:
            row = connection.execute(
                """SELECT target_band, exam_date, hours_per_week, rest_days
                   FROM learner_goal WHERE learner_id = %s
                   ORDER BY updated_at DESC LIMIT 1""",
                (learner_id,),
            ).fetchone()
        if row is None:
            raise LookupError(f"No learner_goal found for learner '{learner_id}'")
        return LearnerGoal.model_validate(row)

    def load_latest_placement(self, learner_id: str) -> PlacementSummary | None:
        with self._connect() as connection:
            result = connection.execute(
                """SELECT * FROM placement_result WHERE learner_id = %s
                   ORDER BY completed_at DESC LIMIT 1""",
                (learner_id,),
            ).fetchone()
            if result is None:
                return None
            skills = connection.execute(
                "SELECT skill, band_estimate, band_low, band_high, confidence "
                "FROM placement_skill_result WHERE placement_result_id = %s",
                (result["id"],),
            ).fetchall()
        return PlacementSummary(
            overall_estimate=result["overall_estimate"],
            recommended_focus=result["recommended_focus"],
            skill_results=[PlacementSkillResult.model_validate(row) for row in skills],
        )

    def _plan_from_row(self, connection, plan: dict) -> StudyPlan:  # noqa: ANN001
        item_rows = connection.execute(
            "SELECT * FROM plan_item WHERE plan_id = %s ORDER BY week, day", (plan["id"],)
        ).fetchall()
        targets = connection.execute(
            """SELECT pit.plan_item_id, pit.entry_id FROM plan_item_target pit
               JOIN plan_item pi ON pi.id = pit.plan_item_id WHERE pi.plan_id = %s""",
            (plan["id"],),
        ).fetchall()
        targets_by_item: dict[str, list[PlanItemTarget]] = {}
        for target in targets:
            targets_by_item.setdefault(str(target["plan_item_id"]), []).append(
                PlanItemTarget(entry_id=str(target["entry_id"]))
            )
        return StudyPlan(
            id=str(plan["id"]), learner_id=str(plan["learner_id"]), version=plan["version"],
            status=PlanStatus(plan["status"]), generated_at=plan["generated_at"],
            rationale=plan["rationale"], reject_reason=plan.get("reject_reason"),
            review_thread_id=plan.get("review_thread_id"),
            items=[
                PlanItem(
                    item_id=str(item["id"]), week=item["week"], day=item["day"],
                    activity=item["activity"], duration_min=item["duration_min"],
                    skill=item.get("skill"),
                    targets=targets_by_item.get(str(item["id"]), []),
                ) for item in item_rows
            ],
        )

    def load_current_plan(self, learner_id: str) -> StudyPlan | None:
        """The plan in force: the ACTIVE plan, else the newest pending (proposed) one."""
        with self._connect() as connection:
            plan = connection.execute(
                """SELECT * FROM study_plan WHERE learner_id = %s
                   AND status IN ('proposed', 'active')
                   ORDER BY (status = 'active') DESC, version DESC LIMIT 1""",
                (learner_id,),
            ).fetchone()
            return self._plan_from_row(connection, plan) if plan else None

    def list_pending_plans(self, learner_id: str) -> list[StudyPlan]:
        """Proposals still waiting for the learner's decision (newest first)."""
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT * FROM study_plan WHERE learner_id = %s AND status = 'proposed' ORDER BY version DESC",
                (learner_id,),
            ).fetchall()
            return [self._plan_from_row(connection, row) for row in rows]

    def set_review_thread(self, plan_id: str, thread_id: str) -> None:
        """Remember which LangGraph thread is waiting on this proposal (for the UI)."""
        with self._connect() as connection:
            connection.execute(
                "UPDATE study_plan SET review_thread_id = %s WHERE id = %s", (thread_id, plan_id)
            )

    def get_plan(self, plan_id: str) -> StudyPlan | None:
        try:
            with self._connect() as connection:
                plan = connection.execute(
                    "SELECT * FROM study_plan WHERE id = %s", (plan_id,)
                ).fetchone()
                return self._plan_from_row(connection, plan) if plan else None
        except psycopg.errors.DataError:
            return None

    def save_plan(self, plan: StudyPlan) -> StudyPlan:
        """Store *plan* as a new PROPOSAL. The learner's active plan is left untouched.

        Older unconfirmed proposals are superseded. Use ``accept_plan`` / ``reject_plan``.
        """
        with self._connect() as connection, connection.transaction():
            connection.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", (plan.learner_id,))
            version = connection.execute(
                "SELECT COALESCE(MAX(version), 0) + 1 AS v FROM study_plan WHERE learner_id = %s",
                (plan.learner_id,),
            ).fetchone()["v"]
            connection.execute(
                "UPDATE study_plan SET status = 'superseded' WHERE learner_id = %s AND status = 'proposed'",
                (plan.learner_id,),
            )
            connection.execute(
                """INSERT INTO study_plan (id, learner_id, version, status, rationale, generated_at)
                   VALUES (%s, %s, %s, 'proposed', %s, %s)""",
                (plan.id, plan.learner_id, version, plan.rationale, plan.generated_at),
            )
            persisted_items: list[PlanItem] = []
            for item in plan.items:
                item_id = item.item_id or str(uuid4())
                connection.execute(
                    """INSERT INTO plan_item (id, plan_id, week, day, activity, duration_min, skill)
                       VALUES (%s, %s, %s, %s, %s, %s, %s)""",
                    (item_id, plan.id, item.week, item.day, item.activity, item.duration_min, item.skill),
                )
                for target in item.targets:
                    connection.execute(
                        "INSERT INTO plan_item_target (plan_item_id, entry_id) VALUES (%s, %s)",
                        (item_id, target.entry_id),
                    )
                persisted_items.append(item.model_copy(update={"item_id": item_id}))
        return plan.model_copy(
            update={"items": persisted_items, "version": version, "status": PlanStatus.proposed}
        )

    def accept_plan(self, plan_id: str) -> StudyPlan:
        """Make a proposed plan ACTIVE and supersede the learner's previous active plan.

        Raises LookupError (unknown plan) or ValueError (plan is not 'proposed').
        """
        with self._connect() as connection, connection.transaction():
            head = connection.execute(
                "SELECT learner_id FROM study_plan WHERE id = %s", (plan_id,)
            ).fetchone()
            if head is None:
                raise LookupError(f"Plan '{plan_id}' not found")
            connection.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", (str(head["learner_id"]),))
            plan = connection.execute(
                "SELECT * FROM study_plan WHERE id = %s FOR UPDATE", (plan_id,)
            ).fetchone()
            if plan["status"] != "proposed":
                raise ValueError(f"Plan is '{plan['status']}'; only a proposed plan can be accepted")
            connection.execute(
                "UPDATE study_plan SET status = 'superseded' WHERE learner_id = %s AND status = 'active'",
                (plan["learner_id"],),
            )
            plan = connection.execute(
                "UPDATE study_plan SET status = 'active' WHERE id = %s RETURNING *", (plan_id,)
            ).fetchone()
            return self._plan_from_row(connection, plan)

    def reject_plan(self, plan_id: str, reason: str) -> StudyPlan:
        """Reject a proposed plan and record why. The learner's active plan is kept.

        Raises LookupError (unknown plan) or ValueError (empty reason / not 'proposed').
        """
        reason = (reason or "").strip()
        if not reason:
            raise ValueError("A reason is required to reject a plan")
        with self._connect() as connection, connection.transaction():
            plan = connection.execute(
                "SELECT * FROM study_plan WHERE id = %s FOR UPDATE", (plan_id,)
            ).fetchone()
            if plan is None:
                raise LookupError(f"Plan '{plan_id}' not found")
            if plan["status"] != "proposed":
                raise ValueError(f"Plan is '{plan['status']}'; only a proposed plan can be rejected")
            plan = connection.execute(
                "UPDATE study_plan SET status = 'rejected', reject_reason = %s WHERE id = %s RETURNING *",
                (reason, plan_id),
            ).fetchone()
            return self._plan_from_row(connection, plan)
