---
status: adopted:touch-head-one-target
kind: feature
appetite: small
lane: public
---

# One touch target per column in the list's head

> **Candidate, not a contract.** `code cairn feature` promotes it into `spec/{slug}/GOAL.md`,
> where appetite, non-goals and R-IDs are negotiated. Body sections mirror the GOAL template so
> promotion is a move-and-fill.

## Problem

Under a coarse pointer, where the list's head shows (720 px and wider), an editor's column name
cell holds two targets side by side between its resize handles: the name, which sorts, and the
menu chevron, which opens the column's field actions. Each edge's 18 px belongs to the handle, so
the two share what's left. At a column's 80 px minimum that is 42 px: the name gets 18 px and the
chevron 24 px, both under the 44 px a fingertip wants. `list-column-widths` settled the order in
which they give way (the chevron first, then the name), but no order removes the trade-off: two
targets in a narrow middle zone can't both be 44 px wide.

## Why it was deferred

Raised by the `list-column-widths` review (cycle 2, 2026-12-03). That cycle's contract keeps the
head's controls as they are and only sizes them; merging them changes how a tablet sorts, which
is the maintainer's call, not a fix.

## Outcome / vision

By touch, each column name in the head is one target as wide as its middle zone. A tap opens a
small menu: sort ascending or descending (or clear the sort), and, for an editor, the column's
field actions. With a mouse, the head looks and works as it does today.

## Sketch of the acceptance criteria

- **R1** — WHILE the pointer is coarse and the list head shows, each column name cell SHALL hold
  one target between its handles, at least 44 px wide wherever the column is 80 px wide or more.
- **R2** — WHEN the viewer taps a column's name by touch, the system SHALL open a menu offering
  that column's sort and, for an editor, its field actions.
- **R3** — With a mouse, a click on a name SHALL still sort, and the chevron SHALL still open the
  field actions.

## Notes

- Cost: a tablet sort takes two taps instead of one. The trade-off it removes is the head's
  middle-zone split, written once in the coarse-pointer block of `cairn.css`.
- The menu could reuse the column's existing menu (`.pop`), with the sort items added at the top.
- Smoke step 22's touch checks measure the split today; they would measure the one target.
- Found by: `list-column-widths` review, cycle 2.
