# Unified server completion — 2026-11-21

All seven plan tasks are complete (100%); status `completed`. There are no phase
files. Branch `feat/unified-learning-server` is based on updated main `69e41f4`.
Merge conflicts are resolved and the backup stash is retained. No integration
push has been made. Integration commits are on `feat/unified-learning-server`,
which has no upstream configured.

Reading/Listening, Speaking and UC-05/UC-06 share FastAPI at port 8000, including
`/exam`, `/learning` and shared `/docs`. Personalization retains 14 API endpoints,
plan approval/resume, SRS and its existing local demo state. No live assessment
synchronization is claimed. Writing stays on 8765 and Next.js on 3000.

The local adaptive UC-01 implementation is removed as requested. Main's existing
placement frontend and data are preserved; the placement page, navigation and
migration tests have zero diff from main. Frontend/UC-09 Speaking defaults,
packaging, startup docs and journal are synchronized with the implementation.

## Verification outcome

All 23 new integration cases and all 308 frontend tests passed. Focused final
regressions passed 144 tests, with two skipped. Lint, Next.js route
type generation + TypeScript, editable install, dependency consistency, wheel
build/resources, compile and whitespace checks passed.

Full backend + root suite: 1080 passed, 85 skipped, 20 failed, 69 warnings and
15 passing subtests, with the obsolete CLI test module excluded. The full suite
is not green. Twelve failures concern existing Windows SQLite cleanup and eight
concern an outdated UC-05 fixture; representative failures from both families
were reproduced with pristine main source. No new regression was observed.
Details and limits are in `testing.md`; implementation review is in `review.md`.
