# 01 — Server side: one task set, two renderings

Read-only research for the plan step. Anchors are in this worktree, from the board-view branch base.

## 1. Load and redraw: one function draws the page

- **Load:** `project_view` (`routes/projects.py:249`) → `project_page` (`:232`) → `list_context` (`:124`) → `page("projects/list.html")`.
  `list_context` reads the view once (`:148`), then sort, grouping, widths and expanded rows. It reads `tasks.for_project`, ordered by `section_id, position` (`db/tasks.py:69`). It sorts the flat list with `ordering.ordered` (`:157`), buckets the rows by section (`:159-161`), and splits each section into lanes with one `splitter` (`:163-172`).
- **Redraw:** every task edit ends in `redraw` (`routes/tasks.py:220`). It parses the `Cairn-List` URL and calls `_draw` (`:271`), which calls the same `project_page` for `/p/{id}`; "Show completed" comes from the URL's query alone (`:276`). The layout is held in the view store and isn't part of the URL, so a redraw draws the board when the person's view says Board, and parity holds with no change to `redraw`.
- **Where to branch:** in `list_context`, read the layout from the `view` it already holds (no new statement). Put a bool in the context and branch inside `projects/list.html` around the `<div class="list">` block (`list.html:80-142`): `{% if board %}{% include "projects/board.html" %}{% else %}…{% endif %}`. The header (title, view control, Show completed) and `data-list-url` (`:45`) stay shared.
- **Two name traps:**
  - **Don't name the context key `layout`.** `layout` is the template base: `http.page` takes a `layout=` keyword (`http.py:86-89`), `redraw` sets `context["layout"]` (`tasks.py:246`), and `list.html:39` does `{% extends layout %}`. `project_page` splats the context into `page(...)`, so a `layout` key would be read as the base template's path. Use `board` (bool) and `layout_own` in the context. The store key can still be `"layout"`.
  - **Don't call the board's columns `columns`.** `columns` already holds the project's field columns.
- **Same shape, no second model.**
  - The sectioned board consumes `loose` and `sections` (each `(section, rows, lanes)`) as they are. Each section's `rows` is already in the view's sort order, or in the dragged order under manual.
  - The value board needs each value's cards across all sections. Call the existing `splitter` once more, on the flat top-level rows, which gives one lane per value. The splitter's reads happen when it is built, so the extra call costs no statement.
  - Today the flat `rows` (`:157`) is ordered by section *id*, not section position. Under manual it is therefore not the list's order, and under a sort, ties fall in section-id order.
  - The fix: build the pre-sort input as `loose`, then each section in its order (`sections.of_project` is already read at `:174`; move that read up). The sort is stable, so every section's rows come out exactly as today: the list's HTML doesn't change. Expose that flat list as `rows`; `project_page:236` can then use it instead of rebuilding its own.
  - Under manual this flat list is R3's order (no section first, then each section in order, each in dragged order). Under a sort it is the global sort, so a value column is sorted across sections, as R3 asks.

## 2. Q6: empty option columns (`db/grouping.py`)

- `splitter` (`:241`) returns only the lanes that hold rows. Lanes run in this order: an option at its place in the field's order, archived options included (`_option` `:110-123`); a person or team by name; "No value" last (`(1,)` key, `:261`).
- The option list is read inside `_option` (`:112`) and is not exposed. A template-side derivation would need the options in the context, and reading them again costs one more statement than the list, which breaks R8.
- **Smallest change:** add a keyword to the returned function, `split(rows, *, every=False)`. When `every` is true it seeds the lanes before the loop:
  - every **live** option of a single-select, keyed by its place;
  - the `None` lane, so "No value" is always there and always last.
- Archived options and people or teams still appear only when present. To get the seeds out of `_option`, plumb its already-read options out through `_placer`, either as a `(placed, seeds)` pair or as a small callable object. About 12 lines. The API caller (`api/read.py:168`) keeps the default `every=False`, so its output is unchanged.
- An empty lane's `rows` is `[]`. `Lane.settable` (`:96`) already says whether a column may take a drop: not an archived option, not a disabled person.

## 3. Q7: loose tasks today

- `list_context` returns `loose` and `loose_lanes` (`:179-180`). `list.html:132` draws them with `section.html` with `section=None`: no header, above `#sections`. Their add row shows only while the project has no sections (`section.html:75`).
- The board mirrors this in the template alone: draw a "No section" column first `{% if loose or not sections %}`. No server change.

## 4. View store: adding `layout`

- **`db/views.py`:**
  - `VIEW_KEYS = ("sort", "group", "widths", "layout")` (`:44`). That alone makes `reset` (`:110`) drop the person's own layout.
  - Add `LAYOUTS = ("list", "board")` and a reader beside `expanded` (`:82`): `layout(view) -> (value, own)`. It takes the person's own value if valid, else the project default if valid, else `"list"`, falling through as `grouping.current:224-229` does.
  - Update the module docstring (`:9-14`). No migration is needed: keys are free text, and `view_default` / `view_personal` already hold any key (`:24-27`).
