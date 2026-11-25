---
title: Unified Reading Listening Speaking and personalization server
status: completed
progress: 100%
priority: P1
branch: feat/unified-learning-server
base_commit: 69e41f4
created: 2026-11-21
---

# Unified learning server

## Scope and implementation

Create the integration branch from updated main, retaining the saved stash of
prior workspace changes. Restore Reading/Listening and Speaking integration on that base. Preserve the
placement UI already present on main; exclude the local adaptive UC-01 work. Use `ielts_agent.api.main:app` as one FastAPI process
on port 8000 for Reading/Listening, Speaking and the existing UC-05 study planner /
UC-06 SRS demo. Writing stays on 8765 and the Next.js frontend on 3000.

Speaking uses an APIRouter plus explicit static and upload-middleware installation;
its standalone entrypoint remains compatible. The personalization adapter exposes
`app.demo_uc05_uc06.DemoService` through 14 existing API endpoints and serves the
packaged dashboard at `/learning` and `/learning/`, without another HTTP server.
It initializes lazily and retains service shutdown cleanup.

Keep existing contracts, main migrations, authentication behavior, plan
approval/resume and local persistence. The carried-over adaptive placement
API, store, service, SQL migration 005, tests and session component are removed;
the main placement frontend and its data remain. Personalization retains `demo-learner`,
seed memory/sample attempts and PERSONALIZATION_DATA_DIR (`.demo_uc05_uc06` by
default); integrating real Reading/Listening or Speaking results into that demo
profile is outside scope. LLM_MODEL selects its LiteLLM provider/model.

Frontend Speaking inherits BACKEND_URL unless overridden; UC-09 also defaults
Speaking to port 8000. Package both Python trees and required templates/runtime
dependencies so the installed application serves every module.

## Acceptance

- A branch based on updated main contains the integration; saved prior changes
  remain recoverable from the retained stash.
- One uvicorn process serves Reading/Listening, Speaking and UC-05/UC-06; the
  main placement UI remains without the removed local adaptive API endpoints.
- `/docs` lists APIs for all three groups; `/exam`, `/static`, `/learning` and
  `/learning/` serve the existing interfaces without route collisions.
- Speaking upload/session/export behavior and existing authenticated routes work.
- All 14 personalization API endpoints retain status/payload behavior; planning
  approval, SRS answers and paused checkpoint resume use existing local state.
- Personalization initializes only when used and closes its LLM resources at
  shutdown; startup of unrelated routes does not initialize the demo.
- Frontend and UC-09 use the common Speaking address by default, preserving
  explicit overrides and separate Writing configuration.
- Install metadata includes both packages and dashboard assets; startup docs
  explain model configuration, state location and remaining demo limitations.
- The new integration tests and frontend checks pass without live model calls;
  inherited suite failures and excluded obsolete CLI tests are reported explicitly
  and distinguished from changes introduced by this integration.

## Tasks

- [x] Create branch from updated main and preserve earlier workspace changes.
- [x] Restore Reading/Listening and install Speaking; preserve main placement UI
  while removing local adaptive UC-01 implementation.
- [x] Add personalization router, dashboard, lazy service and shutdown handling.
- [x] Update frontend/UC-09 defaults and dependency/package declarations.
- [x] Update startup docs, architecture and journal for all three modules.
- [x] Verify expanded API, planning/SRS, persistence, packaging and regressions.
- [x] Review final main-based integration and reconcile verification evidence.

## Verification and caveats

All 23 new shared-server and personalization tests passed within the expanded
suite. Focused final regressions passed 144 tests, with two skipped. Frontend final run: 308 passed; ESLint and Next.js typegen + TypeScript
passed after regenerating stale route types. Editable package installation,
`pip check`, wheel build/resource inspection, compile and whitespace checks passed.

The full backend + root suite (excluding `tests/test_run_uc05.py`) produced
1080 passed, 85 skipped, 20 failed, 69 warnings and 15 passing subtests. The full
suite is not green: 12 Speaking failures concern Windows WinError 32 while
cleaning SQLite files held by an existing workflow cache; eight UC-05 failures
use an older fixture that violates current validation. Source in those failure
areas is unchanged. One representative case from each family also failed with
pristine main source (`.cache/uc09` via PYTHONPATH). No new regression was observed.
The obsolete CLI test module expects a nonexistent `main()` while the current
script performs real model calls during import; it was excluded from offline
verification. See `reports/testing.md` and `reports/review.md`.

All seven tasks are reconciled; this plan has no phase files. Implementation and
review are complete with the above verification caveats. Merge conflicts are
resolved. The backup stash is retained, and this integration has not been
committed or pushed.
