# GOAL — Drag a list column to the width you want, as a project default or for yourself

> **Origin spec.** The *what* and *why* — the locked contract `code-review` grades against.
> The *how* lives in [`PLAN.md`](PLAN.md) and [`TECH.md`](TECH.md) (written by `code-plan`).

- **slug:** list-column-widths
- **kind:** feature
- **appetite:** big · *a handle on each column name of a project's list, widths kept in the
  view-settings store as a project default and a per-person override, and one browser smoke step.
  It also closes `issues/list-wide-columns-focus-under-pin.md` (R9).*

## Problem

`list-wide-columns` (#22) gave each field column a good starting width, computed on the server
from what the column holds (`fields.widths` in `src/cairn/db/fields.py`). It is still a guess, and
people read a project differently: one wants a wide notes column, another wants every field narrow
so more fit on screen. Today no one can change a column's width. Assignee and Due date are fixed
(156 px and 112 px, `.list` in `src/cairn/web/static/css/cairn.css`), and the task column's title
track is `minmax(0, 1fr)` with a floor on the list.

That last point is also why a defect from #22 is still open. The pinned task column has no width
of its own as one CSS value, so the view can't keep focus clear of it: shift-tabbing back through
a list scrolled sideways can put focus on a cell the pinned column covers, and the cell and its
focus ring stay hidden until the list is scrolled by hand (pre-existing since #22; its review,
cycle 1, F1; `issues/list-wide-columns-focus-under-pin.md`). Giving the task column a width of its
own fixes that by construction, so this cycle takes it on.

The maintainer raised both on 2026-12-02.

## Outcome / vision

On a desktop or a tablet, each column name in a project's list has a handle on its right edge.
Drag it and the column takes that width, between a minimum and a maximum the plan sets. Widths are
kept the way sort and grouping are:

- an editor can make their widths the project's default;
- each person can set their own, and their widths follow them from device to device.

Double-clicking a handle puts that column back to its default. A focused handle takes the arrow
keys, so widths can be set without a mouse. A phone keeps today's layout, with no handles.

Widths are presentation: they live beside sort and grouping, not in the API. They are stored so
that the next cycles on the same header (`row-meta-order`, then `column-order`) add their own
settings beside them without moving them.

## Acceptance criteria (the contract)

"Wide" below means a viewport of 720 px and up; "phone" means narrower.

- **R1** — WHILE wide, each named column in a project's list (the task column, Assignee, Due date and
  each field column; not the trailing "+") SHALL have a handle on its right edge (Q2). WHEN a person drags a handle, its column SHALL follow
  the pointer and keep the width where the drag ends. A width SHALL never go below the minimum or
  above the maximum the plan sets; a drag past either SHALL stop there.
- **R2** — WHEN a person sets a width, it SHALL apply only to their view of that project; it SHALL
  be kept on the server, so the same person sees it on their next load in any browser or device;
  every other person's list SHALL be unchanged; and it SHALL need no editing rights and write no
  activity row (list-sort R9, by the same rule).
- **R3** — WHERE the viewer is one of the project's editors, they SHALL be able to make their
  current widths the project's default, with the same "Make this the project's view" (Q3). Every person
  without widths of their own SHALL see it on their next load, and the change SHALL write one
  activity row on the project (who, when, before and after). For anyone else the action SHALL not
  be rendered, and a request to make it SHALL be refused with 403 naming the rule (list-sort R11).
- **R4** — WHEN a person double-clicks a handle, that column SHALL go back to the width it would
  have without their own setting for it: the project's default for that column if there is one,
  else its starting width (`list-wide-columns`). Their other columns' widths SHALL be unchanged.
- **R5** — A handle SHALL be reachable by keyboard and named for screen readers by its column.
  WHEN a focused handle gets the Left or Right arrow key, its column SHALL narrow or widen, within
  R1's bounds, and the width SHALL be kept as a drag's is (R2).
- **R6** — At phone width there SHALL be no handles, and no set width SHALL apply: the list SHALL
  look and behave as it does on `main` (list-wide-columns R5, list-sort R8, section-groups R13,
  subtask-rows R8 hold).
