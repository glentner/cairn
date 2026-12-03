# PLAN — Drag a list column to the width you want, as a project default or for yourself

> **Status:** Revised after the adversarial review · **Last updated:** 2026-12-03
> **Authoritative technical design.** The *how*. Vision/contract is [`GOAL.md`](GOAL.md);
> the phased executable roadmap is [`TECH.md`](TECH.md). Backing detail is in
> [`research/`](research/). Every design element traces to a GOAL R-ID.

## 1. Summary

Widths are one more view setting. A new key, `widths`, maps each column's identity (its sort
key: `title`, `assignee`, `due`, `field:<id>`) to px, in the store sort and grouping already use,
and each column resolves on its own: the person's width, else the project's, else its starting
width. The list template draws each width as a CSS variable on `.list`; one grid, declared on
each line so a subtask's indent comes off its own title, replaces four, and an empty `auto`
track takes the slack once the task column has a width (Q4(d), by CSS's own track sizing). A
handle on each column name drags, takes the arrow keys and resets on double-click, as the pane's
handle does; the width it shows is held through any redraw until a drawn list agrees. One
`focusin` listener keeps keyboard focus clear of the pinned column by measuring it.

## 2. Design

### 2.1 The store (`src/cairn/db/views.py`, new `src/cairn/db/widths.py`)

- `VIEW_KEYS = ("sort", "group", "widths")`. The reset then drops a person's widths with their
  sort and grouping (Q1(a), R8); folds and open rows stay. No migration (`views` docstring).
- `_EFFECTIVE` returns the person's rows and **all** the project's default rows in its one
  statement, default rows first and the person's after (`ORDER BY own`), so building `values`
  in row order lets the person's win. `View` gains `defaults: dict[str, Any]`; `values` keeps
  its meaning (own over default). `ordering.current` and `grouping.current` take their fallback
  from `view.defaults` instead of a second read (`views.default(conn, …)`), so a list draw reads
  the store once in every case (R10) ([01](research/01-store.md)).
- `cairn.db.widths`, one module per view setting as `ordering` and `grouping` are:
  - `KEY = "widths"`; `BOUNDS`: the task column (`title`) 288–1200 px, every other column
    80–480 px; `clamp(key, px)` returns an `int`.
  - `keys(columns)`: `title`, `assignee`, `due` and each `field:<id>`, the columns' identities
    (R7: a field's id, so Move left/right changes nothing stored).
  - `current(view, columns, starting) -> (drawn, own)`: for each column, the person's px, else
    the project's, else (fields only) its starting width from `fields.widths`; values that are
    not ints and keys that are not live columns are skipped, never an error (R7); every value is
    clamped. `own` is whether the person has a `widths` row.
  - `parse(column, width, columns) -> (key, px | None)`: `tasks.Invalid` on a column that isn't
    this list's or a width that isn't ASCII digits or empty; words from the request alone, as
    `ordering.parse`.
  - `set_own(conn, project_id, user_id, key, px | None)`: read-modify-write of the person's map
    on the writer, as `views.mark` does, so two tabs can't lose each other's columns; `None`
    removes the column; an empty map deletes the row.
  - `made_default(view, columns)`: the editor's current widths (own over default, set columns
    only, live only) for "Make this the project's view".
  - `forget(conn, project_id, field_id) -> (before, after)`: strip `field:<id>` from every
    `widths` row of the project, personal and default (`json_remove`), deleting rows left `{}`;
    returns the default's before and after for its activity row.

### 2.2 Routes (`src/cairn/web/routes/views.py`, `routes/fields.py`, `routes/projects.py`)

- **New:** `POST /p/{project_id}/view/width` (`set_width`), `column` and `width` (`""` puts the
  column back, R4). `project_or_404` only, no `editing.require`, no activity (R2, § 2); joins
  `ALLOWED` in `tests/test_editing.py`. Answers with `redraw`, like `set_view`, so the view
  control offers the reset after a first width (R8).
- `set_default_view` (R3): after sort and grouping, reads the editor's view once and stores
  `widths.made_default(…)` with `views.set_default(conn, …, "widths", map, {})`, one
  `activity.project(…, "widths", before, after)` (no row when unchanged), and drops the editor's
  own `widths`. A non-editor's request is refused by the `editing.require` already first (403).
- `remove_column` (R7): in its write, `widths.forget(…)`; when the default held the column, an
  activity row for `widths` beside the `column` row (a project's default view is a project
  change, § 2).
- `list_context` (R10): `widths.current(view, columns, fields.widths(conn, columns))` replaces
  `fields.widths(…)` as `widths`, plus `widths_own` and `width_bounds` for the template.

### 2.3 Drawing (`templates/projects/list.html`, `components/view_control.html`, `cairn.css`)

- `.list`'s `style` carries one variable per drawn width — `--w-title`, `--w-assignee`,
  `--w-due` only when set; `--w-field-<id>` for every field — and `--field-cols` and `--fields-w`
  composed from the field variables (`var(--w-field-3) var(--w-field-7)`,
  `calc(var(--w-field-3) + … + 16px)`). One template macro names a column's variable; the style
  and the handle both use it.
- One project grid, **declared on the lines** (`.list:not(.list--mine) :is(.list__head,
  .task-row)`), so each line's `--indent` is in scope ([02](research/02-grid.md), F1):
  `--title: calc(var(--w-title) - var(--task-chrome) - var(--indent, 0px))` and
  `--cols: 16px var(--lead-track,) 28px var(--title, minmax(0, 1fr)) [task-end]
  var(--w-assignee, var(--assignee-w)) var(--w-due, var(--due-w)) var(--field-cols,) 28px auto`.
  While `--w-title` is unset `--title` is invalid and the title takes `1fr`, the filler 0; once
  set the title is exact less the line's indent, the empty `auto` track takes the slack, and
  every row still fills the view (Q4(d), list-wide-columns R4). The variables are set on
  `.list`: the chevrons' rule sets `--lead-track` and `--task-chrome` (60 px, 88 px with the
  lead); the 640 px container rule sets only `--assignee-w: 104px; --due-w: 84px;
  --title-floor: 280px` (Q7(a), F4), so a set Assignee or Due applies in a narrowed view too.
  My Tasks keeps `.list`'s grid untouched.
