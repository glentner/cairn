---
status: adopted:pane-rights-before-render
kind: refactor
appetite: small
lane: public
---

# Settle the pane's editing rights before rendering

> **Candidate, not a contract.** `code cairn feature` promotes it into `spec/{slug}/GOAL.md`,
> where appetite, non-goals and R-IDs are negotiated. Body sections mirror the GOAL template so
> promotion is a move-and-fill.

## Problem

The list pages and every fragment that redraws a row now read editing answers their handler
settled (`http.settle`, from `editing.can_edit_many`). Everything else still asks the
`can_edit(id, kind)` template global as it renders, and each new question is a SQLite read made
on the event loop's thread, in the middle of rendering:

- the task pane: `components/task_detail.html:14-17` asks `task`, `assign`, `trash` and
  `restore` for the open task, and its parts ask again (`detail_title.html:3`,
  `done_button.html:3`, `notes.html:3`, `task_people.html:4,7`, `team_field.html:4`, and
  `task_homes.html:13`, `project` once per home), and each subtask line's checkbox
  (`components/subtask.html` → `check.html:4`, `task` per subtask);
- each comment's edit control (`components/comment.html:7`, `comment_edit` per comment) and the
  comment box (`components/task_comments.html:13`);
- attachments (`components/attachments.html:9`, `attachments/changed.html:4`,
  `attachments/viewer.html:12`);
- the project form (`projects/form.html:6`, `visibility`) and the field picker
  (`fields/picker.html:50`, `field`).

Their targets are bounded by one task or one project, so the count doesn't grow with a list;
it does grow with one task's comments and subtasks, one read or more for each.

## Why it was deferred

Pre-existing, present on `main`. The `rights-before-render` cycle ruled (GOAL Q1, A) that it
settles the three list pages and the row fragments only, the work the list-view cycles build on;
taking every template would have touched some twenty call sites and more handlers, and made the
appetite big.

## Outcome / vision

No template reads SQLite for rights: every handler that renders an edit control settles its
answers first, the way the list pages do, and the global becomes a reader of settled answers
only (or goes).

## Sketch of the acceptance criteria

- **R1** — WHILE the pane, a comment, the attachments list, the project form or the field picker
  renders, no SQLite statement SHALL run to decide an editing right.
- **R2** — The answers SHALL equal `cairn.db.editing.can_edit`'s, and the HTML SHALL not change.

## Notes

- Related: `spec/rights-before-render/` (the shape it extends: `http.settle`); its tests
  (`tests/test_row_rights.py`) list the pane's templates as the ones still allowed to ask.
- § Invariants 2 records this as its known limitation; `src/cairn/web/http.py` and
  `src/cairn/db/editing.py` are high-blast-radius paths.
- Found by: `rights-before-render` P2 (2026-12-01)
