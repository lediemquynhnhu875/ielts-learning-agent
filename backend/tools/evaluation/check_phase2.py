"""Read-only preflight for the local Phase 2 demo; never prints credentials."""

import json
from pathlib import Path
import sys

from dotenv import dotenv_values
import httpx

ROOT = Path(__file__).resolve().parents[1]


def main():
    env = dotenv_values(ROOT / ".env")
    headers = {"Authorization": "Bearer " + env["API_TOKEN"]} if env.get("API_TOKEN") else {}
    failures = []

    def get(label, url, private=False):
        try:
            response = httpx.get(url, headers=headers if private else {}, timeout=30)
            response.raise_for_status()
            return response
        except httpx.HTTPError as error:
            failures.append(label)
            print(f"FAIL {label}: {type(error).__name__}")
            return None

    for skill in ("reading", "listening"):
        response = get(skill, f"http://127.0.0.1:8000/api/exercises?skill={skill}", True)
        if response is None:
            continue
        items = response.json()["items"]
        print(f"{skill}: {len(items)} verified items on first page")
        if not items:
            failures.append(skill + " empty")
        for item in items[:2]:
            print(f"  {item['id']} | {item['title']} | {item['question_count']} questions")
        if skill == "listening" and items:
            audio = get("listening audio", f"http://127.0.0.1:8000/api/exercises/{items[0]['id']}/audio", True)
            if audio is not None:
                if not audio.content.startswith(b"RIFF"):
                    failures.append("invalid WAV")
                print(f"  WAV: {len(audio.content)} bytes")

    speaking = get("speaking", "http://127.0.0.1:8010/api/exam/capabilities")
    if speaking is not None:
        data = speaking.json()
        print("speaking:", json.dumps({k: data.get(k) for k in ("stt_ready", "grading_ready", "descriptors_ready", "configuration_error")}, ensure_ascii=False))
        if not all(data.get(k) for k in ("stt_ready", "grading_ready", "descriptors_ready")):
            failures.append("speaking configuration")
    writing = get("writing", "http://127.0.0.1:8765/api/status")
    if writing is not None:
        print("writing:", json.dumps(writing.json(), ensure_ascii=False))
        if not writing.json().get("rubric_ready"):
            failures.append("writing rubric")
    frontend = get("frontend proxy", "http://127.0.0.1:3000/api/backend/exercises")
    if frontend is not None:
        print("frontend proxy: HTTP 200")
        if frontend.json().get("total", 0) < 2:
            failures.append("frontend exercise bank")
    print("Preflight:", "PASS" if not failures else "FAIL: " + ", ".join(failures))
    print("Configuration checks do not replace a live Speaking/Writing assessment.")
    return bool(failures)


if __name__ == "__main__":
    sys.exit(main())