- `--task-w: var(--w-title, calc(var(--task-chrome) + var(--title-floor)))` on `.list`, and the
  list's `min-width` is `--task-w` + Assignee + Due + `--fields-w` + 28 px + four gaps: today's
  floor (title 200 px, 280 px narrowed) plus the filler's 8 px gap.
- Phone (R6): every rule above sits at 720 px and up; the phone grid reads none of the
  variables, and the head (with its handles) is hidden there.
- `view_control.html` (R8): the reset shows while `sort_own or group_own or widths_own`; "Make
  this the project's view" keeps its one action (Q3(a)); its title says "view", not "sort".

### 2.4 The handles (`templates/projects/list.html`, `cairn.css`, `static/js/cairn.js`)

- Each named head cell (the task column's pinned cell, Assignee, Due date, each field; not the
  trailing "+") ends in `<span class="list__handle" role="separator"
  aria-orientation="vertical" tabindex="0" aria-label="Resize the {name} column"
  aria-valuemin aria-valuemax data-col data-var>`, for every viewer (R1, R2, R5). Absolutely
  placed on the cell's right edge, centred in the gap, 12 px wide. On `pointer: coarse` a 44 px
  ring reaching 18 px into each cell; stacking: a field's menu-chevron ring above the handle's,
  the handle's above the sort ring (F5). Hidden below 720 px with the head.
- A range input was the first choice (F8) and can't carry it: the grid's width is a variable on
  `.list` that the held-field rule doesn't keep; an unset column has no drawn value, so its
  input reads as held from the first load; Chromium fires `change` on every keydown; `step`
  quantizes drags. Probed ([03](research/03-gesture-and-morph.md)).
