# Research 02 — Inventory: what changes, what is deleted, line counts

Read-only survey of `$WT` at `9ad684e` (on `main` `eaa04c8`, which already carries the person's
page; the GOAL's anchors cite `9f100dc`, and line numbers below are this tree's).

## 1. Routes that answer a change to a task (R1)

"Redraw" = the page named by the list URL, drawn by its load function, plus the pane if
`HX-Current-URL` is `/t/<id>`, morphed into `#view`.

| Route (path:line) | Posted from (target / swap) | Answers today | After |
|---|---|---|---|
| `add_task` tasks.py:236 | section.html:59, :76 (`#rows` beforeend) | `task_branch.html` `fresh`, no oob | redraw; new row marked/focused (R4) |
| `update_task` tasks.py:285 | row title task_row.html:46, detail_title.html:7, pane fields task_detail.html:68/92/94/104, team_field.html:8 (all `none`) | `tasks/changed.html` via `_changed`: `_around(edit)` pieces; `oob_pane` (done_button + detail_title) from a row; assignee_note + team_field oob from the pane | redraw |
| `complete_task` tasks.py:301 | check.html:11 (`closest .task-row`/`.subtask` outerHTML), done_button.html:12 (`this`) | `changed.html` main=row/subtask/done + `_around(complete)` + `oob_pane` | redraw (`just_done` per id) |
| `trash_task` :534, `restore_task` :549 | task_detail.html:35, :48 (`#pane` innerHTML) | `task_detail.html` + `tasks/oob.html` (`oob_remove`, parent row/branch, pane line) | redraw |
| `move_task` :564 | cairn.js:504 (`htmx.ajax`, swap none) | 204; cairn.js:510-512 refetches the list after a drop on `data-lane-any` | redraw; refetch goes |
| `add_subtask` :626 | pane form task_detail.html:126 (`#subtasks-N` beforeend); branch form task_branch.html:22 (`#kids-N` beforeend, from=branch) | `changed.html` main=subtask or branch + `_around(add)` (parent row/branch, `oob_kid`, `oob_sub_append`) | redraw |
| `add_home` :681 | task_homes.html:23 (`#pane`) | `task_detail.html` + `oob_row` in My Tasks only | redraw |
| `remove_home` :719 | task_homes.html:15 (`#pane`) | `task_detail.html` + `oob_remove` (if `p` is that home) + `oob_row` (mine). Refusal (last home) answers the pane with `homes_note` and changes nothing | redraw; the refusal can stay pane-only |
| `restore_value` :893 | task_history.html:21 (`#pane`) | `task_detail.html` + `_around(edit\|complete)` | redraw |
| `set_value` fields.py:444 | field_value.html:33/39/50/53, picker.html:25-60 (`none`) | `fields/changed.html` via `_value_changed` (:488): `value_oob` cell in row (`in_list`) and pane (`in_pane`) | redraw |
| `toggle_option` fields.py:462 | picker.html:13 (`closest .pop` innerHTML) | picker + the same oob copies | **open** (see §6.1) |
| `upload_to_task` attachments.py:289, `link_on_task` :330, `trash`/`restore` :373/:380 (task target) | attachments.html:39/49/62/78 (block outerHTML) | `attachments/changed.html` via `_answer` (:121): block + `oob_history` + `oob_row` taken from `_around(edit)` | redraw for a task; a project target keeps block + `project_clip` oob |
| `add_to_inbox` mine.py:84 | mine/list.html:24 (`#view` innerHTML) | `mine_page` whole; the fragment layout sends an empty pane, so an open pane closes | same function, morphed, pane kept |

**Not in R1, answers kept:** notes (`save_notes`), comments (4 routes), people
(`set_person`/`remove_person`), attachment rename (`attachments/renamed.html`, `oob` on
attachments.html), project attachments (`project_clip` oob), views.py `set_view`/`reset_view`/
`set_default_view` and fields.py column routes (`current_list`, via `_to_list` innerHTML; they
would get the morph for free if `current_list` becomes the redraw), `fold_view` (204).
`expand_view` (views.py:180) is the chevron, a change to the person's view (§ Invariants 2, and
on the route walk's allow-list), so it is in the non-goal's family and keeps `branch_context`
(projects.py:199). Whether its `completed` form value (views.py:208) should read the list URL
header instead is a scope call for the plan.

## 2. What becomes dead (production lines, blank separators included)

