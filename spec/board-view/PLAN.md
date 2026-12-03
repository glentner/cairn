# PLAN — A board view of a project, beside the list

> **Status:** Draft for review · **Last updated:** 2026-12-03
> **Authoritative technical design.** The *how*. Vision/contract is [`GOAL.md`](GOAL.md);
> the phased executable roadmap is [`TECH.md`](TECH.md). Backing detail is in
> [`research/`](research/). Every design element traces to a GOAL R-ID.

## 1. Summary

The board is the project's page drawn a second way. One new view setting, `layout`, kept in the
store the sort and grouping already use, makes `list_context` (which already reads the view)
hand the same sorted, grouped, settled task set to a board template instead of the list's. The
board's columns are the sections or the view's grouping, its cards are drawn from the row's own
parts, and a drop posts the routes that already move a task or set its value, so rights, the
activity log and redraw parity hold because the same code runs. Three phases: the switch and a
read-only sectioned board, then drag between sections (the two are shippable alone), then
columns by a grouping's values, which is the cut line if the build day runs out.

## 2. Design

### The setting (R1)

- `src/cairn/db/views.py`: `VIEW_KEYS = ("sort", "group", "widths", "layout")`, so `reset`
  drops it with the rest. `LAYOUTS = ("list", "board")` and `layout(view) -> (value, own)`: the
  person's own value if it is one of `LAYOUTS`, else the project default if it is, else `"list"`
  (the fallback `grouping.current` uses). No migration: keys are free text.
