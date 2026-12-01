# Research 01 — The batched form of the rule (`cairn.db.editing`)

Scope: how `can_edit` answers a set of targets in a constant number of statements, with answers
equal to today's. Evidence is from the code and a throwaway probe (a migrated copy of the schema,
seeded with 8 people incl. 2 admins, 4 teams, 10 public/private projects, user and team editors,
~250 tasks with 1–3 homes, subtasks to depth 3 with copied homes, ~10% trashed).

## 1. Actions the list pages need

- **Each row:** `task` only. `components/task_row.html:12` (title), `components/check.html:4`
  (checkbox, same id) and `components/field_cell.html:6` / `field_value.html:8` (cells, same
  `task_id`) all ask `can_edit(task.id, "task")`.
- **Once per page:** `project` (`projects/list.html:14`, and `task_row.html:13` for the grip,
  same `project.id`; on team and My Tasks pages `project` is undefined, so rows ask only `task`),
  and `field` once per column (`projects/list.html:66`).
- Nothing else on a row asks. `check.html` and `field_cell.html` are shared with the pane
  (`subtask.html:3`, `task_fields.html:7`), which keeps asking during render under Q1 (A), so
  whatever the templates read must still work for those callers.

So the batch must support `task` over an arbitrary id set; `project` is one id and `field` is a
handful bounded by columns, not rows.

## 2. SQL shape for `Action.TASK` over many ids

One statement, built from the existing fragments (`TASK_VISIBLE`, `_EDITS`), ids passed as one
JSON parameter. It returns the ids the viewer may edit; everything absent is `False`.

```sql
WITH RECURSIVE
ids(id) AS (SELECT DISTINCT value FROM json_each(:ids)),
up(root, parent_id, assignee_id, team_id) AS (
    SELECT t.id, t.parent_id, t.assignee_id, t.team_id FROM task t
     WHERE t.id IN (SELECT id FROM ids)
    UNION ALL
    SELECT up.root, t.parent_id, t.assignee_id, t.team_id FROM task t JOIN up ON t.id = up.parent_id
)
SELECT t.id FROM task t
 WHERE t.id IN (SELECT id FROM ids)
   AND {TASK_VISIBLE}
   AND (:admin
        OR EXISTS (SELECT 1 FROM task_home h JOIN project p ON p.id = h.project_id
                    WHERE h.task_id = t.id AND {_EDITS})
        OR t.id IN (SELECT up.root FROM up
                     WHERE up.assignee_id = :me
                        OR up.team_id IN (SELECT tm.team_id FROM team_member tm
                                           WHERE tm.user_id = :me)))
```

`_HOLDS` becomes the `up` CTE carrying a `root` column, so one materialised walk serves every id;
the holder test is a non-correlated `IN`, computed once.

**Passing ids — `json_each(:ids)` recommended.**

- `json_each`: one fixed SQL text (one prepared statement, one plan the index test can check),
  and it is the established idiom here (`visibility.visible_homes_of`, `tasks.py:167`,
  `fields.py:387`, `sections.py:26`).
- `IN (?,?,…)`: SQL text changes with N (statement-cache misses, no fixed text to test); the
  limit is not the issue (SQLite 3.53.1 here, `SQLITE_LIMIT_VARIABLE_NUMBER` = 32766).
- Temp table: **refused**. On a reader connection (`PRAGMA query_only = ON`,
  `src/cairn/db/__init__.py:45`) `CREATE TEMP TABLE` raises `OperationalError: attempt to write a
  readonly database`. Ruled out.

**Statement count (probe, `set_trace_callback`):** the batch spends **1** statement for N = 2 and
N = 40 (0 if the id set is empty and the function returns early). Today's per-row path spent 2
and 76 for the same rows (1–3 per row). 40 rows: 0.09 ms batched vs 0.32 ms per row.

