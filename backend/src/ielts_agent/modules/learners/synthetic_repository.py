"""Read-only access to the imported synthetic dataset (schema ``synthetic_demo``).

The data comes from ``scripts/import_synthetic.py``: simulated learners and generated answers
with deliberately injected errors. It is never a gold label (topic rule 1.5.3): the band a
script aimed for and the band an independent model estimated are both shown as estimates.
"""

from __future__ import annotations

from collections import Counter
from decimal import Decimal
from typing import Any

import psycopg

from ielts_agent.modules.exercise_bank.repository import Bank, BankNotInitializedError


class SyntheticDataUnavailable(RuntimeError):
    """Schema ``synthetic_demo`` has not been imported on this database."""


# Writing profile dimension -> criterion code; band_validation key -> criterion code.
_PROFILE_KEYS = {"task_response": "TR", "coherence": "CC", "lexical_resource": "LR", "grammar": "GRA"}
_MODEL_KEYS = {"task_achievement": "TR", "coherence_cohesion": "CC", "lexical_resource": "LR",
               "grammatical_range_accuracy": "GRA"}
_CRITERION_NAMES = {
    "TA": "Task Achievement", "TR": "Task Response", "CC": "Coherence and Cohesion",
    "LR": "Lexical Resource", "GRA": "Grammatical Range and Accuracy", "FC": "Fluency and Coherence",
}
# Error code area -> criterion code (WRI.LEX.COLLOCATION -> LR).
_AREA_CRITERION = {"TR": "TR", "TA": "TR", "CC": "CC", "LEX": "LR", "GRA": "GRA", "FC": "FC"}
DISPUTE_BANDS = 1.0


def _number(value):
    return float(value) if isinstance(value, (Decimal, int, float)) else None


def _iso(value):
    return value.isoformat() if hasattr(value, "isoformat") else value


def criterion_of(code: str) -> str | None:
    """``WRI.LEX.COLLOCATION`` -> ``LR``; unknown areas map to ``None``."""
    parts = (code or "").split(".")
    return _AREA_CRITERION.get(parts[1]) if len(parts) >= 3 else None


def _criterion_label(code: str, task_type: str | None) -> tuple[str, str]:
    # Task 1 is scored on Task Achievement; the dataset stores both tasks under one key.
    shown = "TA" if code == "TR" and task_type == "task1" else code
    return shown, _CRITERION_NAMES[shown]


def _text_and_parts(row: dict) -> tuple[str, list[dict]]:
    raw = row.get("raw") or {}
    parts = [{"id": str(p.get("id", "")), "text": str(p.get("text", ""))}
             for p in raw.get("answers") or [] if isinstance(p, dict)]
    text = row.get("answer_text") or raw.get("text") or "\n".join(p["text"] for p in parts)
    return text, parts


def _errors(row: dict) -> list[dict]:
    return [{"code": e.get("code", ""), "snippet": e.get("snippet") or "", "part_id": e.get("id"),
             "verified": e.get("verified", True) is not False, "criterion": criterion_of(e.get("code", ""))}
            for e in row.get("errors") or [] if isinstance(e, dict)]


def _validation(row: dict) -> dict:
    return (row.get("metrics") or {}).get("band_validation") or {}


def summarize_answer(row: dict) -> dict:
    validation = _validation(row)
    metrics = row.get("metrics") or {}
    words = metrics.get("words")
    word_count = words if isinstance(words, int) else sum(words.values()) if isinstance(words, dict) else None
    status = validation.get("status")
    return {
        "answer_id": row["answer_id"],
        "skill": row.get("skill"),
        "task_type": row.get("task_type"),
        "task_subtype": row.get("task_subtype"),
        "task_id": row.get("task_id"),
        "learner_id": row.get("learner_id"),
        "target_band": _number(row.get("target_band")),
        "estimated_band": _number(validation.get("estimated_band")),
        "band_drift": _number(validation.get("band_drift")),
        "validation_status": status,
        "review_required": status == "drift_exceeded_review",
        "word_count": word_count,
        "error_count": len(row.get("errors") or []),
        "split": row.get("split"),
    }


