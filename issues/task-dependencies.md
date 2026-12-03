---
status: adopted:task-dependencies
kind: feature
appetite: big
lane: public
---

# Tasks that block other tasks

> **Candidate, not a contract.** `code cairn feature` promotes it into `spec/{slug}/GOAL.md`,
> where appetite, non-goals and R-IDs are negotiated. Body sections mirror the GOAL template so
> promotion is a move-and-fill.

## Problem

A team's work has an order: the contract can't be signed before the venue is chosen. Cairn has no
way to say so. A board moved in from another tool loses its "blocked by" links, and they survive
only as a line in each task's notes.

## Why it was deferred

Not in the 0.1.0 spike; asked for by the maintainer once a board migration needed it (2026-12-02).

## Outcome / vision

Each task names the tasks (and milestones) it depends on. Its detail pane shows both directions:
**Blocked by** (what must finish first) and **Blocking** (what waits on it), each a list of linked
task rows with their completion state. A task whose blockers are all done reads as ready; one with
open blockers shows a quiet mark in the list.

## Sketch of the acceptance criteria

- **R1** — A user who may edit a task SHALL add or remove a task it depends on; the dependency is
  stored once and shown on both tasks, as "Blocked by" on one and "Blocking" on the other.
- **R2** — Adding a dependency that would close a cycle SHALL be refused, naming the cycle.
- **R3** — A dependency SHALL be shown only to viewers who can see both tasks; a hidden task never
  leaks its title through a link (B8's visibility rule).
- **R4** — A task with an open blocker SHALL carry a quiet mark in the list view, and a task
  whose blockers are all complete SHALL not.
- **R5** — Dependencies SHALL be readable and writable through `/api/v1` and the MCP, under the
  same rights as the web, and every change SHALL be in the activity log.

## Notes

- Open for shaping: who may add a dependency (the dependent task's editors, the blocker's, or both);
  whether a dependency may cross projects; whether completing a task with open blockers warns.
- Related: `issues/milestones.md` builds on this.
- Found by: a board migration from another tool (2026-12-02).
