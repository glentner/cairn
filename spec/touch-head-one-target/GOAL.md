# GOAL — One touch target per column name in the list's head

> **Origin spec.** The *what* and *why* — the locked contract `code-review` grades against.
> The *how* lives in [`PLAN.md`](PLAN.md) and [`TECH.md`](TECH.md) (written by `code-plan`).

- **slug:** touch-head-one-target
- **kind:** feature
- **appetite:** small · *the list head's controls under a coarse pointer, the column menu they
  open, and step 22's touch checks. No schema, no API, no new store.*

## Problem

By touch, where the list's head shows (720 px and wider), an editor's field column holds two
targets side by side between its resize handles: the name, which sorts, and the menu chevron,
which opens the column's field actions. Each edge's 18 px is its handle's alone
(`list-column-widths` review, cycle 1, F1), so the two share what is left, and at a column's
80 px minimum neither is the 44 px a fingertip wants. `list-column-widths` (cycle 2, N1) settled
the order in which they give way, the chevron first and then the name; no order removes the
trade-off, because two targets in a 44 px middle can't both be 44 px.

Measured on `main` at 4649a84 with the probe `.local/touch-head-one-target/probe.py` (Chromium,
1024 by 800, touch; px of each cell's centre line where a tap reaches each target, by
`elementFromPoint`):

| column, width | editor (Ada): name / chevron | viewer (Oz): name |
|---|---|---|
| text or number field, 80 px | 18 / 24 | 43 |
| text or number field, 100 px | 38 / 24 | 63 |
| text or number field, 126 px | 44 / 44 | 89 |
| text or number field, 152 px | 70 / 44 | 115 |
| Due date or Assignee, 80 px | 43 (no chevron) | 43 |

In every cell the two edges (37 px together) reach the handles and nothing else. So the
split hurts only an editor's field columns below 126 px; Task name, Due date, Assignee and every
viewer's column already have one target, the whole middle zone (43–44 px at 80 px, the 1 px
being the edges' rounding).

> **Note (2026-12-03, review cycle 1, F1).** That is wrong for Task name. Its name was one
> target, but not its whole middle zone: by touch it reached only as far as its text (75 px of
> a 200 px cell, the rest reaching nothing), since the rule that stretches a name never applied
> to the task column's cell. R1 holds it to the whole zone like every other column.

Where the split came from: it is not a regression but the meeting of three shipped designs.
The chevron and its menu are pre-factory (custom fields, 7b71a68); `list-sort` (#11, e2b054b,
its R7) put a sort button on each name beside the chevron; `list-column-widths` (#34, 53e6290)
gave the edges to the handles and wrote the name-first split in the coarse-pointer block of
`cairn.css`, and its review raised this seed (cycle 2, 2026-12-03).

## Outcome / vision

On a tablet, each column name in the head is one target as wide as its middle zone. A tap opens
the column's small menu: sort it either way, or clear the sort, and, for an editor on a field
column, the field actions the chevron opens today. Sorting by touch takes two taps instead of
one; in return no target in the head is narrower than a fingertip, at any width. With a mouse
the head looks and works as it does today.

The touch head is one construction, written once: the column's existing menu (`.pop`), opened
by the name. A reader of the coarse-pointer block sees one rule for the middle zone, not a split.

## Acceptance criteria (the contract)

"By touch" means while the page's primary pointer is coarse (`(pointer: coarse)`, as every
touch rule in `cairn.css` reads it) at 720 px and wider, where the head shows; "with a mouse"
means a fine pointer there. "Named columns" are Task name, Due date, Assignee and each field
column, not the trailing "+". Widths are measured as step 22 measures them, within 1 px.

- **R1** — WHILE by touch, each named column's head cell SHALL hold one target between its
  handle zones, the column's name, reaching across the whole middle zone (everything but each
  edge's 18 px, which stays its handle's alone), so it is at least 44 px wide wherever the column
  is 80 px or wider. No menu chevron SHALL be drawn or take a tap, for any viewer, in any column
  (Q1 settles which columns and viewers).
- **R2** — WHEN a person taps a column's name by touch, the system SHALL open that column's menu
  beside the name and SHALL NOT change the sort. The menu SHALL offer sorting by that column in
  either direction and clearing the sort, with the active sort shown, as Q2 settles. The name
  SHALL be announced to a screen reader as opening that column's menu.
