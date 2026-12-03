# 03 — Tests: the board as one more surface

Every harness the board needs already exists and is keyed by *a project's page as one viewer
with one stored view*. The board is selected by a stored view key, so in almost every harness
the board is one more `views.set_own(…, "layout", "board")` in a setup, not a new harness.
Anchors are on `feature/board-view` at 7820d92 (= `main` 8f23a42 for these files).

## Findings

**1. Redraw parity (R7)** — `tests/test_redraw.py:427` `test_every_change_answers_what_a_load_draws`,
parametrized over `SETUPS` (`:336`). A `Setup` (`:321`) is `url`, `row` (the row the walk
edits), `pane` (opened from its row), `view` (stored keys). `arrive` (`:357`) writes every
`view` key with `views.set_own` and special-cases only `expanded` and `group`, so
`view={"layout": "board"}` needs **no change to `arrive`**. Variants today: completed via the
URL (`?completed=1`), sort/group/expanded via `view`. `Walk.change` (`:270`) compares each
answer with fresh loads of `data-list-url` and the pane; it is layout-blind.
What breaks for a board setup: `:438-439` asserts the row has a title input (a card has none);
`wanted` (`:483`) expects row cells, the add row and "move where the list drags"; `add_tasks`
(`:578`) finds the list's `data-sortable-tasks`. Smallest change: (a) four setups —
`board` (sections, manual, pane open), `board-sorted-completed` (`?completed=1`,
`sort: title:asc`), `board-grouped` (`group: stage`, manual, pane), `board-grouped-sorted`;
(b) a `board = setup.view.get("layout") == "board"` guard: skip "rename from a row", the cells
and the add rows; keep the tick (needs the card to carry `id="task-{id}"` and the `.tick`
button — recommend it, so `row_control`/`is_tick` work as is) and every pane change; (c) one
new change, "drop in another column", built like the list's move (`:583-597`): read the column
and card attributes the board draws and post what the board's `onEnd` sends (`/t/{id}/move`
for a section column, `/t/{id}/fields/{fid}` or `POST /t/{id}` assignee/team for a value
column), and for the manual sectioned board "move within a board column". The tick's
"a ticked row stayed" check (`:455-458`) covers Q3's "leaves the board". Timing: the 8 setups
run in ~6 s (1.1–1.4 s per project setup); four board setups add ~5 s.
Also: `test_every_page_that_names_its_list_has_a_drawer` (`:736`) fixes the set of templates
drawing `data-list-url`. Keep `data-list-url` on `projects/list.html`'s wrapper and include the
board inside it, and the test is untouched. A new `projects/board.html` that draws it needs a
`urls` entry.

**2. Rights and statements (R8)** — Three harnesses, all reusable:
- `tests/test_row_rights.py:246` (list load, 2 vs 40 rows, `PAGES` `:238`, `more_rows` `:145`
  keyed by page name) and `tests/test_redraw.py:801` (a tick's answer, 20 vs 200, `grow`
  `:775`, `TICKERS` `:771`). Add a `"board"` page: `PAGES["board"] = ("ted", same URL)`,
  `more_rows`/`grow` treat `"board"` as `"project"` and store Ted's `layout` at `start == 0`.
  This is R8's "20 cards and 200", literally. Note that `grow` groups by Venue, which is a
  *text* field, so not groupable. Group the board page by `stage` so it measures a grouped
  board.
- `tests/test_group_view.py:651` `test_a_grouped_list_asks_the_rule_no_more_than_ungrouped`:
  measures rights and totals per grouping at 2 and 40 rows, under `unsettled_asks`. This is the
  "no more than the list" half. Parametrize `measure(group)` by `layout` and assert
  `board.rights <= list.rights` and `board.total <= list.total` for the same group and viewer,
  and totals equal at 2 and 40.
- `Unsettled`: `src/cairn/web/http.py:177`, raised by the `can_edit`/`blockers` globals
  (`:199`, `:270`) in tests and production alike, so a card asking an unsettled answer fails
  any test that renders it. `unsettled_asks` (`test_row_rights.py:276`) reports *which* ask
  missed. `test_a_row_reads_answers_settled_before_rendering` (`:316`) runs over
  `test_row_html.CASES`, so **a board Case added for the goldens (§4) gets the unsettled-ask
  and no-statements-while-rendering checks for free**. `tests/test_rights_spent.py` holds fixed
  historical ceilings (`CEILINGS` `:72`); it has no list-vs-list baseline. Leave it alone and
  express R8 through the comparisons above.

