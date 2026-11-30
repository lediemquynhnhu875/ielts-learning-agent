# 2026-11-30 — UC-04 and UC-09 module refactor

## Context

The team requested the agreed backend/frontend structure for Reading/Listening
generation and mock exams. Implementation was scoped to UC-04, related practice
and UC-09; it does not migrate the business logic of Writing, Speaking or
Planning/SRS.

## Changes and decisions

The Python package now lives in `backend/src/ielts_agent/`. Generation,
Listening verification/publication and their repositories belong to
`modules/exercise_bank`; practice belongs to `modules/practice`; mock exam
orchestration, grader adapters and repositories belong to `modules/mock_exams`.
API, integration and unit tests follow these boundaries. Shared SQL migrations
and seed assets remain in `infrastructure/db/` with their existing contents.

Frontend ownership is consolidated under `features/exercise-bank`,
`features/practice` and `features/mock-exams`. Next.js route groups organize
exercise and mock pages without changing their URLs. The canonical backend
entrypoint is `ielts_agent.main:app`; the previous API entrypoint remains valid.

Root `pyproject.toml` remains a compatibility bridge for `app/` and
`prototypes.writing`. Their eventual migration is deferred. Speaking moves with
the package but retains its internal organization; resource paths are adjusted
for the added `src/` level. No database schema or grading policy changes are
part of this refactor.

## Validation and limits

- Backend tests excluding Speaking: **841 passed, 75 skipped**, matching the
  clean baseline selection. PostgreSQL integration was skipped because no local
  PostgreSQL or Docker service was available.
- Both offline evaluation suites passed **6/6** cases. These verify replay
  contracts, not live model quality.
- Full OpenAPI comparison preserved all **81 paths and 38 schemas**.
- Wheel checks preserved **21 SQL/seed assets**; all eight shipped Listening
  audio bundles passed verification from outside the repository.
- The broader Speaking suite reported **13 SQLite locking failures**. A
  representative failure reproduced on clean HEAD; the full suite is not green.
- Frontend lint has no errors; route typegen and TypeScript checks pass after regenerating route caches. Vitest: **309 passed, 1 pre-existing sidebar-menu failure**; both sidebar files match HEAD.
- Legacy tests that require missing fakes/data or existing planner fixtures remain outside this slice's verified coverage.
- Independent review has no remaining findings.

## Follow-up

Run the PostgreSQL integration suite in CI or a configured local test database,
and address the documented pre-existing test failures separately before claiming full-suite coverage. Preserve this scoped migration boundary when moving the remaining
backend modules in later work.
