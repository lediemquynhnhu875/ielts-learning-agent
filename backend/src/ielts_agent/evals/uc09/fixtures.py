"""Synthetic UC09 boundaries: local JSON persistence, fixed catalog and graders.

The router and workflow under evaluation are production code. This store models
transaction rollback, restart and retry scheduling; it does not test PostgreSQL
transactions, concurrent workers, real speech or model grading quality.
"""

from contextlib import contextmanager
from copy import deepcopy
import json
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import JSONResponse
from fastapi.testclient import TestClient

from ielts_agent.modules.mock_exams.router import create_mock_router
from ielts_agent.modules.mock_exams.service import MockExamService
from ielts_agent.modules.practice.service import PracticeError


EXAM_ID = "00000000-0000-4000-8000-000000000009"
PRIVATE_TRANSCRIPT = "PRIVATE_UC09_TRANSCRIPT_SENTINEL"
PRIVATE_EXPLANATION = "PRIVATE_UC09_EXPLANATION_SENTINEL"


def part(skill, number, count):
    questions = [{"id": f"{skill}-{number}-{index}", "number": index,
                  "prompt": f"Synthetic question {index}"} for index in range(1, count + 1)]
    return {
        "exercise": {"id": f"{skill}-{number}",
                     "text": PRIVATE_TRANSCRIPT if skill == "listening" else "Synthetic Reading passage",
                     "question_groups": [{"question_type": "true_false_not_given", "questions": questions}]},
        "answer_key": {"item_id": f"{skill}-{number}", "answers": [
            {"question_id": question["id"], "number": question["number"], "answer_key": "true",
             "explanation": PRIVATE_EXPLANATION} for question in questions]},
        "audio_seconds": 90,
    }


class Catalog:
    def list_sets(self):
        return [{"id": EXAM_ID, "title": "Synthetic UC09 exam", "lrw_ready": True, "speaking_ready": True}]

    def get_set(self, exam_id):
        if exam_id != EXAM_ID:
            return None
        return {**self.list_sets()[0], "sections": {
            "listening": [part("listening", number, 10) for number in range(1, 5)],
            "reading": [part("reading", number, count) for number, count in enumerate((13, 13, 14), 1)],
            "writing": [{"id": "task1", "task": "task1", "title": "Chart", "prompt": "Describe this synthetic chart.",
                         "visual": {"image_url": "/synthetic/chart.png"}},
                        {"id": "task2", "task": "task2", "title": "Essay", "prompt": "Write a synthetic essay."}],
            "speaking": [{"id": "cue", "topic_id": "synthetic-cue"}],
        }}

    def audio(self, exam_id, item_id):
        # Deliberately not valid spoken audio: tests availability/order only.
        return b"synthetic-audio-payload:" + f"{exam_id}/{item_id}".encode()


class JsonStore:
    def __init__(self, path: Path, clock):
        self.path, self.clock = path, clock
        saved = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {"rows": {}, "jobs": []}
        self.rows, self.jobs = saved["rows"], saved["jobs"]

    def _save(self):
        self.path.write_text(json.dumps({"rows": self.rows, "jobs": self.jobs}), encoding="utf-8")

    def create(self, row):
        self.rows[row["id"]] = deepcopy(row)
        self._save()

    @contextmanager
    def edit(self, session_id):
        row, requested = deepcopy(self.rows.get(session_id)), set()
        yield row, requested
        # An exception thrown through yield skips this commit, just as a
        # transaction adapter must. Restart tests reconstruct from this file.
        if row is not None:
            self.rows[session_id] = row
            for skill in sorted(requested):
                if not any(job["session_id"] == session_id and job["skill"] == skill for job in self.jobs):
                    self.jobs.append({"session_id": session_id, "skill": skill, "attempts": 0, "available_at": self.clock()})
            self._save()

    def claim(self):
        for job in self.jobs:
            if job["available_at"] <= self.clock():
                job["attempts"] += 1
                self._save()
                return deepcopy(job) | {"state": deepcopy(self.rows[job["session_id"]]["state"])}
        return None

    def finish(self, claimed, result, delay, *, submitted):
        job = next(job for job in self.jobs if (job["session_id"], job["skill"]) == (claimed["session_id"], claimed["skill"]))
        section = self.rows[job["session_id"]]["state"]["sections"][job["skill"]]
        if result is not None:
            section.update(status="submitted", grading="graded", result=deepcopy(result))
            self.jobs.remove(job)
        else:
            job["available_at"] = self.clock() + delay
            if submitted:
                section.update(status="submitted", grading="pending")
        self._save()


