# 01 — The store: table, row column, cycle check, history

Research for `task-dependencies` PLAN/TECH. Lab figures are from a scratch database built from
migrations 001–009 plus the DDL below (5,000 tasks, 20 projects, 4,000 dependency rows),
SQLite 3.54.

## Recommendations

0. **Precondition not met.** `list-region-refresh` is planned on its own branch but not on `main`.
   GOAL → Related says the plan stops. Its plan deletes `_around`/`oob_row` (most `tasks.row`
   callers below) and adds `test_a_redraw_spends_the_same_statements_for_20_rows_and_200` (the
   R9 test to extend). This branch is also one commit behind `origin/main` (#21, no migration),
   so `010` is free.
1. **DDL** (`010_dependency.sql`), shaped like `task_home`/`task_person`:
   ```sql
   -- Cairn's schema, version 10: a task can wait on another (task dependencies).
   --
   -- Additive only: one new table and its index; no stored row changes.

   -- "task_id is blocked by blocker_id", stored once; the blocker's "Blocking" list reads it
   -- the other way. Rows outlive the trash (tasks are only soft-deleted), and reads hide a
   -- row while either end is trashed, so a restore brings it back.
   CREATE TABLE dependency (
       task_id    INTEGER NOT NULL REFERENCES task (id),
       blocker_id INTEGER NOT NULL REFERENCES task (id),
       PRIMARY KEY (task_id, blocker_id),
       CHECK (task_id <> blocker_id)
   ) STRICT, WITHOUT ROWID;
   CREATE INDEX dependency_blocker ON dependency (blocker_id);
   ```
   No `ON DELETE` clause: tasks are never hard-deleted. No `added_by`/`added_at`: the activity
   row holds who and when, as for `task_person`. In a WITHOUT ROWID table a secondary index
   already carries the key, so `(blocker_id)` covers `(blocker_id, task_id)` lookups.
2. **Row column:** add the count to `_ROW_COLUMNS`, with the blocker's visibility from
   `visibility.py`, never inline:
   ```sql
   (SELECT count(*) FROM dependency d JOIN task b ON b.id = d.blocker_id
     WHERE d.task_id = t.id AND b.deleted_at IS NULL AND b.completed_at IS NULL
       AND {task_visible("b")}) AS blocker_count
   ```
   The template draws the mark only when `not completed_at and blocker_count`. Every query
   built on `_ROW_COLUMNS` then needs `:me` (§2). In the lab every plan uses only searches.
3. **`task_visible(alias)`** is a safe pure refactor (§3). For the history filter (rec. 5),
   which has an id expression rather than a row alias, take the id expression as the parameter
   instead: `task_visible(task_id: str = "t.id")`, with `TASK_VISIBLE = task_visible("t.id")`.
4. **Cycle check:** run it on the **writer, inside the same `db.write()`** as the insert. Run on
   a reader, two concurrent adds (A←B and B←A) could both pass. Use `UNION`, never `UNION ALL`
   (§4). Order: a self-pair → R3 refusal (don't rely on the CHECK's `IntegrityError`); already
   there → no-op; then the walk; then `INSERT … ON CONFLICT DO NOTHING`, and write the activity
   row only when `rowcount` is 1 (R3: a re-add changes nothing). Removal is a plain
   `DELETE`, as `task_person`'s is (`tasks.py:410`).
5. **History:** field `blocked_by`, before/after the blocker's bare id (`null` on the other side).
   Hide rows whose other task the viewer can't see **in SQL, in `activity.of_task`**, beside its
   existing project filter. Python in `lines()` would cost a statement per row, or a batch. Add a
   `case "blocked_by"` to `history._describe`, with a task-title lookup on `_Names`. Do **not**
   add `blocked_by` to `RESTORABLE`. The restore route then 404s these rows unchanged (§5).
6. **Web liveness:** the web's `task_or_404` lets trashed tasks through (§6). The dependency
   routes must check both ends are live themselves: a trashed or invisible blocker is a 404, as
   `/api/v1` does via `live_task_or_404`.
7. **R9 test:** extend list-region-refresh's 20/200 counter with dependency rows (visible, hidden,
   trashed, completed blockers) and an opened parent, so `BENEATH` is counted. Widen the plan
   tests' scan regexes (§4a), which today can't see a scan of `d` or `b`.

## Evidence