def answer_detail(row: dict) -> dict:
    """Full view of one answer: text, injected errors and per-criterion bands of both sources."""
    validation = _validation(row)
    profile = row.get("profile_dimensions") if isinstance(row.get("profile_dimensions"), dict) else {}
    model = validation.get("criteria") or {}
    rationale = validation.get("rationale") or {}
    errors = _errors(row)
    criteria = []
    if row.get("skill") == "writing":
        by_code = {code: key for key, code in _MODEL_KEYS.items()}
        for key, code in _PROFILE_KEYS.items():
            shown, name = _criterion_label(code, row.get("task_type"))
            profile_band, model_band = _number(profile.get(key)), _number(model.get(by_code[code]))
            criteria.append({
                "code": shown, "name": name, "profile_band": profile_band, "model_band": model_band,
                "model_rationale": rationale.get(by_code[code], ""),
                "disputed": profile_band is not None and model_band is not None
                and abs(profile_band - model_band) >= DISPUTE_BANDS,
                "evidence": [e["snippet"] for e in errors if e["criterion"] == code and e["snippet"]][:3],
            })
    text, parts = _text_and_parts(row)
    return {
        **summarize_answer(row),
        "text": text,
        "parts": parts,
        "errors": errors,
        "criteria": criteria,
        "max_band_drift": _number(validation.get("max_band_drift")),
        "evaluator_model": validation.get("evaluator_model"),
        "generator_model": row.get("model"),
        "learner_profile": row.get("learner_profile") or {},
    }


def summarize_errors(rows: list[dict]) -> list[dict]:
    """Group errors over a learner's answers: count per code, first snippet as an example."""
    counts: Counter = Counter()
    first: dict[str, dict] = {}
    for row in rows:
        for error in _errors(row):
            if not error["verified"]:
                continue
            counts[error["code"]] += 1
            if error["code"] not in first and error["snippet"]:
                first[error["code"]] = {"answer_id": row["answer_id"], "snippet": error["snippet"]}
    return [{"code": code, "skill": "speaking" if code.startswith("SPE.") else "writing",
             "criterion": criterion_of(code), "count": count, "example": first.get(code)}
            for code, count in sorted(counts.items(), key=lambda item: (-item[1], item[0]))]


# Weekday indexes 0 = Sunday ... 6 = Saturday. The dataset stores only how many rest days a learner
# takes; until the learner picks days in Settings, rest falls on the weekend first.
_DEFAULT_REST_ORDER = [0, 6, 5, 4, 3, 2, 1]


def rest_weekdays(row: dict) -> list[int]:
    chosen = (row.get("raw") or {}).get("rest_weekdays")
    if isinstance(chosen, list) and all(isinstance(day, int) and 0 <= day <= 6 for day in chosen):
        return sorted(set(chosen))
    count = row.get("rest_days")
    count = count if isinstance(count, int) and 0 <= count <= 6 else 0
    return sorted(_DEFAULT_REST_ORDER[:count])


def learner_view(row: dict) -> dict:
    bands = {skill: _number(band) for skill, band in (row.get("bands") or {}).items()}
    return {
        "learner_id": row["learner_id"],
        "is_synthetic": row.get("is_synthetic") is not False,
        "native_language": row.get("native_language"),
        "age": row.get("age"),
        "years_english": _number(row.get("years_english")),
        "overall_band": _number(row.get("overall_band")),
        "bands": bands,
        "target_band": _number(row.get("target_band")),
        "hours_per_week": _number(row.get("hours_per_week")),
        "rest_days": row.get("rest_days"),
        "rest_weekdays": rest_weekdays(row),
        "exam_date": _iso(row.get("exam_date")),
        "joined_at": _iso(row.get("joined_at")),
        "placement_at": _iso(row.get("placement_at")),
        "weaknesses": list(row.get("weaknesses") or []),
        "profile_dimensions": {key: _number(value) for key, value in (row.get("profile_dimensions") or {}).items()},
    }


def attempt_view(raw: dict) -> dict:
    """One generation attempt: validator verdict, cost and the reasons it was rejected."""
    return {
        "attempt": raw.get("attempt"),
        "status": raw.get("status"),
        "model": raw.get("model"),
        "latency_s": _number(raw.get("latency_s")),
        "tokens_in": raw.get("tokens_in"),
        "tokens_out": raw.get("tokens_out"),
        "errors": [str(e) for e in raw.get("errors") or []],
    }


def generation_view(answer: dict, cell: dict | None, attempts: list[dict]) -> dict:
    cell = cell or {}
    return {
        "job_id": answer.get("job_id"),
        "cell_id": answer.get("cell_id"),
        "intended_band": _number(cell.get("intended_band")),
        "learner_profile_mode": cell.get("learner_profile_mode"),
        "persona": cell.get("persona") or answer.get("learner_profile") or {},
        "plan": answer.get("plan") or cell.get("plan") or {},
        "target_words": cell.get("target_words"),
        "attempts": [attempt_view(a) for a in attempts],
    }


