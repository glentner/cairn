---
status: unshaped
kind: feature
appetite: small
lane: public
---

# Drag a card on a board by assignee or owning team

> **Candidate, not a contract.** `code cairn feature` promotes it into `spec/{slug}/GOAL.md`,
> where appetite, non-goals and R-IDs are negotiated. Body sections mirror the GOAL template so
> promotion is a move-and-fill.

## Problem

The board (`spec/board-view/`) lets a person drag a card to another section or another value of
a single-select, person or team field, but a board by assignee or by owning team is read-only:
its value changes in the pane or sheet. To offer the drag only where the person may assign the
task, the page must know, for every card, the editing rule's `ASSIGN` answer.
`cairn.db.editing.can_edit_many` answers `TASK` for any number of tasks in one statement
(`_EDITABLE_TASKS`), but every other action per target: `ASSIGN` and `RESTORE` cost about two
statements a task (`can_see_task`, then `_EDITS_A_HOME`), so a board of 200 cards would spend
about 400 statements, against `board-view` R8's "the same number for 20 cards and 200".

## Why it was deferred

`board-view`'s plan sign-off (2026-12-03, Q-R8) took option (C), no drag on those boards, over
changing `src/cairn/db/editing.py` (a high-blast-radius path) the day before the first release.
Not a defect: the boards are read-only by design in that cycle. Pre-existing: `can_edit_many`'s
per-target cost for actions other than `TASK` is on `main`.

## Outcome / vision

`can_edit_many` answers `ASSIGN` and `RESTORE` in one statement however many tasks, shaped like
`_EDITABLE_TASKS`, with the same answers `can_edit` gives each. A board by assignee or owning
team then settles `assign` for its cards and offers the drag to whoever may assign each one, as
the other boards do, posting `POST /t/{id}` with `assignee_id` or `team_id`.

## Sketch of the acceptance criteria

- **R1** — `can_edit_many(…, ASSIGN)` and `(…, RESTORE)` SHALL return exactly the targets
  `can_edit` allows one by one, for every person, task and action in the test fixtures (admins,
  project editors of one home and of another, viewers, trashed and hidden tasks), in one SQLite
  statement whatever the number of targets.
- **R2** — WHERE a person may assign a card's task, a board by assignee or by owning team SHALL
  let them drag it to another column, setting the value through the route the pane uses, with
  its activity row; a card they may not assign SHALL offer no drag.
- **R3** — Rendering such a board SHALL spend the same number of statements for 20 cards and for
  200, and at most one more than the list for the same view.

## Notes

- Touches `src/cairn/db/editing.py` (§ Invariants 2, high-blast-radius: a human gate).
- Builds on: `board-view`'s drop lists (`data-drop-path`, `data-drop-values`), `Group.action`.
- Found by: `board-view`'s adversarial design review, 2026-12-03.
