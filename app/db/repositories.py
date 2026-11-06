"""PostgreSQL repositories used by UC-05 and UC-06.

The repositories deliberately return the Pydantic domain models, keeping SQL
and connection details outside the LangGraph nodes.
"""
from __future__ import annotations

from datetime import date, datetime, timezone
from typing import Iterator
from uuid import uuid4

import psycopg
from psycopg.rows import dict_row

from psycopg.types.string import TextLoader

psycopg.adapters.register_loader("uuid", TextLoader)
from app.agents.uc05_study_planner.models import (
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
from app.agents.uc06_srs.models import NextReviewInfo, SRSCard
from app.agents.uc06_srs.normalize import normalize_word
from app.agents.uc06_srs.sm2 import apply_review
from app.agents.uc06_srs.store import DuplicateCardError


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class PostgresWeaknessMemoryStore:
    """Persistent long-term weakness memory backed by ``memory_entry``."""

    def __init__(self, database_url: str) -> None:
        if not database_url:
            raise ValueError("DATABASE_URL is required for PostgreSQL persistence")
        self._database_url = database_url

    def _connect(self):  # noqa: ANN202
        return psycopg.connect(self._database_url, row_factory=dict_row)

    @staticmethod
    def _entry(row: dict) -> MemoryEntry:
        return MemoryEntry.model_validate(row)

    def upsert(
        self,
        learner_id: str,
        weakness_key: str,
        skill: str,
        category: str,
        weakness: str,
    ) -> MemoryEntry:
        now = _utcnow()
        entry_id = str(uuid4())
        sql = """
            INSERT INTO memory_entry (
                id, learner_id, weakness_key, skill, category, weakness,
                count, mastery, status, first_seen, last_seen
            ) VALUES (%s, %s, %s, %s, %s, %s, 1, 0, 'active', %s, %s)
            ON CONFLICT (learner_id, weakness_key) DO UPDATE SET
                count = memory_entry.count + 1,
                last_seen = EXCLUDED.last_seen,
                status = CASE
                    WHEN memory_entry.count + 1 > 3 AND memory_entry.mastery < 0.4
                        THEN 'active'
                    WHEN memory_entry.count + 1 > 3 AND memory_entry.mastery >= 0.4
                        THEN 'improving'
                    ELSE memory_entry.status
                END
            RETURNING *
        """
        with self._connect() as connection:
            row = connection.execute(
                sql,
                (entry_id, learner_id, weakness_key, skill, category, weakness, now, now),
            ).fetchone()
        return self._entry(row)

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
        return psycopg.connect(self._database_url, row_factory=dict_row)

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
        return psycopg.connect(self._database_url, row_factory=dict_row)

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

    def load_current_plan(self, learner_id: str) -> StudyPlan | None:
        with self._connect() as connection:
            plan = connection.execute(
                """SELECT * FROM study_plan WHERE learner_id = %s
                   AND status IN ('proposed', 'active')
                   ORDER BY version DESC LIMIT 1""",
                (learner_id,),
            ).fetchone()
            if plan is None:
                return None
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
            rationale=plan["rationale"],
            items=[
                PlanItem(
                    item_id=str(item["id"]), week=item["week"], day=item["day"],
                    activity=item["activity"], duration_min=item["duration_min"],
                    targets=targets_by_item.get(str(item["id"]), []),
                ) for item in item_rows
            ],
        )

    def save_plan(self, plan: StudyPlan) -> StudyPlan:
        with self._connect() as connection, connection.transaction():
            # Serialise concurrent saves for the same learner, then retire older plans.
            connection.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", (plan.learner_id,))
            version = connection.execute(
                "SELECT COALESCE(MAX(version), 0) + 1 AS v FROM study_plan WHERE learner_id = %s",
                (plan.learner_id,),
            ).fetchone()["v"]
            connection.execute(
                """UPDATE study_plan SET status = 'superseded'
                   WHERE learner_id = %s AND status IN ('proposed', 'active')""",
                (plan.learner_id,),
            )
            connection.execute(
                """INSERT INTO study_plan (id, learner_id, version, status, rationale, generated_at)
                   VALUES (%s, %s, %s, %s, %s, %s)""",
                (plan.id, plan.learner_id, version, plan.status.value, plan.rationale, plan.generated_at),
            )
            persisted_items: list[PlanItem] = []
            for item in plan.items:
                item_id = item.item_id or str(uuid4())
                connection.execute(
                    """INSERT INTO plan_item (id, plan_id, week, day, activity, duration_min)
                       VALUES (%s, %s, %s, %s, %s, %s)""",
                    (item_id, plan.id, item.week, item.day, item.activity, item.duration_min),
                )
                for target in item.targets:
                    connection.execute(
                        "INSERT INTO plan_item_target (plan_item_id, entry_id) VALUES (%s, %s)",
                        (item_id, target.entry_id),
                    )
                persisted_items.append(item.model_copy(update={"item_id": item_id}))
        return plan.model_copy(update={"items": persisted_items, "version": version})