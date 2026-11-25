# Shared PostgreSQL verification — 2026-11-21

## Passing real-database regression

**896 passed, no failures or skips**, 72.04 seconds. Tests used the dedicated
`ielts_shared_test` PostgreSQL database through TEST_DATABASE_URL.

Command scope:
`pytest backend/tests --ignore=backend/tests/speaking tests/test_demo_uc05_uc06.py tests/test_uc05_workflow.py tests/test_uc06_agent_resume.py tests/test_translate.py`

Coverage includes nine local-import cases, six personalization cases, five
Speaking PostgreSQL and five Writing PostgreSQL cases, shared HTTP adapters,
full migration history and the existing Reading/Listening seed behavior.
Seed idempotency, planning progress/approval, SRS restart, concurrent access,
transaction rollback and durable checkpoints were exercised.

The checkpoint importer was tested against an actual SQLite checkpoint paused
for teacher review. Importing into the official PostgreSQL saver is idempotent,
resume does not rerun graders, and the original local checkpoint is unchanged.
Trusted personalization pickle import and rejected/conflicting imports use
isolated fixtures; those tests do not imply existing user files were imported.

## Other passing checks

- Legacy Writing unittest suite: **42 passed**.
- Frontend: **310 passed**; lint and TypeScript passed.
- Clean-source wheel: all four new SQL migrations, personalization seed,
  PostgreSQL adapters and import CLI are present; no SQLite, pickle or `.env`
  application-state payloads are packaged.
- `pip check`, Python compile and final Git whitespace checks passed.
- Independent review closed all four findings; see `review.md`.

## Actual database operation

An ignored SQL backup of about 20 MB was saved under `.cache/db-backups/` before
migration. The four new migrations applied successfully without modifying
previous SQL files or deleting existing ledger/content. The user's existing
EXERCISE_BANK_AUTO_SEED=false was preserved; startup seeding was not forced.
No prior local application-state files were found in the inspected workspace
or main-worktree locations, so no actual user-data import was performed. The
CLI remains available for older SQLite/file stores supplied later.

## Verification limits

This run deliberately excludes the inherited Speaking legacy directory and does
not rerun every root test. The prior full-suite baseline failures are not claimed
fixed, and a whole-repository green state is not claimed. No live provider,
audio-capture or band-accuracy benchmark follows from these storage tests.
Existing learner/seed/business logic and assessment-to-planner boundaries remain.
