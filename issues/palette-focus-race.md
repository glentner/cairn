---
status: adopted:smoke-serve-teardown
kind: test
appetite: small
lane: public
---

# The palette's smoke step waits for focus to come back, instead of reading it once

> **Candidate, not a contract.** `code cairn feature` promotes it into `spec/{slug}/GOAL.md`,
> where appetite, non-goals and R-IDs are negotiated. Body sections mirror the GOAL template so
> promotion is a move-and-fill.

## Problem

Step 17 (`tests/browser/palette.py`) focuses the quick-add field, opens the palette with the
chord, closes it with Esc, and then reads `document.activeElement` once. If the page puts focus
back a moment after the palette reports itself closed, that single read fails: "focus didn't return
to the quick-add field". CI failed on it twice on 2026-12-02, once on `main` after #21 and once on
this roadmap's own tidy PR, which changes no code; both reruns passed.

## Why it was deferred

Found while merging docs-only work. The palette itself behaves; the check reads too early.

## Outcome / vision

- The check waits for focus to return (Playwright's `to_be_focused`, with its usual timeout)
  rather than reading once, here and at any other one-shot focus read in the browser steps.
- Step 17 passes repeatedly under CI's load.

## Sketch of the acceptance criteria

- **R1** — Every focus assertion in `tests/browser/` SHALL wait for the expected element to have
  focus, up to a bound, instead of reading `document.activeElement` once.
