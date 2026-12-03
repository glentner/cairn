---
status: unshaped
kind: feature
appetite: small
lane: public
---

# Add a task in a board's column

> **Candidate, not a contract.** `code cairn feature` promotes it into `spec/{slug}/GOAL.md`,
> where appetite, non-goals and R-IDs are negotiated. Body sections mirror the GOAL template so
> promotion is a move-and-fill.

## Problem

The board (`spec/board-view/`) shows a project's tasks as cards in columns, but no column has an
add-task row. Someone planning on the board switches to the list to add a task, then back to the
board to see it in its column.

## Why it was deferred

Out of `board-view`'s appetite, one build day for the first release on Friday 2026-12-04: the
foreman's ruling at its GOAL sign-off (2026-12-03) accepted "no adding on the board" as a
non-goal and named this seed. Not a defect: the board as shipped adds no tasks by design.

## Outcome / vision

Each column ends in an add-task row, as each section and lane does in the list. A task added in a
section's column lands at that section's end; one added in a value's column takes that value, as
a lane's add row gives it (`section-groups` R6). The row shows where the list's would: to a
person who may add tasks to the project and, in a value's column, may set the value.

## Sketch of the acceptance criteria

- **R1** — WHERE a person may add tasks to the project, each column of the board SHALL end in an
  add-task row; a task added there SHALL appear as a card in that column after the redraw, and
  its history SHALL record any value the column gave it.
- **R2** — IF the person may not set a value column's value, THEN that column SHALL show no add
  row, as a lane's add row is absent (`section-groups` R6).
- **R3** — At phone width the add row SHALL be a target at least 44 px tall, and the quick-add
  button SHALL focus the first column's add row on the board.

## Notes

- Open for shaping: which section a task added in a value's column takes (none, or the first
  section); whether "No value" has an add row.
- Builds on: `components/section.html`'s add row and the lane's pre-filled value; `cairn.js`'s
  quick-add.
- Its `ROADMAP.md` entry is the foreman's to add (the board-view planner writes only under
  `spec/board-view/` and `issues/`).
- Found by: the board-view shaping, 2026-12-03.