- **R3** — WHEN a person picks a sort item in the menu, the menu SHALL close and the list SHALL
  redraw sorted as the head's sort does today: the column's arrow in its direction (list-sort
  R7), applied to that person's own view only, kept on the server, needing no editing rights and
  writing no activity row (list-sort R9).
- **R4** — WHERE the viewer is one of the project's editors, a field column's menu SHALL also
  offer the field actions its chevron's menu offers today (Edit field… where they may edit the
  field, Move left, Move right, Remove from project), each working as it does today. For anyone
  else, and in the Task name, Due date and Assignee columns, no field action SHALL be rendered
  (B19; list-sort R7, R11).
- **R5** — WHILE with a mouse, the head SHALL look and behave as on `main`: a click on a name
  sorts by it, ascending, and reverses the column already sorted (list-sort R7), and an editor's
  chevron opens the field's menu. That menu is R2's, the same for every pointer (Q3): its sort
  items at its top are the one visible change for a mouse.
- **R6** — By touch, a finger dragged from a handle's line SHALL still resize its column and open
  no menu (`list-column-widths` R1, its review cycle 1, F1). At phone width, under 720 px, the
  list SHALL be unchanged: no head, and the header's sort control as list-sort R8 has it.
- **R7** — Smoke step 22's touch checks SHALL measure this head, as Q4 settles, at 1024 px for
  each kind of named column at its 80 px minimum, for an editor and a viewer: R1's zones, R2's
  tap that opens the menu and posts no sort, R3's pick, R4's field actions present for the
  editor and absent for the viewer, and R6's drag (in the engines that drive a touch
  drag today). Its mouse checks SHALL pass unchanged. The
  console SHALL be free of errors.

## Non-goals (no-gos)

- Any change with a mouse to what the head draws or what a click on it does (R5); the chevron's
  menu gains its sort items and nothing else.
- Any change at phone width (R6): no head shows there, and the header's sort control is
  unchanged.
- A new widget: the menu is the column's existing `.pop` (Clarifications, the brief).
- Hybrid devices follow their primary pointer, as every other touch rule in `cairn.css` does: no
  `any-pointer` reading, and no switch when a tablet's trackpad is used.
- The header's view control, the board's and the graph's heads, My Tasks and a team's page.
- Long-press or other gestures on a name.

## Clarifications

- **Q0:** Does a tap on a column's name by touch sort, or open a menu? **A:** It opens a menu.
  "Two tap is fine": under a coarse pointer each column name in the list's head becomes one
  target that opens a menu (sort ascending, descending or clear, plus an editor's field
  actions), and with a mouse the head stays as it is today (the maintainer, by chat to the
  foreman, 2026-12-03). This changes `list-sort` R7 by touch: there a tap on a name sorted at
  once; by touch it now opens the menu, and R7 holds as written for a mouse. It retires
  `list-column-widths`' name-first split (its review, cycle 2, N1) by touch, since one target
  has nothing to share the middle with; cycle 1's F1 (each edge is its handle's) holds.
