# PLAN — Drag a list column to the width you want, as a project default or for yourself

> **Status:** Draft for review · **Last updated:** 2026-12-03
> **Authoritative technical design.** The *how*. Vision/contract is [`GOAL.md`](GOAL.md);
> the phased executable roadmap is [`TECH.md`](TECH.md). Backing detail is in
> [`research/`](research/). Every design element traces to a GOAL R-ID.

## 1. Summary

Widths are one more view setting. A new key, `widths`, maps each column's identity (its sort
key: `title`, `assignee`, `due`, `field:<id>`) to px, in the store sort and grouping already use,
and each column resolves on its own: the person's width, else the project's, else its starting
width. The list template draws each width as a CSS variable on `.list`; one grid built from those
variables replaces four, an empty `auto` track takes the slack once the task column has a width
(Q4(d), by CSS's own track sizing), and the same variables give the pinned column's width to
`scroll-margin`, which closes the focus-under-pin defect without a script. A handle on each
column name drags, takes the arrow keys and resets on double-click, as the pane's handle does;
the width it shows is *held* through any redraw, as a changed field is, until a drawn list agrees.

## 2. Design

### 2.1 The store (`src/cairn/db/views.py`, new `src/cairn/db/widths.py`)

- `VIEW_KEYS = ("sort", "group", "widths")`. The reset then drops a person's widths with their
  sort and grouping (Q1(a), R8); folds and open rows stay. No migration (`views` docstring).
- `_EFFECTIVE` returns the person's rows and **all** the project's default rows in its one
  statement; `View` gains `defaults: dict[str, Any]`, and `values` keeps its meaning (own over
  default). `ordering.current` and `grouping.current` take their fallback from `view.defaults`
  instead of a second read (`views.default(conn, …)`), so a list draw reads the store once in
  every case (R10) ([01](research/01-store.md)).
- `cairn.db.widths`, one module per view setting as `ordering` and `grouping` are:
  - `KEY = "widths"`; `BOUNDS`: the task column (`title`) 200–800 px, every other column
    72–480 px; `clamp(key, px)`.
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
- One project grid, on `.list:not(.list--mine)` ([02](research/02-grid.md)):
  `16px var(--lead-track,) 28px var(--title, minmax(0, 1fr)) [task-end]
  var(--w-assignee, var(--assignee-w)) var(--w-due, var(--due-w)) var(--field-cols,) 28px auto`,
  with `--title: calc(var(--w-title) - var(--task-chrome))`. While `--w-title` is unset `--title`
  is invalid and the title takes `1fr`, the filler 0; once set the title is exact and the empty
  `auto` track takes the slack, so every row still fills the view (Q4(d), list-wide-columns R4).
  The chevrons' rule sets `--lead-track` and `--task-chrome`; the 640 px container rule sets
  `--assignee-w: 104px; --due-w: 84px; --title-floor: 280px`, so a set Assignee or Due applies in
  a narrowed view too (Q7(a)). My Tasks keeps `.list`'s grid untouched.
- `--task-w: var(--w-title, calc(var(--task-chrome) + var(--title-floor)))`, and the list's
  `min-width` is `--task-w` + Assignee + Due + `--fields-w` + 28 px + four gaps: today's floor
  (title 200 px, 280 px narrowed) plus the filler's 8 px gap. Whenever the list scrolls
  sideways, `--task-w` is the pinned column's width.
- Phone (R6): every rule above sits at 720 px and up; the phone grid reads none of the
  variables, and the head (with its handles) is hidden there.
- `view_control.html` (R8): the reset shows while `sort_own or group_own or widths_own`; "Make
  this the project's view" keeps its one action (Q3(a)); its title says "view", not "sort".

### 2.4 The handles (`templates/projects/list.html`, `cairn.css`, `static/js/cairn.js`)

- Each named head cell (the task column's pinned cell, Assignee, Due date, each field; not the
  trailing "+") ends in `<span class="list__handle" role="separator"
  aria-orientation="vertical" tabindex="0" aria-label="Resize the {name} column"
  aria-valuemin aria-valuemax data-col data-var>`, for every viewer (R1, R2, R5). Absolutely
  placed on the cell's right edge, centred on the gap, 12 px wide; on `pointer: coarse` a 44 px
  ring above the names' sort rings (§ 8; deviation row). Hidden below 720 px with the head.
- cairn.js, beside the pane's handle and in its shape ([03](research/03-gesture-and-morph.md)):
  - **Drag (R1, R10):** `pointerdown` (button 0, wide only) captures, reads the drawn width (the
    head cell's box less its left padding) and the bounds from the handle's `aria-valuemin`/
    `-max`; `pointermove` sets the variable, clamped, and holds it; `pointerup` saves once if
    the width changed; `pointercancel` puts the start back. A click without movement saves
    nothing.
  - **Keys (R5):** Left/Right ±16 px, Shift ±64, clamped and held; saved on the arrow's `keyup`.
  - **Double-click (R4):** drops the held width and posts `width=""`; the redraw draws the
    fallback.
  - **Saving:** `htmx.ajax("POST", …/view/width, {source: list, swap: "none", values})`, so it
    takes its turn and its redraw lands through `land()`.
  - **Held widths (R10):** each list keeps the widths the page set (variable → px). The morph's
    `beforeNodeMorphed`, for a `.list`, writes each held width onto a drawn list that disagrees
    and retires those it agrees with. A save's settlement retires its own entry if it is still
    the value that save sent (a refused save; a newer drag is untouched). This joins the
    morph's existing rule — "never undoes what the person holds and hasn't sent" — whose
    comment lists it; `put`'s Sortable hold is unchanged.
  - **Description (R5):** `aria-valuenow`/`-text` from the measured width after each settle,
    resize and move, as `describeHandle` does.

### 2.5 Focus clear of the pin (`cairn.css`)

At 720 px and up, every descendant of a line's cells after `task-end` (`.task-row`'s and
`.list__head`'s children other than `.list__task`) gets `scroll-margin-inline-start:
calc(var(--task-w) + var(--s2))` (R9; [04](research/04-focus-under-pin.md)). Field cells, the
"+" and the field handles are covered; the pinned cells and the task column's handle are not.
No script measures the column.

### Design fit

- **Seam:** the view-settings store (`cairn.db.views`, one module per setting), the list's
  `--cols` grid, the morph's held-state callbacks and the pane handle's gesture in `cairn.js`.
- **Adds:** a column's width is a variable on the list, resolved person → project → start; a
  width the page set is held through a redraw like a changed field.
- **Cost:** about +300 / −35 production lines: `widths.py` ~95, `views.py` +15/−5,
  `ordering.py`/`grouping.py` −4, routes +40, templates +25/−5, `cairn.css` +45/−20, `cairn.js`
  +85 (tests, goldens, docs and spec apart).
- **Case analyses:** none grown. The grid's unset/set split, the chevrons' and the narrowed
  view's variants are variables, not grids; the "held" analysis gains one kind of held thing.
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
| R6   | every new rule at 720 px+; phone grid reads no variable; handles hidden with the head |
| R7   | identity by field id; `widths.forget` on removal (+ activity on the default); unusable values skipped in `current` |
| R8   | `widths` in `VIEW_KEYS`; `widths_own` in the control's condition |
| R9   | `scroll-margin-inline-start` from `--task-w` (§ 2.5) |
| R10  | save on `pointerup`/`keyup`; held widths survive any merge; one `_EFFECTIVE` statement, fallbacks from `view.defaults` |
| R11  | `tests/browser/widths.py`, smoke step 22 on 127.0.0.1:8802 (§ 6) |

## 3. Invariant gate (AGENTS.md constitution check)

Walked before research and again on the drafted design: § 2, § 3 (no change: no migration, no
DDL, one statement per write inside `db.write()`), § 8, § 9, § Conventions. No path on the
high-blast-radius list is touched (`editing.py`, `visibility.py`, `http.py`, `web/__init__.py`,
migrations: none); trigger 2 doesn't fire. The coupled core's `static/` ↔ `assets.py` pair:
`cairn.css`/`cairn.js` change, and `assets.VERSION` digests everything under `static/`, so it
moves by itself; `assets.py` is not edited.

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
  held widths), § Invariants 2 (design change) in the same commits; no spec ids in `src/` or
  `tests/` (`verify/no-spec-ids.sh`).

### Deviation justifications

| Deviation | Why needed | Simpler alternative rejected because |
|-----------|-----------|--------------------------------------|
| The filler track sits after the trailing "+" track, so with a set task width the "+" and each row's Details chevron sit just after the last column, not at the view's right edge (Q-A) | Q4(d): "an empty track after the last column"; after the last track, every line's cells auto-place as today and the filler stays empty with no rule | A filler before the trailing track keeps them at the edge but needs an explicit placement rule for the trailing cell in every kind of line (head, row, subtask row): a new special case per line |
| On `pointer: coarse`, a handle's 44 px ring overlaps the outer 22 px of its column's name and of the next (Q-B) | § 8's 44 px targets, on a column edge with names on both sides | A 24 px touch handle misses § 8; touch-only resizing through a menu adds a second control for one action |
| `_EFFECTIVE` returns every default row, not only those the person hasn't overridden | R4's per-column fallback needs the default map beside the person's, inside R10's one read | A second `views.default` read breaks R10; a per-key override hides the default (R4 wrong) |
| The list's floor gains 8 px (the filler's gap) | the filler is a track, and tracks are separated by the gap | A negative margin or a gapless grid special-cases every line |

Each row read against the R-IDs it touches: none narrows R1–R11 as `GOAL.md` words them.
Figures rederived: floor = 16 + 28 + 200 + 2·8 = 260 px task column; min-width = 260 + 156 +
112 + 28 + 4·8 = 588 px plus fields (today 580); narrowed: 60 + 280 + 104 + 84 + 28 + 32 = 588.

## 4. Rabbit holes (resolved)

- **Per-key store vs per-column fallback** → both maps in the one read; fallbacks of sort and
  grouping lose their second read ([01](research/01-store.md)).
- **"Unset" without a branch in the grid** → probed: a custom property built from an unset one
  falls back; an empty `auto` track stretches only with no `fr` track ([02](research/02-grid.md)).
- **A redraw undoing a width** (mid-drag; a stale answer between drop and save) → held widths,
  probed against the vendored Idiomorph: kept, retired on agreement, nodes preserved
  ([03](research/03-gesture-and-morph.md)).
- **R9 without a script** → probed: `scroll-margin-inline-start` on the cells clears the pin on
  Shift+Tab; `main` reproduces the defect ([04](research/04-focus-under-pin.md)).
- **Research triggers:** appetite big → full research, done by the planner in sequence (the
  foreman's brief: no subagents); trigger 1 no (no unknown cause); trigger 2 no (§ 3 above);
  trigger 3 yes (R11's smoke step and R10's budget test are gate-shaped).
- **Adversarial review: owed.** The skill runs it as a fresh child; this planner was told to
  spawn none, so the foreman runs it on GOAL + this PLAN + `verify/` before the sign-off, and
  its findings fold into a revision. A planner's self-review (§ 4.1) is no substitute.

### 4.1 Planner's red-team pass (not a fresh review)

Where the drafted gates could pass on a broken build, and what the plan does about it:

- R9 checked only at the desktop default would pass with a wrong narrowed floor or a wrong
  chevron chrome → step 22 checks R9 with a parent open (the chevrons' column), at 1280 px and
  768 px (the narrowed container), at the default task width and at a set one, on a field cell
  and on a field handle; each prints the cell's left and the pin's right first (precondition:
  the cell starts under the pin or off view).
- A drag check that only reads the variable could pass while the grid ignores it → it reads
  the head cell's box and a row's cell box, not the `style`.
- "Saved once" → counts the POSTs to `/view/width` per drag (1), per click (0), per
  double-click (1, `width=""`), per arrow key (1 each).
- Held widths → the step delays a tick's answer (`page.route`) past a drag's start and its
  drop, asserts the answer landed (the ticked row's state changed) and the width didn't move.
- R2's "unchanged for another person" → compares the other person's resolved tracks before and
  after, not the presence of a variable.
- R6 → at 375 px a person with widths and one without draw the same cell boxes; no handle is
  displayed.
- R10's budget → a pytest counts statements on `view_personal`/`view_default` per draw (exactly
  one) with own widths, default widths and an own sort whose field is gone.

## 5. Risks & open questions

- **Q-A, for the gate:** the filler after "+" (deviation row 1). Recommend accepting it: Q4(d)
  read as worded, no placement rule.
- **Q-B, for the gate:** touch rings overlapping names' edges (row 2). Recommend accepting.
- **Merge with `task-dependencies`** (lands first; the build merges `main` then). Shared files:
  `src/cairn/web/static/css/cairn.css` (both add rules, in different blocks),
  `AGENTS.md`, `README.md`, `docs/architecture.md`, `tests/test_editing.py` (both extend
  `ALLOWED`/walks), `tests/browser/smoke.py` (step 20 and its import list; ours adds step 22),
  `tests/test_row_html.py` and the project-list goldens (`tests/golden/rows/project-list*.html`:
  both change them, so they are regenerated after the merge, never merged by hand). Its mark
  inside `components/task_row.html`'s first cell sits in the title track this cycle narrows or
  widens; this cycle doesn't touch `task_row.html`, `http.py` or `routes/tasks.py`.
  `milestones` (planned) also edits `smoke.py` (step 21, 8801).
- **Step number.** `milestones`' signed-off plan takes step 21 on 8801, so this is step 22 on
  8802. If this cycle lands first, `smoke.py` runs 20 then 22 until milestones lands.
- **Measuring the task column** from its pinned head cell (box less left padding) relies on
  `.list__task`'s margin/padding trick; step 22 compares the stored width with the drawn grid.
- **Safari** (no smoke): `scroll-margin` on focus, the invalid-var fallback and the `auto`
  stretch are standard; checked by a human (§ 6).
- **Cost of the keys.** Each arrow release is a save and a redraw; a held key saves once.

## 6. Verification strategy

- **pytest**, new `tests/test_column_widths.py`: set, clear and clamp a width; refuse an
  unknown column or junk (400) and another's project (404); no activity on own changes; the
  project default from an editor's merged widths, its one activity row, 403 for a viewer and
  the editor's own dropped; R4's fallback order (own → default → starting); reset drops widths
  and keeps folds; Move left/right keeps a width; removal strips it from personal and default
  rows (with the default's activity row) and a re-added field starts fresh; junk stored values
  ignored; the drawn `style` and `--field-cols` order; the view control's reset and make-default
  items; one view-store statement per draw. Plus `tests/test_editing.py` (allow-list),
  `tests/test_list_widths.py` (`[task-end]` in three grids), `tests/test_row_html.py` (goldens).
- **Browser**, new `tests/browser/widths.py` (port 8802; smoke step 22 in P4): every check §
  4.1 names, plus R11's list — drag a field's handle and the task column's; past both bounds;
  kept after a reload and in a second browser as the same person; unchanged for another person;
  double-click back to the project's default and to the starting width; the arrow keys; R9; the
  view still filled with a narrow task column; console free of errors.
- **Full gate each phase:** the profile's `verify` (ruff, the suite ~170 s, the smoke ~4 min
  under the foreman's shared lock).
- **What no gate sees (a human, in P4's body):** the handle's look and hit area at desktop and
  on a tablet (pointer and touch), its cursor and hover line in light and dark; the drag's feel
  over a 300-row list; Safari's focus scroll and grid fallback.

---

*Backing research: [`research/00-digest.md`](research/00-digest.md).*
