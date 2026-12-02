---
status: unshaped
kind: fix
appetite: small
lane: public
---

# Keyboard focus can land under the pinned task column

> **Candidate, not a contract.** `code cairn feature` promotes it into `spec/{slug}/GOAL.md`,
> where appetite, non-goals and R-IDs are negotiated. Body sections mirror the GOAL template so
> promotion is a move-and-fill.

## Problem

A project's list that is wider than its view scrolls sideways with its task column pinned at the
left (`.list__task` in `src/cairn/web/static/css/cairn.css`). Shift-tabbing back through a row's
field cells while the list is scrolled can put focus on a cell that the pinned column covers: the
browser counts that cell as in view, because it is inside the scroller's box, so it doesn't scroll
it out from under the pin. The focus ring and the cell are hidden until the list is scrolled back
by hand.

The cell stays reachable: the task's pane holds every value, and scrolling shows it.

## Why it was deferred

Found while planning `list-wide-columns` (its PLAN § 5), and introduced by that cycle: before it,
nothing was pinned. The fix is a `scroll-padding-left` on the view as wide as the pinned column,
but that width is not one CSS value today (the title's track is `minmax(0, 1fr)` with a floor on
the list). `issues/list-column-widths.md` gives the task column a width of its own, which makes the
fix one line, so it waits for that cycle.

## Outcome / vision

Moving focus by keyboard to any cell of a scrolled list always brings that cell fully into view,
beside the pinned column, never under it.

## Sketch of the acceptance criteria

- **R1** — WHEN focus moves by keyboard to a field cell of a list scrolled sideways, the view
  SHALL scroll so the cell lies wholly to the right of the pinned task column.

## Notes

- Likely fix: `scroll-padding-left` on `.view` from the task column's width, once
  `list-column-widths` makes it a CSS value.
- A browser check: scroll a wide list to its right end, shift-tab back to the first field cell,
  and check that `elementFromPoint` at the cell's centre lands in the cell.
- Related: `spec/list-wide-columns/PLAN.md` § 5, `issues/list-column-widths.md`.
- Found by: `list-wide-columns` plan.
