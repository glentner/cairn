# 01 — The store and the count: the `milestone` column, and blockers as done/total

Research for `milestones` PLAN/TECH. Code read on `origin/main` (0b5510a). Lab: a scratch
database built from `origin/main`'s migrations 001–009, plus `010_dependency.sql` as
`task-dependencies` PLAN § 2 defines it, plus the `011` below. SQLite 3.53.1, Python 3.14.
Scale figures use 5,000 tasks, 4,000 dependency rows, after `ANALYZE`.

## Recommendations

0. **Precondition not met.** Neither `list-region-refresh` (no `redraw` in `src/cairn/web/`)
   nor `task-dependencies` (no `dependency` in `src/`) is on `origin/main`. Both are only on
   their branches. GOAL → Related says the plan stops and says so. Everything below is planned
   against their signed-off designs.
1. **Migration `011_milestone.sql`**, numbered after `task-dependencies`' `010`:
   ```sql
   -- Cairn's schema, version 11: a task can be a milestone.
   --
   -- Additive only: one new column; no stored row changes.

   -- A milestone is a task that marks the end of a stretch of work; its work is what it is
   -- blocked by (`dependency`). 1 marks it, 0 (every task stored before) doesn't.
   ALTER TABLE task ADD COLUMN milestone INTEGER NOT NULL DEFAULT 0 CHECK (milestone IN (0, 1));
   ```
   `migrate.py` needs nothing else. It finds `NNN_name.sql` files (`migrate.py:22`), requires
   numbers contiguous from 1 (`:39-41`), backs up a database that holds data (`:55-56`), and
   runs each file in one `db.write()` before setting `user_version` (`:58-62`). The form follows
   precedent: `005_theme_and_trash.sql:7-8` (`ADD COLUMN … NOT NULL DEFAULT … CHECK`) and
   `001_initial.sql:19-20` (booleans `INTEGER … CHECK (x IN (0, 1))`). Add no index: nothing
   filters or sorts by milestone (non-goals).
2. **Reading the column costs zero statements.** Add `t.milestone` to `_ROW_COLUMNS` and nothing
   else. `_DETAIL` is `SELECT t.*` (`tasks.py:172-179`), so it already carries the column.
3. **The count is one statement**, `dependencies.blockers(conn, me, task_ids) ->
   dict[int, Blockers]`. `Blockers` is a `NamedTuple(done, total)` with an `open` property
   (`total - done`). It replaces `open_blockers` in `task-dependencies`' design (rec. 4). The SQL
   and the plan are in § 3.
4. **Name it `blockers`.** Ideally `task-dependencies` builds it under that name and shape from
   the start (its PLAN already says "Milestones widens this same statement to done/total").
   Then nothing gets renamed.

## Evidence

**1. The column, measured.** The ALTER ran over 12 stored rows: all came out `milestone = 0`;
`pragma_table_xinfo` gives `INTEGER, notnull 1, default '0'`; `task` stays STRICT. The CHECK
holds on UPDATE and INSERT:

| value written | result |
|---|---|
| `2`, `-1`, INSERT `7` | `CHECK constraint failed: milestone IN (0, 1)` |
| `'yes'`, `0.5` | STRICT: `cannot store TEXT/REAL value in INTEGER column` |
| `None` | `NOT NULL constraint failed` |
| `True`, `'1'`, `1.0`, `0` | accepted, stored as integer 1/1/1/0 |

STRICT turns a lossless `'1'` into 1, so `tasks.clean` (`tasks.py:426`) should still normalise
to an int 0/1 itself (e.g. via `http.checked`), not rely on the column.

**FTS.** `task_fts_au` (`009_search.sql:62-64`) fires only `WHEN old.id IS NOT new.id OR
old.title IS NOT new.title OR old.notes IS NOT new.notes`. Measured: `UPDATE task SET milestone =
1, updated_at = …` changed 1 row in total (`total_changes` delta 1) and left `task_fts_data`
unchanged (14 blocks, 318 bytes). A title edit, for contrast, changed 9 rows and added a block.
FTS5 `integrity-check` (`rank = 1`), `PRAGMA integrity_check` and `quick_check` all return ok,
and `foreign_key_check` is empty. § Invariants 3 holds: this is a plain UPDATE, never a REPLACE.

