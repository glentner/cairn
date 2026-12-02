---
status: adopted:team-field
kind: feature
appetite: big
lane: public
---

# A custom field that holds a team

> **Candidate, not a contract.** `code cairn feature` promotes it into `spec/{slug}/GOAL.md`,
> where appetite, non-goals and R-IDs are negotiated. Body sections mirror the GOAL template so
> promotion is a move-and-fill.

## Problem

A task's owning team decides My Tasks and editing. A team in any other role on a task (the team
it's for, the one reviewing it) can only be recorded as a single select whose options copy the
team names by hand, so labels and colours drift from the real teams. The field library's seven
types (`src/cairn/db/fields.py` → `TYPES`) have `person` but nothing for a team, and
`task_value` (`001_initial.sql`) has no column to keep one.

## Why it was deferred

Not deferred: filed at shaping, from the maintainer's list-view request of 2026-12-01 (item 1).
It precedes the sort and grouping work, which group by a team field.

## Outcome / vision

A field type `team` beside `person`: one team, picked from the team list, shown as the team's
coloured pill. It is not the owning team, and its values follow the editing rule every value
follows.

## Sketch of the acceptance criteria

- **R1** — WHEN a person creates a field, Team SHALL be one of the types.
- **R2** — A team field's value SHALL show as the team's pill, and be set through the web,
  `/api/v1` and the MCP under the editing rule.
- **R3** — Setting it SHALL NOT change the task's owning team.

## Notes

- Related: `spec/team-field/`; `mcp-field-tools` (create and list fields over the MCP).
- Found by: the maintainer's request (2026-12-01).
