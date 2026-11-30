"""Server-side adapters for the Writing and Speaking graders used by UC-09."""

import math
import os
from urllib.parse import urlencode

import httpx


class GradingUnavailable(RuntimeError):
    """The full attempt and its grade can be retried by the exam worker."""


def valid_band(value) -> bool:
    return type(value) in (float, int) and 0 <= value <= 9 and value * 2 == round(value * 2)


class MockGraders:
    def __init__(self, *, transport: httpx.BaseTransport | None = None):
        self.writing_url = (os.getenv("WRITING_BACKEND_URL") or os.getenv("BACKEND_URL") or "http://127.0.0.1:8000").rstrip("/")
        self.speaking_url = (os.getenv("SPEAKING_BACKEND_URL") or os.getenv("BACKEND_URL") or "http://127.0.0.1:8000").rstrip("/")
        self.speaking_public_url = (os.getenv("UC09_SPEAKING_PUBLIC_URL") or self.speaking_url).rstrip("/")
        self.speaking_token = os.getenv("UC09_SPEAKING_TOKEN", "")
        self.transport = transport

    def _request(self, method, url, *, timeout, headers=None, body=None):
        try:
            with httpx.Client(timeout=timeout, transport=self.transport) as client:
                response = client.request(method, url, headers=headers, json=body)
                response.raise_for_status()
                result = response.json()
        except (ValueError, httpx.HTTPError) as exc:
            raise GradingUnavailable("Dịch vụ chấm hiện chưa phản hồi hợp lệ.") from exc
        if not isinstance(result, dict):
            raise GradingUnavailable("Dịch vụ chấm trả dữ liệu không hợp lệ.")
        return result

    def grade_writing(self, content: list[dict], answers: dict[str, str], session_id: str) -> dict:
        task_results = {}
        if len(content) != 2 or {task.get("task") for task in content} != {"task1", "task2"}:
            raise GradingUnavailable("Đề Writing cần đủ Task 1 và Task 2.")
        for task in content:
            item_id, kind = task["id"], task["task"]
            essay = answers.get(item_id) or ""
            if not essay.strip():
                task_results[kind] = {"status": "no_response", "band": 0.0}
                continue
            attempt_id = f"{session_id}:{kind}"
            payload = {"task": kind, "prompt_text": task["prompt"], "essay_text": essay,
                       "attempt_id": attempt_id, "mode": "live"}
            if kind == "task1":
                payload["visual"] = task.get("visual")
            result = self._request("POST", self.writing_url + "/api/assess", timeout=240, body=payload)
            band = result.get("overall_band")
            if (result.get("mode") != "live" or result.get("attempt_id") != attempt_id
                    or result.get("status") not in {"final", "provisional"} or not valid_band(band)):
                raise GradingUnavailable(f"Chưa nhận được điểm Writing {kind} hợp lệ.")
            task_results[kind] = {"status": result["status"], "band": band, "run_id": result.get("run_id")}
        task1, task2 = task_results["task1"], task_results["task2"]
        weighted = (task1["band"] + 2 * task2["band"]) / 3
        return {"band": math.floor(weighted * 2 + 0.5) / 2, "tasks": task_results,
                "provisional": any(row["status"] == "provisional" for row in task_results.values())}

    def _speaking_headers(self):
        if not self.speaking_token:
            raise GradingUnavailable("Chưa cấu hình UC09_SPEAKING_TOKEN cho dịch vụ Speaking.")
        return {"Authorization": f"Bearer {self.speaking_token}"}

    def start_speaking(self, session_id: str, content: dict | list[dict]) -> dict:
        if isinstance(content, list) and len(content) == 1:
            content = content[0]
        if not isinstance(content, dict) or not content.get("topic_id"):
            raise GradingUnavailable("Bộ đề chưa có chủ đề Speaking.")
        result = self._request("POST", self.speaking_url + "/api/uc09/sessions", timeout=30,
                               headers=self._speaking_headers(),
                               body={"mock_session_id": str(session_id), "topic_id": content["topic_id"]})
        speaking_id = result.get("id")
        if not isinstance(speaking_id, str) or not speaking_id:
            raise GradingUnavailable("Dịch vụ Speaking chưa cấp mã lượt thi.")
        query = urlencode({"uc09_session": speaking_id})
        return {"id": speaking_id, "url": f"{self.speaking_public_url}/exam?{query}"}

    def read_speaking(self, speaking_id: str, *, grade: bool = False) -> dict:
        url = self.speaking_url + f"/api/uc09/sessions/{speaking_id}"
        if grade:
            url += "/assessment"
        result = self._request("POST" if grade else "GET", url, timeout=240 if grade else 15,
                               headers=self._speaking_headers())
        submitted, band, review_pending = (result.get(field) for field in ("submitted", "band", "review_pending"))
        if (type(submitted) is not bool or type(review_pending) is not bool
                or (band is not None and (not submitted or not valid_band(band)))):
            raise GradingUnavailable("Kết quả Speaking không hợp lệ.")
        return {"submitted": submitted, "band": band, "review_pending": review_pending}
