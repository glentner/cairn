---
status: adopted:safari-drag-scrolls-back
kind: fix
appetite: small
lane: public
---

# In Safari, dragging a row while the list is scrolled sideways scrolls it back

> **Candidate, not a contract.** `code cairn feature` promotes it into `spec/{slug}/GOAL.md`,
> where appetite, non-goals and R-IDs are negotiated. Body sections mirror the GOAL template so
> promotion is a move-and-fill.

## Problem

A project's list wider than its view scrolls sideways, with the task column pinned at the left
(`list-wide-columns`, R6: "dragging a task SHALL work as … on `main`"). In WebKit, dragging a row
by its grip while the list is scrolled sideways scrolls the list back towards its left edge as the
row moves: smoke step 18's `drag-scrolled` check (`tests/browser/columns.py:317`–`:328`) finds
`scrollLeft` 881 before the drag and 751 (another run, 801) after. In Chromium it holds still.

**Measured, not read.** The `safari-and-touch` cycle's probe ran the smoke in Playwright's WebKit
(macOS build) on 2026-12-03. With SortableJS's lists made with `scroll: false`, all nine of step
18's checks pass, so the movement is SortableJS's own autoscroll. SortableJS 1.15.7 turns off its
pointer-event path for a Safari user agent that isn't an iPhone, iPad or iPod (`supportPointer`),
so on a Mac it takes its mouse path, where its autoscroll runs; the grip sits within its edge zone
of the view's left side. `src/cairn/web/static/js/cairn.js:626` (`DRAG`) and `:647`, `:663` make
the lists with the default `scroll` options.

Not yet seen in Safari itself: Playwright's WebKit is Safari's engine, but the check belongs on
a Mac's Safari before the fix is designed.

## Why it was deferred

Found by `safari-and-touch`, a test cycle that changes no product code while other cycles are in
`cairn.js`. That cycle's WebKit run marks the check as a known WebKit failure that names this
seed, and fails the step if the check starts to pass, so the fix must remove the mark.

## Outcome / vision

In Safari as in Chromium, a row dragged by its grip on a list scrolled sideways leaves the
sideways scroll where it was, and a long list still scrolls up or down when a row is dragged near
its top or bottom edge.

## Sketch of the acceptance criteria

- **R1** — WHEN a row is dragged by its grip on a list scrolled sideways, in WebKit, the list's
  sideways scroll SHALL stay where it was, and the row SHALL land where it is let go.
- **R2** — WHEN a row is dragged to within reach of a long list's top or bottom edge, in either
  engine, the list SHALL scroll that way, as it does today.
- **R3** — The smoke's known-WebKit-failure mark for step 18's `drag-scrolled` check SHALL be gone,
  and the check SHALL pass in both engines.

## Notes

- **The fix is a decision, not one line.** `scroll: false` would also drop the vertical autoscroll
  a long list needs when a row is dragged near its top or bottom edge. Options to weigh: limit
  SortableJS's autoscroll to the vertical axis (its `scrollFn`, or a smaller `scrollSensitivity`
  on the sideways edge), force its fallback the same way in every engine (`forceFallback`), or
  keep the grip out of the edge zone.
- Related: `spec/list-wide-columns/` (R6, the sideways scroll), `spec/safari-and-touch/` (the
  measurement and the mark).
- Found by: `safari-and-touch` (2026-12-03), its probe's step 18 in WebKit.
