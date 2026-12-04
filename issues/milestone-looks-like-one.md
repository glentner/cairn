---
status: unshaped
kind: feature
appetite: small
lane: public
---

# A milestone looks like a milestone, in the project's colour

> **Candidate, not a contract.** `code cairn feature` promotes it into `spec/{slug}/GOAL.md`,
> where appetite, non-goals and R-IDs are negotiated. Body sections mirror the GOAL template so
> promotion is a move-and-fill.

## Problem

A milestone's only mark is its check: a diamond where a task has a circle (`check.html`,
`cairn.css` "A milestone's tick is a diamond"). Everything else about its row, its card and its
pane reads as an ordinary task, so in a list of twenty a milestone doesn't stand out as the end of
a stretch of work.

The diamond is also out of line with the circles. A task's tick is a 20 px box; a milestone's is a
15 px square turned 45° (13 px in a subtask row and the pane's done button). Its drawn diagonal is
about the circle's width, but its box is 5 px narrower, so the title after it starts 5 px further
left than every other title in the column.

Found by the maintainer using a real project, 2026-12-04.

## Outcome / vision

A milestone is told from a task at a glance, wherever it is drawn (a list row, a subtask row, a
board card, the pane, the graph), and it lines up with the rows around it.

## Sketch of the acceptance criteria

- **R1** — A milestone's check SHALL take the same room as a task's, so its title starts where
  every other title in the column starts, in a row, a subtask row and the pane.
- **R2** — A milestone SHALL be drawn in its project's colour (the colour a project's dot and
  capstone already take), not a fixed colour: at least its check; the shaping decides how much
  more (a tinted title, a row band, the board card's edge, the graph node).
- **R3** — The mark SHALL read as a milestone in light and dark, with enough contrast against
  each project colour, done and not done.

## Notes

- The maintainer is partial to the diamond and asks that alternatives be considered (a flag, a
  stone from the mark, a filled diamond) before settling. Show the candidates side by side.
- Not green: that is another tracker's milestone colour.
- A milestone in a list that mixes projects (My Tasks, a person's page) takes its own project's
  colour.
