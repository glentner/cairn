---
status: unshaped
kind: fix
appetite: small
lane: public
---

# A tap, a drag or a scroll during a view transition is lost

> **Candidate, not a contract.** `code cairn feature` promotes it into `spec/{slug}/GOAL.md`,
> where appetite, non-goals and R-IDs are negotiated. Body sections mirror the GOAL template so
> promotion is a move-and-fill.

## Problem

Every htmx swap runs in a view transition (`globalViewTransitions` in `base.html`), and while one
runs, about 300 ms, the browser hit-tests every point to `<html>`. The page already handles that
for a click: `cairn.js` ("View transitions") ends the transition and replays the click on what lies
under the pointer. Nothing does the same for the other inputs, so a person quick enough, or on a
slow device, loses them:

- **A press that starts a pointer drag** on the graph (`pointerdown` lands on `<html>`, so no drag
  starts and no date is posted). Seen in the smoke (step 26) whenever a transition starts just
  before its press: `spec/smoke-waits-for-state/GOAL.md`, *Measured*.
- **A board scrolled while the pane's transition runs** is put back where it was when the
  transition ends. In four traced smoke failures (step 24), the board was set to 120 px about
  200–250 ms after the pane's transition began, and read 0 as it ended.
- **A tap** is probably safe: in the smoke's step 22, a tap on a column's name during a running
  transition opened its menu 12 times of 12 (the tap's click is replayed). Step 22 still failed
  twice in CI with a tap that opened nothing (runs 47268722123 and 47285237622), cause unknown;
  the smoke now reports what lay under such a tap and whether a transition ran, which should say
  whether it belongs here.

The defect is pre-existing: it came with global view transitions (`f330fae`).

## Why it was deferred

Found while fixing the smoke's waits (smoke-waits-for-state, 2026-12-04), whose scope is the tests
only. The foreman ruled the app's side out of that cycle; the maintainer decides its priority.

## Outcome / vision

A press, a drag or a scroll a person makes during a swap's transition does what it would have done
a moment later, as a click already does.

## Sketch of the acceptance criteria

- **R1** — WHEN a pointer press lands on `<html>` during a view transition, the page SHALL end the
  transition and deliver the press to what lies under the pointer, as it does a click.
- **R2** — WHEN a person scrolls the board, the list or the graph during a view transition, the
  scroll SHALL be kept when the transition ends.

## Notes

- The smoke's `--late-transitions MS` option (from smoke-waits-for-state) holds every transition
  late, and is the way to see these by hand.
- Worth deciding first: whether transitions should run at all on the swaps a person acts on next
  (the pane's open, a redraw), rather than replaying every kind of input.
