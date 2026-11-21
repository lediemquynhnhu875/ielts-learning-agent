# Unified learning server review

Reviewed 2026-11-21 after moving integration onto a branch based on main.
No blocking defects found in the reviewed integration. This was a code review;
the parent agent is running the full verification suite separately.

## Reviewed behavior

- api/main.py installs Reading/Listening, Speaking and UC05/UC06 routes in one
  FastAPI process. The personalization adapter never starts ThreadingHTTPServer
  or a second process. The legacy demo starts its own server only when explicitly
  invoked through its main() entrypoint.
- The learning page is served at /learning and /learning/; its existing absolute
  API URLs resolve on the shared origin. Personalization paths and HTTP methods
  do not collide with practice routes.
- Personalization state remains lazy. Importing or starting the common API,
  fetching health, static pages or OpenAPI does not construct DemoRuntime or
  create demo learner files.
- DemoService serializes requests, shares existing runtime/graphs and uses the
  same dispatch for legacy and unified HTTP entrypoints. UC05 approval/rejection
  and UC06 answers pass the fixed demo learner ID to existing ownership checks.
  Proposed plans are not automatically accepted.
- Existing durable local checkpoints remain in use. Restart and reset rebuild
  that runtime without replacing graph semantics. Reset targets only the four
  known local demo state filenames.
- Router lifespan flushes the initialized LLM client on shutdown; unused runtime
  is not created for shutdown. Main migration and worker cleanup paths
  remain present.
- Packaging includes ielts_agent and app, dashboard HTML, planner/SRS skill
  contracts and SQL resource. Immediate Speaking and graph imports plus
  personalization LiteLLM are declared dependencies.
- PostgreSQL UUID text-loader overrides are connection-local in all three
  personalization repository factories. Repository import no longer changes
  UUID decoding globally for the UC04 database.
- UC09 Speaking defaults target the common backend while explicit backend/public
  URL overrides and existing service token policy remain intact.

## Boundaries and verification

- Personalization remains the existing local single-demo-learner workflow. It
  does not link real Reading/Listening attempts or Speaking assessments to study
  plans. Its API remains a local demo surface, including reset. Documentation
  and delivery should make that boundary clear.
- Existing UC04 bearer checks and Speaking route policy remain as before.
- Added tests cover lazy initialization, shared page/schema, explicit acceptance,
  rejection reasons, foreign learner access, SRS restart/history, malformed JSON,
  reset, client flush and global UUID isolation. This review did not execute tests.
- Stash/frontend merge conflicts are resolved. Final test results and inherited
  suite limitations are recorded in `testing.md`.


## Existing main-suite failures: source diagnosis

Parent reported 20 failures in the full inherited suite; the 23 new integration
cases passed. Read-only source comparison found no diff from main in Speaking
workflow.py/exam_api.py/grading-contract tests or UC05 planner tests, validators
and capacity code (`git diff --quiet main -- ...` exited 0).

- Speaking workflow_for stores GradingWorkflow objects in the module-level
  _WORKFLOWS map indefinitely. Each object owns an open sqlite3 connection. No
  cleanup/eviction closes those cached connections when HTTP tests finish.
  TemporaryDirectory cleanup therefore cannot delete grading-workflow.sqlite3
  on Windows, consistent with the reported WinError 32 failures. This lifetime
  predates the router consolidation.
- UC05 VALID_JSON_RESPONSE in test_uc05_study_planner.py provides activities only
  for week 1 and omits skill on both targeted activities. Unchanged business
  validation requires an activity in every week up to the computed horizon
  (at most six) and an explicit matching skill for targeted weaknesses. Thus the
  fixture called valid by older happy/retry tests is rejected by main's current
  validator. This mismatch does not originate in the HTTP adapter.

These source-based diagnoses were subsequently corroborated by parent execution
of one representative case from each family using pristine main source at
`.cache/uc09` through PYTHONPATH. All 20 failures were not separately rerun on the
baseline. No new regression was observed; the full inherited suite is not green.