- `src/cairn/web/routes/views.py`: `_settings` returns `(sort, group, layout)`; an unknown
  layout raises `tasks.Invalid` (400). Its guard becomes "a request that names none of sort,
  group and layout names a sort", so `layout=board` alone is accepted. `set_view` stores the
  person's own layout (no right, no activity). `set_default_view` adds `"layout": (layout,
  "list")` to `made`; its loop already writes the project activity row named after the key, and
  `activity.record` skips a no-op, so the editor's "make this the project's view" always sends the
  layout and a row is written only when the default changes.
- `components/view_control.html`: the List / Board switch, two buttons posting `/p/{id}/view`
  with `layout` (buttons, not radio inputs: `test_editing.edit_controls` counts inputs on a
  view-only page), shown to every viewer beside the control. The default button's `hx-vals`
  gains `"layout"` after `"sort"` (a test reads `sort` first). Reset shows while `layout_own` too.
  On the board, the control's grouping half names the columns: "Sections" for "None", else the
  grouping's name (R2).

### One context, two renderings (R2, R3, R7, R8)

- `src/cairn/web/routes/projects.py` `list_context`:
  - reads `board, layout_own = views.layout(view)` from the view it already holds (no
    statement);
  - builds the pre-sort input as the loose tasks, then each section in its order, instead of
    section-id order (`sections.of_project` moves up; it is read today), and exposes the sorted
    flat list as `flat_rows`. The sort is stable (`ordering.py:141`, `:146-147`), so each
    section's rows, and the list's HTML, are unchanged; under manual, `flat_rows` is exactly
    R3's order;
  - on the board, skips the subtask walk (`opened=frozenset()`): no subtask is drawn (R3);
  - on a grouped board, `board_lanes = split(flat_rows, every=True)`: one lane per value across
    all sections, in R2's order, from the `splitter` it already built (no statement).
  Context keys: `board` (bool), `layout_own`, `flat_rows`, `board_lanes`. Never `layout` (the
  base template's name in `http.page`), never `columns` (the field columns), never a bare `rows`
  (`section.html`'s loop variable).
- `project_page` takes `flat_rows` from the context instead of rebuilding it, and settles as
  today. On a board by assignee or owning team it settles `assign` for the cards, as Q-R8 is
  ruled (§ 5): the template's grip and the handler's settle both read `Group.action`, so the
  ask and the answer can't drift apart and `http.Unsettled` can't fire.
- `src/cairn/db/grouping.py` `splitter` returns a function `split(rows, *, every=False)`. With
  `every=True` it seeds, before bucketing, every live option of a single-select (from the
  options `_option` already read, passed out through `_placer`) and the "No value" lane, so those
  columns draw empty (Q6). Archived options, people and teams appear only while they hold a
  card. `Lane.settable` already says which lanes may take a value. The API's call keeps the
  default, so `/api/v1` and the MCP are unchanged.
- `templates/projects/list.html`: `{% if board %}{% include "projects/board.html" %}{% else
  %}`…the list's `<div class="list">`…`{% endif %}`. The header, "Show completed" and
  `data-list-url` stay shared, so `redraw` and `_draw` draw the board whenever the person's view
  says Board, with no change (R7: the page's URL and the store decide; no route chooses).
- `templates/projects/board.html` (new): `<div class="board" id="board">`, one column per
  section (`loose` first while it holds a card or the project has no sections, Q7; then
  `sections`), or per `board_lanes` entry. A column header is the section's name or
  `lane_value.html`, with the card count. Cards in the column's order. Every column and its card
  list carry a stable id from what they show (`board-s-{sid}`, `board-s-none`,
  `board-{key}-{value id|none}`), so the morph matches a column by identity, not position, when
  a column comes or goes (Q6, Q7), and keeps its scroll. A column's card list fills the column
  (`flex: 1`, a minimum height), so an empty column takes a drop. An empty project's board says
  so in one line pointing to List, where tasks are added (the board has no add row).
- The card (in `board.html`, or `components/card.html` if it reads better), copied from the
  row's opener: the whole card carries `hx-get="/t/{id}"`, `hx-target="#pane"`, `hx-push-url`
  and the row's `click[!target.closest(…)]` trigger excluding its tick and grip, and the title is
  an `<a href="/t/{id}">` for the keyboard (Enter), as the row's `task-row__open` is (R4).
  `id="task-{id}"`, `data-task-id`, the grip where the person may set the board's value,
  `check.html` (`target="closest .card"`), a line of marks, then each shown field holding a
  value, except the board's own field, through `field_value.html` with `still=true` (Q1).
  - The row's inline avatar, due date, blocked/milestone mark and subtask count move into
    macros in `components/task_marks.html`, written with whitespace control so the row keeps
    its spaces; `task_row.html` (which also draws My Tasks and the person and team pages) calls
    them. The goldens normalise whitespace (`tests/test_row_html.py:370`), so they prove the
    rows golden-equal, not byte-identical; the builder diffs one raw row by hand too.
  - `field_value.html` gains `still` (default false): `may_value = not still and can_edit(…)`.
    An explicit flag, not a new `where` value, so its `where` analysis doesn't grow.

### Drag (R5, R6)

- **Who may drag a card** is one rule the board's key gives: the project's `project` answer on a
  sectioned board; the task's `task` answer by a field; by assignee or owning team, as Q-R8 is
  ruled (§ 5; its `assign` answer under the recommended (A)). `grouping.Group` gains `action`
  (`None` for "none", `"assign"` for assignee and team,
  `"task"` for a field) so the template asks `can_edit(project.id, "project")` or
  `can_edit(card.id, grouping.action)`. A card with no right draws no grip (R5, R10).
- **Where a drop goes** is drawn by the server on each drop list, and the client posts it:
  - `data-drop-path`: `/move` on a section column (and on the list's sections, which today hard-
    code it in JS), `` (empty) for assignee and team, `/fields/{fid}` for a field;
  - `data-drop-values`: `{"project", "section"}` for a section; `{"assignee_id": id}`,
    `{"team_id": id}` or `{"value": id}` for a value. For "No value" the key is **present with
    an empty value** (`{"assignee_id": ""}`, `{"team_id": ""}`, `{"value": ""}`):
    `require_changes` and `tasks.clean` act only on keys that are sent, so an empty body would
    ask no right, store nothing and answer 200 (review finding 2);
  - `data-no-reorder` where the list keeps no manual order: every value column, and every
    section column while the view is sorted. (Not `data-sorted`, which already means "the list
    is sorted" in CSS and tests.)
  `cairn.js` `sortables`: `onEnd` posts `/t/{card}{data-drop-path}` with `data-drop-values`, plus
  the neighbours only where the target isn't `data-no-reorder`; `data-no-reorder` gives Sortable
  `sort: false` (no reorder within, R6), and a board column takes a drop only if it carries
  `data-drop-path`, which an unsettable column (`Lane.settable` false: an archived option, a
  disabled person) doesn't draw (`group.put`; `test_group_folds.py:369` counts `put:` and is
  updated to the new count). Sortables are destroyed by `[data-sortable-tasks]`, not by `.rows`,
  and the handle selector is `.task-row__grip, .card__grip`, so a morph never stacks a second
  Sortable on a kept column (one drop, one POST; review finding 3). The list's own drop is the
  same code reading the same attributes, so the hard-coded move URL in `onEnd` goes; the list's
  `data-lane` / `data-lane-any` groups (`taskGroup`) are unchanged, so lane drops stay as they
  are.
- `routes/tasks.py` `move_task`: a move that names no neighbour goes to the section's end
  (`tasks.move_to_end`, which exists), as a stale neighbour already does. That is R6's "a card
  dropped in another section's column under a sort takes the end of its dragged order". The list
  always names a neighbour except into an empty section, where both give the same place.
- Rights, logging and the redraw come from the routes: `/t/{id}/move` (PROJECT, `position`
  row), `POST /t/{id}` (ASSIGN through `require_changes`, `assignee_id`/`team_id` rows),
  `POST /t/{id}/fields/{fid}` (TASK, `field:<id>` row); each refuses with 403 naming the rule and
  answers with `redraw`.

### Phone and the page (R4, R9)

- CSS, its own section in `cairn.css`: `.board` is a flex row of 280 px columns scrolling
  sideways inside `#board` (the header stays put); column headers like a lane's, ≥ 44 px; cards
  ≥ 44 px; room for the open pane at ≥ 1100 px. Below 720 px (the JS's `listWide` breakpoint):
  each column `calc(100% - 40px)` wide with `scroll-snap-type: x mandatory`, and `.card__grip`
  hidden, so phones never drag and change values in the sheet (Q4). Tablets keep the grip, and
  touch drag comes from the shared Sortable setup (the ruling's "for free"): a 44 px `::before`
  ring on coarse pointers and `touch-action: none` on the grip.
- The phone's sheet is `#pane` restyled, so a card's opener needs no width branch; the board
  draws no quick-add button (it has no add rows); `markCurrent` widens to `.task-row, .card`; j/k
  read `.task-row` only, so they ignore cards. The board doesn't use `.list`, or `keepWidths`
  would run on it. `#board` has a stable id, so the morph keeps its sideways scroll.

### Design fit

- **Seam:** `list_context` and the view store (`cairn.db.views`), with `grouping.splitter`, the
  task routes and `cairn.js`'s `sortables`.
- **Adds:** one view setting, `layout`, and one idea: a drop list says where its drop goes
  (`data-drop-path`, `data-drop-values`, `data-no-reorder`).
- **Cost:** about 60 lines of Python, 150 of templates, 80 of CSS and 20 of JS changed, ~310 in
  all (research 01, 02), tests, goldens and spec apart; about 15 more in `editing.py` if Q-R8 is
  ruled (A).
- **Case analyses:** `list.html` branches once on `board`, which is the setting itself. The drop
  handler doesn't grow a board case: the target is data the server draws. `field_value.html`
  takes a flag instead of a new `where`. The value board reuses `splitter`'s case analysis on the
  grouping key; `Group.action` sits beside it.
- **Deleted:** the move URL and form hard-coded in `onEnd`; `project_page`'s rebuild of the flat
  rows; the inline avatar, due date and marks in `task_row.html` (now macros both call).

### Requirement → design map

| R-ID | Design element(s) that satisfy it |
|------|-----------------------------------|
| R1 | `VIEW_KEYS` + `views.layout`; `_settings`, `set_view`, `set_default_view` take `layout`; the switch in `view_control.html` |
| R2 | `board.html` columns from `loose`/`sections` or `split(flat_rows, every=True)`; `lane_value.html` headers with counts; the control names the columns |
| R3 | `list_context`'s `flat_rows` in list order, sorted stably; subtask walk skipped on the board; "Show completed" from the URL as today |
| R4 | the card: tick, marks macros, `field_value.html` `still`; the row's `hx-get` opener into `#pane` (the sheet at phone width) |
| R5 | grip per card from the board key's right (`Group.action`); `data-drop-*` posting the existing routes; their 403s and activity rows |
| R6 | `data-no-reorder` → `sort: false`; neighbours only on manual section columns; `move_task` with no neighbour → `move_to_end`; value routes never touch section or position |
| R7 | `redraw` → `project_page` unchanged; `#board` kept by the morph; `sortables` remade on load |
| R8 | the list's one `settle`; on an assignee or owning-team board, as Q-R8 is ruled; subtask walk skipped |
| R9 | the board's CSS section and phone query; grip hidden < 720 px |
| R10 | no grip, `check.html`'s still mark and `field_value.html`'s plain text for a view-only person; read-only pane |
| R11 | `tests/browser/board.py`, step 24 |

## 3. Invariant gate (AGENTS.md constitution check)

Walked before research (intent) and again against this design.

- **§ 1 Visibility.** No new read: the board's tasks are the list's, from `tasks.for_project`
  through visibility; the drop routes ask visibility first (`task_or_404`, `project_or_404`). A
  hidden project's `/view` posts still answer 404 (a `layout` body joins `test_list_view.py:573`).
- **§ 2 Editing and the activity log.** Every drop goes through a route that calls
  `editing.require` and logs in its transaction; no new unsafe route, so the route walk is
  unchanged. Controls draw from settled answers only: the grip from `project`, `task` or
  `assign`; the tick from `task`; field values `still`. A person's own layout is a view setting
  (no right, no activity, the allow-listed `/view` route); the project's default layout is a
  project change (`require`, one activity row), as § 2 says of the default view. The § 2 text
  that lists the view's parts ("its sort, grouping and column widths…") gains "List or Board" in
  the same commit (Conventions: a design change updates § Invariants).
- **§ 3 Database.** No migration: `view_personal` and `view_default` hold any key.
- **§ 7 MCP / API.** Untouched: `api/read.py` reads only `ordering.current` and
  `grouping.current`; `split`'s default keeps its output.
- **§ 8 Interface.** The page loads by itself and redraws through `redraw` from its URL and the
  store, with no origin case; one set of templates for every width; 44 px targets; nothing only by
  hover (a card opens by click, tap or Enter on its title; drag has the pane as its non-drag
  path). Nothing new for the service worker to cache (no new static file).
- **§ 9 Tests.** Made-up people only; the browser step binds 127.0.0.1:8804; goldens rewritten
  in a commit of their own.
- **High-blast-radius paths.** None in P1–P2: not `http.py` (`settle` already takes `assign=`),
  `editing.py`, visibility, migrations or `mcp.py`. P3 touches `src/cairn/db/editing.py` only if
  Q-R8 is ruled (A): a set query inside the one rule, pinned against `_answer`, which keeps § 2's
  "one rule, in one place" and needs the human gate at landing.

### Deviation justifications

| Deviation | Why needed | Simpler alternative rejected because |
|-----------|-----------|--------------------------------------|
| — | — | — |

Empty as drafted. If Q-R8 is ruled (A), one row joins it at the sign-off: "`can_edit_many`
answers `ASSIGN` and `RESTORE` in one statement (a high-blast-radius file) · a board by assignee
or owning team must settle ASSIGN per card within R8's constant budget · per-target asks (about
400 statements for 200 cards) fail R8, and drawing the grip from `project` bends § 2".

Each choice that could have been a row was taken the by-construction way instead: the
drop's target is data the server draws, not a board branch in `onEnd`; `field_value.html` takes
a flag, not a new `where`; the no-neighbour move goes to the end in `move_task` (unifying it
with the stale-neighbour case), not a new `end` field. The one place the design can't meet an
R-ID as worded (R8 on an assignee or owning-team board) is a question for the sign-off (§ 5),
never a row.

## 4. Rabbit holes (resolved)

- **Does the board need its own model?** No: the list's context holds every column; a value
  board is one more call of the `splitter` already built, on the flat rows
  ([`research/01-server.md`](research/01-server.md) §1–2).
- **The list's flat order isn't the list's order.** `for_project` orders by section *id*; the
  board under manual needs section *position*. Build the pre-sort input in section order; the
  stable sort leaves each section's rows as today (01 §1).
- **Empty option columns without a statement.** `every=True` seeds from the options `_option`
  already read (01 §2).
- **R6's "end of the dragged order".** `tasks.move` with no neighbour gives position 1.0, near
  the top. A move naming no neighbour now goes to the end, as a stale neighbour already did
  (01 §5; 02 proposed an `end` flag, not taken: [`research/00-digest.md`](research/00-digest.md)).
- **One drop path for four kinds of value.** The server draws the target per list, the client
  posts it (01 §5, 02 §1). `POST /t/{id}` takes a partial form and ignores unknown keys
  (`tasks.clean`), and `require_changes` asks ASSIGN only for the keys sent.
- **Touch.** The list's Sortable uses no touch options and drags by its grip; the board does the
  same, so a CSS rule below 720 px is the whole of "no drag on a phone", and tablets get touch
  drag from the shared setup (02 §2).
- **Two name traps.** The context key `layout` would replace the base template; `columns` is
  taken (01 §1).
- **Tests are existing harnesses** keyed by a stored view, so the board joins them with one
  `views.set_own(…, "layout", "board")` (03).
- **Collisions with cycles in flight** (02 §6, 03 §6): `held-search-choices` rewrites
  `cairn.js:401–511`, the board touches `596–681` and `markCurrent`; `row-meta-order` hasn't
  touched static files yet, and the board's CSS is its own section; `safari-and-touch` takes step
  23 on port 8803, the board takes step 24 on 8804 and touches no other step module.
- **Adversarial design review** (run 2026-12-03, see § 4a).

### 4a. Adversarial design review

A fresh reviewer read only GOAL and this design (2026-12-03), checked the claims against the
code at 7820d92, and returned 13 findings. Each changed the design or a risk:

1. HIGH, R8: settling `assign` is per card (two statements each), not one. → Q-R8 re-presented
   with the true cost and three options (§ 5).
2. HIGH, R5: a "No value" drop with an empty body does nothing on assignee and team. → the
   drop's values name the key with an empty value; a test per kind reads it back.
3. MEDIUM, R5/R7: Sortables would stack on kept columns across morphs; the handle selector
   missed the card grip. → destroy by `[data-sortable-tasks]`; handle covers both grips; the
   smoke counts one POST per drop.
4. MEDIUM, R4/R9: the title alone isn't a focusable opener, and a 44 px check on `.card` could
   pass while the real target fails. → the card copies the row's opener (whole-card `hx-get`,
   `<a>` title); the check measures the `hx-get` element.
