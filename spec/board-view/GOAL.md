# GOAL — A board view of a project, beside the list

> **Origin spec.** The *what* and *why*, the locked contract review grades against.
> The *how* lives in [`PLAN.md`](PLAN.md) and [`TECH.md`](TECH.md), written at the plan step.

- **slug:** board-view
- **kind:** feature
- **appetite:** big · *one focused build day, for the first release on Friday 2026-12-04. The
  board is a second way to draw what the list already draws: no migration, no new rights, no
  API change. Its new parts are a view setting, a board template with its card, the columns'
  CSS, and the drop that sets a value.*

## Problem

Cairn shows a project one way: the list. Some people plan in columns (Kanban): a card per task,
moved across a board from one state to the next. Today they get no board, so a team that tracks
work by stage or by person reads a long list and edits a cell to move a task along.

## Outcome / vision

A project's header offers **List** and **Board** side by side. A person who picks Board sees a
column per section, or, when their view is grouped, a column per value of the grouping (a
status option, a person, a team), and a card per task in it. They move a task along by dragging
its card into the next column, and the card's value changes as if they had edited it in the
list, with the same rights and the same line in the task's history. The choice follows them from
the desktop to the phone, as their sort and grouping do.

The board is the list drawn another way, not a second list. It shows the same tasks, in the
same order, from the same view settings, and it changes through the same routes. A reader who
knows the list reads the board at a glance: a column is what a lane or a section is in the list,
a card is what a row is, and the view control above it says which.

The plan starts from what the board reuses, and adds no second construction beside any of them:

- **The view store** (`cairn.db.views`, `list-sort`): one more view setting for List or Board,
  with the project default, "Reset to the project's view" and the header's view control.
- **Grouping** (`cairn.db.grouping`, `section-groups`): the board's columns are the view's
  grouping (Q8), its choices, its value order and its "No value" last, its lane headers drawn
  like the value, and `splitter` as the one place values come from.
- **The row's parts** (`components/task_row.html`, `person_chip.html`, `field_value.html`,
  `check.html`): a card draws its title, tick, assignee, due date and fields with the parts a row
  draws them with.
- **Rights settled before render** (`http.settle`, `pane-rights-before-render`): the board
  settles every answer its cards and drops ask, once per page, as the list does.
- **The redraw and morph path** (`cairn.js` `put`, `sortables`, held redraws through a drag;
  `list-region-refresh`): a change from the board or its pane redraws the page from its URL, and
  the board's Sortables are made again from what was drawn.
- **The routes that already set values and log them**: `/t/{id}/move` for a section, and the
  assignee, owning-team and field edits the list's cells send.
- **The pane and the phone's task sheet**: a card opens its task there, as a row does.

Each PR's question carries screenshots of a sectioned board and a board by a single-select, at
desktop and phone widths, light and dark.

## Acceptance criteria (the contract)

