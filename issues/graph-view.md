---
status: adopted:graph-view
kind: feature
appetite: big
lane: public
---

# A graph view: wire dependencies and plan dates by hand

> **Candidate, not a contract.** `code cairn feature` promotes it into `spec/{slug}/GOAL.md`,
> where appetite, non-goals and R-IDs are negotiated. Body sections mirror the GOAL template so
> promotion is a move-and-fill.

## Problem

Dependencies (`spec/task-dependencies/`, #27) and milestones (`spec/milestones/`, #28) give a
project a shape in time, but a list shows it one task at a time. Wiring many links means opening
each task's pane, and planning dates means editing each due date in turn.

## Why it was deferred

The maintainer named it on 2026-12-02 as a view to build after dependencies and milestones land:
it is their visual editor.

## Outcome / vision

A project's view menu offers **Graph**. Tasks and milestones are nodes, dependencies are arrows,
laid out along time by due date. A person selects tasks on the canvas and draws a link from one to
another to add a dependency, and drags a node along the time axis to change its due date. Blocked
work, and work past a milestone's date, stand out.

## Sketch of the acceptance criteria

- **R1** — The graph SHALL show a project's tasks and milestones the person can see, with an arrow
  for each dependency between two of them.
- **R2** — Drawing a link from one node to another SHALL add that dependency, under the same rights
  and cycle check as adding it in the pane.
- **R3** — Dragging a node along the time axis SHALL change its due date, under the same rights as
  editing it, and SHALL be in the activity log.
- **R4** — Selecting several nodes SHALL let a person act on them together (link, move dates).

## Notes

- Open for shaping: the layout (a timeline with lanes, or a free graph); undated tasks; scale
  (hundreds of tasks); phone support, or wide screens only; the drawing library, or none.
- Waited on dependencies and milestones; both have landed (#27, #28), so this builds on them.
- Found by: the maintainer, 2026-12-02.
