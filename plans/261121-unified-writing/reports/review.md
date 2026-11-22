# Writing integration code review

Reviewed 2026-11-21. No blocking defects found in the reviewed integration.
Review was read-only except this report; test results are being gathered by the
parent/tester and are not asserted here.

## Findings

- The Writing router calls the existing prototype functions in the same FastAPI
  process using run_in_threadpool. It does not start ThreadingHTTPServer or a
  background proxy process. Main installs the router beside the existing modules.
- Importing main, fetching the Writing HTML or generating OpenAPI does not import
  prototypes.writing.app, load its local environment, open SQLite or call a model.
  Status imports only when requested and writing_status reports configuration
  without creating a database or calling providers.
- The package-relative settings import supports native package hosting; direct
  python app.py retains its previous local settings import. Legacy Handler uses
  the same extracted status helper and keeps its standalone main guard.
- POST origin validation runs before body parsing or prototype import. Same-origin
  and no-Origin server requests retain the prior contract; foreign origins fail.
  The scheme is derived from the current request, so shared HTTPS is supported.
- JSON collection enforces the existing 4,500,000-byte limit both for declared
  lengths and streamed chunks. Empty, malformed, non-object and invalid declared
  sizes are rejected before model or SQLite work. Speaking middleware is unchanged.
- Assessment, suggested-answer generation, Task 1 visual validation, Task 2 rubric
  retrieval, evidence checks, demo/live behavior and SQLite persistence remain
  in existing prototype functions. The adapter maps suggested-answer failures to
  the existing 502 response and validation failures to the existing 400 response.
- Both Writing page variants use existing absolute API paths on the shared origin.
  Status exposes only model IDs and rubric availability, not API credentials.
- Frontend and UC09 defaults inherit the common backend address and preserve
  explicit WRITING_BACKEND_URL overrides. Existing frontend mode selection and
  token forwarding behavior were not changed by these defaults.
- Packaging includes prototypes.writing code, index.html and the assessment skill
  document. Its explicit resource list does not request local environment files,
  rubric JSON or SQLite data; wheel inspection should verify actual contents.

## Preserved limits and verification requirements

Writing still uses its existing local configuration and rubric files, stores
runs in its existing local SQLite file and has not gained Planning synchronization.
No live provider quality or calibration result follows from consolidating servers.
Wheel-installed live use still needs configuration/rubrics installed separately.

Focused HTTP tests should verify origin rejection before import, unknown/malformed
and streamed oversized bodies, real demo persistence, Task 1 and Task 2 live stubs,
suggested-answer responses, shared OpenAPI and legacy standalone verification.
The parent/tester owns these checks and packaging evidence.
