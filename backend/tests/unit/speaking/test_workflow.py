"""LangGraph grading workflow: routing, teacher interrupt, checkpoint resume and HTTP."""

import asyncio
from copy import deepcopy
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
import wave
from uuid import uuid4

import numpy as np
from fastapi import FastAPI
from fastapi.testclient import TestClient

from ielts_agent.modules.speaking.exam_api import install_exam_routes, resolve_assessment
from ielts_agent.modules.speaking.sessions import SessionStore
from ielts_agent.modules.speaking.workflow import GradingWorkflow, needs_teacher


TEXT = "I learned programming with my friends because we wanted to build useful things."


def graded(status, bands_a=(6, 6, 6), bands_b=(6, 6, 6), retryable=False):
    def rows(bands):
        return [{"criterion": c, "band": b} for c, b in zip(("FC", "LR", "GRA"), bands)]
    criteria = [{"criterion": c, "band": None, "status": "insufficient_evidence",
                 "grader_bands": {"A": a, "B": b}} for c, a, b in zip(("FC", "LR", "GRA"), bands_a, bands_b)]
    criteria.append({"criterion": "PR", "band": None, "status": "not_assessed"})
    return {"assessment": {"run_id": "run-1", "status": status, "criteria": criteria, "overall_band": None,
                           "grading_errors": ["UC03: grader disagreement ≥1.0; teacher reconciliation required"]
                           if status == "pending_teacher" else [], "limitations": ""},
            "graders": [{"grader_role": "A", "valid": True, "result": {"criteria": rows(bands_a)}},
                        {"grader_role": "B", "valid": True, "result": {"criteria": rows(bands_b)}}],
            "retryable": retryable, "context_compression": {"tokens_before": 900, "tokens_after": 900}}


REVIEW = {"teacher_id": str(uuid4()), "action": "approve", "note": "", "decisions": {},
          "bands": {"FC": 6.0, "LR": 6.0, "GRA": 6.0}, "overall_band": 6.0}


class GraphTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "workflow.sqlite3"
        self.resolved = []

    def workflow(self, result):
        def resolver(assessment, review):
            self.resolved.append(review)
            return resolve_assessment(assessment, review)
        workflow = GradingWorkflow(self.path, lambda session, answers: deepcopy(result), resolver)
        self.addCleanup(workflow.conn.close)
        return workflow

    def test_agreeing_graders_publish_without_teacher(self):
        result, summary = self.workflow(graded("final")).start("s1", {"session_id": "s1"}, [])
        self.assertEqual(result["assessment"]["status"], "final")
        self.assertEqual(summary["status"], "completed")
        self.assertEqual([e["node"] for e in summary["events"]], ["grade", "publish"])
        self.assertEqual(summary["events"][0]["context_tokens_after"], 900)

    def test_disagreement_pauses_at_teacher_review(self):
        workflow = self.workflow(graded("pending_teacher", (5, 6, 6), (6.5, 6, 6)))
        _, summary = workflow.start("s1", {"session_id": "s1"}, [])
        self.assertEqual(summary["status"], "awaiting_teacher")
        self.assertEqual(summary["next"], ["teacher_review"])
        self.assertEqual(summary["interrupt"]["criteria"][0]["grader_bands"], {"A": 5, "B": 6.5})
        self.assertTrue(workflow.pending(summary["thread_id"]))
        self.assertEqual(self.resolved, [])

    def test_teacher_decision_resumes_the_paused_thread(self):
        workflow = self.workflow(graded("pending_teacher", (5, 6, 6), (6.5, 6, 6)))
        _, summary = workflow.start("s1", {"session_id": "s1"}, [])
        assessment, after = workflow.resume(summary["thread_id"], REVIEW)
        self.assertEqual(assessment["status"], "final")
        self.assertEqual(assessment["overall_band"], 6.0)
        self.assertEqual(after["status"], "completed")
        self.assertEqual([e["node"] for e in after["events"]], ["grade", "teacher_review", "publish"])
        self.assertFalse(workflow.pending(summary["thread_id"]))

    def test_paused_thread_survives_a_restart(self):
        first = self.workflow(graded("pending_teacher", (5, 6, 6), (6.5, 6, 6)))
        _, summary = first.start("s1", {"session_id": "s1"}, [])
        first.conn.close()
        restarted = self.workflow({"never": "called"})
        self.assertTrue(restarted.pending(summary["thread_id"]))
        assessment, after = restarted.resume(summary["thread_id"], REVIEW)
        self.assertEqual(assessment["status"], "final")
        self.assertEqual(after["status"], "completed")

    def test_rejection_keeps_the_run_pending(self):
        workflow = self.workflow(graded("pending_teacher", (5, 6, 6), (6.5, 6, 6)))
        _, summary = workflow.start("s1", {"session_id": "s1"}, [])
        assessment, after = workflow.resume(summary["thread_id"], {**REVIEW, "action": "reject", "bands": {}})
        self.assertEqual(assessment["status"], "pending_teacher")
        self.assertEqual(after["status"], "completed")

    def test_provider_outage_is_not_sent_to_a_teacher(self):
        self.assertFalse(needs_teacher(graded("pending_teacher", retryable=True)))
        self.assertFalse(needs_teacher({**graded("pending_teacher"), "graders": []}))
        _, summary = self.workflow(graded("provisional", retryable=True)).start("s1", {}, [])
        self.assertEqual(summary["status"], "completed")

    def test_each_run_gets_its_own_thread_and_checkpoints(self):
        workflow = self.workflow(graded("final"))
        _, first = workflow.start("s1", {}, [])
        _, second = workflow.start("s1", {}, [])
        self.assertNotEqual(first["thread_id"], second["thread_id"])
        inspected = workflow.inspect(first["thread_id"])
        self.assertEqual(inspected["status"], "completed")
        self.assertGreaterEqual(len(inspected["checkpoints"]), 3)
        self.assertIsNone(workflow.inspect("unknown-thread"))


class WorkflowHttpTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.store = SessionStore(Path(temp.name) / "sessions.sqlite3")
        for target, value in (("ielts_agent.modules.speaking.exam_api.store", self.store),):
            scope = patch(target, value)
            scope.start()
            self.addCleanup(scope.stop)
        offline = patch.dict("os.environ", {"SPEAKING_QUESTION_MODEL": ""})
        offline.start()
        self.addCleanup(offline.stop)
        app = FastAPI()
        install_exam_routes(app, Path.cwd(),
                            lambda *args: {"transcript": TEXT, "words": [], "audio_seconds": 0.1, "metrics": {}},
                            {".wav"}, 24 * 1024 * 1024, asyncio.Semaphore(1), lambda content: (0.1, np.zeros(1600)))
        self.client = TestClient(app)
        self.addCleanup(self.client.close)

    def finished_session(self):
        output = BytesIO()
        with wave.open(output, "wb") as wav:
            wav.setparams((1, 2, 16000, 0, "NONE", "not compressed"))
            wav.writeframes(b"\x00\x00" * 1600)
        data = self.client.post("/api/exam/sessions", json={"mode": "voice"}).json()
        for n in range(40):
            s = data["session"]
            if s["status"] == "finished":
                return s["id"]
            response = self.client.post(f"/api/exam/sessions/{s['id']}/voice",
                                        files={"audio": ("a.wav", output.getvalue(), "audio/wav")},
                                        data={"question_id": s["current_question"]["question_id"],
                                              "version": s["version"], "request_id": f"r{n}"})
            self.assertEqual(response.status_code, 200, response.text)
            data = response.json()
        self.fail("session did not finish")

    def test_disagreement_waits_for_teacher_then_resumes(self):
        sid = self.finished_session()
        with patch("ielts_agent.modules.speaking.exam_api.grade_session",
                   return_value=graded("pending_teacher", (5, 6, 6), (6.5, 6, 6))):
            result = self.client.post(f"/api/exam/sessions/{sid}/assessment").json()
        self.assertEqual(result["workflow"]["status"], "awaiting_teacher")
        state = self.client.get(f"/api/exam/sessions/{sid}/workflow").json()
        self.assertEqual(state["next"], ["teacher_review"])
        response = self.client.post(f"/api/exam/sessions/{sid}/teacher-review",
                                    json={"teacher_id": str(uuid4()), "action": "approve"})
        self.assertEqual(response.status_code, 200, response.text)
        body = response.json()
        self.assertEqual(body["assessment"]["status"], "final")
        self.assertEqual(body["workflow"]["status"], "completed")
        state = self.client.get(f"/api/exam/sessions/{sid}/workflow").json()
        self.assertEqual(state["next"], [])
        self.assertEqual([e["node"] for e in state["events"]], ["grade", "teacher_review", "publish"])

    def test_session_without_workflow_run_reports_404(self):
        sid = self.finished_session()
        self.assertEqual(self.client.get(f"/api/exam/sessions/{sid}/workflow").status_code, 404)


if __name__ == "__main__":
    unittest.main()
