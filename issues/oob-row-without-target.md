---
status: unshaped
kind: fix
appetite: small
lane: public
---

# A row sent out of band to a page that doesn't draw it

> **Candidate, not a contract.** `code cairn feature` promotes it into `spec/{slug}/GOAL.md`,
> where appetite, non-goals and R-IDs are negotiated. Body sections mirror the GOAL template so
> promotion is a move-and-fill.

## Problem

An edit's answer carries copies of the rows around the task out of band
(`routes/tasks.py` → `_around`, drawn by `tasks/oob.html`): the task's own row, its parent's
row with the new count, a parent's branch. Each one is meant only for a row the requesting page
draws. When the page doesn't draw it, htmx finds no target and logs `htmx:oobErrorNoTarget` in
the console; nothing on the page breaks, but the answer is wrong and the error is noise.

The server decides "drawn" from the database: in My Tasks, whether the task is one of the
viewer's (`tasks.is_mine`); in a project's list, whether every task above it is open. It
doesn't look at "Show completed", and three paths send a row that isn't there:

- **My Tasks, a completed parent.** With "Show completed" off, a person's own completed task is
  hidden. Ticking their open subtask of it sends the parent's row with its new count.
- **The project's list, a hidden completed subtask.** With "Show completed" off and a parent
  open, its completed subtasks are hidden. Unticking one's line in the parent's pane sends that
  subtask's row.
- **My Tasks, the pane of a task that isn't the viewer's** (on `main` before subtask-rows). A
  pane opened from My Tasks can show a task that isn't in My Tasks (a parent or subtask reached
  through the pane's links). An edit there sends the task's own row. The frozen golden
  `tests/golden/rows/restore-mine.uma` draws exactly that answer.

## Why it was deferred

Found by subtask-rows' review cycle 2, as LOW, beside a MEDIUM case of the same class that the
cycle fixed (a subtask line ticked in a pane from My Tasks). These paths are on the edges, the
third is on `main` already and pinned by a golden the cycle may not change, and the right fix
needs a decision the cycle doesn't own.

The root cause is that whether a row is drawn depends on the page's life, not only on the
database: a row ticked while the page is open stays drawn, completed, until a reload, though
"Show completed" is off. So a rule that reads "Show completed" alone would drop the update for a
row that is on the page, and a rule that ignores it sends rows that aren't.

## Outcome / vision

An edit's answer sends a row out of band only when the page that asked draws that row, from
every origin (row, pane, subtask line, the list's add row), and the console stays clean.

## Sketch of the acceptance criteria

- **R1** — WHEN an edit's answer would update a row the requesting page doesn't draw, THEN the
  answer SHALL NOT carry it, or the page SHALL drop it without an error.
- **R2** — WHEN the page does draw the row, including one ticked during the page's life, it
  SHALL still get the update, as today.

## Notes

- Candidate fixes:
  - the client says which rows it draws: the request carries the ids (or a digest) of the
    `.task-row`s on the page, and `_around` sends only those;
  - out-of-band swaps that tolerate a missing target: a client-side hook that drops an
    out-of-band piece with no target before htmx reports it, so the server can keep sending
    its best guess.
- Either changes `restore-mine.uma`'s answer, or how it lands, which the cycle that takes this
  on rewrites on purpose.
- Related: `spec/subtask-rows/REVIEW.md` → Review cycle 2, G2; `issues/subtask-rows.md`.
- Found by: subtask-rows review cycle 2.
