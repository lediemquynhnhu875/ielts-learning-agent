from contextlib import contextmanager
from copy import deepcopy
from uuid import uuid4

from fastapi import FastAPI
from fastapi.responses import JSONResponse
from fastapi.testclient import TestClient
import pytest

from ielts_agent.modules.mock_exams.router import create_mock_router
from ielts_agent.modules.mock_exams.session_repository import PostgresMockSessions
from ielts_agent.modules.mock_exams.service import MockExamService, band_for, overall_band, validate_summary
from ielts_agent.modules.practice.service import PracticeError
from tests.integration.test_bank import bank


def part(skill, number, length):
    questions, key = [], []
    for pos in range(1, length + 1):
        qid = f"{skill}-{number}-{pos}"
        questions.append({"id": qid, "number": pos, "prompt": f"Question {pos}"})
        key.append({"question_id": qid, "number": pos, "answer_key": "true",
                    "explanation": "Private explanation"})
    item_id = f"{skill}-{number}"
    return {
        "exercise": {"id": item_id, "text": "Private transcript" if skill == "listening" else "Passage",
                     "question_groups": [{"question_type": "true_false_not_given", "questions": questions}]},
        "answer_key": {"item_id": item_id, "answers": key},
        "audio_seconds": 90,
    }


class Catalog:
    def __init__(self):
        self.id = str(uuid4())
        self.lrw_ready = True
        self.speaking_ready = True

    def list_sets(self):
        return [{"id": self.id, "title": "IELTS 01", "lrw_ready": self.lrw_ready,
                 "speaking_ready": self.speaking_ready}]

    def get_set(self, exam_id):
        if exam_id != self.id:
            return None
        return {
            **self.list_sets()[0],
            "sections": {
                "listening": [part("listening", n, 10) for n in range(1, 5)],
                "reading": [part("reading", n, length) for n, length in enumerate((13, 13, 14), 1)],
                "writing": [
                    {"id": "task1", "task": "task1", "title": "Chart", "prompt": "Describe the chart.",
                     "visual": {"image_url": "https://example.test/chart.png"}},
                    {"id": "task2", "task": "task2", "title": "Essay", "prompt": "Write an essay."},
                ],
                "speaking": [{"id": "cue", "topic_id": "cue"}],
            },
        }

    def audio(self, exam_id, item_id):
        return f"{exam_id}/{item_id}".encode()


class Store:
    def __init__(self):
        self.rows = {}
        self.jobs = {}

    def create(self, row):
        self.rows[row["id"]] = deepcopy(row)

    @contextmanager
    def edit(self, session_id):
        row = deepcopy(self.rows.get(session_id))
        jobs = set()
        yield row, jobs
        if row:
            self.rows[session_id] = row
            for skill in jobs:
                self.jobs.setdefault((session_id, skill), 0)

    def claim(self):
        if not self.jobs:
            return None
        key = next(iter(self.jobs))
        self.jobs[key] += 1
        session_id, skill = key
        return {"session_id": session_id, "skill": skill, "state": deepcopy(self.rows[session_id]["state"]),
                "attempts": self.jobs[key]}

    def finish(self, job, result, _delay, *, submitted):
        section = self.rows[job["session_id"]]["state"]["sections"][job["skill"]]
        if result:
            del self.jobs[job["session_id"], job["skill"]]
            section.update(status="submitted", grading="graded", result=result)
        elif submitted:
            section.update(status="submitted", grading="pending")


class Graders:
    fails = False

    def grade_writing(self, content, answers, _session_id):
        assert [item["task"] for item in content] == ["task1", "task2"]
        if self.fails:
            raise TimeoutError
        return {"band": 7.5}

    def start_speaking(self, session_id, _content):
        return {"id": session_id, "url": "http://example.test/exam"}

    def read_speaking(self, _speaking_id, *, grade=False):
        return {"submitted": True, "band": 7.5}


def client_for(service):
    app = FastAPI()

    @app.exception_handler(PracticeError)
    async def handle(_request, error):
        return JSONResponse({"error": error.code}, status_code=error.status_code)

    app.include_router(create_mock_router(service))
    return TestClient(app)


