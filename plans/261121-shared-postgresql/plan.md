---
title: Shared PostgreSQL persistence for all learning modules
status: completed
progress: 100%
branch: feat/unified-learning-server
created: 2026-11-21
---

# Shared PostgreSQL

The unified API explicitly passes its configured DATABASE_URL to Speaking,
Writing and personalization. Existing Reading/Listening and mock-exam tables
remain unchanged. Preserve all API shapes, grading logic, learner ownership,
plan approvals, SRS schedules, durable checkpoints and seed content.

## Reviewed design

- Speaking: six schema-qualified relational tables, stable answer/history order,
  transaction advisory lock matching SQLite serialization, official PG saver.
- Writing: runs/errors/rubric vectors in three schema-qualified tables; preserve
  redacted payloads and error deduplication. Request-local storage selection.
- Personalization: JSONB domain snapshots preserving existing model IDs and
  dictionary semantics, serialized with advisory locks and official checkpoint
  writes in the same transaction. Existing seed content in a versioned JSON file.
- Existing backend seed loader/EXERCISE_BANK_AUTO_SEED is extended; no new seed command.
- New numbered migrations only; official checkpoint DDL is included in the
  project's migration runner. No per-request DDL or silent SQLite fallback.
- Idempotent existing seed-loader integration and non-destructive local-data import, retaining originals.
  Existing Reading/Listening seed commands and database content remain intact.
- Explicit local stores remain available to isolated offline tests only.

Each module's implementation approach was scouted and reviewed before code.

## Tasks and acceptance

- [x] Inspect all stores, SQL contracts, checkpoints and seed conventions.
- [x] Review module transaction and PostgreSQL adapter designs.
- [x] Add numbered migrations, checkpoint DDL, versioned seed and import CLI.
- [x] Switch active shared API stores to the same configured database.
- [x] Verify migrations/seed/import idempotency and existing data preservation.
- [x] Verify real PostgreSQL session/audio/grading, Writing/vector and planning/
  approval/SRS/checkpoint behavior, including restart and concurrency.
- [x] Review changes and update configuration/startup/data-migration docs.

No new assessment-to-planner synchronization or grading-policy change is included.
The existing demo learner remains the same learner; its persistence changes only.
No existing databases, local files or user records will be deleted.

## Completion and verification

Startup, shared schemas, migration/checkpoint DDL, existing seed-loader behavior,
non-destructive import flags and trust requirements are documented. Frontend
wording separates browser-local token state from PostgreSQL application state.
All seven tasks are complete; no phase files exist.

- Real PostgreSQL broad regression: **896 passed**, no failures or skips, in
  72.04 seconds, using dedicated `ielts_shared_test` via TEST_DATABASE_URL.
  Scope: non-Speaking backend plus selected personalization/workflow/SRS/translate
  root tests; see `reports/testing.md`.
- Includes nine local-import, six personalization, five Speaking PostgreSQL,
  five Writing PostgreSQL and shared-API cases, plus full migrations and existing
  Reading/Listening seed tests. Actual SQLite paused-teacher checkpoint import
  is idempotent and resumes on PostgreSQL without re-running graders; source
  checkpoint remains unchanged.
- Legacy Writing: 42 passed. Frontend: 310 passed; lint and TypeScript passed.
- Clean-source wheel includes four SQL migrations, versioned seed, adapters and
  import CLI, excluding SQLite/pickle/.env state. `pip check`, compile and Git
  whitespace checks passed. Independent review closed all four findings.
- Before applying actual database changes, an ignored SQL backup (about 20 MB)
  was saved under `.cache/db-backups/`. Four new migrations applied successfully;
  prior SQL/ledger/data remain intact. EXERCISE_BANK_AUTO_SEED remains false.
- No old application-state files were found in inspected workspace/main-worktree
  locations, so no actual local user-data import was performed. Import fixture
  tests verify migration of older stores supplied later.

The full repository and all inherited Speaking legacy tests were not rerun;
these passing selected checks are not a whole-repository green claim or a live
provider/band-quality benchmark. Implementation, verification and review for
this persistence change are complete. Branch remains feat/unified-learning-server
without upstream. The user subsequently requested commits; changes are committed
on this feature branch and have not been pushed.
Older completed plans remain untouched.