| Deletion | Where | Lines |
|---|---|---|
| `CHANGED` | tasks.py:66 | 2 |
| `_pane_shows` (+ `urlparse` import) | tasks.py:202, :27 | 5 |
| `_changed` | tasks.py:314-344 | 33 |
| `COUNTED`, `CROSSING` | tasks.py:347-350 | 6 |
| `_around` / `is_drawn` | tasks.py:353-427 | 77 |
| `_pane_after` | tasks.py:430-440 | 13 |
| `row_context` | tasks.py:443-465 | 25 |
| `settle_rows` | tasks.py:468-472 | 7 |
| module docstring's routing paragraph (rewritten shorter) | tasks.py:3-10 | ~4 |
| answer tails of 9 handlers, each to one `return` | tasks.py (add_task 8, complete 2, trash 4, restore 4, add_subtask 8, add_home 7, remove_home 9, restore_value 5) | ~39 |
| `IS_MINE`, `ancestors`, `is_mine` (only `_around` calls them) | db/tasks.py:138-147, :216-227, :236-238 | ~30 |
| `_value_changed` | fields.py:488-515 | 30 |
| `_answer`'s task branch | attachments.py:126-131 | ~7 |
| `columns_context` (callers: tasks.py:281, :464 only) | projects.py:225-241 | 19 |
| `current_list`, absorbed into the redraw | views.py:42-59 | 18 |
| `tasks/changed.html`, `tasks/oob.html`, `fields/changed.html` | templates | 14 + 12 + 5 |
| `{% include "tasks/oob.html" %}` | task_detail.html:139 | 1 |
| `oob_history` and `oob_row` lines | attachments/changed.html:4-5 | 2 |
| `branch_oob` doc, `sub_oob` doc | task_branch.html:8-10, subtask.html:2 | ~2 |
| lane-any refetch | cairn.js:510-512 | 3 |
| **Total deletable** | | **≈ 354** |

Inline flags that go with no line change: `oob` on task_row.html:24, `branch_oob` on
task_branch.html:13 (and `oob=False` :14), `sub_oob` on subtask.html:3, `value_oob` on
field_value.html:14 (doc :6), `oob` on done_button.html:4/:10, detail_title.html:4/:6,
team_field.html:5/:8, assignee_note.html:3, `oob_history` on task_history.html:5. All are
pane pieces or rows whose only senders are the deleted templates, so the full-pane redraw
makes every one dead. These stay: `oob` on attachments.html (renamed.html), project_clip.html,
the admin tables, api_keys, and the pane wrapper in layouts/fragment.html:5.

**Docs:** docs/architecture.md:103-110 (the `_around` paragraph); views.py docstring :14-16;
fields.py docstring "Values" :21-24; the GOAL's § Invariants 8 line goes in AGENTS.md.

## 3. Production-line method and estimate

```zsh
BASE=$(git merge-base origin/main HEAD)   # the cycle's base, after list-wide-columns lands
git diff --numstat "$BASE" HEAD -- src \
  ':(exclude)src/cairn/web/static/js/*.min.js' ':(exclude)src/cairn/web/static/js/idiomorph*' \
  | awk '$1 != "-" {a += $1; d += $2} END {print "+" a, "-" d, "net", a - d}'
```

R6 holds iff net ≤ 0. The `idiomorph*` exclusion also covers a vendored licence file kept beside
the script. Sanity check, sibling against `main` (three-dot, so from its base):
`git diff --numstat main...feature/list-wide-columns -- src …` → **+57 / −19, net +38**
(db/fields.py +45/−15, projects.py +1, field_value.html +7/−1, list.html +4/−3; P1 only).

**New code:** a redraw function generalizing `current_list` over four pages ≈ 25; splitting the
team and person routes into callable `*_page(request, conn, id, **extra)` like `mine_page` ≈ 8;
cairn.js list-URL header ≈ 3 (it can join the `configRequest` handler at :327, which already
finds `[data-list-url]`); `assets.IDIOMORPH` + `SHELL` + script tag ≈ 2; `hx-ext` and
fragment.html:5's pane swap become morph (0, edits); `just_done`/`added` keyed by task id ≈ 3;
rewritten docstrings ≈ 8; the picker case 0–5. **≈ 50–55 added.**

## 4. Overlap with `list-wide-columns`

