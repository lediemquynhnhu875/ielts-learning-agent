# UC04 and UC09 refactor validation

## Verified scope
- Backend before/after, excluding Speaking: 841 passed, 75 skipped in both runs.
- UC04 offline eval: 6/6; UC09 offline eval: 6/6.
- Full OpenAPI before/after identical: 81 paths, 38 schemas.
- Wheel built from fresh build directory; imports, OpenAPI and resources verified outside repository.
- 21 SQL/seed files preserved (text line endings normalized for comparison); all 8 Listening audio bundles verified.
- Frontend ESLint: 0 errors, 4 existing warnings in unchanged auth/study files.
- Next route typegen and TypeScript --noEmit passed after archiving stale .next/dev/types generated for old route paths.
- Vitest: 309 passed, 1 pre-existing failure. Every relocated UC04/UC09 test passed.
- Independent review: all findings resolved; no remaining findings. Python AST comparison confirms UC04/UC09 business logic unchanged apart from imports.
- git diff --check passed.

## Coverage limits and existing failures
- No PostgreSQL service or Docker daemon available; DB integration tests skipped.
- Speaking regression run: 215 passed, 20 skipped, 13 failures from Windows SQLite checkpoint file locking during temporary-directory cleanup. A representative linked-UC09 test reproduces the identical WinError 32 on a clean HEAD snapshot.
- Frontend sidebar test expects guest routes without /study; implementation includes /study. Both test and implementation match HEAD exactly and were left unchanged.
- Legacy root tests: test_run_uc05 cannot collect because fakes_uc05.py is absent. Remaining selection: 156 passed, 10 skipped, 10 failures due missing synthetic data and existing planner fixtures. These files/modules were not modified.

## Reproduce
```powershell
python -m pip install -e . --no-deps --no-build-isolation
python -m pytest backend/tests --ignore=backend/tests/speaking -q
python -m ielts_agent.evals.uc04.suite run --label candidate --output-dir .cache/uc04-eval --offline
# UC09 run_suite is also covered by backend/tests/evals.
cd frontend
npm run lint
npx next typegen
npx tsc --noEmit
npm test
```

## Migration boundary
Only UC04/UC09 module ownership and related frontend structure are consolidated. Root pyproject.toml continues packaging app/ and prototypes.writing. Existing ielts_agent.api.main remains compatible; ielts_agent.main is the canonical entrypoint. No migration content, seed content, API payload, authentication or grading policy changed.