def disagreement_stats(rows: list[dict]) -> list[dict]:
    """Per Writing criterion: share of answers whose script band and model band differ by one band or more."""
    totals: Counter = Counter()
    split: Counter = Counter()
    for row in rows:
        for criterion in answer_detail(row)["criteria"]:
            if criterion["profile_band"] is None or criterion["model_band"] is None:
                continue
            key = "TR" if criterion["code"] == "TA" else criterion["code"]
            totals[key] += 1
            split[key] += criterion["disputed"]
    return [{"skill": "writing", "criterion": code, "cases": totals[code], "disputed": split[code],
             "rate": round(split[code] / totals[code], 4) if totals[code] else 0.0}
            for code in ("TR", "CC", "LR", "GRA") if totals[code]]


_REJECTION_RULES = [
    ("too_long", ("above the limit",)),
    ("too_short", ("minimum is", "target about")),
    ("missing_planned_errors", ("planned errors missing", "planned structural weakness")),
    ("sentence_length", ("average sentence length", "maximum sentence length")),
    ("long_words", ("long-word ratio",)),
    ("vietnamese_text", ("Vietnamese characters",)),
    ("off_task", ("talks about the writing instructions", "mentions band/IELTS")),
]


def rejection_reason(message: str) -> str:
    """Group a validator message into a stable category code (``other`` when unknown)."""
    return next((code for code, needles in _REJECTION_RULES if any(n in message for n in needles)), "other")


def generation_stats(jobs: list[dict], attempts: list[dict]) -> dict:
    """Generation pipeline: how often the validator accepted an answer on the first try, retries and cost."""
    final_ok = [j for j in jobs if j.get("status") == "ok"]
    first_ok = [j for j in final_ok if j.get("attempt") == 1]
    by_attempts = Counter(j.get("attempt") for j in jobs)
    latencies = [_number(a.get("latency_s")) for a in attempts if _number(a.get("latency_s")) is not None]
    reasons: Counter = Counter()
    for attempt in attempts:
        for error in attempt.get("errors") or []:
            reasons[rejection_reason(str(error))] += 1
    return {
        "jobs": len(jobs),
        "jobs_ok": len(final_ok),
        "jobs_invalid": len(jobs) - len(final_ok),
        "attempts": len(attempts),
        "attempts_ok": sum(1 for a in attempts if a.get("status") == "ok"),
        "first_pass_rate": round(len(first_ok) / len(jobs), 4) if jobs else 0.0,
        "attempts_per_job": [{"attempts": k, "jobs": by_attempts[k]} for k in sorted(k for k in by_attempts if k is not None)],
        "avg_latency_s": round(sum(latencies) / len(latencies), 1) if latencies else None,
        "tokens_in": sum(a.get("tokens_in") or 0 for a in attempts),
        "tokens_out": sum(a.get("tokens_out") or 0 for a in attempts),
        "models": sorted({a.get("model") for a in attempts if a.get("model")}),
        "rejections": [{"reason": r, "count": c} for r, c in reasons.most_common()],
    }


_ANSWER_COLUMNS = """answer_id, skill, task_type, task_subtype, task_id, learner_id, target_band, split, model,
    metrics, errors, profile_dimensions, learner_profile, answer_text, raw, job_id, cell_id, plan"""


