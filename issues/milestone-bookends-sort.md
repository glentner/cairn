---
status: adopted:sorted-list-fixes
kind: feature
appetite: small
lane: public
---

# A sorted list puts a milestone at the end of its ties

> **Candidate, not a contract.** `code cairn feature` promotes it into `spec/{slug}/GOAL.md`,
> where appetite, non-goals and R-IDs are negotiated. Body sections mirror the GOAL template so
> promotion is a move-and-fill.

## Problem

A sort is stable over the manual order (`cairn.db.ordering`): rows that tie on the sorted value
keep their manual order. A milestone usually shares its due date with the work that finishes on
it, so in a list grouped by team and sorted by due date the milestone lands wherever the manual
order happened to put it among those ties, often in the middle of them. It reads as one more
task rather than the stretch's end.

Found by the maintainer using a real project, 2026-12-04.

## Outcome / vision

When the sorted value would put a milestone at the edge of a run of tasks, it is drawn there: the
book end of the work that ties with it. A milestone that the sort really places mid-list stays
mid-list.

## Sketch of the acceptance criteria

- **R1** — WHEN a list is sorted and a milestone ties with other rows on the sorted value, the
  milestone SHALL come after them in an ascending sort and before them in a descending one (the
  end of the work, read in the sort's direction).
- **R2** — Ties among milestones, and among tasks, SHALL keep the manual order, as now.
- **R3** — The same order SHALL hold in every lane of a grouped list, on the board's cards, in
  `/api/v1` and the MCP's lists: one answer from `ordering`, as today.

## Notes

- Open for shaping: whether R1 applies to every sort key or only to dates (due, start); a
  milestone that ties on title or assignee may not mean "end of the work".
- Rows with no value still follow in manual order; a milestone with no due date is not moved.
