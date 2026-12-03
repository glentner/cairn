---
status: adopted:board-view
kind: feature
appetite: big
lane: public
---

# A board view of a project, beside the list

> **Candidate, not a contract.** `code cairn feature` promotes it into `spec/{slug}/GOAL.md`,
> where appetite, non-goals and R-IDs are negotiated. Body sections mirror the GOAL template so
> promotion is a move-and-fill.

## Problem

Cairn shows a project one way: the list. Some people plan in columns (Kanban): a card per task,
moved across a board from one state to the next. Today they get no board.

## Why it was deferred

The maintainer named it on 2026-12-02 as a view to build once the slated list-view, search,
dependency and milestone cycles land, because the board reuses what they bring: per-person views
(list-sort), groups by a column (section-groups), and subtasks drawn as rows.

## Outcome / vision

A project's view menu offers **Board** beside **List**. Columns are the project's sections, or the
values of a single-select, person or team column (the same choices grouping offers). Each task is a
card showing its title, assignee, due date and the fields the list shows. Dragging a card to
another column sets that value, as dragging a row into a lane does. The view follows the person
across devices, like the list's.

## Sketch of the acceptance criteria

- **R1** — A person SHALL switch a project between List and Board, and Cairn SHALL keep the choice
  per person, as it keeps their list view.
- **R2** — The board's columns SHALL be the project's sections, or the values of one groupable
  column, with a "No value" column last.
- **R3** — Dragging a card to another column SHALL set that value, under the same rights as
  editing it in the list, and SHALL be in the activity log.
- **R4** — The board SHALL work at phone widths (columns scroll sideways, a card opens the task
  sheet) and SHALL show exactly the tasks the list shows that person.

## Notes

- Open for shaping: card contents; whether a column folds; ordering within a column (sort's
  rules or a manual card order); whether completed cards show.
- Builds on: list-sort's view store, section-groups' lane values and drag.
- Found by: the maintainer, 2026-12-02.