**Writing it.** `tasks.update` builds `UPDATE task SET {name} = :{name}` from what `clean`
returns (`tasks.py:468-486`). `activity.task_edits` logs each stored key against the `tasks.get`
row from before (`activity.py:100-109`). So adding `milestone` to `clean` gets R5's activity row
in the same transaction with no new write code. Rights, history labels and the API are other
briefs.

**2. Where rows are read.** One edit, to `_ROW_COLUMNS` (`tasks.py:37-48`), covers every query
behind a drawn row:

| Query | Draws |
|---|---|
| `LIST_QUERY` `tasks.py:54` (`for_project`) | a project's list; also `api/read.py:158` |
| `BENEATH` `:76` (`beneath`, via `routes/projects.py:110`) | subtask rows under open rows |
| `MY_TASKS_OPEN/ALL` `:135-136` (`mine`) | My Tasks (`routes/mine.py:57`); `api/read.py:202` |
| `TEAM_TASKS` `:169`, `ASSIGNED_TASKS` `:170` | team page (`routes/teams.py:36`), person page (`routes/people.py:27`) |
| `row()` `:252` | single-row redraws (`routes/tasks.py:278,340,403-419,652,715,756`; `routes/projects.py:211`) |

These already get it through `_DETAIL`'s `t.*`:

- `get` (`:262`): the pane, the parent, and an out-of-band subtask line (`routes/tasks.py:640,648`).
- `subtasks` (`:274`): the pane's subtask lines (`routes/tasks.py:103`).
- `get_many` (`:266`): `shape.task_list` (`api/shape.py:109`), which every API list goes
  through, because `read.py` passes it only ids.

`shape.task` (`api/shape.py:53-95`) names its fields one by one, so R6 adds
`milestone=bool(row["milestone"])` there and to `schemas.Subtask` if wanted. It needs no new
read. No other `SELECT … FROM task t` draws a row; `search.py:353` names tasks only, a non-goal.
In the lab, `LIST_QUERY`'s plan with the column is unchanged: `SEARCH h USING COVERING INDEX
task_home_project`, then a PK lookup.

**3. The count.** The proposed SQL:
```sql
SELECT d.task_id AS id, count(*) AS total, count(t.completed_at) AS done
  FROM dependency d
  JOIN task s ON s.id = d.task_id
  JOIN task t ON t.id = d.blocker_id
 WHERE d.task_id IN (SELECT value FROM json_each(:tasks))
   AND s.deleted_at IS NULL
   AND t.deleted_at IS NULL AND {TASK_VISIBLE}
 GROUP BY d.task_id
```
`TASK_VISIBLE` (`visibility.py:28-31`) is spliced in as it stands: an `EXISTS` over
`task_home vh JOIN project vp` on `vh.task_id = t.id`, with the one parameter `:me`. The other
end is named `t` so it fits. `count(t.completed_at)` counts the done blockers, since `count(col)`
skips NULLs. The pair matches `_ROW_COLUMNS`' `subtask_done` / `subtask_count` wording. Python
fills in zeros, as `visibility.visible_homes_of` does (`visibility.py:72-87`):
```python
class Blockers(NamedTuple):
    done: int = 0
    total: int = 0

    @property
    def open(self) -> int:
        return self.total - self.done


def blockers(conn, me, task_ids) -> dict[int, Blockers]:
    answer = dict.fromkeys(task_ids, Blockers())
    for r in conn.execute(SQL, {"tasks": json.dumps(list(answer)), "me": me}):
        answer[r["id"]] = Blockers(r["done"], r["total"])
    return answer