- **R7** — A width SHALL belong to its column, not to a place in the list: WHEN a field column is
  moved (its menu's Move left or Move right), its width SHALL move with it. A field added to the
  project SHALL start at its starting width. A field removed from the project SHALL drop out of
  every stored width, and a stored width the list can no longer use SHALL be ignored when the list
  is drawn, never an error.
- **R8** — WHILE a person has widths of their own for a project, the view control SHALL offer
  "Reset to the project's view", and WHEN they choose it, their widths SHALL go back to the
  project's default along with their sort and grouping (Q1).
- **R9** — WHEN focus moves by keyboard to a field cell or a handle of a list scrolled sideways,
  the view SHALL scroll so the focused element lies wholly to the right of the pinned task column,
  at the task column's default width and at any width set for it.
- **R10** — A drag SHALL be saved once, when it ends, not on every move. WHEN the page merges a
  redraw while a drag is in progress, the drag SHALL survive the merge or hold it until the drop
  (list-region-refresh R2), and a width just set SHALL not snap back. Drawing the list with widths
  SHALL stay within its per-request budget: no view-store read beyond the one it has
  (list-region-refresh R7).
- **R11** — A browser smoke step SHALL show, at a desktop width on a project whose columns need
  more than the view: dragging a field column's handle and the task column's; the width kept
  after a reload and in a second browser signed in as the same person, and unchanged for another
  person; a double-click putting a column back; a width changed by the arrow keys; and R9, by
  scrolling to the list's right end, shift-tabbing back to the first field cell, and checking that
  `elementFromPoint` at the cell's centre lands in the cell. The console SHALL be free of errors.

## Non-goals (no-gos)

- Widths in `/api/v1` or the MCP: they are presentation only, and no client but the page draws
  columns (seed Notes).
- Reordering columns, Assignee and Due date included (`issues/column-order.md`), and putting the
  due date first (`issues/row-meta-order.md`). See Q5.
- Hiding columns.
- Widths on My Tasks or a team's page: they have no field columns, and their columns stay as they
  are.
- Any change at phone width (R6).
- Auto-fitting a column to its content on double-click, as spreadsheets do: double-click resets
  (R4).
- Keeping the project header in view while the list scrolls sideways
  (`issues/list-header-scrolls-off.md`, its own cycle).

## Clarifications

- **Q1:** Does "Reset to the project's view" drop a person's widths? Today it drops their sort and
  grouping and keeps their folds.
  - (a) **Recommended.** Yes: widths reset with sort and grouping. They have a project default, and
    `cairn.db.views`' own rule puts every key with a project default in `VIEW_KEYS`, which the
    reset drops ("Reset to the project's view drops the person's rows for exactly these keys");
    folds are kept because they have none. list-sort's Q3 says the same: the reset "drops all of
    their own settings for that project". It also extends list-sort R10: the reset shows while a
    person has widths of their own.
  - (b) No: widths are kept like folds, and only double-click (R4) puts a column back.
  - (c) A separate "Reset column widths" item beside the reset.
  - **A:** (a), as recommended (foreman's ruling, 2026-12-03).
- **Q2:** Which columns get a handle? The seed's Outcome says "each column name"; its R1 says "any
  field column's width, and the task column's".
  - (a) **Recommended.** Every column with a name on a wide screen: the task column, Assignee, Due
    date and each field column. Not the trailing "+" column. Assignee and Due date are the
    columns most often too wide or too narrow for a project, and `column-order` treats them as
    columns like the fields, so keying them the same way now saves that cycle a special case.
  - (b) The task column and the field columns only; Assignee and Due date stay fixed.
  - **A:** (a), as recommended (foreman's ruling, 2026-12-03).
- **Q3:** How does an editor make their widths the project's default? The view control has one
  action, "Make this the project's view", which today makes the editor's sort and grouping the
  default and drops their own.
  - (a) **Recommended.** The same action makes their widths the default too, writing an activity
    row for each setting that changed, as it does now. Widths are part of how the list looks, and
    one "project's view" is simpler than two.
  - (b) A separate action, "Make these widths the project's", so an editor can share a sort
    without sharing widths, or the reverse.
  - **A:** (a), as recommended (foreman's ruling, 2026-12-03).
- **Q4:** `list-wide-columns` R4 says a project's list SHALL fill its view at wide widths, and today
  the task column's title track takes the slack (`minmax(0, 1fr)`). What happens to that slack
  once the task column has a set width?
  - (a) **Recommended.** While no width is set for the task column (by the person or the project),
    it takes the slack as today and that R4 holds. Once one is set, the task column is exactly that
    wide, and a list whose columns need less than the view ends short of its right edge: R4 is
    narrowed to lists whose task column has no set width. A drag always shows its effect, and a
    list scrolled sideways has a task column of exactly its set width, which is what R9 needs.
  - (b) A set width is the task column's floor, and it still grows to fill the view: R4 holds
    always, but narrowing the task column does nothing visible while the list has room to spare.
  - (c) The slack goes to the last field column instead.
  - **A:** (d), the foreman's ruling, 2026-12-03: a set width is exact, for the task column as for
    any other, and the slack goes to an empty track after the last column, so every row still
    fills the view. `list-wide-columns` R4 holds unchanged; a drag always shows its effect; a list
    scrolled sideways has a task column of exactly its set width (R9). While no width is set for
    the task column, it takes the slack as today. The filler holds no content and takes no focus.
  - Implementation note (foreman, 2026-12-03, review 1): rows are blocks, so the slack needs no track.
- **Q5:** How does this relate to the two seeds that rework the same header, now on the roadmap?
  **A:** `issues/row-meta-order.md` (Part I) puts the due date first in a row's fields, and
  `issues/column-order.md` (Part II) lets an editor set a column order as the project's default and
  each person keep their own. Both land after this cycle, and column-order uses the same
  view-settings store (`VIEW_KEYS` in `cairn.db.views`). This cycle keeps widths under one key of
  their own, a map from each column's identity to its width, with no order in it, so a later
  column-order key sits beside it and neither needs a migration; R7 holds the identity rule. Moving
  the due date or any column changes no stored width, and neither seed's scope is taken here
  (foreman's brief, 2026-12-03).
- **Q6:** Does `issues/list-wide-columns-focus-under-pin.md` close here? **A:** Yes, as R9, with
  that seed's R1 widened to a focused handle, which sits in the same scrolled header. The seed is
  marked `adopted:list-column-widths` in this commit (foreman's brief, 2026-12-03; the seed's own
  Notes and the `list-wide-columns` foreman's ruling at review, 2026-12-02).
- **Q7:** Does a set width apply only at desktop width, or at a tablet's too, where an open pane
  narrows the view and Assignee and Due date shrink to 104 px and 84 px (`@container view
  (max-width: 640px)`)?
  - (a) **Recommended.** At every wide width: the seed excludes only the phone (its R6), so a set
    width applies from 720 px up, the narrowed view included, and the plan decides how the 640 px
    rule yields to it. Columns without a set width keep that rule.
  - (b) Set widths apply only while the view is wider than 640 px; in a narrowed view every column
    falls back to today's narrow widths.
  - **A:** (a), as recommended (foreman's ruling, 2026-12-03).

- **Q8:** The contract has 11 R-IDs, over the size guide of 8–10. Split? **A:** No: one
  deliverable, and R6, R9 and R10 mostly hold earlier cycles' contracts in force (foreman's ruling,
  2026-12-03).

## Related materials

- Seed: `issues/list-column-widths.md`; absorbed: `issues/list-wide-columns-focus-under-pin.md`.
- Neighbours: `issues/row-meta-order.md`, `issues/column-order.md`.
- Earlier contracts: `spec/list-wide-columns/GOAL.md` (R4, R5; its Clarification on review F1),
  `spec/list-sort/GOAL.md` (R8–R11, Q3), `spec/list-region-refresh/GOAL.md` (R2, R7),
  `spec/section-groups/GOAL.md` (R13), `spec/subtask-rows/GOAL.md` (R8).
- Anchors: `src/cairn/db/views.py` (`VIEW_KEYS`, `reset`, `set_default`, `live_sections`),
  `src/cairn/web/routes/views.py` (`reset_view`, `set_default_view`),
  `src/cairn/web/templates/components/view_control.html`, `src/cairn/db/fields.py` (`widths`,
  `WIDTHS`, `LABEL_FLOOR`, `LABEL_CAP`), `src/cairn/web/templates/projects/list.html`
  (`--field-cols`, `--fields-w`), `src/cairn/web/static/css/cairn.css` (`.list`, `.list__task`,
  the 640 px container rule, `.view`'s scroll padding).
- Smoke: `tests/browser/columns.py` (step 18).
- Design: `spec/spike-0.1.0/DESIGN.md` B11 (custom fields), B18 (every width), B19 (editing).