**Per action, regardless of N:** `task` 1; `project` 1 (today's query, unchanged); `field` 1–3
per column (today's query, unchanged). A page therefore spends 1 + 1 + (≤3 × columns).

## 3. One implementation, not two

**Recommend: the single-target `TASK` answer becomes a batch of one** (`target in
can_edit_many(conn, user, [target], TASK)`), so equality with the batch holds by construction
and R3 needs no separate proof for `task`.

- **Probe:** with `can_edit`'s `TASK` branch swapped for the batch of one, `tests/test_editing.py`
  (18 tests) and the whole non-browser suite pass unchanged.
- **`editing.require` on routes:** keeps calling `can_edit` through the module global, so the
  `watching` spy in `test_every_write_route_asks_can_edit` still sees every route (R6). Do **not**
  make `require` call the batch function directly: the spy patches `editing.can_edit` only. A
  route's `task` check drops from 1–3 statements to 1.
- **`test_editing_queries_use_indexes`:** `_HOLDS` (only `TASK` uses it) is replaced by the
  batched query; the test's tuple swaps `_HOLDS` for it and adds an `ids` key to its params (extra
  named params are ignored by sqlite3, so one dict serves all three queries). Probe plan: every
  `task`, `task_home`, `project`, `project_editor`, `team_member` access is a `SEARCH` on a
  primary key or index; the only `SCAN`s are of `json_each`, `ids` and `up` (CTE tables), which
  the test's regex (`SCAN (task|project|project_editor|task_home)`) allows. With the batch of one
  patched in, the existing test passed as is.
- **Two implementations side by side** would leave `_HOLDS` and a second, differently shaped
  query to drift, and R3 would rest on a property test alone. If the plan prefers it anyway, the
  probe's exhaustive comparison (every person × every task) is the test to keep.
- `ASSIGN`, `RESTORE`, `TRASH` keep `_EDITS_A_HOME` / `_HOME_NOT_EDITED` unchanged; no row asks
  them.

## 4. Edge cases (R3)

Probe: every person × every task (plus a missing id and duplicates), 4 seeds, ~2,000 pairs each:
**0 mismatches** between the batch and `editing.can_edit`; batch-of-one also 0 mismatches.

- **Subtasks, multi-level:** `up` walks from each root to the top; any assignee or team on the
  way counts, as `_HOLDS` does. Subtasks carry copies of their parent's homes (`tasks.py:7`), so
  visibility and the home-editor test read their own `task_home` rows, as today.
- **Several homes, some invisible:** `_EDITS` includes `project_visible('p')`, so an invisible
  home never makes someone an editor; visibility needs only one visible home.
- **Private projects / can't see:** `TASK_VISIBLE` gates everything, admins included (an admin
  doesn't see another's private project, so can't edit a task homed only there).
- **Admins:** `:admin` short-circuits after visibility, as `user.is_admin or …` does.
- **Trashed tasks:** `task.deleted_at` exists, but neither `can_see_task` nor `can_edit` filters
  it. The batch must not either, or R3 breaks for a trashed id.
- **Duplicates:** `SELECT DISTINCT` plus set semantics. **Empty set:** return early, no
  statement. **Missing ids:** absent from the result, so `False`, as today.
- **Id types:** coerce to `int` before `json.dumps`; a string id (`"5"`) silently matches nothing
  (probe). Bind `:admin` as `int(user.is_admin)` as `can_edit` does.
- **Parent cycles:** `UNION ALL` loops forever on a cycle, exactly as today's `_HOLDS`; the schema
  never makes one. Not a regression; `UNION` would make it terminate at no cost if wanted.

## 5. `FIELD` for the columns

Not worth a batched SQL form. Columns are bounded by the project, not by rows, so R1 holds with
one `can_edit(field_id, FIELD)` per column; R2 only needs the handler to ask before render. A
`can_edit_many` that loops the single rule for non-`TASK` actions gives one call site with no
second rule. Revisit only if a page ever shows rows from many projects with their columns.

## 6. Extension point

```text
editing.can_edit_many(conn, user, targets: Iterable[int], action: Action | str) -> frozenset[int]
    The targets `user` may change by `action`; argument order mirrors can_edit.
    TASK: one statement for any number of ids (top-level and subtasks mixed).
    Other actions: the single rule per target (constant per page).
editing.can_edit(conn, user, target, action) -> bool
    TASK: target in can_edit_many(conn, user, [target], TASK); others unchanged.
```

Later cycles add rows by adding ids to the `targets` the handler passes (subtask ids under
expanded parents, a group's rows). The handler turns the result into `{(action, id): bool}`. That
is the key shape of the request cache today (`request.scope["cairn.can_edit"]`, `http.py:189`;
`Action` is a `StrEnum`, so `("task", 5)` and `(Action.TASK, 5)` hash alike). How templates read
it is research topic 02's call.

## Risks

- `editing.py` and `http.py` are on the high-blast-radius list: a human gate on any CONFIRMED
  finding there.
- Adding a `deleted_at` filter, or dropping visibility-before-admin, would silently change
  answers. Keep an exhaustive equivalence test (person × task, with subtasks, multi-home,
  private, admin, trashed) beside the index test.
