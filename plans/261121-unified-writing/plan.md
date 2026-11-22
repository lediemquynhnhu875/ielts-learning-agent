---
title: Integrate Writing into the shared learning server
status: completed
progress: 100%
priority: P1
branch: feat/unified-learning-server
created: 2026-11-21
---

# Unified Writing server

## Reviewed scope and approach

Extend the existing main-based integration branch. Register the Writing prototype
through a FastAPI adapter in `ielts_agent.api.main:app` on port 8000; retain its
standalone entrypoint for compatibility. Serve its HTML at `/writing` and
`/writing/`, preserving `GET /api/status`, `POST /api/assess` and
`POST /api/suggested-answer` paths and response contracts. Reuse existing
Task 1/2 validation, demo/live grading, RAG rubric, feedback and SQLite logic.
Lazy-load Writing so prototype environment/model overrides do not run during
unrelated module startup. Do not create another HTTP server behind the adapter.

Frontend and UC-09 Writing defaults inherit the common backend address, with
WRITING_BACKEND_URL retained as an explicit override. Remove the old local
frontend 8765 override. Package `prototypes.writing` and its HTML alongside
`app` and `ielts_agent`; exclude official rubric files, local `.env` and SQLite.
Writing live configuration remains in `prototypes/writing/.env` and its role
model/provider variables. Backend 8000, Next.js 3000 and PostgreSQL host 55432
remain the three processes/services needed for the integrated application.

Prior Reading/Listening, Speaking and personalization business logic, storage and
main placement UI are outside this slice. No errors-to-Planning synchronization,
new rubric, changed grading policy, live provider benchmark or push is included.
The user separately requested commits after implementation. Source scout and adapter approach are reviewed before implementation;
final code review and verification are separate gates below.

## Acceptance and verification contracts

- One backend serves all skills and planning; no Writing process on 8765 is
  needed. Existing standalone Writing remains usable when explicitly selected.
- `/writing`, `/writing/` serve HTML and shared OpenAPI lists the three Writing
  API routes. Other modules' routes and lifecycle remain intact.
- Status response preserves model/rubric availability fields without exposing
  secrets. Missing live rubric returns the existing failure contract.
- POST keeps origin checks; foreign origins fail, same-origin/no-Origin server
  calls work. Empty, malformed, non-object and oversized JSON bodies are rejected;
  declared and streamed sizes cannot bypass the existing 4,500,000-byte limit.
- Writing audio/file uploads are not introduced; the existing Speaking upload
  middleware and body-limit behavior remain functional alongside Writing JSON.
- Real demo assessment works with isolated temporary SQLite. Task 1 requires its
  visual payload; Task 2 remains compatible. Live Task 1/2 and suggested-answer
  paths use stubbed model/rubric responses for offline verification.
- Frontend and UC-09 use the shared default and retain explicit Writing override;
  frontend demo/live policy and existing bearer-token boundaries stay unchanged.
- Wheel includes Writing code and HTML but excludes `.env`, rubric and databases.
  Local environment is not loaded simply by importing/starting unrelated routes.
- Focused backend, Writing and frontend checks pass without real provider calls;
  inherited baseline failures and unverified external integrations are reported.

## Tasks

- [x] Scout prototype handlers/config/SQLite and review integration approach.
- [x] Add lazy Writing adapter and retain standalone compatibility.
- [x] Update package resources, frontend/UC-09 defaults and local override.
- [x] Update startup docs, configuration notes and journal.
- [x] Verify route/origin/body/demo/live-stub/Task1/2/SQLite/package regressions.
- [x] Review final changes and reconcile evidence and plan status.

## Verification

- Broader non-Speaking backend plus selected personalization root tests:
  **812 passed, 58 skipped**.
- Writing API tests: **29 passed**, including live grading with model/rubric
  stubs. Legacy Writing unittest suite: **37 passed**.
- Frontend: **309 passed**; lint and TypeScript checks passed.
- Shared-app smoke confirmed three Writing OpenAPI paths and that the prototype
  app was not imported by shared startup.
- Clean wheel built from tracked and new source assets; all seven expected
  resources were present. No `.env`, rubric, databases or removed adaptive
  placement files were included. Editable install was refreshed for the Writing
  package without reinstalling dependencies. Compile and whitespace checks passed.
- Final dependency consistency and Writing code/HTML imports from outside the
  repository root passed.
- Independent code review passed; see `reports/review.md`.

These checks do not claim a green full-repository suite or validated live-provider
band accuracy. The previous broad suite had 20 inherited Speaking/UC-05 failures;
those unchanged failure areas were not rerun in this slice. Selected checks use
stubs and isolated local state. See `reports/testing.md` for commands and limits.

All six tasks are reconciled; no phase files exist. Implementation and review
are complete. Branch remains `feat/unified-learning-server`, without an upstream;
Writing changes are committed on that feature branch, with no push performed.
Earlier completed plans remain unchanged.
