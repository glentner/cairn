---
status: adopted:sorted-list-fixes
kind: feature
appetite: small
lane: public
---

# A sorted list still moves a task to another section by drag

> **Candidate, not a contract.** `code cairn feature` promotes it into `spec/{slug}/GOAL.md`,
> where appetite, non-goals and R-IDs are negotiated. Body sections mirror the GOAL template so
> promotion is a move-and-fill.

## Problem

While a list is sorted, nothing drags but sections: rows have no grip and their containers no
Sortable (`projects/list.html`, `components/section.html`). That was by design, since a sorted
list's order isn't the manual order a drag would write. But it also takes away the only way the
list offers to move a task to another section or lane, and nothing says why: a person who has
sorted by due date finds the grips gone and doesn't know that clearing the sort brings them back.

The board already does the other half: sorted, its cards drag between columns but not within
one (`data-no-reorder`).

Found by the maintainer using a real project, 2026-12-04.

## Outcome / vision

Sorting changes how a list is read, not what a person can do to it: a task drags to another
section or lane in a sorted list as in the board, and lands where the sort puts it there.

## Sketch of the acceptance criteria

- **R1** — WHEN a list is sorted, an editor SHALL be able to drag a row to another section, or to
  another lane of a grouped list, and it SHALL land in its sorted place there, as a sorted board's
  card does.
- **R2** — A drag within one section (or lane) of a sorted list SHALL NOT reorder it, and SHALL
  say why where the drop would have gone (the sort keeps the order; clear it to arrange by hand).
- **R3** — Touch SHALL work as the mouse does (the list's touch drag, `issues/safari-and-touch.md`).

## Notes

- Keep the manual order untouched by a sorted drag: the task joins the new section at a defined
  place in its manual order (its end, as the board's drop does today?) so clearing the sort shows
  something predictable. Decide in shaping.
- A small cue on the sort control while sorted (e.g. "Sorted by Due · Clear") may be enough for
  R2's "say why"; shaping decides.
