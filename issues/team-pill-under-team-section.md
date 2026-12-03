---
status: unshaped
kind: fix
appetite: small
lane: public
---

# Leave out a row's team pill under its team's own heading

> **Candidate, not a contract.** `code cairn feature` promotes it into `spec/{slug}/GOAL.md`,
> where appetite, non-goals and R-IDs are negotiated. Body sections mirror the GOAL template so
> promotion is a move-and-fill.

## Problem

A row draws its owning team as a coloured pill beside the assignee
(`src/cairn/web/templates/components/task_row.html`, `.task-row__team`). When the list is grouped
by team (`cairn.db.grouping`, grouping `team`), every row already sits under a lane whose heading
is that team's pill, so each row repeats what the heading says. Projects also often name a
section after the team that does its work, and then the section's header says it too. On a phone
the repeated pill takes room on the line under the title, and a long team name takes the whole
line (B18).

## Why it was deferred

Seen while shaping `row-meta-order` (2026-12-03), from that seed's open note. It is a separate
rule from where a row's fields sit (what a grouping makes redundant), so it was kept out of that
cycle.

## Outcome / vision

- A row doesn't repeat what the heading above it already says: under a team's lane, it draws no
  team pill. Everywhere else the pill stays.

## Sketch of the acceptance criteria

- **R1** — WHILE a list is grouped by team, a row in a team's lane SHALL NOT draw its team pill,
  on a phone or a wide screen.
- **R2** — A row in the "No value" lane, or in a list not grouped by team, SHALL draw its team
  pill as today.

## Notes

- Open: whether a section that only shares a team's name (a name the editor typed) counts. A name
  match is a guess about meaning, so start with the lane, which is the team by construction.
- Open: on a wide screen the pill sits in the Assignee column beside the avatar; leaving it out
  there too keeps one rule for both layouts.
- Neighbours: `issues/team-pill-ellipsis.md` (a long team name's pill clips), and
  `spec/row-meta-order/` (the row's field order).
- The row goldens (`tests/golden/rows/`) change on purpose (§ Invariants 9).
