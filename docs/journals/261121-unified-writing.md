# 2026-11-21 — Writing in the shared learning server

The next integration slice on `feat/unified-learning-server` adds the existing
Writing prototype to FastAPI on 8000. `/writing` and `/writing/` serve its HTML;
status, assess and suggested-answer APIs retain prototype Task 1/2 logic,
validation, rubric selection, model configuration and SQLite persistence.
Writing loads lazily so its local environment rules do not run at main startup.

Frontend and UC-09 Writing defaults inherit the shared backend; the optional
WRITING_BACKEND_URL override and standalone app.py remain compatible. The old
frontend local override to 8765 is cleared. No hidden Writing server is started.
The package includes Writing Python/HTML resources, excluding local secrets,
official rubric files and SQLite data.

Live grading still requires the local Task 1/2 rubric files and role models with
provider keys; demo output is synthetic. Writing errors are not connected to the
Planning profile by this routing change. Verification passed 29 Writing API
cases, 37 legacy Writing unittests, 812 selected backend/personalization tests
(58 skipped) and 309 frontend tests, plus lint, TypeScript, startup/OpenAPI,
packaging/resource, compile, dependency consistency and whitespace checks.
Installed Writing code/HTML also resolved outside the repo root. Independent review passed.
The full repository suite was not rerun; prior inherited Speaking/UC-05 failures
are not claimed fixed. No real provider or band-accuracy benchmark was performed.
All six plan tasks are synchronized complete. Writing changes are committed on
the feature branch, with no upstream configured and no push performed.
