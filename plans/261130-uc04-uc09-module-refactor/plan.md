---
status: completed
scope: UC04 Reading/Listening and UC09
---
# UC04 and UC09 module refactor

Approved design: backend/src/ielts_agent with feature-owned modules; frontend feature-owned APIs/components and platform route groups.

## Constraints
- Preserve API URLs, request/response models, auth, timing, grading and answer redaction.
- Preserve SQL migration bytes/checksums and seed data.
- Speaking, Writing and Planning only receive necessary path/import updates.
- Keep root Python packaging temporarily for existing app/prototypes packages.

## Reviewed plan
Reviewed by scope_review: preserve lazy catalog imports, shared validators and resource fingerprinting; update src path calculations.

## Phases
- [x] Scout callers/resources and baseline: 841 passed, 75 skipped (no test PostgreSQL).
- [x] Move Python package to src and consolidate UC04, practice and UC09 modules.
- [x] Organize scoped backend tests and frontend feature/route ownership.
- [x] Update packaging, docs, offline evaluation fingerprints and resource paths.
- [x] Run regressions, offline evals, frontend checks, package verification and independent review.

## Acceptance
- Generation, publication, practice, mock timing/resume/grading regression tests pass.
- UC04/UC09 offline eval cases pass.
- Unified API and unrelated resource smoke checks pass.
- Packaged skills, SQL, seeds and audio remain available.

## Validation limits
PostgreSQL tests require CI/a running test database. Broader suites retain pre-existing failures (Windows SQLite cleanup, sidebar menu assertion, missing legacy test fixtures/data). See validation.md. No code-review findings remain; public OpenAPI is identical.
