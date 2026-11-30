# 2026-11-30 — Backend persistence module ownership

## Context

The follow-up request moves the remaining business persistence out of shared
database infrastructure after the UC-04/UC-09 module refactor.

## Changes and decisions

- Speaking persistence moves to `modules/speaking/repository.py`; Writing
  persistence moves to `modules/writing/repository.py`.
- Imported demo corpus persistence moves to
  `modules/learners/synthetic_repository.py`. This does not introduce live
  account or learner-profile management.
- Seed loading moves to `infrastructure/db/seeds/loader.py` and uses package
  resources. Shared database infrastructure retains migrations, SQL, CLI,
  local import and seed assets.
- The remaining persistence, migration and local-import tests move into
  `backend/tests/integration/`. Seed tests also locate bundled resources
  through `importlib.resources`.

Speaking agent code, `app/` and `prototypes.writing` retain their current
business logic. Callers use the new repository paths; API payloads, SQL history,
resource contents and loader behavior must remain unchanged.

## Validation limits and follow-up

Run the PostgreSQL integration cases against a configured test database before
claiming database-backed execution coverage. Preserve the previously documented
baseline failures outside this persistence refactor.

## Final verification

Backend regression selection: **841 passed, 75 skipped**. UC04 and UC09 offline
evaluations each passed **6/6**. OpenAPI is identical and adapter AST comparison
confirms storage behavior was preserved. An extracted fresh wheel imported all
new adapters, management/import modules and the single WritingStorageError type;
all eight audio bundles passed verification. The 21 original SQL/seed assets
retain their contents. Independent review approved with no remaining findings.
PostgreSQL integration remains unverified without a running test database.