5. MEDIUM, R7: columns matched by position would swap scroll when a column comes or goes. →
   stable ids per column and card list.
6. MEDIUM, Q6/Q7: an empty column has no height to drop into. → card lists fill the column; the
   smoke drags into an empty option column.
7. MEDIUM, gate: parity is tautological, and "flattened board equals the list" can't see a
   wrong column. → an oracle from the database alone (§ 6).
8. MEDIUM, gate: the parity walk's move would post `/move` on a value board. → it posts what
   the target draws.
9. LOW/MEDIUM: the list's HTML does change in P2 (drop attributes), and `put:` breaks a test that
   counts it. → named in § 5 and in P2; the reviewer's alternative (a fallback to today's move
   where no `data-drop-path` is drawn, list untouched) was weighed and not taken: it keeps two
   ways to say where a drop goes, where the design's bar is one.
10. LOW: the goldens normalise whitespace, so "byte-identical" was overclaimed. → whitespace-
    controlled macros, a raw diff by hand, the claim is "golden-equal".
11. LOW: `data-sorted` and `rows` are taken names. → `data-no-reorder`, `flat_rows`.
12. LOW, Q9: the default button now flips everyone's layout too. → said in its title (§ 5).
13. LOW: an empty project's board said "Add a first task below" with no add row. → its own
    one-line empty state pointing to List.