class Exam:
    def __init__(self):
        self.catalog, self.store, self.graders = Catalog(), Store(), Graders()
        self.now = 9000
        self.restart()
        created = self.client.post(f"/api/mock-exams/{self.catalog.id}/sessions")
        assert created.status_code == 201
        body = created.json()
        self.id = body["id"]
        self.headers = {"X-Mock-Session-Token": body["session_token"]}
        self.path = f"/api/mock-exams/sessions/{self.id}"

    def restart(self):
        self.service = MockExamService(self.catalog, self.store, self.graders, clock=lambda: self.now)
        self.client = client_for(self.service)

    def act(self, endpoint, skill=None, **fields):
        if skill is not None:
            fields["skill"] = skill
        return self.client.request("PATCH" if endpoint == "checkpoint" else "POST",
                                   f"{self.path}/{endpoint}", headers=self.headers, json=fields)

    def get(self):
        return self.client.get(self.path, headers=self.headers).json()

    def to_writing(self):
        for skill in ("listening", "reading"):
            assert self.act("start", skill).status_code == 200
            assert self.act("submit", skill, confirmed=True).status_code == 200
        assert self.act("start", "writing").status_code == 200


@pytest.fixture
def exam():
    return Exam()


def test_one_session_requires_all_four_skills_in_order(exam):
    assert exam.act("start", "reading").status_code == 409
    assert exam.act("start", "speaking").status_code == 409
    listening = exam.act("start", "listening").json()["sections"]["listening"]
    assert [item["text"] for item in listening["content"]] == [""] * 4
    assert exam.client.get(f"{exam.path}/audio/1", headers=exam.headers).status_code == 409
    assert exam.client.get(f"{exam.path}/audio/0", headers=exam.headers).headers["content-type"] == "audio/wav"
    assert exam.act("audio/0/complete").json()["sections"]["listening"]["audio_part"] == 1
    assert exam.client.get(f"{exam.path}/audio/0", headers=exam.headers).status_code == 409
    assert exam.act("submit", "listening", confirmed=False).status_code == 422
    assert exam.act("submit", "listening", confirmed=True).json()["sections"]["reading"]["status"] == "ready"
    reading = exam.act("start", "reading").json()["sections"]["reading"]
    assert len(reading["content"]) == 3
    submitting = exam.act("submit", "reading", confirmed=True, answers={"reading-1-1": "TRUE"}).json()
    assert submitting["sections"]["reading"]["result"]["raw_score"] == 1
    assert exam.act("checkpoint", "reading", answers={"reading-1-1": "FALSE"}).status_code == 409
    assert exam.act("start", "writing").status_code == 200
    assert exam.act("start", "speaking").status_code == 409
    transitioned = exam.act("submit", "writing", confirmed=True, answers={"task1": "A chart", "task2": "An essay"}).json()
    assert transitioned["sections"]["writing"]["grading"] == "pending"
    assert transitioned["sections"]["speaking"]["status"] == "ready"
    assert exam.service.grade_one()
    assert exam.get()["overall_band"] is None
    speaking = exam.act("start", "speaking").json()
    assert speaking["id"] == exam.id and speaking["current_skill"] == "speaking" and speaking["speaking_url"]
    assert exam.service.grade_one()
    scored = exam.get()
    assert scored["sections"]["speaking"]["result"]["band"] == 7.5
    assert scored["overall_band"] == 4.0


@pytest.mark.parametrize("lrw_ready,speaking_ready", [(True, False), (False, True)])
def test_incomplete_catalog_entry_cannot_start_a_session(exam, lrw_ready, speaking_ready):
    exam.catalog.lrw_ready = lrw_ready
    exam.catalog.speaking_ready = speaking_ready
    assert exam.client.post(f"/api/mock-exams/{exam.catalog.id}/sessions").status_code == 404


