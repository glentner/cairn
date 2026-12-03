---
status: unshaped
kind: fix
appetite: small
lane: public
---

# A task due far away draws a graph millions of pixels wide

> **Candidate, not a contract.** `code cairn feature` promotes it into `spec/{slug}/GOAL.md`,
> where appetite, non-goals and R-IDs are negotiated. Body sections mirror the GOAL template so
> promotion is a move-and-fill.

## Problem

A task's due date takes any ISO date (`tasks._clean_date`), so a slip of the keyboard ("2206"
for "2026") or a placeholder such as 9999-12-31 is stored as given. The graph fits its span at
no fewer than 8 px a day, so one such task stretches the canvas to the date: a single task due
9999-12-31 drew a canvas about 23 million px wide and a page of about 15 MB in `graph-view`'s
review (2026-12-03). The list and the board show the date and are unaffected.

## Why it was deferred

Out of `graph-view`'s scope (the foreman's ruling on review 1, 2026-12-03): the geometry lays
any date out without raising, and the fix is a decision about dates, not about the graph.

## Outcome / vision

A far or mistyped date neither breaks nor bloats the graph, and the person who typed it has a
chance to notice it.

## Sketch of the acceptance criteria

- **R1** — WHEN a project holds a task due far from the rest of its span, the graph SHALL draw
  in a bounded width and page size.
- **R2** — The task SHALL still be found on the graph, and its date shown as stored.

## Notes

- Open for shaping: refuse or warn on dates far from today when they're entered; draw far tasks
  at the canvas's edge, past a break in the axis; or cap the span and list what lies beyond it.
- Found by: `graph-view`'s blind review 1, 2026-12-03 (`spec/graph-view/REVIEW.md`).
