---
status: unshaped
kind: feature
appetite: small
lane: public
---

# Put one column of a project's default view back to its starting width

> **Candidate, not a contract.** `code cairn feature` promotes it into `spec/{slug}/GOAL.md`,
> where appetite, non-goals and R-IDs are negotiated. Body sections mirror the GOAL template so
> promotion is a move-and-fill.

## Problem

`list-column-widths` lets an editor make their current column widths the project's default
("Make this the project's view"). A person's own width for a column can be put back with a
double-click on its handle, which falls back to the project's default for that column, and only
then to the column's starting width. Nothing takes a column out of the project's default: an
editor who double-clicks sees the project's width again, and making the view the project's
stores their current widths, which include it. Once a project has a default width for a column,
that column can't return to its starting width (the one computed from what the column holds)
for anyone.

## Why it was deferred

Found by the adversarial review of the `list-column-widths` plan (F6, 2026-12-03). That cycle's
contract (its R3 and R4) doesn't ask for it, and the foreman ruled not to widen the cycle.

## Outcome / vision

An editor can put one column of the project's default view back to its starting width, so that
everyone without their own width for it sees the starting width again.

## Sketch of the acceptance criteria

- **R1** — WHERE the viewer is one of the project's editors, they SHALL be able to remove one
  column's width from the project's default view, writing one activity row on the project.
  Everyone without their own width for that column SHALL then see its starting width.

## Notes

- Candidates: a double-click by an editor whose own width is already unset, or an item in the
  view control ("Reset column widths to their defaults"), or a menu item in the column's menu.
- The store is `widths` in `cairn.db.views` (`view_default`); the fallback order is in
  `cairn.db.widths`.
- Found by: `list-column-widths` plan review, F6.
