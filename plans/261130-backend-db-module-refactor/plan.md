---
status: completed
scope: remaining backend database adapters
---
# Complete backend database module ownership

## Plan
- [x] Inspect remaining DB adapters, callers, shared infrastructure and test resources.
- [x] Move Speaking/Writing storage and imported learner data adapters into feature modules.
- [x] Move exercise seed loading into infrastructure/db/seeds/loader.py; preserve resource data.
- [x] Update imports, persistence test locations and documentation; preserve management CLI.
- [x] Run backend regressions, offline evals, OpenAPI/resource checks and independent review.

## Constraints
Shared SQL migrations, migration ledger, cross-module local import utility and database CLI stay under infrastructure/db. Existing agent/business logic, payloads, SQL bytes and seed contents are unchanged. app/ and prototypes remain in place; their imports follow relocated adapters. Existing DB-dependent tests may skip without a configured test database.

## Validation
- Backend excluding Speaking: 841 passed, 75 skipped; unchanged from prior slice.
- UC04 and UC09 offline evaluations: 6/6 each.
- Full OpenAPI unchanged; four moved adapters preserve non-import AST/storage behavior.
- Fresh wheel outside repository: all adapters, management/import modules, canonical WritingStorageError and eight audio bundles verified.
- 21 SQL/seed assets retain their original content; legacy DB module files absent from wheel.
- Independent review approved with no remaining findings.
- PostgreSQL execution remains skipped without a configured test database.