| File | Sibling | This cycle | A rebase meets |
|---|---|---|---|
| field_value.html | adds 2 doc lines right after :6; changes picker button :58 | drops `value_oob` (doc :6, attr :14) | **adjacent-line conflict at :6-8**; :14 is clean |
| projects/list.html | doc :1-4; the `.list` tag's `style` :68-70 | perhaps the `.list` tag's `hx-vals` (`p`, `completed`) and an `added` hook | conflict if the same tag is edited |
| routes/projects.py | `widths` in `list_context`'s return (:186) | deletes `columns_context` (:225) | clean |
| task_row.html | P2 (not yet committed) wraps the grip..name in `<span class="list__task">`, +2 at :27 and :71 | :24 `oob` | probably clean; close |
| cairn.css | P2 +25/−8 | none expected | — |
| tests/browser/sorting.py | +6/−5 | R5 console listener | possible |
| goldens | 1367fe9 rewrites 38 of them for `list__task` | rewrites 25 answers | regenerate after the rebase; never merge by hand |

## 5. Tests that pin today's answers

- **Goldens** (`tests/golden/rows/`: 49 HTML + rights.json; main added 4 person goldens since the
  GOAL's 46). Unchanged in meaning: 23 list/page goldens (`project-list*`, `team*`, `person*`,
  `mine*`, `task-full*`) and `expand.tom`. Answers to changes, all rewritten to page + pane:
  25 (`add-task`, `complete-*` ×6, `update-pane*` ×2, `add-subtask*` ×4, `add-first-subtask*` ×2,
  `add-home-mine`, `remove-home-mine`, `restore`, `restore-mine` (Problem 3's bad row goes),
  `link-pane*` ×2, `field-value-row`, `field-value-subrow`, `rename-subtask-pane-open`,
  `trash-subtask`). `test_row_html.py` builds them from `CASES` (:516) through `htmx_post` (:415),
  which sends `p`/`mine` and an optional `hx-current-url`. It must now also send the list-URL
  header. `test_every_golden_is_a_case` (:745) needs a file for every case.
- **test_subtask_rows.py:** helpers `oob_row`, `subtree_of` (:732-750); 12 tests at :754-1023 assert
  oob rows, branches, `#kids`/`#subtasks` appends and `delete:` swaps; :977 pins the add form's
  `hx-target="#kids-N"`; :1009 and :1034 pin "answer starts with a task-branch".
- **test_projects.py:** `oob()` helper :78, which test_fields and test_teams import; asserts at
  :260, :341, :358, :272 (`just-done`) and :357/:364 (the subtask line answer).
- **test_teams.py** :186, :323, :330, :540 (the admin oob at :492 stays). **test_fields.py**
  :141, :194, :261.
- **test_list_view.py:** `REDRAWS` (:227) with `…no_grip_while_sorted` (:261, 18 params),
  `…redraw_no_project_row_draw_none` (:276) and `…stale_sort_redraws_a_row…` (:304) all pin
  one-row answers.
- **test_row_rights.py:** `PANE` lists `attachments/changed.html` (:66). This entry stays if the
  project branch keeps the template. `test_a_row_reads_answers_settled_before_rendering` runs
  over `CASES`.
- **test_editing.py route walk** (:756) checks only refusals: 403, no write, and `can_edit`
  asked in the worker thread. `settle` (via `can_edit_many`) is not counted. It does not
  constrain successful answers, so the new answers need no allow-list change.
- **Browser:** no step listens for console errors. Only `pageerror` is listened for, in
  grouping.py, subtasks.py, step10.py and palette.py (R5).

## 6. Implications for PLAN

- **Projected delta:** about −354 deleted and +50–55 added, so **net ≈ −300 production lines**.
  R6 has a wide margin, and the `db/tasks.py` helpers are a third of it. Tests and goldens are
  not counted.
- **Open questions:**
  1. `toggle_option` keeps its picker open, but the redrawn `.pop` is empty (it loads lazily),
     so a morph would empty the open picker. Either idiomorph skips an open `[popover]`, or the
     picker stays the main answer.
  2. layouts/fragment.html:5 swaps the pane `innerHTML`. Under that swap R2's caret in the pane
     title and the pane's scroll can't survive, so the change answers need it morphed.
  3. The team and person pages draw an empty pane block (team.html:48, person.html:46).
     Their pane carries `mine=1`, so today `_around` treats it as My Tasks (another hole).
  4. `just_done` and `fresh` are page-wide booleans in check.html and task_row.html. A redraw
     must key them by task id, and section.html has no `added` hook.
- **Gates:**
  - routes/attachments.py is under § Invariants 6 `[human gate]`.
  - Keep any morph-header helper out of `web/http.py`, which is on the gate list. Put it beside
    `_to_list` or the redraw.
