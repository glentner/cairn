# Research 03 — the store key, the expand route, the subtask query, order and rights

Scope: GOAL R3, R5, R6, R7, R9. Code cited on `origin/main` (63cb502) unless a branch is named;
`list-sort` is a PLAN only (no code yet), `rights-before-render` is built (P1, P2).

## Recommendations

1. **Store: no migration.** `expanded` is list state in `view_personal` (list-sort PLAN § "Extension:
   view settings"; its key CHECK guards form only, so `expanded` passes). Not in `VIEW_KEYS`, never
   in `view_default`, kept by "Reset". Value: a JSON array of task ids, sorted, no duplicates.
2. **Route:** `POST /p/{project_id:int}/view/expanded/{task_id:int}`, form `open=1` opens and
   anything else closes (as `done == "1"`, `routes/tasks.py:276`). Task id in the path, so a
   non-number is the router's 404. In `routes/views.py` beside `/view` and `/view/reset`.
3. **One walk statement** for the subtask rows (SQL below), probed: index searches only, one
   statement at any depth. Use `t.id IN (SELECT id FROM kid)`: a plain `JOIN` scans `task`.
4. **Order:** read all values once, then call `ordering.ordered` **once** on all walked subtask
   rows (in id order), then group by `parent_id`. Do not call it per parent (each call can read
   select options).
5. **Rights:** subtask ids join `settle(tasks=…)` (still one `can_edit_many` statement). Row
   controls read `task` on the subtask; "Add subtask…" reads `task` on the parent, which is
   already settled because the parent is drawn. No `editing.py` change.

## 1. The store and the route

**Order of checks** (all 404, same body, before any write):

1. `project_or_404(db.read, me, project_id)` (`routes/projects.py:43-47`): an unseen project.
2. `task = task_or_404(db.read, me, task_id)` (`routes/tasks.py:53-57`): a missing or unseen task.
3. `task["deleted_at"] is not None or tasks.home(db.read, task_id, project_id) is None`
   (`tasks.py:178`) → 404: a trashed task, or a visible task not in this project. `tasks.get`
   is `t.*` (`tasks.py:118-125`), so `deleted_at` is in hand; `task_or_404` alone lets trashed
   tasks through.

Step 3 implies visibility (B8, `visibility.py:28-31`); step 2 keeps the route like every task
route. `open=0` gets the same checks. No editing rule, no activity row (as list-sort's R9).

**The write: one `db.write()`.** Read the own `expanded` row (PK), add or drop the id in Python,
prune, upsert. Pruning keeps only ids that are live tasks with a home in this project:

```sql
SELECT e.value FROM json_each(:ids) e
 WHERE EXISTS (SELECT 1 FROM task t JOIN task_home h ON h.task_id = t.id AND h.project_id = :project
                WHERE t.id = e.value AND t.deleted_at IS NULL)
```

Plan (probed): `SCAN e VIRTUAL TABLE` plus primary-key searches. A one-statement form also
probed fine (`INSERT … SELECT json_group_array(…)` over the old array `UNION SELECT :task WHERE
:open`, same `EXISTS`, `ON CONFLICT … DO UPDATE`) if the PLAN wants one statement per write.
Closing keeps descendants' ids (reopening restores nesting); pruning bounds the array by the
project's live tasks, so no cap.

**`tests/test_editing.py`:** `ALLOWED` (`:694-706`) gains
`("POST", "/p/{project_id:int}/view/expanded/{task_id:int}")` under list-sort's reason, "your
own view of a project". The walk skips it, and R7's own test covers it. `edit_controls`' post
pattern (`:110`) becomes:

```text
"post": r'hx-post="(?!/t/\d+/comments"|/p/\d+/view(?:/reset|/expanded/\d+)?")',
```

This is anchored at the closing quote, so `/view/default` still counts (list-sort deviation row 5).
The chevron must be a `<button>` with `aria-expanded`, never `role="checkbox"` or an `<input>`,
both of which `edit_controls` counts. `test_a_non_editor_reads_plain_text` (`:429`) should
give `stray` a subtask and expand it for its view-only person. The page then carries a
chevron and a subtask row, and still `edit_controls == []`. Coordinate with section-groups'
fold route: one regex family `/p/\d+/view(?:/…)?`.

**R7 test cells:** a private project of another person (404); in a visible project, a task
id that doesn't exist, a task in someone else's private project, a visible task homed only
in another public project, and a trashed task in this project (each 404 with an identical
body). Each comes paired with a 200 for a live task here, plus `PRAGMA data_version`
unchanged after every 404. Two people: one's expansion never shows in the other's list.

## 2. The subtask query

Subtask homes are copies of the parent's. `create` copies them (`tasks.py:209-218`).
`add_home` and `remove_home` carry them to descendants (`:222-258`). Routes and API refuse a
subtask's own home change (`routes/tasks.py:534-535`, `api/write.py:122-123`). Trash and
restore follow `trashed_with` (`:394-424`). There is no reparenting: `parent_id` is written
only by `create` (`:206`). So restricting each walked row to "has a home in this project"
(the `task_home` PK) is exact. The walk can't loop, and `UNION` on the id alone guards it
anyway.

```sql
WITH RECURSIVE
open(id) AS (SELECT value FROM json_each(:expanded)),
kid(id) AS (
    SELECT s.id FROM task s
     WHERE s.parent_id IN (SELECT value FROM json_each(:roots))
       AND s.deleted_at IS NULL AND (:completed OR s.completed_at IS NULL)
       AND EXISTS (SELECT 1 FROM task_home h WHERE h.task_id = s.id AND h.project_id = :project)
    UNION
    SELECT s.id FROM kid JOIN task s ON s.parent_id = kid.id
     WHERE kid.id IN (SELECT id FROM open)
       AND s.deleted_at IS NULL AND (:completed OR s.completed_at IS NULL)
       AND EXISTS (SELECT 1 FROM task_home h WHERE h.task_id = s.id AND h.project_id = :project)
)
-- _ROW_COLUMNS (with list-sort's t.start_date, t.created_at), then:
  FROM task t
  LEFT JOIN user u ON u.id = t.assignee_id
  LEFT JOIN team tm ON tm.id = t.team_id
 WHERE t.id IN (SELECT id FROM kid)
```

- `:roots` is the drawn top-level rows that are in `expanded`, computed in Python from the
  `LIST_QUERY` rows. For the route it is `[task_id]`. `:expanded` is the whole array, so
  nested expansions draw.
- **R5 falls out of the walk.** A completed subtask is not walked when the toggle is off, so
  its subtree is hidden. A hidden completed top row is never a root. A child of a collapsed
  row is never reached. The count still comes from `_ROW_COLUMNS`' own subqueries
  (`tasks.py:37-40`), which ignore the toggle, so it reads done/total. Skip the statement when
  `:roots` is empty.
- **Probe:** an in-memory database built from `001`-`005` plus list-sort's DDL, about 16k
  tasks over two projects, a 31-level chain, and `ANALYZE`. Plan: `SEARCH t USING INTEGER
  PRIMARY KEY`, `SEARCH s USING INDEX task_parent` (`001_initial.sql:140`), `SEARCH h …
  PRIMARY KEY (task_id=? AND project_id=?)`. The only scans are `json_each` and the CTE's own
  queue. No `TEMP B-TREE` (no `ORDER BY`).
  **With `FROM kid JOIN task t ON t.id = kid.id`, SQLite chose `SCAN t` (a full scan of
  `task`) with and without stats.** `CROSS JOIN` or the `IN` form above fixes it. `IN` matches
  `editing._EDITABLE_TASKS` (rights-before-render `editing.py:120-139`).
- Results checked: toggle on/off, a completed middle level (hidden with its child), a trashed
  sibling, the chain fully expanded (30 rows, 0.11 ms) and five levels expanded (5 rows); 200
  expanded parents, 400 rows, 1.3 ms.
- **Against one statement per level:** same index search, but statements grow with the
  deepest expanded chain, so the R1 spy's totals depend on depth. The walk is constant.
- **Deep chains:** the walk is one statement however deep. The limit is the template: a bare
  recursive Jinja include (jinja2 3.1.6, Python 3.14, recursion limit 1000) rendered 500
  levels and raised `RecursionError` at 1000. A chain past a few hundred levels expanded at
  every level would answer 500. Only a script builds such a chain, and the 500 hits that
  person's own list. Options:
  - stop descending in the Python tree assembly at a fixed depth (e.g. 100), which is a
    deviation row against Q1's "every level";
  - render the branch from a flat, depth-tagged list in one loop, with no recursion and no
    cap.
- **EXPLAIN test:** yes, as `tests/test_projects.py:410-430` does for `LIST_QUERY`. With
  `ANALYZE`, 50 parents with subtasks and another project's noise, assert:
  - no step starts with `SCAN` except `SCAN json_each…` and `SCAN kid`;
  - `task_parent` appears;
  - `SEARCH t USING INTEGER PRIMARY KEY` appears;
  - no `TEMP B-TREE`.

  This catches the `JOIN` regression above. Note that EXPLAIN names aliases (`SCAN t`), so a
  `\bSCAN (task|…)\b` regex like `test_editing.py`'s would miss it.

## 3. Values and order

- **Values:** `columns_context` (`routes/projects.py:83-91`) calls `fields.values_of`, which
  runs two statements for any number of ids (`fields.py`, `values_of`). Make it **one** call
  over top-level and subtask ids together, after the walk and before ordering (list-sort's
  order is "read values, order, group"). Same for the route: the parent's walked ids.
- **The view store is read once:** `list_context` should take `expanded` from the same
  `views.effective` read that `ordering.current` makes. Either pass a `View` in, or resolve
  the sort from it. Don't add a second store read.
- **Sort (R6):** the walked rows come back in no fixed order. Sort them by `id`, then call
  `ordering.ordered(conn, subs, sort, columns, values)` once and group by `parent_id`. A stable
  sort followed by grouping keeps each parent's children sorted, with empty values last and
  ties in id order. This is the same trick list-sort uses for sections. One call means at most
  one `fields.options` read for a select sort. Per-parent calls would grow statements with
  expanded parents and fail the R1 spy's totals.
- **Manual sort means `id`, not `created_at`.** The pane orders by `t.id` (`tasks.subtasks`,
  `tasks.py:174`). R6 says "the order the pane lists them in". `created_at` has one-second
  resolution (`001_initial.sql:128`) and tests stamp it (list-sort's fixtures), so it can tie
  or disagree with id.

## 4. Rights

- **The rule already answers per subtask.** `_EDITABLE_TASKS` (rights-before-render
  `editing.py:120-139`) requires each id to be visible and the viewer to be:
  - an admin, or
  - an editor of one of the subtask's own visible homes (copies of the parent's), or
  - the assignee, or on the owning team, of the subtask or of any task above it.

  That is Q4's rule. `project_page` (rbr `routes/projects.py`) settles `tasks=` the drawn row
  ids. Add the walked ids: one `can_edit_many` statement for any N (`http.settle`, rbr
  `http.py`).
- **What gates each control:**
  - The subtask row's title, checkbox and cells read `can_edit(sub.id, "task")`
    (`task_row.html:12`, `check.html:4`, `field_cell.html:6`).
  - "Add subtask…" reads `can_edit(parent.id, "task")`, which `add_subtask` requires
    (`routes/tasks.py:477`). That key is settled because the parent row is drawn.
  - The grip asks `can_edit(project.id, "project")` (`task_row.html:13`). For subtask rows
    write `not task.parent_id and …` first, so it short-circuits. Settle `project` in the route
    anyway (bounded by the page).
- **The expand route** calls `settle(request, tasks=[task_id, *walked ids],
  project=project_id)`. No `fields` (no header is drawn).
- **For R4:** if a subtask's row edit also redraws the parent row, the parent id must join
  `settle_rows` (rbr `routes/tasks.py`, `_changed`; today only for `from=subtask`).
- **R3 matrix cells** (reuse rights-before-render's matrix world, `tests/test_row_html.py`):
  - **Own assignee of a subtask** (not its parent's, not an editor): parent row plain with no
    "Add subtask…"; subtask row with title `<input>`, checkbox and cells. Its own expanded
    children are editable, and its own "Add subtask…" is present.
  - **Sub-subtask held only through the grandparent's team:** a member of that team edits all
    three levels.
  - **Assignee of the middle level only:** top level plain, middle and its children editable,
    the middle's sibling plain.
  - **Project editor and admin:** everything editable.
  - **View-only viewer of a public project:** every row plain, chevrons present, no add row.
- **R3's second sentence needs only tests.** A row edit of a subtask goes through the same
  handlers as the pane:
  - `update_task` → `require_changes` (`routes/tasks.py:261`, `:359-369`);
  - `complete_task` → `editing.require(…, TASK, "whether this task is done")` (`:275`);
  - values → `_task_field` and `require(…, TASK, VALUES)` (`routes/fields.py:330`, `:375`,
    `:393`).

  None branches on `from` or `parent_id` before the check. Test pairs (`from=row` against
  `from=pane`):
  - a 403 with the same sentence and nothing written, for a non-holder;
  - the same activity rows, for a holder.

  The answer differs today: `_changed` sends no row copy for a subtask edited from the pane
  (`in_list`, `:302`), and no parent copy for `from=row` (`:312`). That belongs to R4's
  design.

## 5. R9's measure

Extend rights-before-render's `test_a_list_spends_the_same_statements_for_2_rows_and_40` (rbr
`tests/test_row_rights.py:223-246`):

- **A `"project-expanded"` page:** `more_rows` makes each k a top row with subtasks drawn at
  N=2 and N=40, and the viewer's `expanded` holds every parent. The mix per k:
  - a subtask assigned to the viewer under a parent they can't edit;
  - a sub-subtask held through the grandparent's team;
  - a completed subtask, hidden with the toggle off;
  - one parent with subtasks that is not expanded.

  Assert rights statements are equal and at least 1, and total statements are equal. The
  row-count assertion counts every drawn `id="task-N"`, subtasks included. Add a depth pair
  too: a chain expanded 2 deep against 12 deep, with equal totals.
- **The route:** `POST …/view/expanded/{parent}` with `open=1`, with 2 subtasks against 40
  (some nested and expanded). Same assertions. The writer's statements are constant, so
  totals stay comparable.
- **R2's by-key test** (`test_a_row_reads_answers_settled_before_rendering`) gains two cases:
  - the project page with expansions;
  - the route's answer.

  Use the "own assignee of a subtask" viewer for both, so the add row and the subtask rows
  ask only settled keys. `task_branch.html` is not one of `is_the_panes`' templates, so its
  asks are graded without changing the test.
