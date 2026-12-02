---
status: adopted:section-groups
kind: feature
appetite: small
lane: public
---

# Group a list by a team field

> **Candidate, not a contract.** `code cairn feature` promotes it into `spec/{slug}/GOAL.md`,
> where appetite, non-goals and R-IDs are negotiated. Body sections mirror the GOAL template so
> promotion is a move-and-fill.

## Problem

`section-groups` groups a project's list by the owning team, the assignee, or a single-select or
person column. Its GOAL also names team columns (R2), but the `team` field type comes with
`team-field`, which had not landed on the tree `section-groups` was built on. So a team column
is not offered as a grouping: `cairn.db.grouping.FIELD_LANES` has no `team` entry.

## Why it was deferred

The type didn't exist on the tree that was built, and faking it would have tested nothing real.
The grouping model keeps its groupable field types in one table, and
`tests/test_list_groups.py` fails while any field type is neither in that table nor named not
groupable, so whichever of `section-groups` and `team-field` lands second can't miss it: that
cycle adds the entry here.

## Outcome / vision

A team column is offered in the view control's Group by block, by name; its lanes run by the
team's name ignoring case, each drawn as the team's colour pill, with "No value" last; a lane's
add row gives a new task that team in the column; `/api/v1` and `list_tasks` take
`field:<id>` for it and give each task its group.

## Sketch of the acceptance criteria

- **R1** — WHERE a project shows a team column, the list SHALL offer it as a grouping and split
  each section by its value, as for a person column, each header the team's colour pill.
- **R2** — A task added in a team column's lane SHALL hold that team in the column, logged in its
  history.

## Notes

- Related: `spec/section-groups/` (TECH amendment 2), the `team-field` cycle, `cairn.db.grouping`
  (`FIELD_LANES`, `_person` as the model for a named value), `components/lane_value.html`.
- Found by: `section-groups` P1.
