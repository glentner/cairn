# 00 — Digest: the board is the list drawn a second way

Three read-only briefs, run in parallel on 2026-12-03 against `main` at 8f23a42:
[`01-server.md`](01-server.md) (context, store, routes, rights),
[`02-client.md`](02-client.md) (drag, redraw, phone) and
[`03-tests.md`](03-tests.md) (harnesses and the smoke). They agree on the shape; where they
differ, the decision is below.

## Decisions

1. **One page, one context.** `list_context` reads `layout` from the view it already holds and
   puts `board` (a bool) in the context; `projects/list.html` includes `projects/board.html` in
   place of its `<div class="list">`. The header, `data-list-url`, `redraw` and `_draw` are
   unchanged, so a redraw draws the board whenever the person's view says Board (01 §1, 03 §1).
   The context key is `board`, never `layout` (that name is the base template's in `http.page`),
   and the board's columns are never called `columns` (the field columns).
2. **The store.** `layout` joins `VIEW_KEYS` (`list` | `board`); `views.layout(view)` reads it
   with `grouping.current`'s fallback. `/p/{id}/view` and `/view/default` take it; `_settings`'
   "names neither" guard learns `layout`. No route, migration or allow-list entry is added, and
   Reset drops it because it is in `VIEW_KEYS` (01 §4, 03 §3). Q9's condition holds.
3. **The task set.** `list_context` builds its pre-sort input as the loose tasks, then each
   section in its order (today it is section-id order), and exposes the sorted flat list as
   `rows`; the sort is stable, so every section's rows, and the list's HTML, are unchanged.
   `project_page` uses `rows` instead of rebuilding it. Under manual this flat list is R3's order.
   On the board the subtask walk is skipped (no `beneath` rows; R3 says subtasks are never cards).
4. **Columns.** Sectioned board: `loose` (shown while it holds a card or there are no sections,
   Q7) and `sections`, as they are. Value board: the `splitter` already built, called once more on
   `rows`, with a new keyword `every=True` that seeds every live single-select option and the "No
   value" lane from the options `_option` already read (Q6). No second grouping model, no extra
   statement; the API keeps `every=False` and its output (01 §2).
5. **Drops go to the routes that exist** (01 §5, 02 §1). Section: `POST /t/{id}/move`. Assignee
   and owning team: `POST /t/{id}` (`assignee_id`, `team_id`). A single-select, person or team
   field: `POST /t/{id}/fields/{fid}` (`value`). A blank value clears. The **server** draws the
   target on each drop list (`data-drop-path`, `data-drop-values`) and the **client** posts it,
   with neighbours only where the list keeps a manual order. That removes the hard-coded move
   from `cairn.js`'s `onEnd` rather than adding a board branch beside it.
   - Contradiction resolved: 02 proposed an `end=1` flag on the move for a sorted board's
     cross-column drop; 01 proposed that a move naming no neighbour go to the section's end
     (`tasks.move_to_end`, already there). **Take 01's**: no new form field, and it matches the
     stale-neighbour branch, which already goes to the end. The list's drops always name a
     neighbour except into an empty section, where both give the same place.
6. **Rights.** The list already settles `task`, `blockers`, `project` and `field`, which covers
   the tick, the card's fields, the blocked mark, and the drag on a sectioned board (`project`)
   and on a field board (`task`). An **assignee or owning-team board needs `assign`** per card.
   Brief 01 counted that as one more `can_edit_many` statement; the adversarial review showed it
   is per card (`can_edit_many` answers only `TASK` in one statement), so it fails R8 as worded.
   A question for the sign-off with three options, not a row (PLAN § 5, Q-R8).
7. **Cards.** `check.html` (tick, `target="closest .card"`), `field_value.html` read-only, and
   `lane_value.html` for value headers are reused. The row's inline avatar, due date,
   blocked/milestone mark and subtask count move into macros (`components/task_marks.html`) that
   the row and the card both call; the row's HTML must stay byte-identical (goldens).
   `field_value.html` takes an explicit `still` flag (read-only) rather than a new `where` value,
   so its existing case analysis doesn't grow.
8. **Client.** Board columns are `[data-sortable-tasks]` lists made by the same `sortables` loop;
   `data-no-reorder` (named so, since `data-sorted` is taken) gives Sortable `sort: false` (every value column, and every section column under
   a sort). A card drags by a `.card__grip` drawn only where the person may set the board's value;
   the grip is hidden below 720 px (the JS's own `listWide` breakpoint), so phones never drag and
   tablets get touch drag for free (Q4 ruling). An unsettable column (archived option, disabled
   person) takes no drop through `group.put`. Cards open with the row's `hx-get="/t/{id}"`
   markup; the board scrolls in its own `#board` (kept by the morph), doesn't use `.list` (or
   `keepWidths` runs), and draws no quick-add button. j/k and the selection read `.task-row`
   only, so they ignore cards. CSS is its own section and phone query (02 §5–6).
9. **Tests are the existing harnesses with the board added** (03): parity setups in
   `tests/test_redraw.py`, `PAGES["board"]` in `test_row_rights.py` and the 20/200 redraw test,
   `test_group_view.py:651` parametrized by layout, goldens `project-board.*`, a new
   `tests/test_board_view.py`, and a browser step `tests/browser/board.py` at step 24, port 8804,
   engine-neutral (mouse drag, taps), so it doesn't collide with `safari-and-touch` (step 23,
   port 8803). The header switch rewrites 15 goldens in a commit of its own.

## Not taken

- A `/t/{id}/drop` route that dispatches by kind: a second route with its own walk entry, beside
  three that already set, check and log the same values.
- A separate board context or `board_context`: the list's context already holds every column.
- Radio inputs for the switch: `test_editing.edit_controls` counts inputs on a view-only page.
  Buttons posting `/p/{id}/view`, as the view control's are.
- Putting a refused drop back on the client (02's "gap the list has too"): pre-existing list
  behaviour, outside R5 (which is the server's 403). Reported to the foreman as a seed draft.
