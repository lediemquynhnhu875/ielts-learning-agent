"""Local PostgreSQL-backed API for the Next.js StudyFlow screen.

Run from the repository root with ``python -m ielts_agent.modules.study_planner.study_api``. It binds only to
loopback and uses the same ``DATABASE_URL`` as the PostgreSQL agent repositories.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import hmac
import json
import logging
import os
import secrets
import time
import uuid
from datetime import date, timedelta
from http.cookies import SimpleCookie
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib.parse import parse_qs, urlparse

import psycopg
from psycopg.rows import dict_row

from ielts_agent.modules.study_planner.agent import StudyPlannerAgent
from ielts_agent.modules.study_planner.context import fit_context
from ielts_agent.modules.srs.agent import SRSAgent
from ielts_agent.modules.srs.models import CardGenerationRequest
from ielts_agent.modules.srs.tools import SRSTools
from ielts_agent.infrastructure.llm.config import Settings
from ielts_agent.infrastructure.llm.json_utils import extract_json
from ielts_agent.infrastructure.llm.llm import LLMClient
from ielts_agent.modules.study_planner.db.repositories import PostgresSRSCardStore, PostgresStudyPlannerRepository

logger = logging.getLogger(__name__)


class StudyRuntime:
    def __init__(self) -> None:
        self.settings = Settings.from_env()
        if not self.settings.database_url:
            raise ValueError("DATABASE_URL is required; point it at the imported PostgreSQL database")
        self.database_url = self.settings.database_url
        configured_secret = os.getenv("STUDY_SESSION_SECRET")
        if configured_secret:
            self.session_secret = configured_secret.encode("utf-8")
        else:
            self.session_secret = secrets.token_bytes(32)
            logger.warning("STUDY_SESSION_SECRET is unset; demo sessions expire when this API process restarts")
        self.repo = PostgresStudyPlannerRepository(self.database_url)
        self.cards = PostgresSRSCardStore(self.database_url)
        self.planner = StudyPlannerAgent(self.settings, repository=self.repo)
        self.workflow = self.planner.create_approval_workflow()
        # Let the agent construct its configured Postgres checkpointer as well as
        # its Postgres card store. Injecting a store selects the in-memory test path.
        self.srs = SRSAgent(self.settings)
        self.cards = self.srs.store
        self.llm = LLMClient(self.settings)

    @staticmethod
    def _password_hash(password: str, salt: bytes | None = None) -> str:
        salt = salt or secrets.token_bytes(16)
        digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 310_000)
        return f"{base64.urlsafe_b64encode(salt).decode()}${base64.urlsafe_b64encode(digest).decode()}"

    @staticmethod
    def _password_matches(password: str, stored: str) -> bool:
        try:
            salt_text, digest_text = stored.split("$", 1)
            salt = base64.urlsafe_b64decode(salt_text.encode())
            expected = base64.urlsafe_b64decode(digest_text.encode())
        except (ValueError, TypeError):
            return False
        actual = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 310_000)
        return hmac.compare_digest(actual, expected)

    @staticmethod
    def _b64(value: bytes) -> str:
        return base64.urlsafe_b64encode(value).decode("ascii").rstrip("=")

    def issue_session(self, account_id: str) -> str:
        payload = self._b64(json.dumps({"account_id": account_id, "exp": int(time.time()) + 60 * 60 * 24 * 14},
                                       separators=(",", ":")).encode())
        signature = self._b64(hmac.new(self.session_secret, payload.encode("ascii"), hashlib.sha256).digest())
        return f"{payload}.{signature}"

    def session_user(self, cookie_header: str | None) -> dict[str, Any] | None:
        cookies = SimpleCookie()
        try:
            cookies.load(cookie_header or "")
            token = cookies.get("study_session").value if cookies.get("study_session") else ""
            payload, signature = token.split(".", 1)
            expected = self._b64(hmac.new(self.session_secret, payload.encode("ascii"), hashlib.sha256).digest())
            if not hmac.compare_digest(signature, expected):
                return None
            decoded = base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4))
            claims = json.loads(decoded)
            if int(claims.get("exp", 0)) < int(time.time()):
                return None
            account_id = claims["account_id"]
        except (ValueError, TypeError, KeyError, json.JSONDecodeError):
            return None
        with self.connect() as connection:
            row = connection.execute(
                """SELECT da.id::text AS id, da.email, da.display_name,
                          l.id::text AS learner_id, l.external_ref,
                          (SELECT count(*) FROM attempt a WHERE a.learner_id = l.id) AS attempt_count,
                          (SELECT count(*) FROM memory_entry m WHERE m.learner_id = l.id) AS memory_count
                   FROM demo_account da JOIN learner l ON l.id = da.learner_id WHERE da.id = %s""",
                (account_id,),
            ).fetchone()
        return dict(row) if row else None

    def signup(self, email: str, password: str, display_name: str) -> tuple[dict[str, Any], str]:
        email = email.strip().casefold()
        display_name = display_name.strip()
        if "@" not in email or len(email) > 254:
            raise ValueError("Enter a valid email address.")
        if len(password) < 8:
            raise ValueError("Password must contain at least 8 characters.")
        if not display_name or len(display_name) > 100:
            raise ValueError("Display name must contain 1 to 100 characters.")
        account_id = str(uuid.uuid4())
        learner_id = str(uuid.uuid4())
        external_ref = f"NEW-{learner_id[:8].upper()}"
        try:
            with self.connect() as connection:
                # Fresh signups have no imported history. The preloaded eval
                # account is seeded separately and remains attached to its data.
                connection.execute(
                    "INSERT INTO learner (id, external_ref) VALUES (%s, %s)",
                    (learner_id, external_ref),
                )
                connection.execute(
                    """INSERT INTO learner_goal
                       (id, learner_id, target_band, exam_date, hours_per_week, rest_days)
                       VALUES (%s, %s, 6.5, %s, 7, '{}')""",
                    (str(uuid.uuid4()), learner_id, date.today() + timedelta(days=90)),
                )
                connection.execute(
                    "INSERT INTO demo_account (id, email, display_name, password_hash, learner_id) "
                    "VALUES (%s, %s, %s, %s, %s)",
                    (account_id, email, display_name, self._password_hash(password), learner_id),
                )
        except psycopg.errors.UniqueViolation as exc:
            raise ValueError("This email already has an account.") from exc
        token = self.issue_session(account_id)
        user = self.session_user(f"study_session={token}")
        if user is None:
            raise RuntimeError("Could not load the newly created learner.")
        return user, token

    def login(self, email: str, password: str) -> tuple[dict[str, Any], str]:
        with self.connect() as connection:
            row = connection.execute(
                "SELECT id::text AS id, password_hash FROM demo_account WHERE email = %s",
                (email.strip().casefold(),),
            ).fetchone()
        if row is None or not self._password_matches(password, row["password_hash"]):
            raise PermissionError("Email hoặc mật khẩu chưa đúng.")
        token = self.issue_session(row["id"])
        user = self.session_user(f"study_session={token}")
        if user is None:
            raise RuntimeError("Không tải được phiên đăng nhập vừa tạo.")
        return user, token

    def connect(self):  # noqa: ANN202
        return psycopg.connect(self.database_url, row_factory=dict_row)

    def learners(self) -> list[dict[str, Any]]:
        with self.connect() as connection:
            rows = connection.execute(
                """SELECT l.id::text AS id, l.external_ref,
                          g.target_band, g.exam_date, g.hours_per_week,
                          (SELECT count(*) FROM attempt a WHERE a.learner_id = l.id) AS attempt_count,
                          (SELECT count(*) FROM memory_entry m WHERE m.learner_id = l.id) AS memory_count
                   FROM learner l
                   LEFT JOIN LATERAL (
                     SELECT target_band, exam_date, hours_per_week
                     FROM learner_goal WHERE learner_id = l.id
                     ORDER BY updated_at DESC LIMIT 1
                   ) g ON true
                   ORDER BY l.external_ref NULLS LAST, l.id"""
            ).fetchall()
        return [{**row, "target_band": float(row["target_band"]) if row["target_band"] is not None else None,
                 "exam_date": str(row["exam_date"]) if row["exam_date"] else None,
                 "hours_per_week": float(row["hours_per_week"]) if row["hours_per_week"] is not None else None,
                 "attempt_count": int(row["attempt_count"]), "memory_count": int(row["memory_count"])} for row in rows]

    def dashboard(self, learner_id: str) -> dict[str, Any]:
        goal = self.repo.load_goal(learner_id)
        entries = list(self.repo.memory.iter_all(learner_id))
        memory = [{**entry.model_dump(mode="json"), "key": entry.weakness_key,
                   "mastery": float(entry.mastery), "status": entry.status.value} for entry in entries]
        memory_by_id = {entry.id: entry for entry in entries}
        with self.connect() as connection:
            evidence_rows = connection.execute(
                """SELECT me.entry_id::text AS entry_id, me.attempt_id::text AS attempt_id,
                          me.quote_or_item_id, me.recorded_at
                   FROM memory_evidence me JOIN memory_entry m ON m.id = me.entry_id
                   WHERE m.learner_id = %s ORDER BY me.recorded_at""", (learner_id,),
            ).fetchall()
            plans_rows = connection.execute(
                "SELECT * FROM study_plan WHERE learner_id = %s ORDER BY version DESC", (learner_id,),
            ).fetchall()
            attempts_rows = connection.execute(
                """SELECT a.id::text AS id, a.skill, a.text_or_transcript AS text,
                          a.submitted_at, ci.source_ref, ci.title
                   FROM attempt a LEFT JOIN content_item ci ON ci.id = a.item_id
                   WHERE a.learner_id = %s ORDER BY a.submitted_at DESC""", (learner_id,),
            ).fetchall()
            annotation_rows = connection.execute(
                """SELECT eo.attempt_id::text AS attempt_id, eo.weakness_key AS key,
                          eo.quote_or_item_id AS quote, te.description
                   FROM error_observation eo JOIN attempt a ON a.id = eo.attempt_id
                   JOIN taxonomy_error te ON te.code = eo.weakness_key
                   WHERE a.learner_id = %s ORDER BY eo.observed_at""", (learner_id,),
            ).fetchall()
            taxonomy_rows = connection.execute(
                "SELECT code, label, description FROM taxonomy_error WHERE deprecated = false ORDER BY code"
            ).fetchall()
            review_rows = connection.execute(
                """SELECT card_id::text AS card_id, quality, reviewed_at::date AS date,
                          interval_after AS interval_days, ease_after AS ease
                   FROM srs_review WHERE learner_id = %s ORDER BY reviewed_at""", (learner_id,),
            ).fetchall()

        plans = []
        with self.connect() as connection:
            for row in plans_rows:
                plan = self.repo._plan_from_row(connection, row)
                view = plan.model_dump(mode="json")
                view["status"] = plan.status.value
                for item in view["items"]:
                    item["weaknesses"] = [
                        {"key": memory_by_id[target["entry_id"]].weakness_key,
                         "weakness": memory_by_id[target["entry_id"]].weakness,
                         "count": memory_by_id[target["entry_id"]].count}
                        for target in item.get("targets", []) if target["entry_id"] in memory_by_id
                    ]
                plans.append(view)

        attempts = []
        annotations_by_attempt: dict[str, list[dict[str, Any]]] = {}
        for annotation in annotation_rows:
            annotations_by_attempt.setdefault(annotation["attempt_id"], []).append(dict(annotation))
        for row in attempts_rows:
            attempts.append({"id": row["id"], "skill": row["skill"], "text": row["text"] or "",
                             "title": row["source_ref"] or row["title"] or row["skill"],
                             "submitted_at": row["submitted_at"].isoformat(),
                             "errors": annotations_by_attempt.get(row["id"], [])})

        observations_by_key: dict[str, dict[str, Any]] = {}
        for annotation in annotation_rows:
            item = observations_by_key.setdefault(annotation["key"], {
                "key": annotation["key"], "description": annotation["description"],
                "count": 0, "attempt_ids": set(),
            })
            item["count"] += 1
            item["attempt_ids"].add(annotation["attempt_id"])
        observations = [{**item, "attempt_count": len(item.pop("attempt_ids"))}
                        for item in observations_by_key.values()]
        observations.sort(key=lambda item: (-item["count"], item["key"]))

        context_payload = self.planner.tools.get_learner_context(learner_id)
        context_report: dict[str, Any] = {"source_count": len(entries), "kept_count": 0,
                                          "estimated_tokens": 0, "kept_ids": []}
        if context_payload.get("status") == "ok":
            fitted, report = fit_context(context_payload["payload"])
            context_report = {"source_count": len(context_payload["payload"].memory_entries),
                              "kept_count": report.kept, "estimated_tokens": report.est_tokens,
                              "kept_ids": [entry.id for entry in fitted.memory_entries]}
        cards = [card.model_dump(mode="json") for card in self.cards.get_all_cards(learner_id)]
        stats = self.srs.tools.srs_stats(learner_id)
        return {
            "goal": goal.model_dump(mode="json"), "plans": plans, "memory": memory,
            "evidence": [{**row, "recorded_at": row["recorded_at"].isoformat()} for row in evidence_rows],
            "cards": cards, "reviews": [{**row, "date": str(row["date"]), "ease": float(row["ease"])} for row in review_rows],
            "attempts": attempts, "taxonomy": [dict(row) for row in taxonomy_rows],
            "observations": observations, "context": context_report, "stats": stats,
        }

    def dispatch(self, method: str, path: str, query: dict[str, list[str]], body: dict[str, Any]) -> tuple[int, Any]:
        if method == "GET" and path == "/api/health":
            with self.connect() as connection:
                connection.execute("SELECT 1")
            return HTTPStatus.OK, {"status": "ok", "database": "ok", "api": "study"}
        if method == "GET" and path == "/api/learners":
            return HTTPStatus.OK, {"learners": self.learners()}
        if method == "GET" and path == "/api/dashboard":
            learner_id = query.get("learner_id", [""])[0]
            if not learner_id:
                raise ValueError("Chọn người học trước khi tải StudyFlow.")
            return HTTPStatus.OK, self.dashboard(learner_id)

        if method == "POST" and path == "/api/attempts/suggest":
            return HTTPStatus.OK, self.suggest_attempt_vocabulary(
                str(body.get("learner_id", "")), str(body.get("attempt_id", "")),
                str(body.get("level", "B2")), str(body.get("selected", "")),
            )

        learner_id = str(body.get("learner_id", ""))
        if not learner_id:
            raise ValueError("learner_id is required")

        if method == "POST" and path == "/api/uc05/start":
            return HTTPStatus.OK, self.workflow.start(learner_id, extra_instructions=body.get("note"))
        if method == "POST" and path == "/api/uc05/decide":
            result = self.workflow.decide(str(body.get("thread_id", "")), learner_id,
                                          accept=bool(body.get("accept")), reason=body.get("reason"))
            return HTTPStatus.OK, result
        if method == "POST" and path == "/api/uc05/pending":
            return HTTPStatus.OK, {"plans": self.workflow.pending(learner_id)}
        if method == "POST" and path == "/api/restart":
            thread_id = str(body.get("thread_id", ""))
            kind = str(body.get("kind", ""))
            if kind == "uc05":
                snapshot = self.workflow._graph.get_state(self.workflow._config(thread_id))
                if snapshot.values.get("learner_id") != learner_id:
                    raise PermissionError("Session does not belong to this learner.")
                return HTTPStatus.OK, self.workflow._turn(thread_id)
            if kind == "uc06":
                snapshot = self.srs._graph.get_state(self.srs._config(thread_id))
                if snapshot.values.get("learner_id") != learner_id:
                    raise PermissionError("Session does not belong to this learner.")
                return HTTPStatus.OK, self.srs._turn(thread_id)
            raise ValueError("kind must be uc05 or uc06")
        if method == "POST" and path == "/api/memory/observe":
            key = str(body.get("weakness_key", ""))
            with self.connect() as connection:
                taxonomy = connection.execute(
                    "SELECT code, description FROM taxonomy_error WHERE code = %s AND deprecated = false", (key,)
                ).fetchone()
                attempt = connection.execute(
                    "SELECT skill FROM attempt WHERE id = %s AND learner_id = %s",
                    (body.get("attempt_id"), learner_id),
                ).fetchone()
            if taxonomy is None or attempt is None:
                raise ValueError("Chọn mã lỗi và bài làm thuộc đúng người học.")
            skill = attempt["skill"]
            result = self.planner.tools.memory_write(
                learner_id, key, skill, key.split(".")[1] if "." in key else "Other",
                taxonomy["description"], attempt_id=str(body.get("attempt_id", "")),
                quote_or_item_id=str(body.get("quote", "")),
            )
            if result.get("status") != "ok":
                raise ValueError(result.get("message", "Không ghi được memory"))
            return HTTPStatus.OK, result["data"]
        if method == "POST" and path == "/api/memory/clean":
            attempt_id = str(body.get("attempt_id", ""))
            with self.connect() as connection:
                attempt = connection.execute(
                    "SELECT skill FROM attempt WHERE id = %s AND learner_id = %s", (attempt_id, learner_id)
                ).fetchone()
                if attempt is None:
                    raise ValueError("Không tìm thấy bài làm của người học.")
                keys = {row["weakness_key"] for row in connection.execute(
                    "SELECT DISTINCT weakness_key FROM error_observation WHERE attempt_id = %s", (attempt_id,)
                ).fetchall()}
            result = self.planner.tools.memory_record_clear_session(learner_id, attempt["skill"], keys)
            return HTTPStatus.OK, result["data"]
        if method == "POST" and path == "/api/memory/edit":
            result = self.planner.tools.memory_edit(learner_id, str(body.get("id", "")), str(body.get("weakness", "")))
            if result.get("status") != "ok":
                raise ValueError(result.get("message", "Không sửa được memory"))
            return HTTPStatus.OK, result["data"]
        if method == "POST" and path == "/api/memory/delete":
            result = self.planner.tools.memory_delete(learner_id, str(body.get("id", "")))
            if result.get("status") != "ok":
                raise ValueError(result.get("message", "Không xóa được memory"))
            return HTTPStatus.OK, result["data"]
        if method == "POST" and path == "/api/goal/update":
            with self.connect() as connection:
                row = connection.execute(
                    """UPDATE learner_goal SET target_band = %s, exam_date = %s, hours_per_week = %s,
                              updated_at = now()
                       WHERE id = (SELECT id FROM learner_goal WHERE learner_id = %s
                                   ORDER BY updated_at DESC LIMIT 1) RETURNING id""",
                    (body.get("target_band"), body.get("exam_date"), body.get("hours_per_week"), learner_id),
                ).fetchone()
            if row is None:
                raise LookupError("Người học chưa có learner_goal.")
            return HTTPStatus.OK, {"updated": True}
        if method == "POST" and path == "/api/uc06/start":
            due = self.srs.tools.srs_get_due(learner_id)["cards"]
            card_ids = [card["id"] for card in due[:10]]
            return HTTPStatus.OK, self.srs.start_session(learner_id, card_ids=card_ids,
                                                         mode=str(body.get("mode", "recall")))
        if method == "POST" and path == "/api/uc06/answer":
            return HTTPStatus.OK, self.srs.submit_answer(str(body.get("thread_id", "")), learner_id,
                                                         str(body.get("answer", "")))
        if method == "POST" and path == "/api/cards/add":
            result = self.srs.tools.srs_add_card(learner_id, str(body.get("word", "")),
                str(body.get("meaning", "")), str(body.get("collocation", "")), str(body.get("example", "")),
                body.get("entry_id"))
            if result.get("status") != "ok":
                raise ValueError(result.get("message", "Không thêm được thẻ"))
            return HTTPStatus.OK, result
        if method == "POST" and path == "/api/eval/storage-retry":
            class FlakyStore:
                calls = 0
                def __getattr__(self, name: str):
                    return getattr(self_store, name)
                def add_card(self, card):
                    self.calls += 1
                    if self.calls <= 2:
                        raise psycopg.OperationalError("simulated temporary PostgreSQL connection drop")
                    return self_store.add_card(card)
            self_store = self.cards
            tools = SRSTools(FlakyStore(), self.llm, sleep=lambda _seconds: None)
            result = tools.srs_add_card(learner_id, str(body.get("word", "")),
                str(body.get("meaning", "")), str(body.get("collocation", "")),
                str(body.get("example", "")))
            if result.get("status") != "ok":
                raise ValueError(result.get("message", "Storage retry eval failed"))
            return HTTPStatus.OK, {**result, "simulated_failures": 2, "store_calls": 3,
                                   "notice": "PostgreSQL thất bại tạm 2 lần; lần 3 đã lưu thành công."}
        if method == "POST" and path == "/api/cards/generate":
            entry_id = body.get("entry_id")
            entry = next((e for e in self.repo.memory.iter_all(learner_id) if e.id == entry_id), None) if entry_id else None
            if entry_id and entry is None:
                raise ValueError("Memory entry không thuộc learner này.")
            result = self.srs.card_generation_skill.execute(CardGenerationRequest(
                learner_id=learner_id, skill=entry.skill if entry else "Writing",
                context=entry.weakness if entry else f"IELTS vocabulary for {str(body.get('topic', 'IELTS'))[:100]}",
                entry_id=entry.id if entry else None, weakness_key=entry.weakness_key if entry else None,
                topic=None if entry else str(body.get("topic", "IELTS"))[:100], num_cards=3,
            ))
            if result.get("status") != "ok":
                raise ValueError(result.get("message", "Không tạo được thẻ"))
            return HTTPStatus.OK, result
        if method == "POST" and path == "/api/sentence/grade":
            card = self.cards.get_card(str(body.get("card_id", "")))
            sentence = str(body.get("sentence", "")).strip()[:500]
            if card is None or card.learner_id != learner_id or not sentence:
                raise ValueError("Hãy chọn thẻ của learner này và nhập câu.")
            from ielts_agent.modules.srs.quiz import build_grade_messages, parse_grade
            result = self.llm.chat(operation="uc06_sentence_exercise", user_id=learner_id, use_cache=False,
                messages=build_grade_messages(card.model_dump(),
                    f"Write a meaningful English sentence using the word '{card.word}'.", sentence),
                temperature=0, max_tokens=150)
            grade = parse_grade(result.content)
            if grade is None:
                raise ValueError("Chưa chấm được câu này, hãy thử lại.")
            return HTTPStatus.OK, {"quality": grade[0], "feedback": grade[1]}
        raise LookupError("Not found")

    def suggest_attempt_vocabulary(self, learner_id: str, attempt_id: str, level: str,
                                   selected: str = "") -> dict[str, Any]:
        with self.connect() as connection:
            attempt = connection.execute(
                "SELECT text_or_transcript FROM attempt WHERE id = %s AND learner_id = %s",
                (attempt_id, learner_id),
            ).fetchone()
        if attempt is None:
            raise ValueError("Bài làm không thuộc learner đang chọn.")
        text = (attempt["text_or_transcript"] or "")[:12000]
        if selected and (len(selected) > 80 or selected.casefold() not in text.casefold()):
            raise ValueError("Cụm từ đã chọn phải xuất hiện trong bài và không quá 80 ký tự.")
        prompt = (
            "Return JSON only: {cards:[{word,meaning,collocation,example,estimated_level}]}. "
            f"Suggest up to 3 useful IELTS vocabulary items at CEFR {level}. "
            "Each word or phrase must occur in the supplied text; keep examples concise. "
            f"Selected phrase: {selected or '(choose from text)'}\nText:\n{text}"
        )
        result = self.llm.chat(operation="uc06_attempt_vocabulary", user_id=learner_id,
                               messages=[{"role": "user", "content": prompt}],
                               temperature=0.2, max_tokens=500)
        payload = extract_json(result.content)
        cards = payload.get("cards", []) if isinstance(payload, dict) else []
        return {"cards": [card for card in cards if isinstance(card, dict) and card.get("word")
                           and card.get("meaning")][:3]}


class Handler(BaseHTTPRequestHandler):
    runtime: StudyRuntime

    def log_message(self, *_: Any) -> None:
        return

    def _send(self, status: int, data: Any, headers: dict[str, str] | None = None) -> None:
        payload = json.dumps(data, ensure_ascii=False, default=str).encode("utf-8")
        self.send_response(status)
        self.send_header("content-type", "application/json; charset=utf-8")
        self.send_header("content-length", str(len(payload)))
        for name, value in (headers or {}).items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(payload)

    def _dispatch(self) -> None:
        parsed = urlparse(self.path)
        try:
            length = int(self.headers.get("content-length", "0"))
            raw = self.rfile.read(length) if length else b"{}"
            body = json.loads(raw or b"{}")
            if not isinstance(body, dict):
                raise ValueError("Request body must be a JSON object")

            if self.command == "POST" and parsed.path == "/api/auth/signup":
                user, token = self.runtime.signup(str(body.get("email", "")),
                                                  str(body.get("password", "")),
                                                  str(body.get("display_name", "")))
                secure = "; Secure" if self.headers.get("x-forwarded-proto") == "https" else ""
                self._send(HTTPStatus.CREATED, {"user": user},
                           {"set-cookie": f"study_session={token}; HttpOnly; SameSite=Lax; Path=/; Max-Age=1209600{secure}"})
                return
            if self.command == "POST" and parsed.path == "/api/auth/login":
                user, token = self.runtime.login(str(body.get("email", "")), str(body.get("password", "")))
                secure = "; Secure" if self.headers.get("x-forwarded-proto") == "https" else ""
                self._send(HTTPStatus.OK, {"user": user},
                           {"set-cookie": f"study_session={token}; HttpOnly; SameSite=Lax; Path=/; Max-Age=1209600{secure}"})
                return
            if self.command == "POST" and parsed.path == "/api/auth/logout":
                self._send(HTTPStatus.OK, {"logged_out": True},
                           {"set-cookie": "study_session=; HttpOnly; SameSite=Lax; Path=/; Max-Age=0"})
                return

            if self.command == "GET" and parsed.path == "/api/health":
                status, result = self.runtime.dispatch(self.command, parsed.path, parse_qs(parsed.query), body)
                self._send(int(status), result)
                return

            user = self.runtime.session_user(self.headers.get("cookie"))
            if user is None:
                self._send(HTTPStatus.UNAUTHORIZED, {"error": "unauthorized", "message": "Vui lòng đăng nhập để tiếp tục."})
                return
            if self.command == "GET" and parsed.path == "/api/me":
                self._send(HTTPStatus.OK, {"user": user})
                return
            if self.command == "GET" and parsed.path == "/api/learners":
                self._send(HTTPStatus.OK, {"learners": [user]})
                return
            body["learner_id"] = user["learner_id"]
            query = parse_qs(parsed.query)
            if parsed.path == "/api/dashboard":
                query["learner_id"] = [user["learner_id"]]
            status, result = self.runtime.dispatch(self.command, parsed.path, query, body)
            self._send(int(status), result)
        except PermissionError as exc:
            self._send(HTTPStatus.UNAUTHORIZED, {"error": "unauthorized", "message": str(exc)})
        except (ValueError, LookupError, KeyError, PermissionError) as exc:
            self._send(HTTPStatus.BAD_REQUEST, {"error": str(exc), "message": str(exc)})
        except Exception as exc:  # noqa: BLE001
            logger.exception("Study API request failed")
            self._send(HTTPStatus.INTERNAL_SERVER_ERROR,
                       {"error": "study_api_error", "message": str(exc) or "Yêu cầu chưa hoàn tất."})

    do_GET = _dispatch
    do_POST = _dispatch


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8766)
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    Handler.runtime = StudyRuntime()
    server = ThreadingHTTPServer((args.host, args.port), Handler)
    print(f"PostgreSQL Study API: http://{args.host}:{args.port}")
    print("Using DATABASE_URL from the current environment/.env")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStudy API stopped.")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