- **`routes/views.py`:**
  - `_settings` (`:40`) returns `(sort, group, layout)`.
  - Its "names neither → it's a sort" guard (`:48`) becomes `"sort" in data or not ({"group", "layout"} & data.keys())`. Otherwise a bare `layout=board` post is refused as an empty sort.
  - An unknown layout raises `tasks.Invalid` (400 through `_refuse`).
- **`set_view`** (`:56`): add `views.set_own(..., "layout", layout)`. It needs no right and writes no activity (R1, `list-sort` R9).
- **`set_default_view`** (`:104`): add `"layout": (layout, "list")` to `made` (`:116`). Its loop already writes `activity.project(conn, who, pid, "layout", before, after)` and drops the editor's own row.
  - `activity.record` skips a no-op (`db/activity.py:58`). "Make this the project's view" can therefore always send the layout, and the row is written only when the default changes.
  - The view control's button sends its values in `hx-vals` (`view_control.html:68`): add `"layout"` there.
  - Activity row: target `project`, field `"layout"`, before and after `"list"` or `"board"`, matching `"sort"` and `"group"`.
- **What enumerates keys:**
  - Project activity is not rendered anywhere in the UI. `web/history.py` `LABELS` is for task rows only, and `activity.of_project` has no route caller, so nothing needs a new label.
  - `tests/test_editing.py` `ALLOWED` (`:725`) is unchanged *if the switch reuses* `POST /p/{id}/view` and `/view/default`. A new route would need an allow-list entry: avoid one.
  - `docs/architecture.md:80` lists the personal view parts ("sort, grouping, column widths, folds and open rows"): add the view. The docstrings of `routes/views.py` and `view_control.html` name the keys too.
  - The Reset item's condition (`view_control.html`: `sort_own or group_own or widths_own`) gains `layout_own`.
- **No API or MCP leak.** `api/read.py:151-157` reads only `ordering.current` and `grouping.current`. Nothing reads `VIEW_KEYS`, `view.values` or `view_default` generically (grep: only `db/views.py`, `db/widths.py`, the two routes above and `list_context`/`branch_context`).

## 5. Drops go to routes that already exist

| Board by | Route | Form | Rule | Activity | Answers |
|---|---|---|---|---|---|
| Section | `POST /t/{id}/move` (`tasks.py:500`) | `project`, `section` (blank = no section), `above`, `below` | PROJECT, "the order of its tasks" | `position`, via `moved` (`:550`) | `redraw` |
| Assignee | `POST /t/{id}` (`update_task` `:387`) | `assignee_id` (blank clears) | ASSIGN, via `require_changes` (`:423`) | `assignee_id` (`task_edits`) | `redraw` |
| Owning team | `POST /t/{id}` | `team_id` (blank clears) | ASSIGN | `team_id` | `redraw` |
| Single-select, person or team field | `POST /t/{id}/fields/{fid}` (`set_value`, `routes/fields.py:444`) | `value` = option, user or team id; blank clears | TASK, "this task's fields" | `field:<fid>`, via `_logged` | `redraw` |

- These are the pane's edits, not a list cell's. The list's assignee and team show read-only in the row (`task_row.html:92-95`); only field cells edit in the list.
- **No one route covers every kind.** The server can still make it one client path: render the drop target's URL suffix and form name on the board from `grouping.key` (`""` with `assignee_id` or `team_id`; `/fields/<fid>` with `value`), and each column's `value_id` (blank for No value). The client then posts `/t/{card}{suffix}` with `{name: value}`.
- **Don't reuse `_give_lane_value`** (`tasks.py:436`). It logs `before=None` because it is for new tasks.
- Clearing works through all three: a blank value goes through `tasks.clean:404-423` and `fields.set_value:521-523`.
- An archived option or a disabled person is refused with 400 (`fields._option_id:579`, `tasks.clean:413`). The board simply doesn't offer that column.
- **R6 "end of the section's dragged order": `tasks.move` does not do it.** With no `above` and no `below`, `lo` and `hi` stay `None`; the stale-neighbour branch (`db/tasks.py:521`) fires only when a neighbour *was* named. The position becomes `positions.between(None, None) == STEP == 1.0` (`positions.py:16`): near the top, possibly tied.
  - **Fix, in the route only:** in `move_task`, when both neighbours are absent, call the existing `tasks.move_to_end` (`db/tasks.py:535`) instead of `tasks.move`. About 5 lines.
  - The list is unaffected. Its drags always name a neighbour when the target holds rows, and an empty section gives `STEP` either way.
  - The client must not post a same-column drop under a sort.

## 6. Rights to settle (R5, R8)