Claims the reviewer confirmed: `layout` costs no statement; the section-ordered pre-sort input
leaves the list unchanged; `move_task`'s no-neighbour end changes no in-page list drop (only
stale ones, for the better); `POST /t/{id}` with only `assignee_id` asks ASSIGN only and logs
the pane's row; `field_value.html` can take `still`; the route walk needs no change; R2, R3,
Q6 and Q7 hold by construction (fallback groupings, archived options, multi-home tasks, Reset).

## 5. Risks & open questions

- **Q-R8 (for the sign-off; blocks P3 only): the ASSIGN answers on a board by assignee or
  owning team.** A board by assignee or owning team must know, per card, whether the person may
  assign it (ASSIGN, R5); the list grouped the same way never asks ASSIGN (its rows show the
  assignee and team read-only). `editing.can_edit_many` answers only `TASK` in one statement;
  every other action is asked per target, two statements each for ASSIGN
  (`src/cairn/db/editing.py:169-171`, `:206-207`), so settling `assign` for 200 cards costs
  about 400 statements and fails R8's "the same number for 20 cards and 200" (review finding 1;
  the first draft of this plan said "one statement", which was wrong). Options:
  (A) `can_edit_many` gains a set query for `ASSIGN` (and `RESTORE`, its twin), shaped like
  `_EDITABLE_TASKS`: one statement however many, pinned by a test against `_answer` for every
  person, task and action in the fixtures. The board settles `assign` for its cards: one
  statement more than the list, constant in cards, none when a pane is open. R8 is amended to
  "…no more than the list, plus one `assign` question on a board by assignee or owning team".
  Touches `src/cairn/db/editing.py`, a high-blast-radius path: a human gate at landing, and a
  deviation row if ruled.
  (B) On a board by assignee or owning team, the grip is drawn from the project's `project`
  answer the list already settled (a project editor may assign every task homed here). No
  statement and no `editing.py` change, but the template then draws from a rule other than
  ASSIGN, which bends § 2 ("templates draw from the same rule"), and a person who edits only
  another of a task's homes gets no grip though the route would take their drop: R5 is amended
  to "on a board by assignee or owning team, the project's editors drag; others set it in the
  pane".
  (C) No drag on a board by assignee or owning team in this cycle (the pane sets them); R5 and
  R11 are unchanged in wording because single-select drag is R11's case. A later seed.
  **Recommended: (A).** It keeps the rule in one place and R5 exact, and makes `ASSIGN` as cheap
  as `TASK` for every page that will ask it. If the human gate on `editing.py` is unwelcome
  before Friday, (C) is the fallback that bends nothing: it is a scope cut, not a bend.
