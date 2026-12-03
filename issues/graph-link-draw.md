---
status: unshaped
kind: feature
appetite: small
lane: public
---

# Draw a link on the graph to add a dependency

> **Candidate, not a contract.** `code cairn feature` promotes it into `spec/{slug}/GOAL.md`,
> where appetite, non-goals and R-IDs are negotiated. Body sections mirror the GOAL template so
> promotion is a move-and-fill.

## Problem

The graph (`spec/graph-view/`) draws each dependency as an arrow but adds none: to say one task
waits on another, a person opens the waiting task's pane and finds the blocker by its title.
Wiring a plan's many dependencies means a pane, a search and a pick for each, while both tasks
are already on the screen side by side.

## Why it was deferred

The maintainer accepted a smaller v1 for `graph-view` on 2026-12-03: a read-only timeline plus
drag to a date, with drawing a link (the graph seed's R2) next. Not a defect: the graph as shipped
adds no dependencies by design. `graph-view`'s GOAL Q12 records the evidence that the server side
is nearly free.

## Outcome / vision

A person who may change a task drags from a handle on another task's node to it, and the arrow
appears: the task now waits on the one the line started from, exactly as if they had added it in
the pane, with the same rights, the same refusal of a loop, and the same line in its history.

## Sketch of the acceptance criteria

- **R1** — WHERE a person may change a task's content, drawing a line from another node to its
  node SHALL add the dependency "it waits on that one", by the pane's route, with the same activity
  row, and the redraw SHALL show the arrow.
- **R2** — IF the new dependency would close a loop, THEN Cairn SHALL refuse it with the pane's
  message, naming only the two tasks, and change nothing.
- **R3** — No node SHALL offer to take a line its viewer may not add.

## Notes

- Open for shaping: which end a line starts from (the blocker, recommended, so the line runs the
  way the arrow points); removing a dependency from the graph (selecting an arrow); the handle's
  place, distinct from the date drag's.
- Builds on: `POST /t/{id}/blockers` (`routes/tasks.py`), `api/write.py` `add_dependency`, the
  graph's drag and its put-back on a refusal.
- Found by: the `graph-view` shaping, 2026-12-03.
