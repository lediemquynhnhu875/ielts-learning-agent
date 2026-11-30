"""Persisted mock workflow, timed checkpoints and results."""

from copy import deepcopy
from decimal import Decimal, ROUND_HALF_UP
import logging
import secrets
from time import time
from uuid import uuid4

from ielts_agent.modules.practice.grading import grade
from ielts_agent.modules.mock_exams.grading import GradingUnavailable, valid_band
from ielts_agent.modules.practice.service import PracticeError, _token_hash


logger = logging.getLogger(__name__)
LRW = ("listening", "reading", "writing")
SKILLS = (*LRW, "speaking")
DURATION = {"listening": 1800, "reading": 3600, "writing": 3600, "speaking": 0}
HEARTBEAT_GRACE = 5
LEVELS = {
    "listening": (1, 2, 3, 4, 6, 8, 10, 13, 16, 18, 23, 26, 30, 32, 35, 37, 39),
    "reading": (1, 2, 3, 4, 5, 7, 10, 13, 15, 19, 23, 27, 30, 33, 35, 37, 39),
}


def band_for(skill, raw_score):
    return 0 if not raw_score else 0.5 + sum(raw_score >= limit for limit in LEVELS[skill]) / 2


def overall_band(bands):
    average = sum(Decimal(str(band)) for band in bands) / len(SKILLS)
    return float((average * 2).quantize(Decimal("1"), rounding=ROUND_HALF_UP) / 2)


def validate_summary(summary):
    fields = {"goal", "constraints", "completed", "current_state", "risks_and_next_step"}
    return fields <= summary.keys() and all(isinstance(summary[field], str) and summary[field].strip()
                                             for field in fields)