- **"Make this the project's view" now sends the layout.** An editor on Board who means only to
  set the sort default also makes Board the default for everyone. It is logged (R1 holds); the
  menu item's title says so ("…the sort, grouping, widths and List or Board").
- **A refused drop stays where it was dropped until the next redraw.** Only a stale page can
  send one (no grip, no drop target otherwise); the list has the same behaviour today. Out of
  this cycle's R-IDs; reported to the foreman as a seed draft.
- **Goldens.** The switch in the header rewrites 15 goldens; P1's goldens commit must show only
  the switch, which proves the macro extraction left the rows golden-equal (whitespace aside,
  which the builder checks by hand). P2 rewrites the list's goldens again for the drop
  attributes on `section.html`'s rows; that diff must be those attributes alone. The list's
  behaviour is unchanged (GOAL's "Changing the list" non-goal is about a drop setting a value,
  which the list's lanes still never do), and its existing drop tests prove it.
- **Rebases.** `cairn.js` and the smoke registry are shared with cycles in flight; whichever
  lands second rebases (step 24 / port 8804 whatever the order; launch through `engine.launch`
  once `safari-and-touch` lands it).
- **A WebKit run of the smoke** (`safari-and-touch`'s CI job) will run step 24 too; the step is
  engine-neutral (mouse drag, taps), but its first WebKit run is in CI.

## 6. Verification strategy

- **pytest**, on the existing harnesses (research 03):
  - `tests/test_board_view.py` (new): the setting (per person, held across sign-ins, others
    unchanged, no activity; unknown value 400; `layout` alone accepted; the default with one
    `layout` activity row, editor only with a 403 naming the rule; Reset drops it; a hidden
    project 404s); columns (sections and Q7; grouped order with "No value" last; Q6's empty
    options and archived only while holding a card; counts; the control's column name); cards
    (the flattened board equals the list's top-level rows on the same URL, for each sort, group
    and "Show completed"; no subtask); drops (each posted as drawn sets the value and writes the
    same activity row as the list's or pane's edit on a twin task; "No value" for each of the
    four kinds, read back from the database; cards without the right carry no grip; a forced drop
    is 403 and changes nothing; R6's orders and ends).
  - **An oracle independent of `list_context`** (review finding 7: a redraw and a fresh load both
    come from `list_context`, so parity alone passes when both are wrong). The test computes, from
    the database alone, each column's cards and order: by home section, or by `assignee_id`,
    `team_id` or the field's value; columns in option order, then by name, "No value" last;
    within a column under manual, the loose tasks, then sections by position, then dragged
    position; under a sort, one sort by the key across sections. The board's drawn columns
    (ids, then card ids in order) must equal it, for each layout, grouping, sort and "Show
    completed" the parity walk uses.
  - `tests/test_redraw.py`: four board setups (sectioned manual with a pane, sectioned sorted
    with "Show completed", grouped manual, grouped sorted) and a "drop in another column" change.
    The walk's move (`tests/test_redraw.py:583-597`) posts what the target list draws
    (`data-drop-path`, `data-drop-values`), not a hard-coded `/move`, or on a value board it
    would move a task to no section and still pass (review finding 8).
  - `tests/test_row_rights.py` and the 20/200 redraw test: `PAGES["board"]` (grouped by Stage);
    `tests/test_group_view.py:651` parametrized by layout (board ≤ list, except Q-R8's one).
  - `tests/test_row_html.py`: goldens `project-board.tom`, `project-board-stage.tom`,
    `project-board.oz`, which also get the settled-answers check for free.
- **Browser:** `tests/browser/board.py`, step 24 on port 8804, through the smoke lock: switch
  and back; drag a card between section columns and (P3) between a single-select's columns,
  reload and assert; open a card in the pane; a view-only person sees no grip or tick; at 375 px
  a tap opens the sheet, `step10.no_sideways` holds, the switch, headers and the element that
  carries a card's `hx-get` are ≥ 44 px, and no grip shows; one drop sends exactly one POST
  (stacked Sortables would send more), and (P3) one drag lands in an empty option column;
  `--shots` light and dark, desk and phone; no console error.
- **What no gate can see** (a human checklist item in each phase): whether the board reads at a
  glance in the screenshots, light and dark, desk and phone (column widths, card density,
  long names); and a real touch drag on a tablet (the smoke drives a mouse; the maintainer or
  `safari-and-touch`'s touch step is its first real check).

---

*Backing research: [`research/00-digest.md`](research/00-digest.md).*
