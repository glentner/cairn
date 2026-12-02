---
status: adopted:subtask-rows
kind: feature
appetite: big
lane: public
---

# Subtasks that expand in the list

> **Candidate, not a contract.** `code cairn feature` promotes it into `spec/{slug}/GOAL.md`,
> where appetite, non-goals and R-IDs are negotiated. Body sections mirror the GOAL template so
> promotion is a move-and-fill.

## Problem

A project's list shows top-level tasks only (`LIST_QUERY` in `src/cairn/db/tasks.py` filters
`t.parent_id IS NULL`); a task with subtasks shows a done/total count, and its subtasks can be read
and changed only one at a time in the detail pane (`components/subtask.html`), which shows a
checkbox, a title and an avatar. Working through a task's subtasks, their dates, owners and field
values, means opening each one.

## Why it was deferred

The spike kept the list to one level. Asked for by the maintainer on 2026-12-01, after per-view
sort (`list-sort`) and groups within sections (`section-groups`), on which it builds.

## Outcome / vision

A task with subtasks expands in place into indented rows that carry the project's columns and are
edited like any row, under the same editing rule.

## Sketch of the acceptance criteria

- **R1** — WHEN a person expands a task with subtasks, the list SHALL show its subtasks beneath it,
  indented, as full rows with the project's columns.
- **R2** — Each subtask row SHALL be editable in place exactly where the editing rule (B19) lets the
  viewer change that subtask.
- **R3** — The expanded state SHALL be remembered per person, on the server.

## Notes

- Related: `issues/rights-before-render.md`; the `list-sort` and `section-groups` cycles.
- Found by: the maintainer's request, 2026-12-01
