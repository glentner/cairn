---
status: unshaped
kind: feature
appetite: medium
lane: public
---

# Reorder a list's columns, for the project and for yourself

> **Candidate, not a contract.** `code cairn feature` promotes it into `spec/{slug}/GOAL.md`,
> where appetite, non-goals and R-IDs are negotiated. Body sections mirror the GOAL template so
> promotion is a move-and-fill.

## Problem

A project's list draws the task column, then Assignee and Due date, then the project's fields. A
project editor can move a field's column left or right from its menu (Move left, Move right;
`fields.move_column`), and that order is everyone's. Assignee and Due date can't move, a column
moves one place per click, and no one can keep an order of their own. A team that reads Priority
before Due date, or wants its own status field next to the title, can't arrange that. Sort and
grouping already work as a project default that each person may override (the view settings,
`VIEW_KEYS` in `cairn.db.views`); the columns' order doesn't.

## Why it was deferred

The maintainer asked for it on 2026-12-02, beside `row-meta-order`, as a larger feature than that
fix: `row-meta-order` sets the default order with the due date first, and this seed lets a project
and a person change it.

## Outcome / vision

- On a wide screen, a column's header can be moved left or right: dragged, with a keyboard way
  to do the same.
- A project editor's order is the project's default. Anyone else's change is their own view of
  that project, kept like their sort and grouping, with a way back to the project's order.
- The phone's line under the title follows the same order, so one setting arranges both.
- The task column stays first and pinned (`spec/list-wide-columns/`); only the columns after it
  move.

## Sketch of the acceptance criteria

- **R1** — A project editor SHALL be able to set the order of a list's columns after the task
  column, and that order SHALL be the project's default for everyone.
- **R2** — Any viewer SHALL be able to set their own order for a project. It SHALL override the
  project's default for them only, and SHALL be clearable back to the default.
- **R3** — The order SHALL be kept and applied the way sort and grouping are (the view settings).
  A column that no longer exists SHALL be ignored, and a new column SHALL go at the end.
- **R4** — A phone's line under the title SHALL follow the same order.
- **R5** — Moving a column SHALL be possible from the keyboard as well as by dragging.

## Notes

- Reuse the view-settings store (`VIEW_KEYS` in `cairn.db.views`) and its "ignore what the list
  can no longer use" rule. Don't build a second store.
- The project's field order today is `project_field.position`, which the column menu's moves
  set and the activity log records (`column_order`). Shaping decides whether the project
  default grows from it or replaces it.
- Lands after `list-column-widths`. Widths and order both live on the header, and the shaping
  should decide whether they are kept the same way.
- Not in scope: hiding columns. If the shaping finds that hiding falls out of the same setting,
  say so and leave it as a seed.