class MockExamService:
    def __init__(self, catalog, store, graders, *, clock=time):
        self.catalog = catalog
        self.store = store
        self.graders = graders
        self.clock = clock

    def create(self, exam_id):
        exam = self.catalog.get_set(exam_id)
        if not exam or not (exam["lrw_ready"] and exam["speaking_ready"]):
            raise PracticeError("mock_exam_not_found", "Đề thi thử chưa sẵn sàng.", 404)
        token = secrets.token_urlsafe(32)
        sections = {}
        for skill in SKILLS:
            status = "ready" if skill == SKILLS[0] else "locked"
            sections[skill] = {
                "status": status, "grading": None, "result": None, "content": exam["sections"].get(skill, []),
                "remaining": DURATION[skill], "checkpoint_at": None, "answers": {}, "part": 0,
                "question": None, "audio_offset": 0, "audio_part": 0,
            }
        state = {"exam_id": exam_id, "title": exam["title"], "current_skill": None,
                 "sections": sections, "assistant": {"history": [], "summary": None}}
        row = {"id": str(uuid4()), "token_hash": _token_hash(token), "state": state}
        self.store.create(row)
        return {**self.view(row), "session_token": token}

    def _authorize(self, row, token):
        if not row or not token or not secrets.compare_digest(row["token_hash"], _token_hash(token)):
            raise PracticeError("mock_session_not_found", "Không tìm thấy phiên thi.", 404)
        sections = row["state"]["sections"]
        # A session started under the old flow could have Speaking ready before Writing.
        if sections["speaking"]["status"] == "ready" and sections["writing"]["status"] != "submitted":
            sections["speaking"]["status"] = "locked"
        for skill in LRW:
            section = sections[skill]
            if section["status"] == "active" and self.clock() - section["checkpoint_at"] > HEARTBEAT_GRACE:
                section.update(status="paused", checkpoint_at=None)

    def _remaining(self, section):
        elapsed = 0 if section["checkpoint_at"] is None else max(0, self.clock() - section["checkpoint_at"])
        return max(0.0, section["remaining"] - elapsed)

    def view(self, row):
        state = row["state"]
        sections = {}
        for skill, section in state["sections"].items():
            visible = ("status", "grading", "answers", "part", "question", "audio_offset", "audio_part")
            dto = {key: deepcopy(section[key]) for key in visible}
            dto["remaining_seconds"] = int(self._remaining(section) + 0.999)
            if section["status"] in ("active", "paused") and skill != "speaking":
                dto["content"] = self._learner_content(skill, section["content"])
            if section["result"] is not None:
                dto["result"] = {key: value for key, value in section["result"].items()
                                 if key in ("band", "raw_score", "total_questions")}
            sections[skill] = dto
        bands = [section["result"]["band"] for section in sections.values()
                 if section.get("result", {}).get("band") is not None]
        return {"id": row["id"], "exam_id": state["exam_id"], "title": state["title"],
                "current_skill": state["current_skill"], "sections": sections,
                "speaking_url": state.get("speaking_url"),
                "overall_band": overall_band(bands) if len(bands) == len(SKILLS) else None}

    @staticmethod
    def _learner_content(skill, items):
        if skill == "writing":
            return [{key: item[key] for key in ("id", "task", "title", "prompt")}
                    | {"image_url": (item.get("visual") or {}).get("image_url")} for item in items]
        content = [deepcopy(item["exercise"]) for item in items]
        if skill == "listening":
            for exercise in content:
                exercise["text"] = ""
        return content

    def get(self, session_id, token):
        with self.store.edit(session_id) as (row, _):
            self._authorize(row, token)
            self._refresh_availability(row["state"])
            return self.view(row)

    def _refresh_availability(self, state):
        sections = state["sections"]
        if all(section["status"] != "unavailable" for section in sections.values()):
            return
        exam = self.catalog.get_set(state["exam_id"])
        if not exam:
            return
        for index, skill in enumerate(SKILLS):
            section = sections[skill]
            if section["status"] == "unavailable":
                unlocked = index == 0 or sections[SKILLS[index - 1]]["status"] == "submitted"
                section.update(content=exam["sections"][skill], status="ready" if unlocked else "locked")

    def start(self, session_id, token, skill):
        with self.store.edit(session_id) as (row, jobs):
            self._authorize(row, token)
            state = row["state"]
            section = state["sections"][skill]
            if section["status"] == "unavailable":
                self._refresh_availability(state)
            index = SKILLS.index(skill)
            if any(state["sections"][previous]["status"] != "submitted" for previous in SKILLS[:index]):
                raise PracticeError("mock_section_locked", "Hãy nộp các phần thi trước đó.", 409)
            if section["status"] == "active":
                return self.view(row)
            if section["status"] not in ("ready", "paused"):
                raise PracticeError("mock_section_locked", "Phần thi này chưa thể bắt đầu.", 409)
            if skill == "speaking":
                try:
                    speaking = self.graders.start_speaking(session_id, section["content"])
                except GradingUnavailable as error:
                    raise PracticeError("mock_speaking_unavailable", str(error), 503) from error
                state.update(speaking_id=speaking["id"], speaking_url=speaking["url"])
                jobs.add("speaking")
            else:
                section["checkpoint_at"] = self.clock()
            section["status"] = "active"
            state["current_skill"] = skill
            return self.view(row)

    @staticmethod
    def _editable(section):
        if section["status"] != "active":
            raise PracticeError("mock_section_inactive", "Hãy tiếp tục phần thi trước khi chỉnh sửa.", 409)

    @staticmethod
    def _question_ids(item):
        return {q["id"] for group in item["exercise"]["question_groups"] for q in group["questions"]}

    def _apply(self, section, skill, answers, part, question, audio_offset, audio_index):
        items = section["content"]
        allowed = ({item["id"] for item in items} if skill == "writing"
                   else {item_id for item in items for item_id in self._question_ids(item)})
        if answers.keys() - allowed:
            raise PracticeError("mock_unknown_answer", "Câu trả lời nằm ngoài phần thi.", 422)
        if part is not None and not 0 <= part < len(items):
            raise PracticeError("mock_invalid_part", "Vị trí phần thi không hợp lệ.", 422)
        new_part = section["part"] if part is None else part
        open_ids = {items[new_part]["id"]} if skill == "writing" else self._question_ids(items[new_part])
        if question and question not in open_ids:
            raise PracticeError("mock_unknown_question", "Câu hỏi nằm ngoài phần đang mở.", 422)
        for answer in answers.values():
            try:
                answer.encode("utf-8")
            except UnicodeError as error:
                raise PracticeError("mock_invalid_answer", "Câu trả lời phải là Unicode hợp lệ.", 422) from error
            if "\0" in answer:
                raise PracticeError("mock_invalid_answer", "Câu trả lời chứa ký tự không hợp lệ.", 422)
        section["answers"].update(answers)
        if part is not None:
            if new_part != section["part"]:
                section["question"] = None
            section["part"] = new_part
        if question:
            section["question"] = question
        playing_part = new_part if audio_index is None else audio_index
        if (skill == "listening" and audio_offset is not None and section["audio_part"] < len(items)
                and playing_part == section["audio_part"]):
            seconds = items[section["audio_part"]].get("audio_seconds") or DURATION["listening"]
            section["audio_offset"] = max(section["audio_offset"], min(audio_offset, seconds))

    def checkpoint(self, session_id, token, skill, *, answers, part, question, audio_offset, audio_index=None, pause=False):
        with self.store.edit(session_id) as (row, _):
            self._authorize(row, token)
            section = row["state"]["sections"][skill]
            if section["status"] == "paused":
                return self.view(row)
            self._editable(section)
            remaining = self._remaining(section)
            if remaining > 0:
                self._apply(section, skill, answers, part, question, audio_offset, audio_index)
            section.update(remaining=remaining, checkpoint_at=None if pause else self.clock(),
                           status="paused" if pause else "active")
            return self.view(row)

    def submit(self, session_id, token, skill, *, answers, part, question, audio_offset, audio_index=None):
        with self.store.edit(session_id) as (row, jobs):
            self._authorize(row, token)
            state = row["state"]
            section = state["sections"][skill]
            if section["status"] == "submitted":
                return self.view(row)
            self._editable(section)
            remaining = self._remaining(section)
            if remaining > 0:
                self._apply(section, skill, answers, part, question, audio_offset, audio_index)
            section.update(status="submitted", remaining=remaining, checkpoint_at=None)
            next_section = state["sections"][SKILLS[SKILLS.index(skill) + 1]]
            if next_section["status"] == "locked":
                next_section["status"] = "ready"
            if skill == "writing":
                section["grading"] = "pending"
                jobs.add(skill)
            else:
                raw = sum(grade(item["exercise"], item["answer_key"],
                                {key: value for key, value in section["answers"].items()
                                 if key in self._question_ids(item)})["raw_score"]
                          for item in section["content"])
                section.update(grading="graded", result={"band": band_for(skill, raw),
                                                         "raw_score": raw, "total_questions": 40})
            return self.view(row)

    def audio(self, session_id, token, part):
        with self.store.edit(session_id) as (row, _):
            self._authorize(row, token)
            section = row["state"]["sections"]["listening"]
            self._editable(section)
            if part != section["audio_part"] or not 0 <= part < len(section["content"]):
                raise PracticeError("mock_audio_unavailable", "Audio không ở phần đang phát.", 409)
            exam_id = row["state"]["exam_id"]
            item_id = section["content"][part]["exercise"]["id"]
        data = self.catalog.audio(exam_id, item_id)
        if data is None:
            raise PracticeError("mock_audio_unavailable", "Audio của phần này chưa sẵn sàng.", 404)
        return data

    def complete_audio(self, session_id, token, part):
        with self.store.edit(session_id) as (row, _):
            self._authorize(row, token)
            section = row["state"]["sections"]["listening"]
            self._editable(section)
            if part < section["audio_part"]:
                return self.view(row)
            if part != section["audio_part"] or part >= len(section["content"]):
                raise PracticeError("mock_audio_unavailable", "Audio không ở phần đang phát.", 409)
            section.update(audio_part=part + 1, audio_offset=0)
            return self.view(row)

    def sync_speaking(self, session_id, token):
        with self.store.edit(session_id) as (row, _):
            self._authorize(row, token)
            speaking_id = row["state"].get("speaking_id")
            if not speaking_id or row["state"]["sections"]["speaking"]["status"] == "submitted":
                return self.view(row)
        try:
            info = self.graders.read_speaking(speaking_id)
        except GradingUnavailable as error:
            raise PracticeError("mock_speaking_unavailable", str(error), 503) from error
        with self.store.edit(session_id) as (row, jobs):
            self._authorize(row, token)
            section = row["state"]["sections"]["speaking"]
            if info["submitted"] and section["status"] == "active":
                result = {"band": info["band"]} if info["band"] is not None else None
                section.update(status="submitted", grading="graded" if result else "pending", result=result)
                if result is None:
                    jobs.add("speaking")
            return self.view(row)

    def grade_one(self):
        job = self.store.claim()
        if job is None:
            return False
        skill, state = job["skill"], job["state"]
        section = state["sections"][skill]
        result = None
        submitted = skill == "writing"
        delay = min(300, 2 ** min(job["attempts"], 9))
        try:
            if skill == "writing":
                result = self.graders.grade_writing(section["content"], section["answers"], job["session_id"])
            else:
                info = self.graders.read_speaking(state["speaking_id"])
                submitted = info["submitted"]
                if submitted and info["band"] is None and not info.get("review_pending"):
                    info = self.graders.read_speaking(state["speaking_id"], grade=True)
                if info["band"] is not None:
                    result = {"band": info["band"]}
                elif info.get("review_pending"):
                    delay = 120
                elif not submitted:
                    delay = 15
            if result is not None and not valid_band(result.get("band")):
                result = None
        except Exception:
            logger.exception("Mock %s grading attempt %s failed", skill, job["attempts"])
        self.store.finish(job, result, delay, submitted=submitted)
        return True

    def assistant(self, session_id, token, message):
        with self.store.edit(session_id) as (row, _):
            self._authorize(row, token)
            state = row["state"]
            section_name = state["current_skill"] or "chưa bắt đầu"
            section = state["sections"].get(section_name, {})
            completed = [skill for skill, item in state["sections"].items() if item["status"] == "submitted"]
            next_skill = next((skill for skill in SKILLS if state["sections"][skill]["status"] == "ready"), None)
            waiting = [skill for skill, item in state["sections"].items() if item["grading"] == "pending"]
            remaining = int(self._remaining(section)) if section else 0
            memo = state["assistant"]
            active = section.get("status") in ("active", "paused")
            query = message.casefold()
            if any(word in query for word in ("đáp án", "answer key", "transcript", "bài mẫu")):
                reply = "Đáp án và bài mẫu được giữ kín trong phiên thi."
            elif "tóm tắt" in query or "summary" in query:
                if memo["summary"]:
                    prior = memo["summary"]
                    reply = f"Ở checkpoint trước, {prior['current_state']} {prior['risks_and_next_step']}"
                else:
                    reply = f"Hiện tại: {section_name}. Đã nộp: {', '.join(completed) or 'chưa có phần nào'}."
            elif any(word in query for word in ("giờ", "time", "phút")) and active and section_name in LRW:
                minutes, seconds = divmod(remaining, 60)
                reply = f"Còn {minutes:02d}:{seconds:02d} trong phần {section_name}."
            elif any(word in query for word in ("tiếp", "next")):
                reply = f"Phần tiếp theo là {next_skill}." if next_skill else "Xem trạng thái các phần trên trang Thi thử."
            else:
                reply = "Hãy xác nhận trước khi nộp. Đáp án được giữ kín trong phiên thi. Bạn có thể hỏi giờ còn lại hoặc phần tiếp theo."
            memo["history"].append({"question": message, "reply": reply})
            compacted = sum(len(turn["question"]) + len(turn["reply"]) for turn in memo["history"]) > 2400
            if compacted:
                summary = {
                    "goal": f"Hoàn thành phiên thi {state['title']}.",
                    "constraints": "Mỗi phần có thời gian riêng, cần xác nhận nộp, giữ kín đáp án trong phiên.",
                    "completed": ", ".join(completed) or "Chưa nộp phần nào.",
                    "current_state": f"{section_name}, {section.get('status', 'chưa bắt đầu')}, còn {remaining} giây.",
                    "risks_and_next_step": f"Chờ chấm: {', '.join(waiting) or 'không'}. Tiếp theo: {next_skill or 'xem tiến độ phiên'}.",
                }
                if not validate_summary(summary):
                    raise RuntimeError("Mock assistant compaction requires all five summary fields")
                memo.update(summary=summary, history=memo["history"][-2:])
            return {"reply": reply, "compacted": compacted}
