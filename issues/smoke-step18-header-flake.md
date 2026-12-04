---
status: adopted:smoke-waits-for-state
kind: test
appetite: small
lane: public
---

# Smoke step 18's header check reads once and can catch a transition

> **Candidate, not a contract.** `code cairn feature` promotes it into `spec/{slug}/GOAL.md`,
> where appetite, non-goals and R-IDs are negotiated. Body sections mirror the GOAL template so
> promotion is a move-and-fill.

## Problem

Smoke step 18 (the list's columns) failed once in CI's Chromium run on the graph view's pull
request (#47), at its heads-in-view check: with the pane open and the list scrolled to its right
end, the project's header title (`.project__header h1`) was not in view, or not on top. The same
run passed in WebKit; locally the step passed three times out of three, alone under the smoke's
lock; CI's re-run passed.

The check (`tests/browser/columns.py`, near line 484) reads the page once, after a fixed
`_TRANSITIONS` wait, rather than waiting for a state.

## Why it was deferred

Seen once, and not reproduced. The maintainer chose to file it for later rather than spend the
evening on it (2026-12-03).

## Outcome / vision

The check waits for the state it asserts (Playwright's `expect`, or a short poll), so a pane
transition or a redraw still running when it reads can't fail it, while a real regression still
does.

## Sketch of the acceptance criteria

- **R1** — WHEN step 18 checks that the header title is in view and on top, the check SHALL wait
  for that state up to a bound, not read it once.
- **R2** — A header title that is truly hidden SHALL still fail the check.

## Notes

- Suspect: the pane's open transition, or a redraw, still running when the check reads.
- Worth a look: whether the view switch's third option (graph) changed the header's width.
- CI run 47211604936, job 144630177486 (glentner/cairn).
