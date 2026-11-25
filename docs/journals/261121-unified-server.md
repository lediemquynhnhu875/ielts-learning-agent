# 2026-11-21 — Unified learning server

The integration branch `feat/unified-learning-server` was created from updated
main (`69e41f4`). Earlier workspace changes were saved in a retained stash and
the Reading/Listening and Speaking integration was restored onto the main-based
branch. Following user clarification, the local adaptive UC-01 implementation
was removed. The existing placement UI and data from main remain in place.

Reading/Listening, Speaking and existing UC-05/UC-06 personalization now share
`ielts_agent.api.main:app` on port 8000. Speaking installs its router, assets and
upload middleware; `/learning` serves the existing planning/SRS dashboard.
The personalization adapter preserves 14 demo API endpoints and the plan
approval/resume flow without starting the former separate HTTP server.

Personalization keeps `demo-learner`, seeded sample memory and its local state
under PERSONALIZATION_DATA_DIR (default `.demo_uc05_uc06`). Sharing a server
does not connect live Reading/Listening or Speaking assessments to this demo
profile. LangGraph, LiteLLM, SQLite support and HTML assets are packaged with
the shared app; LLM_MODEL selects the personalization model.

Frontend and UC-09 Speaking defaults use port 8000. Next.js remains on 3000 and
Writing on 8765. Documentation covers startup, model configuration, persisted
state and restarting frontend after environment changes. All 23 new integration tests and 308 frontend tests passed, along with lint,
TypeScript, dependency, wheel/resource, compile and whitespace checks. Focused
final regressions passed 144 tests, with two skipped. The full
backend/root suite remains non-green (1080 passed, 85 skipped, 20 failed): 12
existing Windows SQLite cleanup failures and eight older UC-05 fixture failures.
Representative failures from both families reproduced using pristine main source.
An obsolete CLI test importing live model calls was excluded. No new regression
was observed; the plan reports preserve these verification limits. Merge conflicts
are resolved and the backup stash is retained. Integration changes are committed
on the feature branch, with no upstream configured and no push performed.
