---
status: adopted:list-sort
kind: feature
appetite: big
lane: public
---

# Sort the list by a field, and remember each person's view

> **Candidate, not a contract.** `code cairn feature` promotes it into `spec/{slug}/GOAL.md`,
> where appetite, non-goals and R-IDs are negotiated. Body sections mirror the GOAL template so
> promotion is a move-and-fill.

## Problem

A project's list shows its tasks only in the order its editors dragged them into. A team that
works to deadlines reads its list by due date, and today it can't: nothing sorts the list, and
nothing remembers how a person likes to see a project.

## Why it was deferred

Not deferred: the maintainer asked for it on 2026-12-01, as one of four list-view features
(a team field, sort, groups within sections, subtasks that expand), queued after
`mcp-field-tools`.

## Outcome / vision

A sort key and a direction per view, due date by default; manual sort is today's dragged order.
A project's editors set its default view; each person may change it for themselves, kept per
project on the server, and reset it to the project's.

## Sketch of the acceptance criteria

- **R1** — WHILE a sort other than manual is on, the list SHALL order each section's tasks by it,
  empty values last, with no grip and no drag.
- **R2** — WHEN a person changes the sort, only their own view of that project SHALL change, on
  every device they use.
- **R3** — `/api/v1` and the MCP's `list_tasks` SHALL take an optional sort.

## Notes

- Related: `section-groups` and `subtask-rows` add group and collapse state to the same
  per-person store.
- Found by: the maintainer's request (2026-12-01).