**3. Route walk** — `tests/test_editing.py:769` walks every unsafe route except `ALLOWED`
(`:725`), which already holds `POST /p/{id}/view` and `/view/reset`. `/view/default` is walked
with a generic form (`:801-824`) and must 403 before reading it. **Adding a `layout` key to
both routes needs no change there**, and the drop reuses `/t/{id}/move`, `/t/{id}/fields/{fid}`
and `POST /t/{id}`, all already walked. A *new* route (`/view/layout`, `/t/{id}/drop`) would
need an `ALLOWED` entry or walk values. Two traps:
- `edit_controls` (`:116`) treats any `<input>`, `<select>`, `role="checkbox"`, `data-sortable`
  or `class="grip` as an edit control on a view-only page (`test_a_non_editor_reads_plain_text`
  `:445`). The switch must be buttons posting `/p/{id}/view` (the `post` pattern exempts
  exactly that URL), not radio inputs.
- `routes/views.py:40` `_settings` refuses a body that names neither `sort` nor `group` as an
  empty sort (400), so `{"layout": "board"}` alone is refused today. Test it explicitly.

**4. Goldens** — `tests/test_row_html.py` `Case` (`:398`), `CASES` (`:543`),
`test_every_golden_is_a_case` (`:655`). A board golden fits as is:
`Case("project-board.tom", htmx_get(conference), prepare=laid_out("tom", "board"))`, with
`laid_out` modelled on `opened_by` (`:481`). Add a grouped one (`group` by `stage`) and a
view-only one (`.oz`) for R10. **A goldens rewrite is needed even with row parts reused
unchanged:** the switch goes in the project header (R1), and 15 goldens draw
`project__header` (`project-list.*`, `project-list-expanded.*`, `milestone-list.*`,
`project-list-full.tom`, `task-full.tom`, and the redraw answers `add-subtask-row.asa`,
`complete-row-pane.tom`, `complete-subtask-pane-open.tom`, `mark-milestone.tom`). The rewrite
goes in a commit of its own (Invariants 9). Its diff should be the switch alone, which proves
the list didn't change.

**5. View store tests** — The existing homes are `tests/test_list_view.py` for sort
(per-person `:399`, refused value `:414`, reset `:432/:445`, default + activity `:493`, editor
only `:549`, 404 hidden `:573`) and `tests/test_group_view.py` for group (default + activity
`:397`, editor only `:434`). Put the `layout` key's twins in a new `tests/test_board_view.py`
that imports the `board` fixture and helpers from `test_group_view.py` (`board` `:42`, a
"Board" project world with sections, a loose task, an archived option, person/team fields and
a disabled person; `choose` `:135`, `lanes_of`, `more_rows` `:628`) and
`test_editing`'s `db, people, edit_controls, main_part`. Watch the name: that fixture is a
*project* called Board. Expected edits to existing tests: `test_group_view.py:405-406` pins
the default button's exact `hx-vals` `{"sort": "manual", "group": "team"}`. It gains `layout`.
Keep `sort` first, because `test_list_view.buttons` (`:126`) reads `hx-vals='{"sort": …`.
`test_list_view.py:573` should gain a `{"layout": "board"}` body.

**6. Browser smoke (R11)** — `tests/browser/smoke.py`: ports `:80-87` (8791–8802), one
`stepNN` method per module, each a copy of `step22` (`:966`) (seed, `step10.serve(data,
PORT)`, run with stdout captured, count `ok` lines). The registry is the list at `:1702-1725`.
Console errors: `step10.watch` (`step10.py:211`) records every console error
(`htmx:oobErrorNoTarget` included) and uncaught error. `taken()` (`:252`) is checked after
each smoke step (`smoke.py:1726`) and at the end of a module's `main`
(`grouping.py:610`). Template module: `tests/browser/grouping.py` (seed on `step10.seed`,
`desk`/`phone` contexts from `sorting.py:213/217`, the phone with touch and `is_mobile`).
Drag: `grouping.drag` (`:240`), real `page.mouse` down, then 12 moves, then up, which drives
Sortable's native-DnD path (no `forceFallback`, `cairn.js:626`). It watches requests to tell
a posted move from a refused one. Phone checks: `step10.no_sideways` (`:262`) and
`bounding_box()["height"] >= 44` (`step10.py:426`). Shots: `--shots DIR`, light and dark ×
desk and phone (`grouping.py:572`).

**Concurrent cycle.** The `safari-and-touch` worktree (uncommitted) adds
`tests/browser/engine.py`, makes **step 23 = `touch.py` on port 8803**, changes every module's
`playwright.chromium.launch` to `engine.launch`, edits `step10.py` (`heard`), `smoke.py`
(`--engine`, imports, ports, registry, docstring), `AGENTS.md` § Commands (ports
"8791–8803") and adds a `smoke-webkit` CI job that runs the **whole smoke in WebKit**. To keep
overlap small:
- Claim **step 24, port 8804** whatever order the two land in.
- Put all board checks in a new `tests/browser/board.py` and touch no other step module.
- `smoke.py` edits are four additive hunks: import, `BOARD_PORT`, `step24`, the registry line,
  plus a docstring clause.