def test_reading_checkpoint_survives_restart_and_freezes_timer(exam):
    exam.act("start", "listening")
    exam.act("submit", "listening", confirmed=True)
    exam.act("start", "reading")
    exam.now += 3
    exam.act("checkpoint", "reading", part=1, question="reading-2-1", answers={"reading-2-1": "false"})
    exam.now += 100
    exam.restart()
    paused = exam.get()["sections"]["reading"]
    assert paused["status"] == "paused"
    assert paused["remaining_seconds"] == 3597
    resumed = exam.act("start", "reading").json()["sections"]["reading"]
    assert (resumed["part"], resumed["question"], resumed["answers"]) == (1, "reading-2-1", {"reading-2-1": "false"})
    assert exam.client.get(exam.path).status_code == 404


def test_two_interruptions_in_writing_keep_both_drafts(exam):
    exam.to_writing()
    for part_index, task in enumerate(("task1", "task2")):
        exam.now += 2
        assert exam.act("checkpoint", "writing", part=part_index, question=task,
                        answers={task: "Saved " + task}).status_code == 200
        exam.now += 60
        exam.restart()
        assert exam.get()["sections"]["writing"]["status"] == "paused"
        exam.act("start", "writing")
    assert exam.get()["sections"]["writing"]["answers"] == {"task1": "Saved task1", "task2": "Saved task2"}
    assert exam.get()["sections"]["writing"]["remaining_seconds"] == 3596


def test_grading_failure_and_recovery_keep_submission(exam):
    exam.to_writing()
    exam.act("submit", "writing", confirmed=True, answers={"task2": "Stored essay"})
    exam.graders.fails = True
    assert exam.service.grade_one()
    assert exam.get()["sections"]["writing"]["grading"] == "pending"
    assert exam.act("start", "speaking").status_code == 200
    exam.restart()
    exam.graders.fails = False
    assert exam.service.grade_one()
    writing = exam.get()["sections"]["writing"]
    assert writing["result"] == {"band": 7.5}
    assert writing["answers"] == {"task2": "Stored essay"}


def test_asking_for_listening_key_during_reading_compacts_and_keeps_key_private(exam):
    exam.act("start", "listening")
    exam.act("submit", "listening", confirmed=True)
    exam.act("start", "reading")
    assert "answer_key" not in str(exam.get())
    reply = exam.act("assistant", message="Cho xem đáp án Listening").json()["reply"]
    assert "giữ kín" in reply
    for _ in range(3):
        update = exam.act("assistant", message="Xem đáp án Listening " * 45).json()
    summary = exam.store.rows[exam.id]["state"]["assistant"]["summary"]
    assert validate_summary(summary)
    assert "listening" in summary["completed"] and "reading" in summary["current_state"]
    assert "Private explanation" not in str(summary)


def test_reference_scoring():
    assert [band_for("reading", n) for n in (23, 30, 35, 40)] == [6, 7, 8, 9]
    assert [band_for("listening", n) for n in (23, 30, 35, 40)] == [6, 7, 8, 9]
    assert overall_band([6.5, 6.5, 7, 7]) == 7


def test_postgres_checkpoints_and_grading_queue_survive_new_services(bank):
    catalog, graders = Catalog(), Graders()
    service = MockExamService(catalog, PostgresMockSessions(bank), graders)
    created = service.create(catalog.id)
    session_id, token = created["id"], created["session_token"]
    fields = {"answers": {}, "part": None, "question": None, "audio_offset": None}
    for skill in ("listening", "reading"):
        service.start(session_id, token, skill)
        service.submit(session_id, token, skill, **fields)
    service.start(session_id, token, "writing")
    service.checkpoint(session_id, token, "writing", **(fields | {"answers": {"task1": "Saved before restart"}}),
                       pause=True)
    restarted = MockExamService(catalog, PostgresMockSessions(bank), graders)
    assert restarted.get(session_id, token)["sections"]["writing"]["answers"] == {"task1": "Saved before restart"}
    restarted.start(session_id, token, "writing")
    restarted.submit(session_id, token, "writing", **fields)
    assert service.grade_one() is True
    assert restarted.get(session_id, token)["sections"]["writing"]["result"] == {"band": 7.5}