```
**Measured on seeded cases.** A milestone has blockers that are open/visible, done/visible,
trashed, open/hidden (a private project another user owns), done/hidden, done in the viewer's
own private project, and visible through a second, public home. The owner of the private
project sees `(done 2, total 4)`. The other user sees `(2, 5)`. A trashed subject, a task whose
only blockers are hidden or trashed, a blocker itself, and an id that doesn't exist all answer
`(0, 0)`. Over 200 random ids at scale, the answer equals a naive per-id count.

**Plan:** `SEARCH d USING PRIMARY KEY (task_id=?)`, `LIST SUBQUERY` over `SCAN json_each`,
`SEARCH t`/`SEARCH s USING INTEGER PRIMARY KEY`, `SEARCH vh USING PRIMARY KEY`, `SEARCH vp`. It
has no scan of `task` or `dependency` and no temp B-tree. The plan is the same with no
statistics, with `ANALYZE`, and with an empty `dependency` plus `ANALYZE` (the tests seed none).

**Speed:** 20 ids take 0.03 ms; 200 ids take 0.19 ms.

**Rejected form:** `FROM json_each(:tasks) a JOIN task s … GROUP BY …`. It counts a repeated id
twice (the ask `[10, 10]` gave `(4, 8)`), and it needs `USE TEMP B-TREE FOR GROUP BY` whatever
the key. The `IN (SELECT value FROM json_each…)` form removes duplicates, and its rows come out
in `d`'s key order, so no sort is needed.

**How each consumer reads it, with no second statement:**

- The blocked mark (`task-dependencies` R5) shows when `not task.milestone and not
  task.completed_at and b.open`.
- The milestone count (R3) shows when `task.milestone and b.total`, and reads `b.done/b.total`.
- The confirm (R6/R4) fires on `b.open`.

Write `{% set b = blockers(task.id) %}` once per row. **A completed milestone keeps its count:**
R3's "WHILE it has at least one blocker the viewer can see" doesn't depend on the milestone's
own completion, unlike the blocked mark. The GOAL's evidence screenshot (one open milestone with
a count, one completed) should show it on both. The statement ignores the subject's completion
and drops only a trashed subject.

**4. Naming.** `open_blockers` returning two numbers misnames them. `blockers(id)` → `Blockers(done,
total, .open)` is one rule with one settled answer, and the mark, the confirm and the count each
read the field they need. Considered and rejected:

- Two functions or two globals: two statements, or one answer stored twice.
- `(open, total)`: the count would then compute done in the template.

If `task-dependencies` ships `open_blockers` first, renaming it touches:

- `dependencies.py`;
- the line in `http.settle`;
- the global's registration in `web/__init__.py`;
- `task_row.html`'s mark;
- `components/blocked_confirm.html`;
- `test_row_rights.py`'s unsettled-ask watch;
- that cycle's store, marks and plan tests (its TECH has 3 call-site lines);
- `docs/architecture.md`;
- AGENTS.md § 2.

That is about 10 mechanical sites. Amending its PLAN/TECH before it is built costs nothing.

**5. R7.** The diamond rides on the row query, so it costs zero statements. The count is the one
`blockers` statement inside `http.settle`, which `task-dependencies` already planned as one per
page. Its rows arrive in `d`'s primary-key order, so no step grows with rows. The pane stays on
the one-id path (§ Invariants 2's known limitation). It is not a list, so R7 doesn't apply, and
its count and confirm share one answer. These tests would hold it:

- `test_a_list_spends_the_same_statements_for_2_rows_and_40` (`tests/test_row_rights.py:228-251`,
  `PAGES` :220).
- `test_a_row_reads_answers_settled_before_rendering` (:286). Its unsettled-ask watch,
  extended by `task-dependencies` to the global, catches a fragment that reads per row.
- `list-region-refresh`'s planned `test_a_redraw_spends_the_same_statements_for_20_rows_and_200`
  `[project|team|mine|person]`.

Seed milestones with blockers (visible, hidden, trashed, done) and an open parent in those
tests, so `BENEATH`'s rows are counted too.

## Risks

- **Landing order sets the number.** `available()` refuses gaps and repeats, so `011` before
  `010` fails loudly at startup and in tests. That is safe, but the plan must rebase onto the
  landed `010`.
- **Duplicate ids:** use the `IN` form. If the `json_each` join form comes back, add `dict.fromkeys`.
- **Plan-test regexes** in `test_people.py`/`test_polish.py`/`test_teams.py` can't see a scan of
  `d` (`task-dependencies` research 01 § 4a). `blockers`' own EXPLAIN test should fail on any
  `SCAN` other than `json_each`, and on `TEMP B-TREE`.
- **Subtask lines in a parent's pane:** R2 gives them the diamond. Whether R3's count shows there
  ("row" or "pane") is a reading for the plan. Either way it is the one-id path, outside R7.
