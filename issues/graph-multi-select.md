---
status: unshaped
kind: feature
appetite: big
lane: public
---

# Select several nodes on the graph and act on them together

> **Candidate, not a contract.** `code cairn feature` promotes it into `spec/{slug}/GOAL.md`,
> where appetite, non-goals and R-IDs are negotiated. Body sections mirror the GOAL template so
> promotion is a move-and-fill.

## Problem

On the graph (`spec/graph-view/`) a person moves one task's date at a time. When a stretch of work
slips, every task in it has to be dragged in turn, and the gaps between them drift as they go.

## Why it was deferred

The maintainer accepted a smaller v1 for `graph-view` on 2026-12-03: a read-only timeline plus
drag to a date, with multi-select (the graph seed's R4) a later seed. Not a defect.

## Outcome / vision

A person selects several nodes (a box drawn around them, or a modifier click) and drags them
together: each moves by the same number of days, keeping their spacing, each under its own rights
and with its own line in its history. Later, the same selection might link them in a chain.

## Sketch of the acceptance criteria

- **R1** — A person SHALL be able to select several nodes, and see which are selected.
- **R2** — WHEN they drag a selection sideways, every selected task they may change SHALL move by
  the same number of days, each writing its own activity row; IF any may not be changed, THEN
  the move SHALL say which and change none.

## Notes

- Open for shaping: all-or-nothing against partial moves; one request or one per task; linking a
  selection; keyboard selection.
- Builds on: `graph-view`'s drag, and `graph-link-draw` if a selection can link.
- Found by: the `graph-view` shaping, 2026-12-03.
