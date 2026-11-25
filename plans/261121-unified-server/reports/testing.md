# Unified server verification — 2026-11-21

Target: `feat/unified-learning-server`, based on main `69e41f4`, combining
Reading/Listening, Speaking and the existing UC-05/UC-06 personalization demo.
The local adaptive UC-01 code was removed; main's placement UI/data are unchanged.

## Passing checks

- All 23 new unified-server and personalization tests passed in the full suite.
- Focused final regressions: **144 passed, 2 skipped** in 9.96 seconds, covering
  unified/personalization APIs, practice/mock grading, demo, planner workflow,
  SRS resume and translation.
- Final frontend: **308 passed**, after adaptive UC-01 removal.
- ESLint passed. `next typegen` followed by TypeScript checking passed; route
  generation was necessary to replace stale types from the former branch.
- `pip install -e ".[dev]"`, `pip check` and wheel build passed.
- Wheel inspection confirmed both Python packages and dashboard resources.
- Python compile and final Git whitespace checks passed; final `pip check` passed.
- Main placement page, sidebar navigation and migration tests have zero diff
  from main after removal of the local adaptive implementation.

## Full inherited suite is not green

Backend + root suite, excluding `tests/test_run_uc05.py`:
**1080 passed, 85 skipped, 20 failed, 69 warnings, 15 passing subtests**.

The 20 failures are in unchanged source/test areas:

- 12 Speaking cases fail during Windows cleanup with WinError 32. The existing
  grading workflow cache retains open SQLite connections after tests complete.
- Eight UC-05 cases use an older fixture missing activities/skill data required
  by the current validator, so the purported valid response is rejected.

One representative failure from each family was reproduced using pristine main
source in `.cache/uc09`, selected through PYTHONPATH. This corroborates the
baseline diagnosis; it does not establish an independently rerun baseline for
all 20 cases. No new integration regression was observed. The unrelated workflow
cache and planner fixtures were not changed to make this refactor's suite green.

`tests/test_run_uc05.py` was excluded from offline verification: it expects a
`main()` function absent from the current script, whose module body performs real
model calls when imported. Skipped tests and this exclusion remain verification
limitations; passing offline tests do not prove live provider/audio integration.

Earlier 817-backend/262-frontend results apply only to the initial integration
stage and are superseded by the expanded counts above. Final code review is
recorded in `review.md`.