- **Design direction** (the foreman's brief, 2026-12-03): reuse the column's existing menu
  (`.pop`) rather than a new widget, and keep the touch head one clean construction in one place.
- **Q1:** Which columns, and which viewers, open a menu by touch? Today only an editor's field
  columns have a menu; Task name, Due date, Assignee and every viewer's columns already have one
  target, the name, which sorts at a tap.
  - (a) **Recommended.** Every named column, for every viewer: a tap on any name opens its menu.
    It reads the ruling's "each column name" as written, gives a tablet one gesture for the whole
    head, and makes one rule for the coarse-pointer block. A viewer's menu, and Task name's, Due
    date's and Assignee's for anyone, hold the sort items only (R4).
  - (b) Only an editor's field columns open a menu; every other name still sorts at one tap. It
    keeps one-tap sorting where no split exists today, but two kinds of name behave differently
    side by side, and the same column behaves differently for an editor and a viewer.
  - **A:** (a). Every named column, for every viewer: by touch the name opens the menu. Viewers
    and the three fixed columns get the sort items only. One gesture, one CSS rule (the foreman's
    ruling, 2026-12-03).
- **Q2:** What does the menu's sort part hold, and how does it show the active sort?
  - (a) **Recommended.** "Sort ascending" then "Sort descending", the active one ticked while
    this column is the sort (the `is-on` tick the view control's items use); "Clear sort" below
    them only while this column is the sort; then, for an editor's field column, the field
    actions under a divider, in today's order. The words match the view control's "Ascending",
    "Descending" and "Clear sort", and smoke helpers already find "Clear sort" by name.
  - (b) As (a), but "Clear sort" whenever the list has any sort, clearing whichever it is: one
    more way to reach the manual order, from a column that isn't the sorted one.
  - (c) Words by type ("A → Z", "Oldest first", "1 → 9"): friendlier per column, but seven types'
    worth of wording to keep in step with the view control's.
  - **A:** (a). "Sort ascending", "Sort descending", the active one ticked with the view
    control's `is-on`; "Clear sort" only while this column is the sort; an editor's field actions
    under a divider, in today's order (the foreman's ruling, 2026-12-03).
- **Q3:** With a mouse, does an editor's chevron menu gain the sort items too?
  - (a) **Recommended.** Yes: one menu per column, the same for every pointer. The head itself,
    what it draws and what a click does, is as today (R5); the chevron's menu gains the sort items
    above its field actions, so a mouse can also sort a field descending in one pick. Nothing in
    the menu depends on the pointer, so the touch rule touches only the name and the chevron.
  - (b) No: the sort items show by touch only, so the mouse's chevron menu is exactly today's. It
    is the ruling's most literal reading, at the cost of one more pointer-dependent rule.
  - **A:** (a). One menu for every pointer. With a mouse, what the head draws and what a click on
    the name does stay as today; the chevron's menu gains the sort items at its top. That is
    additive and keeps the menu one construction (the foreman's ruling, 2026-12-03). Those new
    top items are the one visible change for a mouse (R5).
- **Q4:** How do step 22's touch checks change? Its `split` check (an editor's name-first split
  at three widths) and its `touch` check (zones, a tap on a name sorts, a tap on the chevron opens
  its menu, a touch drag) measure today's head.
  - (a) **Recommended.** In step 22, in place: `split` and its helper retire (there is no split);
    `touch` keeps its four kinds of column at 80 px for Ada and Oz and measures R1's one target,
    then R2's tap (menu open, no sort posted), R3's pick of "Sort descending" (posts
    `<column>:desc`, arrow ↓) and "Clear sort", R4's field actions for Ada and none for Oz, and
    R6's drag as today. One step owns the touch head, on its own port, with no new seed.
  - (b) A new smoke step for the touch menu, leaving step 22 to widths: cleaner separation, but a
    new port, a second seed of the same table, and a longer smoke.
  - **A:** (a). Change step 22 in place; drop the `split` check and its helper; no new step or
    port (the foreman's ruling, 2026-12-03).

## Related materials

- Seed: [`issues/touch-head-one-target.md`](../../issues/touch-head-one-target.md).
- Probe: `.local/touch-head-one-target/probe.py` (untracked; its docstring gives the run line).
- Earlier contracts: `spec/list-sort/GOAL.md` (R7, R9, R11), `spec/list-column-widths/GOAL.md`
  (R1) and its `REVIEW.md` (cycle 1, F1; cycle 2, N1), `spec/safari-and-touch/GOAL.md` (the
  smoke's touch runs).
- Anchors on `main` at 4649a84: `src/cairn/web/templates/projects/list.html` (`sort_button`, the
  head, each field's `.list__col-btn` and its `.pop`); `src/cairn/web/static/css/cairn.css` (the
  head's `.list__sort` and `.list__col-btn` rules, and the coarse-pointer block that writes the
  middle zone); `src/cairn/web/templates/components/view_control.html` (its sort items' words and
  ticks).
- Tests that read the head: `tests/browser/widths.py` (`_ZONES`, `_SPLIT`, `split`, the `split`
  and `touch` checks), `tests/test_list_view.py` (`head_buttons`), `tests/test_editing.py`
  (`edit_controls`' "column menu", absent for a viewer), and the golden rows under
  `tests/golden/rows/`.
- Design: `spec/spike-0.1.0/DESIGN.md` B18 (touch, 44 px targets), B19 (editing).