- AGENTS.md gets one Commands line and the port range.
- No CI change: both smoke jobs pick the step up.
- Whichever lands second rebases. If `engine` exists, launch through `engine.launch(playwright,
  headed)` and keep the step engine-neutral (mouse drag, taps), so WebKit passes with no
  `DIFFER` line.

## Recommended test plan per R-ID

| R | Test (file) |
|---|---|
| R1 | `test_board_view.py`: each of these is a twin of `test_list_view.py:399/432/493/549` and `test_group_view.py:397`. A view-only person picks Board, it holds across sign-ins, others are unchanged, and no activity or `view_default` row is written. An unknown `layout` → 400. `{"layout": …}` alone is accepted. The default writes one `layout` activity row; editor only (403 naming the rule). Reset drops `layout` with sort and group. New projects draw List. Goldens show the switch. |
| R2 | `test_board_view.py` on the `board` fixture: column order. Sections: "No section" first only while it holds a card. Grouped: lane order with "No value" last. Q6: every live option, empty or not, and an archived option only while it holds a card. Headers match `lane_value` and carry counts. The control names "Sections" or the grouping. |
| R3 | Same file, for each (sort, group, `completed`): the board's columns flattened equal the list's rows on the same URL, re-cut by value. Card ids = the list's top-level ids, each once, with no subtask. |
| R4/R10 | Goldens `project-board.tom`, `project-board-grouped.tom`, `project-board.oz`; `edit_controls(page) == []` for a view-only person. |
| R5 | Same file: post each drop as drawn → value set, and the activity row equals the one the list's edit writes on a twin task. Cards a person may not move carry no drag attributes, and no column accepts that drop. A forced drop → 403 naming the rule, DB unchanged. |
| R6 | Same file: manual sectioned board, a move within a column and across columns holds after a reload and matches the list. On a sorted board a cross-section drop lands last in the dragged order. On a value board a drop never changes section or position. |
| R7 | `test_redraw.py`: four board setups plus the drop change (§1). Browser `board.py`: sideways scroll kept and a held answer through a drag (the redraw.py pattern). |
| R8 | `PAGES["board"]` in `test_row_rights.py`/`test_redraw.py` (2/40 and 20/200), and `test_group_view.py:651` parametrized by layout (board ≤ list). |
| R9/R11 | `tests/browser/board.py`, step 24 (sketch below). |

`board.py` sketch: `seed(data)` = `step10.seed`, plus a project with three sections and a Stage
single select (a long option name for the phone), and cards in each.
`board(browser, base, world, shots)`:
1. Desk, as Ada: open the project, then click **Board** and wait for the `POST …/view` →
   columns are the sections. Reload: still Board.
2. `drag_card` (a copy of `grouping.drag` with the card or its handle, watching for
   `/t/\d+/move` or `/t/\d+/fields/\d+`) into the next section column. Reload → the card is
   in that column.
3. `group_by(page, "Stage")`, drag a card to another option's column, then reload → there,
   and its pane shows the value.
4. Click a card → `#pane .detail` visible. Pick **List** → rows are back, and reload → List.
5. A view-only person: no `[draggable]` and no tick, and a card opens the read-only pane.
6. Phone 375: a card tap opens the sheet (`step10.tap_row` pattern), `step10.no_sideways`
   passes, and the switch, each column header and each card measure ≥ 44 px. No drag offered.
7. `--shots`: `board-{sections,stage}-{desk,phone}-{light,dark}.png`.
8. `assert not errors`; `main()` ends with `step10.taken()`.

## Per-phase `verify:` shapes

Always `uv run ruff check . && uv run ruff format --check .` first. Smoke only through
`python3 $REPO/.local/foreman/smokelock.py …` (REPO = the main checkout). The lock wraps **any**
argv (`subprocess.call(sys.argv[1:])`), so a single module runs under it too:
`python3 $REPO/.local/foreman/smokelock.py uv run python -m tests.browser.board [--shots DIR]`.
It may wait behind another worktree's full smoke.

- **View setting and switch:** `uv run pytest -q tests/test_board_view.py tests/test_list_view.py
  tests/test_group_view.py tests/test_editing.py tests/test_row_html.py`, then the goldens
  rewrite commit.
- **Sectioned board, cards, pane:** `… tests/test_board_view.py tests/test_row_html.py
  tests/test_row_rights.py tests/test_redraw.py -k "board or settled or statements or
  every_change or drawer"`, then `board.py` alone via the lock.
- **Drag between sections and manual reorder:** `tests/test_board_view.py tests/test_redraw.py
  tests/test_editing.py`, then `board.py` via the lock.
- **Value columns:** the same, plus `tests/test_group_view.py`.
- **Landing:** the profile's full `verify` with the smoke via the lock.

Times: the suite ran in 204 s at the last recorded gate (`.local/list-column-widths/…/p4-gate-full.log`),
and the full smoke ~4.8 min (steps 14, 17 and 19 are 47, 40 and 65 s; grouping 20 s). Expect
`board.py` at ~20–30 s.
