# GOAL — A milestone lines up with its column, in its project's colour

> **Origin spec.** The *what* and *why*, the contract the review grades against. The *how* is
> in [`TECH.md`](TECH.md).

- **slug:** milestone-aligned-in-colour
- **kind:** fix
- **appetite:** small · *the milestone's tick and the graph's milestone node: layout and
  colour only. No schema, no API, no new shape.*

## Problem

A milestone's only mark is its check: a diamond where a task has a circle. A task's tick is a
20 px box (18 px in a subtask line and the pane's done button); a milestone's is a 15 px square
turned 45° (13 px in those two). Its drawn diagonal is about the circle's width, but its box is
5 px narrower, so the title after it starts 5 px further left than every other title in the
column.

The diamond is also drawn in grey like a task's open circle, so in a list of twenty a milestone
barely stands out, and nothing ties it to its project the way the project's dot and the mark's
capstone are.

Found by the maintainer using a real project, 2026-12-04.

## Acceptance criteria (the contract)

- **R1:** A milestone's check SHALL take the same layout room as a task's in every place it's
  drawn (a list row, a subtask row, the pane's done button, a board card, My Tasks / a person's
  page), so its title starts where every other title in the column starts. Its drawn diamond
  stays about the circle's size.
- **R2:** A milestone SHALL be drawn in its own project's colour (the project's chosen colour, as
  its dot uses), never a fixed colour and not green: its diamond's outline and its done fill, and
  the graph's milestone node. In a list mixing projects (My Tasks, a person's page) each
  milestone takes its own project's colour. A project with no colour set uses the default the
  dot and capstone use.
- **R3:** The diamond SHALL keep enough contrast in light and dark, done and not done, against
  every one of the twelve colours; if a colour's `--tint-dot` is too pale on white (or too dark on
  dark), use whichever of the colour's tokens passes, and say which in TECH.

## Non-goals (no-gos)

- Other shapes (a flag, a stone from the mark, a filled diamond): the diamond stays.
- Tinting the title or the row.
- Sort order.

## Clarifications

- 2026-12-04, the maintainer: this cycle is alignment and colour only; the diamond stays, and
  R1 to R3 above are the rulings.