- cairn.js, beside the pane's handle and in its shape:
  - **Drag (R1, R10):** `pointerdown` (button 0, wide only) captures and caches the column's
    key, variable, drawn width (the head cell's box less its left padding) and bounds (the
    handle's `aria-valuemin`/`-max`); `pointermove` sets the variable, rounded and clamped, and
    holds it; `pointerup` saves once if the width changed; `pointercancel` puts the start back.
    A click without movement saves nothing.
  - **Keys (R5):** Left/Right ±16 px, Shift ±64, clamped and held; saved on the arrow's `keyup`,
    and on `blur` while a width is held unsaved.
  - **Double-click (R4):** drops the held width and posts `width=""`; the redraw draws the
    fallback.
  - **Saving:** `htmx.ajax("POST", …/view/width, {source: list, swap: "none", values})`, so it
    takes its turn and its redraw lands through `land()`.
  - **Held widths (R10), a sibling rule:** "a width the page set is kept through any redraw
    until a drawn list agrees, or its save is refused". Each list keeps a map, variable →
    integer px; the morph's `beforeNodeMorphed`, for a `.list`, writes each held width onto a
    drawn list that disagrees and retires those it agrees with; a save's settlement retires its
    entry if it still holds that save's value. The morph's comment names it beside the
    held-field rule; `put`'s Sortable hold is unchanged.
  - **Description (R5):** `aria-valuenow`/`-text` from the measured width after each settle,
    resize and move, as `describeHandle` does.

### 2.5 Focus clear of the pin (`static/js/cairn.js`)

One `focusin` listener on `#view`, at 720 px and up (R9; [04](research/04-focus-under-pin.md),
F2): for a focused element in a list line (`.list__head` or `.task-row`) and outside that line's
`.list__task`, it compares the element's left with the same line's pinned `.list__task` right
edge plus the gap, and scrolls the view left by the shortfall. It measures the pin as drawn, so
it holds at the default width, a set one, with the pane open (where the pin is wider than the
list's floor), in subtask rows and on the head's handles. The first draft's `scroll-margin`
rule is dropped: Chromium ignores it for an element already inside the scrollport.

### Design fit

- **Seam:** the view-settings store (`cairn.db.views`, one module per setting), the list's
  `--cols` grid, the morph's held-state callbacks and the pane handle's gesture in `cairn.js`.
- **Adds:** a column's width is a variable on the list, resolved person → project → start; a
  width the page set is held through a redraw until drawn (a sibling of the held-field rule);
  focus in a list line is scrolled clear of its line's pin.
- **Cost:** about +310 / −40 production lines: `widths.py` ~95, `views.py` +15/−5,
  `ordering.py`/`grouping.py` −4, routes +40, templates +25/−5, `cairn.css` +45/−25, `cairn.js`
  +90 (gesture ~60, held widths ~15, focus ~12) (tests, goldens, docs and spec apart).
- **Case analyses:** none grown. The grid's unset/set split, the chevrons', the subtask indent
  and the narrowed view are variables, not grids. The held-widths rule is a second kind of held
  state, named as such: the held-field rule can't express it (§ 2.4, deviation row).
- **Deleted:** three of the project list's four `--cols` copies (the chevrons' and both 640 px
  ones); `ordering.current`'s and `grouping.current`'s second store read; the template's
  `fields_w` sum.

### Requirement → design map

| R-ID | Design element(s) that satisfy it |
|------|-----------------------------------|
| R1   | § 2.4 handles on the four kinds of named column, not "+"; `widths.BOUNDS` on the handle and in `clamp` on write and draw; drag clamps |
| R2   | `set_width` (visibility only, no activity, `ALLOWED`); the person's map in `view_personal`; drawn from the store on every load |
| R3   | `set_default_view` takes `widths.made_default`, one `widths` activity row, drops the editor's own; 403 by the existing `editing.require`; control unchanged for non-editors |
| R4   | `width=""` removes the column from the person's map; `widths.current` falls to the project's px, then the starting width (§ 2.1); double-click (§ 2.4) |
| R5   | `role="separator"`, `tabindex`, `aria-label` by column, described `aria-value*`; Left/Right ±16 (Shift ±64), saved like a drag |
| R6   | every new rule at 720 px+; phone grid reads no variable; handles hidden with the head; the focus listener checks the width |
| R7   | identity by field id; `widths.forget` on removal (+ activity on the default); unusable values skipped in `current` |
| R8   | `widths` in `VIEW_KEYS`; `widths_own` in the control's condition |
| R9   | the `focusin` listener (§ 2.5) |
| R10  | save on `pointerup`/`keyup`/`blur`; held widths survive any merge; one `_EFFECTIVE` statement, fallbacks from `view.defaults` |
| R11  | `tests/browser/widths.py`, smoke step 22 on 127.0.0.1:8802 (§ 6) |

## 3. Invariant gate (AGENTS.md constitution check)

Walked before research, again on the drafted design, and again on this revision: § 2, § 3 (no
change: no migration, no DDL, one statement per write inside `db.write()`), § 8, § 9,
§ Conventions. No path on the high-blast-radius list is touched (`editing.py`, `visibility.py`,
`http.py`, `web/__init__.py`, migrations: none); trigger 2 doesn't fire. The coupled core's
`static/` ↔ `assets.py` pair: `cairn.css`/`cairn.js` change, and `assets.VERSION` digests
everything under `static/`, so it moves by itself; `assets.py` is not edited.

- **§ 2 Editing and activity** — a person's widths are their own view: visibility only, no
  activity, the new route in the walk's allow-list; § 2's text names widths and counts five
  routes, in P1's commit. The project's default is a project change: `editing.require` first,
  a `widths` activity row in the same write, also when a field's removal changes the default.
  The view control's "Make this the project's view" stays drawn only from `may_change`.
- **§ 3 Database** — no migration: a new key in existing tables (`views` docstring). Every
  write is in the route's `db.write()`; reads on the read connection.
- **§ 8 Interface** — every URL loads by itself (widths are drawn from the store on any load);
  a change answers with `redraw` (no origin branch); built for every width: handles only at
  720 px+, 44 px rings on touch, nothing reachable only by a pointer (keys, R5) or only by a key
  (drag, double-click). Vendored scripts only.
- **§ 9 Tests** — made-up people; smoke step 22 binds 127.0.0.1:8802; goldens rewritten in a
  commit of their own when the head or the list's `style` changes them.
- **§ Conventions** — README (user-visible), `docs/architecture.md` (new module; the morph's
  held widths; the focus listener), § Invariants 2 (design change) in the same commits; no spec
  ids in `src/` or `tests/` (`verify/no-spec-ids.sh`).

### Deviation justifications

| Deviation | Why needed | Simpler alternative rejected because |
|-----------|-----------|--------------------------------------|
| The filler track sits after the trailing "+" track, so with a set task width the "+" and each row's Details chevron sit just after the last column, not at the view's right edge (Q-A, accepted) | Q4(d): "an empty track after the last column"; after the last track, every line's cells auto-place as today and the filler stays empty with no rule | A filler before the trailing track keeps them at the edge but needs an explicit placement rule for the trailing cell in every kind of line |
| On `pointer: coarse`, a handle's 44 px ring reaches 18 px into its column's name and the next's; menu chevron above handle above sort (F5) | § 8's 44 px targets, on a column edge with names on both sides | A narrower touch handle misses § 8; touch-only resizing through a menu adds a second control. The 80 px minimum keeps a whole 44 px sort target |
| Held widths are a sibling of the held-field rule in the morph, not the same rule (F8) | The width lives in a variable on `.list`, which the held-field rule (inputs) can't keep | A range input per handle: probed, the list's variable still reverts, unset columns read as held, `change` fires per keydown (§ 2.4) |
| A script (`focusin`) keeps focus clear of the pin (F2), where the seed expected CSS alone | The pin's width is layout (with the pane open it isn't the list's floor), and Chromium ignores `scroll-margin` inside the scrollport | `scroll-padding` on `.view` can't read the list's variable; `scroll-margin` on the cells was probed and fails |
| `_EFFECTIVE` returns every default row, not only those the person hasn't overridden | R4's per-column fallback needs the default map beside the person's, inside R10's one read | A second `views.default` read breaks R10; a per-key override hides the default (R4 wrong) |
| The list's floor gains 8 px (the filler's gap) | the filler is a track, and tracks are separated by the gap | A negative margin or a gapless grid special-cases every line |

