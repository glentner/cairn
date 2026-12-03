# Review: test-app-logging-capsys

## Cycle 1: foreman, at 316b585 (2026-12-03)

Test-only: no line under `src/` changes (the gate checks it against the merge-base). A
foreman-scoped review, not a blind one.

- **The fixtures** (`tests/conftest.py`) read at a glance: a session-wide fixture swaps
  `litestar.app.LoggingConfig` for `LogsThroughPytest` (Litestar's default, minus the root
  logger, with the `litestar` logger handing its records up), and a per-test fixture gives each
  test its own copy of cmdkit's `Application.exceptions`. Each docstring says why; the first
  names the Litestar internal it reaches and what fails if it moves. Two fixtures, not one:
  module-scoped apps are built before any function-scoped fixture runs (GOAL Q1's sub-note).
- **Red on base:** `tests/test_isolation.py` fails 4 of 6 with base's `conftest.py`; the two
  "after" checks need the leaking test to run first, by design. With base's fixtures, the bucket
  test that dropped its workarounds fails with `caplog.text` empty.
- **Mutants:** 4 of 4 turn the isolation tests red (no `loggers` field, a name Litestar doesn't
  build from, a name that doesn't exist, no error-map copy).
- **R5:** the `test_bucket.py` workarounds are gone; the gate greps `tests/` (untracked files
  too) for any other save-and-restore of those objects, 8 forms, none found.
- **R8:** `AGENTS.md` says the suite takes about 3½ minutes.
- **Timing:** about 13 µs a test (0.4 s per 1,000 empty tests, median of 5); the suite's
  median of three is 238 s on the branch against 244 s on base, under the same load: no cost
  beyond noise.
- **The merged tree** (316b585, `main` at 53e6290): ruff clean; pytest 5,235 cases, 0 failures,
  1 skipped (`systemd-analyze` absent here; CI runs it).

Observation, unchanged from base: Litestar starts one queue-listener thread per app built and
never stops it (PLAN § 5).

**Verdict: approved.**
