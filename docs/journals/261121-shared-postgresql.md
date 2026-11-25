# 2026-11-21 — Shared PostgreSQL persistence

The unified backend now selects Speaking, Writing and personalization adapters
with the same active DATABASE_URL as Reading/Listening. Numbered migrations
008–011 add domain schemas and the official PostgresSaver checkpoint schema;
existing Reading/Listening, UC-09 and synthetic demo data/contracts stay intact.

Speaking moves six tables, audio and grading workflow checkpoints to PostgreSQL.
Writing moves runs/errors/rubric vectors. Personalization keeps its existing
single demo learner and JSONB domain snapshot, with durable graph checkpoints
and transaction/locking behavior preserving approval and SRS semantics.
There is no request-time DDL or silent local fallback. Standalone Speaking also
defaults to PostgreSQL; local adapters require explicit offline-test injection.

The versioned personalization seed preserves ten weaknesses, baseline plan and
two cards. It uses the existing backend seed loader and EXERCISE_BANK_AUTO_SEED,
with seed-if-absent on first use; no new seed command is added. The import-local
CLI transfers old local stores idempotently, rejects conflicts, retains originals
and requires explicit trust before loading pickle checkpoints.

Storage changes do not add assessment-to-planner links or alter band policy.
Official rubric source files remain configuration; vectors become database state.
Before actual migrations, an ignored SQL backup of about 20 MB was saved under
`.cache/db-backups/`. Four new migrations applied without changing prior SQL or
existing data. The user's EXERCISE_BANK_AUTO_SEED=false remains unchanged.
No previous local application state files were found in inspected repository
locations; no user-data import is claimed. Import fixture tests verify the path
for older stores supplied later.

Real PostgreSQL regression passed 896 tests with no failures or skips; legacy
Writing passed 42, and frontend passed 310 with lint/TypeScript. The actual SQLite
paused-teacher checkpoint imported idempotently and resumed on PostgreSQL without
rerunning graders or changing its source. Clean wheel resources, dependency,
compile and whitespace checks passed. Independent review closed all four findings.
All seven plan tasks are synchronized complete; selected regression coverage does
not claim all inherited Speaking/root tests green or validate live grading.
Changes are committed on the feature branch with no upstream and no push.