Each row read against the R-IDs it touches: none narrows R1–R11 as `GOAL.md` words them.
Figures rederived from the rules (F9): task chrome 16 + 28 + 2·8 = 60 px, with the lead
16 + 20 + 28 + 3·8 = 88 px; at the 288 px minimum the deepest subtask's title is 288 − 88 − 112
= 88 px, a top-level row's 200 px (228 px without chevrons). Floors: 260 + 156 + 112 + 28 + 4·8
= 588 px plus fields (today 580); with chevrons 288 + 156 + 112 + 28 + 32 = 616 (today 608);
narrowed 340 + 104 + 84 + 28 + 32 = 588 (today 580). Touch: a 44 px ring centred in the 8 px gap
reaches 22 − 4 = 18 px into each cell; 80 − 2·18 = 44 px left for the sort target. The 1200 px
task maximum covers an unset task column's `1fr` on screens up to about 1840 px with no fields
(at 1920: 1920 − 248 − 64 − 156 − 112 − 28 − 32 = 1280).

## 4. Rabbit holes (resolved)

- **Per-key store vs per-column fallback** → both maps in the one read, ordered so own wins;
  fallbacks of sort and grouping lose their second read ([01](research/01-store.md)).
- **"Unset" without a branch in the grid** → probed: a custom property built from an unset one
  falls back; an empty `auto` track stretches only with no `fr` track ([02](research/02-grid.md)).
