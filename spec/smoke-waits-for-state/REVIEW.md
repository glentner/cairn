# Review: smoke-waits-for-state

## Cycle 1: blind, at f7ab558 (2026-12-04)

One fresh reviewer worked from the GOAL, the rubric and the mutation guide, and the diff against
cc06a95 with `spec/` excluded. `src/` is unchanged. Gate green (pytest 5,549); the whole smoke,
alone under the lock, 26 of 26 in Chromium and in WebKit, each also under `--late-transitions 400`.
Evidence is in `.local/review1/`.

- **F1 (high, confirmed): the smoke's FAIL line cuts off R2's report.** `smoke.py:1915` keeps the
  first 400 characters of the error; `StepFailed`'s prefix (the last check's reason) and
  Playwright's timeout line come first, so `answered()`'s account of the inputs, the transitions
  and what lies under the point is cut to "i". Run alone (`python -m tests.browser.graph`) the
  report is whole; CI runs the smoke, so CI never shows the part R2 exists for. Same for step 22's
  tap. Mutants S26-nosend (Chromium, WebKit) and W-notransitions under late 400.
- **F2 (low, survivor): the guard's exemption isn't pinned to `waits.py`.** `path != SHARED` →
  `path.parent != BROWSER` (exempts all of `tests/browser/`) survives; the sample runs under
  `tmp_path`. The three planted offences in real files are caught.
- **F3 (low, survivors): `waits.sent` and `waits.until` have no test of their own.** `fullmatch` →
  `search`, the method check dropped, and `until` reading once all survive steps 18–26. Behaviour
  at HEAD is right (`probe_sent.py`, 8 cases).
- **R1, R3, R5, R6:** met. Four one-line `src/` regressions (header covered twice, board scroll
  reset, graph drop sends nothing) each fail their step, in both engines.
- **R4:** the reviewer ran `--late-transitions 400` only (steps 18, 24, 26 each 5 of 5 at HEAD); the
  probe's `--starts`, `--held` and `--cpu` rows were out of its scope.
- **R7:** Chromium sum of step times, base 417.9 s, HEAD 475.7 s (+57.8 s, +13.8 %); steps 14
  (+14.8), 19 (+11.8), 22 (+6.6), 24 (+4.0).

## Foreman ruling (2026-12-04)

Changes requested.

- **F1:** fix it. The FAIL line SHALL carry `answered()`'s report whole, whatever precedes it: the
  report can't be what the cut drops. Pin it with a test that formats a step failure with a long
  prior reason and a long Playwright line and finds the report's text in the line the smoke prints.
- **F2:** pin it. A guard sample placed as a file under `tests/browser/` other than `waits.py` is
  caught; the same text in `waits.py` is not.
- **F3:** pin it. Plain unit tests of `sent` (full-path match, method) and `until` (polls until the
  state arrives, fails with what it last saw) that need no browser.
- **R4:** accepted on the build's own `verify/repro.py` record (every row 5 of 5 at HEAD under
  `--starts`, `--held` and `--late 400`, 10 of 10 under load, base red as the GOAL predicts),
  together with the reviewer's independent late-400 runs. Not re-run in the fix check.
- **R7:** numbers stand as measured; whether +14 % fits is the maintainer's call at the PR, made
  against the CI envelope.
- The six remaining substring predicates the reviewer listed: no finding. The build's sweep
  covered the 15 the GOAL named; any others are not this cycle's.

## Cycle 2: blind fix check, at 7da5622 (2026-12-04)

A fresh reviewer checked the fix (f1d351c..7da5622) against cycle 1's findings and the ruling,
reusing cycle 1's harnesses. Gate green (pytest 5,554); the whole smoke alone under the lock, 26
of 26 in Chromium and in WebKit; Chromium sum of step times 469.1 s. Evidence is in `.local/review2/`.

- **F1:** carried out. S26-nosend through the whole Chromium smoke prints the inputs report whole
  after the cut; a failure without `answered()` (S24-reset) prints as in cycle 1, and five plain
  failures print exactly as base's expression did.
- **F2, F3:** carried out and pinned; every cycle-1 survivor and four new mutants are killed.
- **N1 (low, survivor):** the F1 test built `waits.Unanswered` by hand, so reverting `answered()`
  to f7ab558's plain `AssertionError` left the suite green.

## Foreman ruling (2026-12-04)

N1 fixed in eb05e07 (`test_a_lost_act_reaches_the_fail_line_whole`, Playwright's own
`TimeoutError` through the real `answered()` with a stub page). Foreman check: N1's mutant fails
that test (exit 1, junit tests=8); restored, 8 of 8 pass and `git diff --quiet` is clean. The
change is test-only, so no third blind cycle. Approved.

R7 for the maintainer: Chromium sum of step times, base about 417 s, head 469–478 s across three
measurements (about +13 %). The PR's own CI run is the measurement that counts.