**1. Conventions.** `001_initial.sql:3-9` says every table is STRICT and keyed by INTEGER
PRIMARY KEY, and every FK column has an index. In practice the link tables are composite-key
`WITHOUT ROWID`: `team_member` :82-86, `task_home` :143-149, `task_person` :153-158, and also
`project_field`, `task_value`, `task_value_option`, and `view_*` (008). Only `team_member.team_id`
has `ON DELETE CASCADE` (:83). Tasks are never hard-deleted: no `DELETE FROM task` anywhere in
`src/`, and the trash is `deleted_at`/`trashed_with` (`tasks.py:496-525`, `005_theme_and_trash.sql`).
`migrate.py`: name regex `^\d{3}_[a-z0-9_]+\.sql$` (:22); numbering must be contiguous from 1
(:41-43); a backup runs before migrating a non-empty database (:53-55); each file runs in one
`db.write()` and sets `user_version` (:56-60). A new file needs nothing else. 008's header
misnumbers itself "version 7"; don't copy it. `dependency` is not searched, so no FTS triggers.

**2. Queries on `_ROW_COLUMNS` (`tasks.py:37-48`).**

| Query | `:me` today | Function → callers |
|---|---|---|
| `LIST_QUERY` :54 | no | `for_project(conn, project_id, completed)` :186 → `routes/projects.py:149` (`list_context`), `api/read.py:158`; tests `test_projects.py:84,299,326,383,429`, `test_list_sort.py:809,816`, `test_polish.py:126`, `test_teams.py:176` |
| `BENEATH` :76 | no | `beneath` :193 → `subtask_rows` (`routes/projects.py:110`), called by `list_context` :150 and `branch_context` :211; `test_projects.py:459-465` params |
| `MY_TASKS_OPEN/ALL` :101-136 | yes | `mine` :230 → `routes/mine.py:57`, `api/read.py:202` |
| `TEAM_TASKS`, `ASSIGNED_TASKS` :150-170 | yes | `for_team` → `routes/teams.py:36`; `for_assignee` → `routes/people.py:27` |
| `row()` :252-259 | no (positional `?`) | `routes/tasks.py:278, 340, 403, 408, 412, 419, 652, 715, 756`; `routes/projects.py:210` |

Cost: `for_project`, `beneath`/`subtask_rows` and `row` gain a viewer argument. Every web
caller already has `me`. That is about 12 source call sites and about 10 test call sites, plus
the plan tests' params. sqlite3 ignores extra keys in a named-parameter dict, but a missing
`:me` raises `ProgrammingError`, so a missed caller fails loudly.
`api/read.py:158/202` then pays for a column it must not emit (GOAL non-goal). The API
shapes its fields explicitly, so nothing leaks, but don't add the field to `schemas.Task`.
Not on `_ROW_COLUMNS`: `_DETAIL` (:172) behind `get`, `get_many` and `subtasks` (:262-277).
The pane's own count can come from its Blocked-by list. The pane's **subtask lines** (R6) come
from `subtasks()` and, out of band, from `tasks.get` (`routes/tasks.py:640-648`, `subtask.html`).
Either add the same column there (`subtasks()` gains the viewer; callers `routes/tasks.py:103`
and `api/shape.py:150`), or let the complete POST count once and answer with the confirm. The
person page and the team page both draw `components/task_row.html` from `_open_tasks` rows
(`people/person.html:36`, `teams/team.html:38`). So the person page gets the mark too, and is one
of `test_row_rights.py`'s four `PAGES`.

**3. `TASK_VISIBLE`** (`visibility.py:28-31`) users, all with alias `t`: `tasks.py:128,146,163`;
`search.py:223,257,355`; `editing.py:131`; `tests/test_projects.py:435`. With the default
argument the string is unchanged, so no caller changes. `project_visible(alias)` (:19) is the
precedent. Nesting the fragment's inner aliases `vh`/`vp` again inside the count subquery works:
the lab's My Tasks plan holds both, each in its own scope.

**4a. Plans** (with `ANALYZE`, without, and with an empty `dependency` + `ANALYZE`, as the repo's
tests seed none): identical in all three. The added subquery is always `SEARCH d USING PRIMARY
KEY (task_id=?)`, `SEARCH b USING INTEGER PRIMARY KEY`, `SEARCH vh USING PRIMARY KEY`,
`SEARCH vp USING INTEGER PRIMARY KEY`. The only scans are the existing ones: `SCAN mine`, and
`SCAN kid`/`json_each` in `BENEATH`. `LIST_QUERY` still uses `task_home_project` with no
temp B-tree. Cost: list of 250 rows 0.69 → 0.87 ms; My Tasks (all) of 667 rows
2.91 → 3.52 ms. What the tests check:
- `test_projects.py:419-436`: any `SCAN` in `LIST_QUERY` fails; it must use `task_home_project`
  and have no `TEMP B-TREE`; the `TASK_VISIBLE` check has no scan.
