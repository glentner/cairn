---
status: unshaped
kind: fix
appetite: small
lane: public
---

# The browser smoke's console gate misses `console.error`

> **Candidate, not a contract.** `code cairn feature` promotes it into `spec/{slug}/GOAL.md`,
> where appetite, non-goals and R-IDs are negotiated. Body sections mirror the GOAL template so
> promotion is a move-and-fill.

## Problem

The smoke steps that check the console (`tests/browser/sorting.py`, `grouping.py`, `subtasks.py`,
`columns.py`, `step10.py`) listen only for Playwright's `pageerror`, an uncaught exception in the
page. An error the page logs and survives, `console.error` (htmx's swap errors among them), passes
unseen, though the contracts these steps prove say "the console free of errors". The smoke's own
steps 1 to 13 (`tests/browser/smoke.py`) listen for neither.

## Why it was deferred

Seen in `list-wide-columns`' review (`spec/list-wide-columns/REVIEW.md`, cycle 1, seeded
observation S1): the gap is in every step, not that cycle's diff. The reviewer's own listener saw
no console errors in step 18 at 375 to 1440 px.

## Outcome / vision

Every smoke step fails on an error in the browser console, logged or uncaught, with the message in
its FAIL line.

## Sketch of the acceptance criteria

- **R1** — Every browser smoke step SHALL fail when its pages log a `console.error` or raise an
  uncaught error, naming the message.
- **R2** — An error a step provokes on purpose SHALL be named in that step as expected, not
  ignored by a blanket filter.

## Notes

- Likely fix: one shared listener in `tests/browser/step10.py` (`page.on("console")` for type
  `error`, beside `pageerror`) that every step attaches.
- `list-region-refresh`'s plan is taking this on (its R4 holds every smoke step's console free
  of swap errors), so it may close there.
- Related: `issues/list-region-refresh.md`.
- Found by: `list-wide-columns` review, cycle 1.
