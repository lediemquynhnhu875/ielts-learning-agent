# Shared PostgreSQL implementation review

Independent read-only review of Speaking, personalization, migrations and API
wiring. Writing's persistence implementation was authored by this reviewer;
its checks below are integration observations, not an independent store review.
No full test suite was run for this review.

## Closed findings

All implementation review findings are closed:

1. Standalone Speaking now selects the configured PostgreSQL store; explicit
   offline test injection remains supported. Its lifespan closes the workflow
   connection. The shared main factory also injects its own configured store.
2. WritingStorageError is handled by the Writing router as a sanitized HTTP 503.
3. Local SQLite import now closes each source connection in a finally block.
   Official SQLite saver setup runs on a private memory snapshot so it cannot
   change the source file while preparing legacy checkpoint tables.
4. Existing checkpoint comparison now validates normalized official metadata,
   parent configuration and pending writes as well as checkpoint contents.
   Conflicts refuse import instead of silently dropping changed writes.

## Verified design

- Main passes one Settings.database_url to shared Speaking, personalization and
  Writing storage. Explicit fake Bank injection is the only shared-app path
  selecting offline compatibility stores; failures do not choose SQLite.
- Speaking request ContextVar selects the right store in async and sync routes.
  Every exam-api reference to the previous global store now uses the accessor.
  Postgres sessions use short context-managed transactions and one advisory lock,
  preserving duplicate-request and version-check serialization. Finite allowed
  SQL mappings parameterize values; schema arguments are validated identifiers.
  Stable sequence columns preserve original answer/history ordering.
- A separate cached Speaking PostgresSaver connection uses autocommit, dict rows
  and prepare_threshold=0, with a validated schema and explicit closure on app
  shutdown. Cache keys distinguish app-store instances while persisted checkpoint
  thread IDs survive new processes. No saver.setup DDL executes on requests.
- Personalization snapshots and official checkpoints use the same psycopg
  connection and outer transaction. Request advisory locks and row FOR UPDATE
  serialize multiple workers. Official saver pipeline cursor contexts do not
  independently commit the outer transaction; non-pipeline nested transactions
  use savepoints. Connection contexts close resources on success and failure.
- The transactional checkpoint migration matches installed pinned PostgresSaver
  3.2.1 table/version requirements for both workflow schemas. Replacing concurrent
  index creation with ordinary CREATE INDEX permits the existing transactional
  migration runner to install it safely. New migration files preserve prior
  checksums; the package includes SQL and versioned seed JSON resources.
- Snapshot adapters reuse existing repository/domain methods, approval workflow,
  ownership checks and SRS logic. They do not change band/grading policies. Seed
  insertion preserves existing rows. Domain and checkpoint writes remain grouped
  in one request transaction; explicit reset is the existing reset behavior.
- Trusted local personalization import validates domain models, rejects replacing
  modified PostgreSQL state, copies checkpoint/write records via official saver,
  retains source files and uses an import marker for idempotency.

## Seed and import review

Existing `load_exercise_bank_seeds` initializes personalization fixtures under
its existing EXERCISE_BANK_AUTO_SEED mechanism; no additional seed flag or
parallel seed command was introduced. Seed insertion preserves existing state.
The versioned fixture file preserves the existing simulated learner content.

The explicit `import-local` command reads SQLite sources in read-only mode,
parameterizes PostgreSQL inserts and compares existing full rows before writing.
A conflicting existing row raises and rolls back the relational/Speaking import
transaction. Original source files are retained. Checkpoint import requires an
explicit trust flag; arbitrary supplied pickle files are not loaded silently.
Personalization import has a separate ownership-preserving transaction, refuses
non-pristine destination state and records an idempotent source marker. The CLI
must not be described as one atomic transaction across all module imports.

Official saver conversion keeps checkpoint IDs, parent links and pending writes;
metadata comparison uses the official PostgreSQL normalization rather than
requiring the older SQLite metadata representation verbatim. The added real
SQLite-to-PostgreSQL test verifies repeated import, paused teacher-review resume
without regrading and unchanged source bytes.

## Review outcome and validation

Implementation review approved. The parent reports 9 local-import tests passing
against PostgreSQL, including the real saver conversion, and the earlier focused
personalization/import run passed. Three earlier checkpoint-mock failures were
from execution before the comparison fix; the focused suite now passes.

Final parent validation passed 896 selected tests against real PostgreSQL with
no failures or skips; evidence is recorded in testing/progress reports. Parent
also independently reviewed Writing persistence and approved its real-database
tests, closing the authorship-review separation. The remaining modules and
integration were reviewed independently. No whole-repository green or
provider-quality claim is made.