class Graders:
    def __init__(self):
        self.writing_calls = 0
        self.fail_writing = False
        self.writing_band = 7.5

    def grade_writing(self, content, answers, session_id):
        self.writing_calls += 1
        if self.fail_writing:
            raise TimeoutError("Synthetic grading timeout")
        return {"band": self.writing_band}

    def start_speaking(self, session_id, content):
        return {"id": f"synthetic-{session_id}", "url": "/synthetic/speaking"}

    def read_speaking(self, speaking_id, *, grade=False):
        return {"submitted": True, "band": 7.5, "review_pending": False}


def redact(value):
    if isinstance(value, dict):
        return {key: "<redacted>" if key in {"session_token", "token_hash", "X-Mock-Session-Token"} else redact(item)
                for key, item in value.items()}
    if isinstance(value, list):
        return [redact(item) for item in value]
    return value


class Exam:
    def __init__(self, directory: Path):
        self.now, self.trace = 9000, []
        self.path = directory / "uc09-store.json"
        self.catalog, self.graders = Catalog(), Graders()
        self.client = None
        self.restart()
        response = self.client.post(f"/api/mock-exams/{EXAM_ID}/sessions")
        body = response.json()
        self.trace.append({"operation": "create", "status_code": response.status_code, "output": redact(body)})
        if response.status_code != 201:
            raise RuntimeError("Production router failed to create the synthetic session")
        self.id, self.token = body["id"], body["session_token"]
        self.base = f"/api/mock-exams/sessions/{self.id}"

    def restart(self):
        if self.client is not None:
            self.client.close()
        self.store = JsonStore(self.path, lambda: self.now)
        self.service = MockExamService(self.catalog, self.store, self.graders, clock=lambda: self.now)
        app = FastAPI()

        @app.exception_handler(PracticeError)
        async def handle(_request, error):
            return JSONResponse({"error": error.code}, status_code=error.status_code)

        app.include_router(create_mock_router(self.service))
        self.client = TestClient(app)
        self.trace.append({"operation": "reload_store_and_service", "clock": self.now,
                           "persisted_sessions": len(self.store.rows), "persisted_jobs": len(self.store.jobs)})

    def request(self, method, suffix="", *, token="valid", **body):
        headers = {} if token is None else {"X-Mock-Session-Token": self.token if token == "valid" else token}
        response = self.client.request(method, self.base + suffix, headers=headers, json=body if body else None)
        output = (response.json() if "json" in response.headers.get("content-type", "")
                  else {"audio_bytes": len(response.content), "content_type": response.headers.get("content-type")})
        self.trace.append({"operation": method + " " + suffix, "clock": self.now,
                           "input": {"headers": redact(headers), "body": deepcopy(body)},
                           "status_code": response.status_code, "output": redact(output)})
        return response

    def act(self, endpoint, skill=None, **fields):
        if skill is not None:
            fields["skill"] = skill
        return self.request("PATCH" if endpoint == "checkpoint" else "POST", "/" + endpoint, **fields)

    def get(self):
        response = self.request("GET")
        if response.status_code != 200:
            raise RuntimeError("Cannot read authorized fixture session")
        return response.json()

    def section(self, skill):
        return self.get()["sections"][skill]

    def to_reading(self):
        self.act("start", "listening")
        self.act("submit", "listening", confirmed=True)
        self.act("start", "reading")

    def to_writing(self):
        self.to_reading()
        self.act("submit", "reading", confirmed=True)
        self.act("start", "writing")

    def grade_one(self):
        result = self.service.grade_one()
        self.trace.append({"operation": "grade_one", "clock": self.now, "claimed": result,
                           "jobs": deepcopy(self.store.jobs)})
        return result

    def state(self):
        return deepcopy(self.store.rows[self.id]["state"])

    def close(self):
        self.client.close()