- **Subtask rows under a set width** (F1) → the grid declared on the lines, indent subtracted;
  re-probed: one Assignee left and one `task-end` across head, row, depth-2 and depth-4 rows,
  set, unset and scrolled; 88 px title at the minimum ([02](research/02-grid.md)).
- **A redraw undoing a width** → held widths, probed against the vendored Idiomorph: kept,
  retired on agreement, nodes preserved. The range-input alternative probed and rejected
  ([03](research/03-gesture-and-morph.md)).
- **R9** (F2) → a `focusin` listener; re-probed on the review's pages: 16/16 pass (wide and
  pane, unset and set, a row, a subtask, the Assignee and a field handle), `main` fails 15/16
  ([04](research/04-focus-under-pin.md)).
- **Research triggers:** appetite big → full research, done by the planner in sequence (no
  subagents); trigger 1 no; trigger 2 no (§ 3); trigger 3 yes (R11's step, R10's budget test).
- **Adversarial review: ran** (the foreman's, on GOAL + PLAN + `verify/` at `3b473c7`;
  verdict "sign off with revisions"). § 7 folds every finding.

## 5. Risks & open questions

- **Merged with `task-dependencies`** (landed as `e00d7ed`, #27; merged into this branch at
  `08240a7`). Files both cycles change: `src/cairn/web/static/css/cairn.css`, `AGENTS.md`,
  `README.md`, `docs/architecture.md`, `tests/test_editing.py`, `tests/browser/smoke.py` (step
  20 on 8800 is now on the branch), `tests/test_row_html.py` and the project-list goldens (now
  the dependency mark's; this cycle rewrites them, never by hand). Its mark sits in a row's
  title cell, which this cycle narrows or widens; this cycle doesn't touch `task_row.html`,
  `http.py` or `routes/tasks.py`. `milestones` (planned) also edits `smoke.py` (step 21, 8801).
- **Step number.** `milestones`' signed-off plan takes step 21 on 8801, so this is step 22 on
  8802. If this cycle lands first, `smoke.py` runs 20 then 22 until milestones lands.
- **Deferred (F6):** a column can't be taken out of the project's default once an editor makes
  it; R3/R4 don't ask for it. Seeded: `issues/project-default-width-clear.md` + its ROADMAP
  entry (Part II), in this revision's commit.
- **GOAL Q7's premise** ("an open pane narrows the view") doesn't hold on `main`: the pane lies
  over the list at every wide width and the view is ≥ 656 px from 720 px. The ruling is kept
  as a rule; the check forces a narrowed view with a named test-only style (02).
- **Measuring the task column** from its pinned head cell (box less left padding) relies on
  `.list__task`'s margin/padding trick; step 22 compares the stored width with the drawn grid.
- **Past 1840 px with no fields** the unset task column is wider than 1200 px; its first move
  clamps to 1200.
- **Safari** (no smoke): the invalid-var fallback and the `auto` stretch are standard; checked
  by a human (§ 6).
- **Cost of the keys.** Each arrow release is a save and a redraw; a held key saves once.

## 6. Verification strategy

- **pytest**, new `tests/test_column_widths.py`: set, clear and clamp a width (integers only);
  refuse an unknown column or junk (400) and another's project (404); no activity on own
  changes; the project default from an editor's merged widths, its one activity row, 403 for a
  viewer and the editor's own dropped; R4's fallback order (own → default → starting); reset
  drops widths and keeps folds; Move left/right keeps a width; removal strips it from personal
  and default rows (with the default's activity row) and a re-added field starts fresh; junk
  stored values ignored; the drawn `style` and `--field-cols` order; the view control's reset
  and make-default items; `View.values` takes the person's row over the default's (F11); one
  view-store statement per draw. Plus `tests/test_editing.py` (allow-list),
  `tests/test_list_widths.py` (`[task-end]` in three grids), `tests/test_row_html.py` (goldens).
- **Browser**, new `tests/browser/widths.py` (port 8802; smoke step 22 in P4): every check § 7
  names, plus R11's list — drag a field's handle and the task column's; past both bounds; kept
  after a reload and in a second browser signed in afresh as the same person; unchanged for
  another person; double-click back to the project's default and to the starting width; the
  arrow keys; R9; a depth-2 subtask's cells under the head's with a set task width; the view
  still filled with a narrow task column; console free of errors.
- **Full gate each phase:** the profile's `verify` (ruff, the suite ~170 s, the smoke ~4 min
  under the foreman's shared lock).
- **What no gate sees (a human, in P4's body):** the handle's look and hit area at desktop and
  on a tablet (pointer and touch), its cursor and hover line in light and dark; the drag's feel
  over a 300-row list; Safari's focus scroll and grid fallback.

## 7. Adversarial review (folded)

The foreman's reviewer read the GOAL, the drafted PLAN and `verify/` at `3b473c7` and probed
static pages. Verdict: sign off with revisions. Each finding and what changed:

- **F1 (HIGH) subtask rows misalign under a set width** → `--title`/`--cols` declared on the
  lines with the indent subtracted; task minimum 288 px; re-probed (§ 4); the browser step
  checks a depth-2 subtask's cells against the head's under a set width.
- **F2 (HIGH) `scroll-margin` doesn't close R9** → the `focusin` listener (§ 2.5); P3, its gate
  and brief 04 rewritten; R9 checks with the pane open, on a subtask row and on the Assignee
  handle; re-probed (§ 4).
- **F3 held-width gate** → the step records the column's width *at the morph* (a listener on
  `htmx:afterSwap`, before any later `pointermove`), delays the width save's own answer as well
  as a tick's, and keeps the fail-once (delete the held write → red).
- **F4 Q7's narrowed case** → the 640 px rule sets variables only; the check forces a narrowed
  view and proves the rule is live before asserting a set width (02 § The narrowed view).
- **F5 touch rings** → menu chevron > handle > sort; 80 px minimum for every column but the
  task column; 18 px, not 22.
- **F6 a project default width can't be cleared** → not widened; seed and ROADMAP entry (§ 5).
- **F7 double-click checks** → before each double-click, an own width that differs from both
  fallbacks is set; the check asserts before ≠ after and after = the expected fallback.
- **F8 the held width** → the range input evaluated and probed, rejected for the reasons in
  § 2.4; the map kept as a named sibling rule, its lifecycle fixed: save on `pointerup`,
  `keyup` or `blur`; retire on agreement or refusal; integer widths only; key cached at drag
  start.
- **F9 figures** → rederived (§ 3); task maximum 1200 px.
- **F11 gate order** → the second browser signs in afresh; "unchanged for another person" runs
  before the make-default; own rows after default rows in `_EFFECTIVE`, with a pytest.

---

*Backing research: [`research/00-digest.md`](research/00-digest.md).*
