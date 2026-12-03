---
status: adopted:list-region-refresh
kind: refactor
appetite: medium
lane: public
---

# Answer an edit by redrawing the list region and morphing it in, not by routing rows by hand

> **Candidate, not a contract.** `code cairn feature` promotes it into `spec/{slug}/GOAL.md`,
> where appetite, non-goals and R-IDs are negotiated. Body sections mirror the GOAL template so
> promotion is a move-and-fill.

## Problem

An edit's answer carries copies of the rows around the task out of band
(`routes/tasks.py` → `_around`, drawn by `tasks/oob.html`): the task's own row, its parent's row
with the new count, a parent's branch. Each copy is meant only for a row the requesting page
draws, so the server has to guess which rows the page draws. It guesses from:
- the event;
- where the edit came from (row, pane, subtask line, add row);
- the view (a project's list or My Tasks);
- who owns the task;
- "Show completed".

That grid of cases is where subtask-rows spent most of its review cycles:
- cycle 1's F3;
- cycle 2's G1;
- three paths that still send a row the page doesn't draw, so htmx logs `htmx:oobErrorNoTarget`:
  1. **My Tasks, a completed parent.** With "Show completed" off, ticking your open subtask of
     your own hidden, completed task sends the parent's row.
  2. **The project's list, a hidden completed subtask.** With "Show completed" off, unticking
     one's line in its parent's pane sends that subtask's row.
  3. **My Tasks, the pane of a task that isn't yours** (on `main` before subtask-rows). An edit
     there sends the task's own row. The frozen golden `tests/golden/rows/restore-mine.uma` draws
     exactly that answer.
- cycle 3's H1, new with subtask-rows: a task in the trash, or under one, counts as drawn.
  Restoring a live subtask under a trashed parent, or then editing it (from its row in My Tasks,
  or from its pane in either page), sends the parent's branch in the list or its row in My
  Tasks, which neither page draws. The console logs the error; nothing else breaks;
- the same guess outside `_around`, found out of scope by cycle 3 and on `main` before
  subtask-rows: a subtask's pane setting a column's value while its parent is closed sends the
  field cell's copy to a row the list doesn't draw (`routes/fields.py` → `_value_changed`).

**The server can't get this right.** Whether a row is drawn depends on the page's life, not only
on the database. A row ticked while the page is open stays drawn until a reload, even with "Show
completed" off. A rule that reads "Show completed" drops updates for rows that are on the page.
A rule that ignores it sends rows that aren't.

**The roadmap makes it worse.** Dependencies, milestones, the board view, the graph view and the
TUI each show a task in another place, under other rules. Each adds a dimension to the same
grid.

## Why it was deferred

Found as G2 by subtask-rows' review cycle 2, which fixed the MEDIUM case of the same class (G1)
and seeded the rest. On 2026-12-02 the maintainer chose to fix the class at the design level, and
to do it before dependencies, so the features that put one task in several places build on the
simpler model.

## Outcome / vision

After an edit, the server redraws the region the person is looking at. For a project page that is
the affected section, or the whole list body. It redraws with the same code that draws the page:
`views.effective`, grouping, sort, "Show completed", subtask rows. The page merges the result into
what is on screen with a morphing swap (idiomorph, the htmx morph extension), which keeps focus,
scroll position, open folds, the task pane and a drag in progress.

What a person sees after an edit is what a reload would show, by construction. `_around`'s
"is it drawn?" routing goes away, with every error of that class. A new view is a new render
function, not new routing.

**A row ticked during the page's life.** Today it stays visible, completed, until a reload. A
redraw would hide it at once under "Show completed" off. Shaping decides whether to keep today's
behaviour, by having the page name the rows it keeps showing, or to accept the change. That is a
visible change, so it is the maintainer's call.

## Sketch of the acceptance criteria

- **R1** — WHEN a person edits, completes, restores, adds, moves or deletes a task from a project's
  list, My Tasks or the task pane, the answer SHALL redraw the affected region from the same code
  that draws the page. The page SHALL merge it in place, keeping focus, scroll position, open
  folds, the open pane and an unfinished drag.
- **R2** — After any such edit, the region SHALL match what a reload of the page would draw, apart
  from the R3 case if shaping keeps it. A test SHALL check this by comparing the two across
  sorted, grouped and "Show completed" states.
- **R3** — Shaping decides how a task ticked during the page's life is drawn after the redraw;
  whichever way, the GOAL states it.
- **R4** — The browser console SHALL stay free of `htmx:oobErrorNoTarget` and other swap errors in
  every smoke step.
- **R5** — The list's per-request budget (one store read, one walk, one settle) SHALL hold. The size
  of an answer at a few hundred rows SHALL be measured and stated against today's.

## Notes

- **Scope: task rows only.** That means the project list, My Tasks and the task pane. The other
  out-of-band swaps (admin tables, `field_value`, `done_button`, `team_field`, `project_clip`,
  task history) can stay, unless shaping finds they share the grid.
- **What goes.** `_around`, `is_drawn` and `tasks/oob.html` go away or shrink. The goldens in
  `tests/golden/rows/` change on purpose. They are what proves the redrawn rows match the rows the
  page drew before.
- **Fallback.** If redrawing a whole region turns out too heavy somewhere, use events instead: the
  answer names what changed (`HX-Trigger`: task 17, its parent 5), and each part of the page
  refetches itself. Either way, the page decides what it shows.
- **Dependency.** Vendor idiomorph beside `htmx.min.js`, under its BSD licence, as htmx is.
  Check that Sortable drags survive a morph mid-drag; if not, hold the swap until the drag ends.
- **Replaces** `issues/oob-row-without-target.md` (subtask-rows review cycle 2, G2), which only
  patched the symptoms: the client sends its row ids, or the page drops missing targets. That
  file is removed in the commit that adds this one.
- **Order.** After the two list-column cycles, which change the same grid, and before task
  dependencies.
- **Found by:** subtask-rows review cycle 2 (G2). Widened by the maintainer, 2026-12-02.
