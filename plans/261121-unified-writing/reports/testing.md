# Unified Writing verification — 2026-11-21

Target: `feat/unified-learning-server`, adding Writing to the existing shared
Reading/Listening, Speaking and personalization backend at port 8000.

## Passing verification

- Broader non-Speaking backend and selected personalization root tests:
  **812 passed, 58 skipped**. Command scope:
  `pytest backend/tests --ignore=backend/tests/speaking tests/test_demo_uc05_uc06.py tests/test_uc05_workflow.py tests/test_uc06_agent_resume.py tests/test_translate.py`.
- Writing API integration: **29 passed**, including stubbed live model/rubric
  paths, origin checks, request bounds, Task 1/2 validation and isolated SQLite.
- Legacy Writing unittest suite: **37 passed**.
- Frontend: **309 passed**; lint and TypeScript checking passed.
- Startup smoke: shared OpenAPI contains all three Writing API paths; the Writing
  prototype module is absent from imports until Writing is used.
- A clean wheel built from tracked plus new source assets contains all seven
  expected resources. It excludes local `.env`, official rubric files, databases
  and removed adaptive placement files.
- Editable install refreshed without dependency changes to register the new
  `prototypes` package. Compile and Git whitespace checks passed.
- Final `pip check` found no broken requirements. Refreshed editable installation
  resolves `prototypes.writing` and its HTML from a CWD outside the repository
  root. Final Git whitespace check passed.
- Independent implementation review passed; see `review.md`.

## Limits

This is selected regression coverage, not a claim that every repository test is
green. The preceding broad suite had 20 inherited failures in Speaking Windows
SQLite cleanup and older UC-05 fixtures; their unchanged failure areas were not
rerun in this task. The existing obsolete CLI test/live-import caveat from that
slice also remains. Skipped and omitted external integration tests do not prove
live provider, microphone, official-rubric extraction or band accuracy.

No real grading provider calls were required. Live Writing still needs its local
Task 1/2 rubric files and configured role models/provider keys. The adapter keeps
prototype persistence; it does not add Planning synchronization.
