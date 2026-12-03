---
status: adopted:milestones
kind: feature
appetite: big
lane: public
---

# Milestones: the bookends of a project's plan

> **Candidate, not a contract.** `code cairn feature` promotes it into `spec/{slug}/GOAL.md`,
> where appetite, non-goals and R-IDs are negotiated. Body sections mirror the GOAL template so
> promotion is a move-and-fill.

## Problem

A plan has gates: "Venue selected", "Call for papers published". Cairn can only write them as
ordinary tasks, so nothing marks them as gates, and nothing ties the work before a gate to it.

## Why it was deferred

Not in the 0.1.0 spike; asked for by the maintainer with task dependencies (2026-12-02).

## Outcome / vision

A milestone is a transition: the point where every task before it is done. It looks different from a
task (a diamond, not a circle) and reads as a bookend in the list. The work that leads to it is its
dependencies (`issues/task-dependencies.md`), so the milestone shows how much of that work is done,
and completing it is the natural end of that stretch.

Whether a milestone is a kind of task (a `kind` on the task row, sharing dates, sections, fields
and rights) or a separate object is for the plan to decide; the maintainer left it open.

## Sketch of the acceptance criteria

- **R1** — A project editor SHALL create a milestone, and SHALL turn a task into a milestone and
  back.
- **R2** — A milestone SHALL be drawn distinctly from a task in the list, the pane, My Tasks and
  over the API and MCP.
- **R3** — A milestone's dependencies SHALL be the work that leads to it, shown with their
  completion (done/total) on the milestone.
- **R4** — Later, possibly another cycle: WHEN a project defines milestones and a task gets a due
  date, Cairn SHALL suggest the milestone the task leads to, the earliest milestone due on or after
  it, for the user to accept or change.

## Notes

- Waits on: `issues/task-dependencies.md`.
- Open for shaping: the data model (a task kind or its own table); whether a milestone can be
  completed while its dependencies are open; whether R4 suggests or auto-selects, and whether it is
  in the first cycle at all (the maintainer: "Maybe we don't need to do this now").
- Found by: a board migration from another tool (2026-12-02).