- **What the list settles today:** `project_page:238-245` settles `task=drawn` (rows plus open subtasks), `blockers=drawn`, `project=[pid]` and `field=[column ids]`, merged with an open pane's asks.
- **What the board reads:**
  - the tick: `task`, already settled;
  - field values on a card: `task`, already settled;
  - the blocked mark: `blockers`, already settled;
  - dragging on a sectioned board: `project`, already settled;
  - dragging on a field board: `task` per card, already settled;
  - dragging on an assignee or team board: **`assign` per card, not settled by the list.**
- For an assignee or team board, add `assign=[top-level ids] if board and grouping.key in ("assignee", "team") else []` to the same `settle` call. That is one `can_edit_many` statement, constant in N. With a pane open it merges into the pane's own `assign` ask (`settle` dedupes by action), so it costs nothing more.
- Strictly, that board asks one question the list doesn't. The planner should state it against R8, whose measure is the same count for 20 and 200 cards.
- **`tests/test_rights_spent.py`** pins list and pane ceilings (`CEILINGS` `:74`). Add board cases (sectioned, single-select, assignee) with ceilings equal to the list's, +1 for the assignee board without a pane.
- **Cheaper still:** on the board, skip the subtask walk. Pass `opened=frozenset()` when `board`: no `beneath` rows, and fewer ids to settle.

## 7. Card parts (Q1)

- **`check.html`:** reusable as is (`id`, `done`, `milestone`, `target="closest .card"`). It draws the still mark for viewers, from `can_edit(id, "task")`.
- **Assignee avatar (`task_row.html:93`), due date (`:96-98`), blocked/milestone mark (`:56-67`) and subtask count (`:68-72`) are inline markup, not components.**
  - Reusing them without a fork means extracting them into macros (e.g. `components/task_marks.html`) that both the row and the card call.
  - `tests/test_row_html.py` holds **golden HTML** of the list (`tests/golden/rows/`), so the extraction must render byte-identical rows. Any deliberate change (the header switch will be one) rewrites the goldens with `CAIRN_GOLDEN=write`.
- **`field_value.html`** draws read-only from `may_value = can_edit(task_id, "task")` (`:11`). A card must be read-only even for editors. One-line change: `may_value = where != "card" and can_edit(...)`, with `row = where in ("row", "card")` (`:12`) for the compact forms.
  - Use `field_value.html`, not `field_cell.html`: `field_cell` adds the picker popover.
  - The card skips empty values and the field the board is grouped by, in its own loop.
- **Column headers:** `lane_value.html` (with `person_chip.html` inside) draws a value column's header as is. A section column's header is the section name.

## 8. High-blast-radius paths

- Nothing in this design touches `web/http.py` (`settle` already takes `assign=`), `db/editing.py`, visibility, migrations, `web/mcp.py` or `/api/v1`.
- Medium-blast paths, flagged:
  - `routes/tasks.py` `move_task`, shared with the list's drag (the end-of-section branch);
  - `db/grouping.py`, shared with the API through `splitter` (the default keeps its output unchanged);
  - the pre-sort reorder in `list_context`, whose list output is unchanged;
  - `field_value.html` and `task_row.html` (goldens).

## Recommended minimal design

1. **Store:** `layout` joins `VIEW_KEYS`. `views.layout(view)` reads it. `/p/{id}/view` and `/view/default` take `layout`, with no new route; the default writes an activity row named `layout`.
2. **Context:** `list_context` adds `board`, `layout_own`, `rows` (flat, list-ordered then sorted) and `board_lanes = splitter(rows, every=True) if board and grouped else None`. It skips the subtask walk on the board. `project_page` settles `assign` for an assignee or team board.
3. **Template:** `list.html` branches to `projects/board.html`. The sectioned board draws `loose` (Q7) and `sections`; the value board draws `board_lanes` with `lane_value.html` headers. Cards are built from `check.html`, the row's extracted mark macros and `field_value.html` (`where="card"`).
4. **Drops:** the section board posts `/t/{id}/move`, which goes to the end of the section when no neighbour is named. The value board posts `/t/{id}` (`assignee_id`/`team_id`) or `/t/{id}/fields/{fid}` (`value`), chosen by attributes the server renders.

**Estimate (production, excluding CSS/JS):**

| Area | Lines |
|---|---|
| `db/views.py` | ~15 |
| `db/grouping.py` | ~12 |
| `routes/projects.py` | ~15 |
| `routes/views.py` | ~12 |
| `routes/tasks.py` | ~5 |
| **Python total** | **~60** |
| `projects/board.html` with its card | ~110–130 |
| `view_control.html` (switch, Reset, default) | ~15 |
| `list.html` branch | ~4 |
| `field_value.html` | ~2 |
| Row mark macros (net) | ~10 |
| **Templates total** | **~150** |