"The list" and "the board" are a project's page at `/p/{id}` in each view. "The view's sort"
and "the view's grouping" are `list-sort`'s and `section-groups`' (the person's own, else the
project's default). "May set" a value means what editing it in the list needs (B19): moving a
task between sections needs the project's editors (`PROJECT`); the assignee and the owning team
need `ASSIGN`; a field's value needs `TASK` on the task.

- **R1** — The project header SHALL show every viewer, view-only included, a List / Board switch
  beside the view control, naming the view shown. WHEN a person picks a view, the page SHALL show
  it, and Cairn SHALL keep the choice for that person and project on the server, so they see it on
  their next load in any browser or device; it SHALL change no one else's view, need no editing
  rights, and write no activity row. Every project, existing and new, SHALL show List until a
  person picks Board, or an editor makes Board the project's default view (Q9) with the view
  control's existing action, which writes its activity row; "Reset to the project's view" SHALL
  drop the person's own choice with their sort and grouping.
- **R2** — WHILE the view's grouping is "None", the board's columns SHALL be the project's
  sections in their order, with the tasks in no section as Q7 settles. WHILE the view is grouped,
  the columns SHALL be the grouping's values, across every section, in the order `section-groups`
  R4 gives its lanes, with "No value" last, the values shown as Q6 settles. Each column's header
  SHALL draw its value as a lane's header does (a section's name, an option's or a team's colour
  pill, a person's avatar) with the number of cards it holds, and the view control SHALL name
  what the columns are ("Sections", or the grouping's name).
- **R3** — The board SHALL show as cards exactly the top-level tasks the list shows that person
  on the same URL ("Show completed" on or off), each once, in the column of its value; a subtask
  SHALL never be a card. Within a column, cards SHALL be in the view's sort order (`list-sort`
  R2–R3); under the manual sort, in the list's order: the tasks in no section, then each section
  in its order, each in its dragged order.
- **R4** — Each card SHALL show what Q1 settles, drawn as the list's row draws the same values.
  WHEN a person activates a card (click, tap, or Enter on it), Cairn SHALL open its task in the
  pane on a wide screen, and in the task sheet at phone width, as activating the row's title does.
- **R5** — WHERE a person may set a column's value on a card's task, they SHALL be able to drag
  the card to that column; WHEN they drop it there, Cairn SHALL set the task's value to the
  column's (into a section, the task moves there; into "No value", the value is cleared), write
  the same activity row the same edit from the list writes, and the redraw SHALL show the card in
  that column. A card SHALL offer no drag to a person who may not set the board's value on its
  task, and no column SHALL take a drop the person may not make. IF such a change is sent anyway,
  THEN Cairn SHALL refuse it with 403 naming the rule, as the list's edit does, and change nothing.
  On a board by assignee or by owning team, no card SHALL offer a drag in this cycle: its
  columns and cards are read-only, and the value changes in the pane or sheet (Q-R8).
- **R6** — WHILE the view's sort is manual and the columns are sections, a person who may reorder
  the project's tasks SHALL be able to drag a card within its column, or to a place in another
  column, and the new order and section SHALL hold after a reload and match the list's. WHILE the
  sort is other than manual, no column SHALL reorder by drag; a card dropped in another section's
  column SHALL take its sorted place there, and its place in that section's dragged order SHALL
  be the end. On a board whose columns are a grouping's values, within-column drag is as Q5
  settles, and a drop in another column SHALL change the value only, never the task's section or
  its place in the dragged order.
- **R7** — WHEN a person changes a task from the board or from the pane or sheet beside it, the
  board SHALL then show what a reload of the page's URL draws (`list-region-refresh` R1 and R3,
  with the board as one more page that draws tasks), keeping the board's scroll down and
  sideways, the open pane, and a drag in progress (its R2). A test SHALL compare each change's
  answer with a fresh load, on a sectioned board and a grouped one, under a sort and under the
  manual order.
- **R8** — Rendering the board SHALL ask the editing rule, and spend SQLite statements, no more
  than rendering the list for the same project, view and person, by the measure
  `rights-before-render` sets: the same number of statements for a board of 20 cards and of 200.
  A board by assignee or owning team asks no `ASSIGN` question (Q-R8).
- **R9** — At phone width (375 px), the board SHALL behave as Q4 settles; the page SHALL NOT
  scroll sideways outside the board's columns, and the switch, each column header and each card
  SHALL be a target at least 44 px tall.
- **R10** — WHILE a person may only view the project, the board SHALL show its columns, counts
  and cards as for an editor, with no drag and no tick they can't use (B19), and a card SHALL open
  the read-only pane or sheet. The switch SHALL still let them pick their own view.
- **R11** — The browser smoke SHALL switch a project to Board and back, drag a card to another
  column on a sectioned board and on a board by a single-select and see the value hold after a
  reload, see no drag on a board by assignee, and open a card in the pane, at desktop width and
  (opening a card only, per Q4) at 375 px, with no console error.

## Non-goals (no-gos)

