---
status: adopted:section-groups
kind: feature
appetite: big
lane: public
---

# Groups inside sections, as collapsible swim lanes

> **Candidate, not a contract.** `code cairn feature` promotes it into `spec/{slug}/GOAL.md`,
> where appetite, non-goals and R-IDs are negotiated. Body sections mirror the GOAL template so
> promotion is a move-and-fill.

## Problem

A project's list has one level of structure, sections. A team that splits each section by who
does the work, which team owns it, or a stage or role field can't see that split. Folded
sections are remembered by the browser only (`cairn:folded` in `static/js/cairn.js`), so the
phone and the desktop disagree.

## Why it was deferred

Not deferred: filed at shaping from the maintainer's list-view request of 2026-12-01 (item 3),
which approved it as a cycle after `list-sort`.

## Outcome / vision

One group level inside each section, by the owning team, the assignee, or a single-select, team
or person column; collapsible group headers drawn like their value, with a count; add-task rows
that pre-fill the value; folds kept per person on the server.

## Sketch of the acceptance criteria

- **R1** — WHERE a project's view is grouped, each section SHALL split its tasks into groups by
  that key, in option or name order, "No value" last.
- **R2** — WHEN a person folds a section or group, the list SHALL keep that fold for them on
  every device.

## Notes

- Related: `list-sort` (the per-person view store and header control), `team-field`,
  `rights-before-render`, `subtask-rows`.
- Found by: the maintainer's request, 2026-12-01.