class SyntheticStore:
    def __init__(self, bank: Bank):
        self.bank = bank

    def _query(self, sql: str, params: tuple = ()) -> list[dict]:
        try:
            with self.bank._connection() as connection:
                return connection.execute(sql, params).fetchall()
        except (psycopg.errors.UndefinedTable, BankNotInitializedError):
            raise SyntheticDataUnavailable("synthetic_demo has not been imported") from None

    def list_learners(self, limit: int, offset: int, *, with_answers: bool | None = None, q: str | None = None) -> dict:
        having = {True: "HAVING count(a.answer_id) > 0", False: "HAVING count(a.answer_id) = 0", None: ""}[with_answers]
        rows = self._query(
            f"""SELECT l.*, count(a.answer_id) AS answer_count,
                      count(a.answer_id) FILTER (WHERE a.metrics->'band_validation'->>'status' = 'drift_exceeded_review') AS review_count,
                      count(*) OVER () AS total
               FROM synthetic_demo.learners l
               LEFT JOIN synthetic_demo.answers a ON a.learner_id = l.learner_id
               WHERE (%s::text IS NULL OR l.learner_id ILIKE '%%' || %s || '%%')
               GROUP BY l.learner_id
               {having}
               ORDER BY count(a.answer_id) DESC, l.learner_id
               LIMIT %s OFFSET %s""", (q, q, limit, offset))
        return {"total": rows[0]["total"] if rows else 0,
                "items": [{**learner_view(r), "answer_count": r["answer_count"], "review_count": r["review_count"]}
                          for r in rows]}

    def get_learner(self, learner_id: str) -> dict | None:
        rows = self._query("SELECT * FROM synthetic_demo.learners WHERE learner_id = %s", (learner_id,))
        if not rows:
            return None
        answers = self._query(f"SELECT {_ANSWER_COLUMNS} FROM synthetic_demo.answers WHERE learner_id = %s ORDER BY answer_id",
                              (learner_id,))
        return {**learner_view(rows[0]), "answers": [summarize_answer(a) for a in answers],
                "error_summary": summarize_errors(answers)}

    def update_profile(self, learner_id: str, *, target_band: float, exam_date, hours_per_week: float,
                       rest_weekdays: list[int]) -> dict | None:
        """Settings write-back: goal, exam date and schedule. ``rest_days`` keeps the dataset's count."""
        days = sorted(set(rest_weekdays))
        try:
            with self.bank._connection() as connection:
                row = connection.execute(
                    """UPDATE synthetic_demo.learners
                       SET target_band = %s, exam_date = %s, hours_per_week = %s, rest_days = %s,
                           raw = jsonb_set(raw, '{rest_weekdays}', to_jsonb(%s::int[]))
                       WHERE learner_id = %s RETURNING learner_id""",
                    (target_band, exam_date, hours_per_week, len(days), days, learner_id)).fetchone()
        except (psycopg.errors.UndefinedTable, BankNotInitializedError):
            raise SyntheticDataUnavailable("synthetic_demo has not been imported") from None
        return self.get_learner(learner_id) if row else None

    def list_answers(self, *, skill: str | None, learner_id: str | None, review: bool | None, limit: int, offset: int) -> dict:
        where, params = [], []
        if skill:
            where.append("skill = %s"); params.append(skill)
        if learner_id:
            where.append("learner_id = %s"); params.append(learner_id)
        if review is not None:
            where.append("(metrics->'band_validation'->>'status' = 'drift_exceeded_review') = %s"); params.append(review)
        clause = f"WHERE {' AND '.join(where)}" if where else ""
        rows = self._query(
            f"SELECT {_ANSWER_COLUMNS}, count(*) OVER () AS total FROM synthetic_demo.answers {clause} "
            "ORDER BY answer_id LIMIT %s OFFSET %s", (*params, limit, offset))
        return {"total": rows[0]["total"] if rows else 0, "items": [summarize_answer(r) for r in rows]}

    def get_answer(self, answer_id: int) -> dict | None:
        rows = self._query(f"SELECT {_ANSWER_COLUMNS} FROM synthetic_demo.answers WHERE answer_id = %s", (answer_id,))
        if not rows:
            return None
        answer = rows[0]
        cells = self._query("SELECT * FROM synthetic_demo.grid_cells WHERE cell_id = %s", (answer.get("cell_id"),))
        attempts = self._query("SELECT raw FROM synthetic_demo.gen_job_attempts WHERE job_id = %s ORDER BY attempt",
                               (answer.get("job_id"),))
        return {**answer_detail(answer),
                "generation": generation_view(answer, cells[0] if cells else None, [a["raw"] for a in attempts])}

    def stats(self) -> dict:
        """Dataset overview for the teacher: learners, answers, criterion disagreement and generation cost."""
        learners = self._query(
            """SELECT overall_band, count(*) AS n,
                      count(*) FILTER (WHERE EXISTS (SELECT 1 FROM synthetic_demo.answers a WHERE a.learner_id = l.learner_id)) AS with_answers
               FROM synthetic_demo.learners l GROUP BY overall_band ORDER BY overall_band""")
        answers = self._query(f"SELECT {_ANSWER_COLUMNS} FROM synthetic_demo.answers ORDER BY answer_id")
        jobs = self._query("SELECT job_id, attempt, status FROM synthetic_demo.gen_jobs")
        attempts = [row["raw"] for row in self._query("SELECT raw FROM synthetic_demo.gen_job_attempts")]
        summaries = [summarize_answer(a) for a in answers]
        return {
            "learners": {
                "total": sum(r["n"] for r in learners),
                "with_answers": sum(r["with_answers"] for r in learners),
                "by_overall_band": [{"band": _number(r["overall_band"]), "learners": r["n"]} for r in learners],
            },
            "answers": {
                "total": len(summaries),
                "writing": sum(1 for a in summaries if a["skill"] == "writing"),
                "speaking": sum(1 for a in summaries if a["skill"] == "speaking"),
                "review": sum(1 for a in summaries if a["review_required"]),
                # Ngưỡng lệch band model so với kịch bản mà bộ sinh dùng để đánh dấu cần giáo viên duyệt.
                "review_drift_threshold": max((d for a in answers
                                               if (d := _number(_validation(a).get("max_band_drift"))) is not None), default=None),
                "errors": sum(a["error_count"] for a in summaries),
            },
            "disagreement": disagreement_stats([a for a in answers if a.get("skill") == "writing"]),
            "generation": generation_stats(jobs, attempts),
        }