- **Adding tasks on the board.** No add-task row in a column in this cycle; tasks are added in
  the list, one click away. It is the next board seed, [`issues/board-add.md`](../../issues/board-add.md).
- **Folding a column**, and honouring the list's section or lane folds on the board (Q2). Every
  column draws open.
- **Editing on the card**, beyond the tick (Q1): titles and values change in the pane or sheet.
- **Swim lanes on the board** (sections × values), more than one level of columns, or columns by
  a multi-select, date, number, text or checkbox field. The board's columns are one level, from
  grouping's own choices.
- **Changing the list.** The list's lanes keep `section-groups` Q1: a row dragged in the list
  never changes a value. Only the board's drop does.
- **`/api/v1` and the MCP.** The view setting isn't read or written there (as `list-sort`'s
  non-goal says of view settings), and `list_tasks` keeps its order and grouping.
- **A board for My Tasks or a team's page.** Only a project's page has the switch.
- **Drag on a board by assignee or owning team** (Q-R8): the seed
  [`issues/board-assign-drag.md`](../../issues/board-assign-drag.md).
- **Keyboard moves between columns.** A card is reachable and opens by keyboard; its value
  changes from the keyboard in the pane, as today.
- **The graph view.** It follows this cycle, as its own seed on the roadmap.
- **Cut first, if the build day can't land everything:** within-column reorder on a board by a
  grouping's values is already out under Q5; next, the board by a grouping's
  values (R2's grouped half, R6's last sentence and R11's single-select drag) would move to a
  seed `board-value-columns`, leaving a board of sections with drag between them. The plan names
  the phase boundary where that cut falls.

## Clarifications

- **Card order within a column (the maintainer, 2026-12-03):** Card order within a column follows
  the person's list sort. Manual order means section order. Dragging a card between columns sets
  the value. Dragging within a column reorders only when the sort is manual; otherwise it isn't
  offered. R3 and R5–R6 state it. (resolved 2026-12-03)
- **Columns (the maintainer, 2026-12-03):** Columns are the project's sections, or the values of
  one groupable column (single-select, person, team: the same choices grouping offers), with "No
  value" last (seed R2). R2 states it. (resolved 2026-12-03)
- **The view switch, drag rights and the log (the maintainer, 2026-12-03):** The view switch is
  List and Board beside each other, kept per person as the list's view is (seed R1). Drag sets the
  value under the same rights as editing it in the list, and it goes in the activity log (seed
  R3). R1 and R5 state it. (resolved 2026-12-03)
- **Order of work (the maintainer, 2026-12-03):** Board first, then graph. A smaller v1 is
  acceptable if the full board can't land by Friday. Non-goals name the cut. (resolved 2026-12-03)
- **Earlier contracts (shaping, 2026-12-03):** `section-groups` Q1 refused a drop that sets a
  value in the list's lanes. The board's drop sets one by the maintainer's ruling above; the list
  is unchanged (Non-goals). The seed's "as dragging a row into a lane does" is stale: a lane sets
  its value through its add row, not a drag. `list-sort` R9 (a view choice writes no activity) and
  its non-goal on view settings in the API hold for the new setting.
- **Q1 — What does a card show? (2026-12-03, foreman's ruling at GOAL sign-off):** option (A).
  The title with its tick; a line with the assignee's avatar, the due date, the blocked mark and
  the open-subtask count, as the row draws them; then each of the project's shown custom fields
  that holds a value, small and labelled, leaving out the field the columns are by. Read only but
  for the tick. R4 states it. Options (B), title, assignee and due date only, and (C), every
  column with empty ones, were not taken. (resolved 2026-12-03)
- **Q2 — Does a column fold? (2026-12-03, foreman's ruling at GOAL sign-off):** option (A). No:
  every column draws open, and the list's section and lane folds don't apply to the board.
  Options (B), a narrow strip kept in the view store, and (C), honouring the list's folds, were
  not taken. (resolved 2026-12-03)
- **Q3 — Do completed cards show? (2026-12-03, foreman's ruling at GOAL sign-off):** option (A).
  As the list's "Show completed" toggle says, on the same URL; a completed card is drawn as a
  completed row is, and a task ticked done leaves the board on the redraw while the toggle is off
  (`list-region-refresh` R3). R3 and R7 state it. Options (B), never, and (C), a "Completed"
  column, were not taken. (resolved 2026-12-03)
- **Q4 — What does the board do on a phone? (2026-12-03, foreman's ruling at GOAL sign-off):**
  option (A). Columns side by side, each most of the screen wide, scrolling sideways with snap to
  a column; a tap on a card opens the task sheet; no drag below the phone breakpoint, where a
  card's value changes in the sheet. At tablet widths, touch drag is offered only if it falls out
  of the shared Sortable setup for free; otherwise drag is by mouse only, and phones and tablets
  change values in the sheet. R9 and R11 state it. Options (B), a long-press drag on the phone,
  and (C), one column at a time with a picker, were not taken. (resolved 2026-12-03)
- **Q5 — On a board by a grouping's values, under the manual sort, does a card reorder within its
  column? (2026-12-03, foreman's ruling at GOAL sign-off):** option (C). Not in this cycle: the
  column draws the list's order (R3) and offers no within-column drag, and a drop in another
  column changes the value only (R6). This is the foreman's reading of the maintainer's "dragging
  within a column reorders only when the sort is manual": it applies to the sectioned board,
  where a column is one section and so one manual order; a value column interleaves several
  sections' manual orders, and a reorder there would change a task's section unseen. Options (A),
  taking the neighbour's section and place as `section-groups` R7 does, and (B), reordering only
  among the card's own section, were not taken. (resolved 2026-12-03)
- **Q6 — Which value columns show when no card holds the value? (2026-12-03, foreman's ruling at
  GOAL sign-off):** option (A). A single-select's every live option, empty or not (archived
  options only while they hold a card); for the assignee, the owning team, and person and team
  fields, only values that hold a card; "No value" always, last. R2 states it. Options (B), only
  values that hold a card, and (C), every project editor as a person column too, were not taken.
  (resolved 2026-12-03)
- **Q7 — Where do the tasks in no section go on a sectioned board? (2026-12-03, foreman's ruling
  at GOAL sign-off):** option (A). A "No section" column first, shown while it holds a card or
  the project has no sections, as the list draws those tasks above the first section. R2 states
  it. Options (B), always shown, and (C), last, were not taken. (resolved 2026-12-03)
- **Q8 — Are the board's columns the view's grouping, or a setting of their own? (2026-12-03,
  foreman's ruling at GOAL sign-off):** option (A). One setting: the board's columns are the
  view's grouping, "None" gives section columns, and the one view control sets it in either view.
  R2 states it. Option (B), a separate board-columns setting, was not taken. (resolved 2026-12-03)
- **Q9 — Can a project's editors make Board the project's default view? (2026-12-03, foreman's
  ruling at GOAL sign-off):** option (A), on the condition that the existing view store already
  carries a project default for its keys, so that Board is one more value in the same store with
  its reset and activity row; else option (B), personal only. The condition holds on `main` at
  8f23a42: `view_default` holds a default per key, `views.set_default` writes any key, `reset`
  drops every key in `VIEW_KEYS`, and `routes/views.py` `set_default_view` writes one activity row
  per key it sets. The view (List or Board) joins `VIEW_KEYS` and `set_default_view`, with no new
  store machinery: (A). R1 states it. (resolved 2026-12-03)
- **Size (2026-12-03, foreman's ruling at GOAL sign-off):** 11 acceptance criteria, past the
  shaping rule's ~8–10, accepted as one cycle with no split. (resolved 2026-12-03)
- **Scope calls (2026-12-03, foreman's ruling at GOAL sign-off):** accepted as Non-goals word
  them: no adding on the board (seed `issues/board-add.md`, filed in this branch), no editing on
  the card beyond the tick, no `/api/v1` or MCP change, no board for My Tasks or a team's page,
  no keyboard moves between columns. (resolved 2026-12-03)
- **Q-R8 — Drag on a board by assignee or owning team (2026-12-03, foreman's ruling at PLAN
  sign-off):** option (C). No drag on a board by assignee or owning team in this cycle: its
  columns and cards draw read-only, and the value changes in the pane or sheet. A board by a
  single-select, person or team field keeps its drag (P3). Settling `ASSIGN` per card would cost
  about two statements a card (`can_edit_many` answers only `TASK` in one), failing R8; making it
  one statement means changing the rights module, a high-blast-radius path, the day before the
  first release, and this cycle bounds its complexity instead. R5, R8 and R11 are amended to say
  so. Option (A), a one-statement `ASSIGN`/`RESTORE` answer in `can_edit_many` pinned against the
  per-target answer, is the seed [`issues/board-assign-drag.md`](../../issues/board-assign-drag.md);
  option (B), the grip drawn from the project-editor answer, was not taken (it bends § 2).
  (resolved 2026-12-03)
- **Cut order (2026-12-03, foreman's ruling at GOAL sign-off):** accepted. The phases put the
  boundary at it: the first phases deliver a complete sectioned board with drag between sections,
  shippable alone; the board by a grouping's values is the last phase, with
  `board-value-columns` as its fallback seed if the day runs out. (resolved 2026-12-03)

## Related materials

- Seed: [`issues/board-view.md`](../../issues/board-view.md)
- The maintainer's rulings of 2026-12-03 (Clarifications), and the board-then-graph order for the
  first release on Friday 2026-12-04.
- Builds on: `spec/list-sort/` (the view store and control), `spec/section-groups/` (grouping,
  lanes), `spec/subtask-rows/` (subtasks stay under their parent), `spec/list-region-refresh/`
  (the redraw), `spec/rights-before-render/` and `spec/pane-rights-before-render/` (settle).
- Anchors on `main` at 8f23a42:
  - the view store: `src/cairn/db/views.py` (`VIEW_KEYS`, `effective`, `reset`), the view routes
    `src/cairn/web/routes/views.py` (`set_view`, `set_default_view`), and
    `src/cairn/web/templates/components/view_control.html`;
  - grouping: `src/cairn/db/grouping.py` (`LABELS`, `current`, `splitter`, `FIELD_LANES`),
    `components/lane_value.html`;
  - the list: `src/cairn/web/routes/projects.py` (`project_view`, `list_context`),
    `templates/projects/list.html`, `components/section.html`, `components/task_row.html`,
    `components/check.html`, `components/field_value.html`, `components/person_chip.html`;
  - rights: `src/cairn/web/http.py` (`settle`, `can_edit`), `src/cairn/db/editing.py`
    (`Action.PROJECT`, `ASSIGN`, `TASK`, `RULES`);
  - moves and their log: `src/cairn/web/routes/tasks.py` (`move_task`, `moved`), and the value
    edits the list's cells send;
  - script: `src/cairn/web/static/js/cairn.js` (`put`, held redraws, `sortables`, `taskGroup`,
    the phone section's task sheet), `src/cairn/web/static/css/cairn.css`;
  - tests: `tests/browser/` (`grouping.py`, `redraw.py`), run through the smoke lock.
- Rules: `AGENTS.md` § Invariants 1 (visibility), 2 (editing, B19, activity), 8 (the interface,
  B18); `spec/spike-0.1.0/DESIGN.md` B18, B19.
- Followed by: the graph view (its seed on `ROADMAP.md`), and the board seeds this GOAL names.
- In flight beside it: `held-search-choices` (`cairn.js` redraw), `row-meta-order` (`cairn.css`),
  `safari-and-touch` (`tests/browser/`, CI).