- `test_projects.py:440-472` (`BENEATH`, with and without statistics): only `SCAN kid` and
  `SCAN json_each` are allowed; it needs `task_parent` and `SEARCH t USING INTEGER PRIMARY KEY`,
  and no temp B-tree.
- `test_teams.py:445-470` (My Tasks) fails only on `SCAN (a|k|t|pt|task)\b`.
  `test_people.py:150-161` and `test_polish.py:85-97` fail only on `SCAN (t|pt|task)\b`. **None
  of these three would catch a scan of `d` or `b`.**

**4b. Cycle check.** Adding "`:task` is blocked by `:blocker`" closes a cycle iff `:task` is
already among what `:blocker` waits on. The walk ignores trash and visibility:
```sql
WITH RECURSIVE up(id) AS (
    SELECT :blocker
    UNION
    SELECT d.blocker_id FROM dependency d JOIN up ON d.task_id = up.id
)
SELECT 1 FROM up WHERE id = :task LIMIT 1
```
Plan: co-routine, `SEARCH d USING PRIMARY KEY (task_id=?)`. The `LIMIT 1` stops early when a
cycle is found.

| Graph | Ask | Answer | Time |
|---|---|---|---|
| 1,000-long chain | closes, at the far end | refused | 0.34 ms |
| 1,000-long chain | a new task, walks all 1,000 | allowed | 0.33 ms |
| Fan: one task blocked by 2,000 | closes | refused | 0.33 ms |
| Fan: one task blocked by 2,000 | no cycle | allowed | 0.72 ms |
| Lattice: 20 layers × 10, 1,900 edges, 10¹⁹ paths | walks all | allowed | 0.21 ms |
| Lattice | `UNION ALL` instead | interrupted at 0.5 s | — |
| Random DAG, 20,000 edges | walks all | allowed | 0.76 ms |
| Graph already holding a cycle | — | terminates | — |

Adding `WHERE up.id <> :task` to the recursive step gained nothing. Because the walk ignores
trash, a path through a trashed or hidden task refuses too. R3 names only the two chosen tasks,
so that is consistent; GOAL accepts the one bit it reveals.

**5. Activity.** `record` skips equal before/after (`activity.py:58`). `of_task` (:159-170) is the
only reader of a task's history; `/api/v1` and the MCP expose none. Its `project_id` filter
doesn't apply: dependency rows have `project_id` NULL, so `of_project` (:177) never shows them.
The clause, verified in the lab (a private blocker's row is shown to its owner only; plan
`activity_target` then PK lookups):
```sql
AND (a.field <> 'blocked_by' OR EXISTS (SELECT 1 FROM task_home vh JOIN project vp
     ON vp.id = vh.project_id
     WHERE vh.task_id = coalesce(json_extract(a.after, '$'), json_extract(a.before, '$'))
       AND (vp.visibility = 'public' OR vp.owner_id = :me)))
```
Write it as `task_visible(...)` over that expression. `history._describe` returns None for an
unknown field (:166), so rows stay hidden until labelled. `restore_value`
(`routes/tasks.py:893-915`) 404s unless the line is shown and `history.restorable(field)`
(`history.py:107`: `RESTORABLE` or `field:*`). `put_back` (:220-244) would raise on it anyway.

**6. Trash at the door.** `task_or_404` (`routes/tasks.py:69-73`) checks existence and
visibility only. A trashed task opens in the pane with a Restore notice
(`task_detail.html:45-50`), and `editing.py` never reads `deleted_at`. `/api/v1` uses
`live_task_or_404` (`api/read.py:26-30`): trashed means 404 for every read and write
(`write.py:449,458,476,492,523`) and the MCP (`mcp.py:592,605`).

**7. Statement counter** (`tests/test_row_rights.py:120-145`). A trace callback on the writer
and every open reader, with `cairn.db.connect` patched so readers opened later are traced too.
It records every statement, and whether `editing.py` was on the stack.
`test_a_list_spends_the_same_statements_for_2_rows_and_40` (:229-251) runs over `PAGES`
(:220-225: project, team, mine, person). It asserts that (rights statements, all statements)
are equal at 2 and 40 rows, after one unmeasured warm-up GET. The project case opens no rows,
so `BENEATH` isn't counted, and no case has dependencies. The 20/200 test R9 names belongs to
list-region-refresh's TECH (not yet built).
