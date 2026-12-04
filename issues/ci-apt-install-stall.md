---
status: adopted:ci-apt-install-stall
kind: test
appetite: small
lane: public
---

# A stalled apt mirror times out the browser smoke

> **Candidate, not a contract.** `code cairn feature` promotes it into `spec/{slug}/GOAL.md`,
> where appetite, non-goals and R-IDs are negotiated. Body sections mirror the GOAL template so
> promotion is a move-and-fill.

## Problem

The smoke jobs install Playwright's system dependencies with `playwright install --with-deps`,
which runs apt on a fresh runner. On one run (PR #45, job 144355741030) apt fetched 35.1 MB in
12 min 31 s (46.7 kB/s) from the runner's Ubuntu mirror, and the smoke job hit its 15-minute
timeout at step 14. A normal install takes about 40 s. The browser download itself took 3 s; a
cache of it would not help. The fonts apt installs set the text metrics the smoke measures, so
the step can't simply be skipped.

## Outcome / vision

A slow mirror costs a retry, not a timed-out smoke: the install step has its own bound and tries
again, so the smoke keeps its time.

## Sketch of the acceptance criteria

- **R1** — WHEN the dependency install runs past its own bound, it SHALL be stopped and tried
  once more, and the job SHALL fail with the install named if the retry stalls too.
- **R2** — A normal run's smoke job SHALL take no longer than today.

## Notes

- Options: `timeout-minutes` on the install step plus a retry; a different mirror; a cached
  `.deb` set keyed on the runner image.
- Found by: the ci-test-shards cycle, 2026-12-03.
