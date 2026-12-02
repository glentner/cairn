# Research 02 — write paths, keeping the index current (R6, R7, Q6 cost)

Scope: every write that changes searchable words or a query-time filter; whether row-level
triggers on the base tables catch all of them; the cost to a task save; the tests. FTS5 table
and tokenizer details are research 01's.

## 1. Every write of a searchable column

All of them go through `cairn.db.*` functions; no route, CLI command or fixture writes these
columns with its own SQL. `cli/fixtures.py` calls the same functions inside one `db.write()`.

| Column(s) | Statement (file:function) | Reached from |
|---|---|---|
| `task.title` INSERT | `db/tasks.py:create` (`INSERT INTO task (title, created_by, parent_id)`) | web `/p/{id}/tasks`, `/inbox/tasks`, `/t/{id}/subtasks`; API `POST /projects/{id}/tasks`; MCP `create_task`; fixtures |
| `task.title`, `task.notes` UPDATE | `db/tasks.py:update`, one dynamic `UPDATE task SET {sets}, updated_at` listing only the given fields | web `POST /t/{id}` (`routes/tasks.py:update_task`), `POST /t/{id}/notes` (`save_notes`); API `PATCH /tasks/{id}` and create-with-notes (`api/write.py:change_task`, `add_task` = create then update); MCP `create_task`, `update_task`; history restore `web/history.py:put_back` (web `POST /t/{id}/history/{aid}/restore` only) |
| `project.name` | `db/projects.py:create`, `update` (always SETs name, icon, colour, visibility) | web `POST /projects`, `POST /p/{id}`; API `PATCH /projects/{id}` (`api/write.py:change_project`); `users.create` makes an Inbox |
| `user.username/display_name/email` | `db/users.py:create` only | web join (`routes/auth.py`), fixtures. **No path renames a person today**; R6's "a person's names" has no writer yet, the UPDATE trigger is insurance |
| `team.name/description` | `db/teams.py:create`, `update` (always SETs both) | web admin `POST /admin/teams`, `/admin/teams/{id}` only; fixtures |
| `comment.body` | `db/comments.py:add` (INSERT), `edit` (`… WHERE body IS NOT ?1`, a no-op edit writes nothing) | add: web, API `POST /tasks/{id}/comments`, MCP `add_comment`; edit: web `POST /c/{id}`, API `PATCH /comments/{id}` (no MCP tool) |

**Hard deletes:** none. `grep DELETE FROM` in `src/` hits only `section`, `task_home`,
`task_person`, `team_member`, `project_field`, `task_value*`, `blob`, `door`, `project_editor`.
Task trash, comment delete and attachment trash are soft; nothing deletes a team (its
`team_member` cascade is never exercised), project or user. Add DELETE triggers anyway: cheap,
and a future purge stays correct.

**Statements a row trigger would miss:** none in `src/`. No `executescript`, no
`INSERT OR REPLACE`/`REPLACE INTO`, no `UPDATE … FROM` on these tables; every `ON CONFLICT` is
on a link table. Migrations go through `migrate._statements` + `conn.execute`, not
`executescript`. Hazards to state as rules in TECH.md:

- **`REPLACE` desyncs the index.** `recursive_triggers` is off (not in `db.PRAGMAS`), so a
  REPLACE's implicit delete fires no DELETE trigger. Verified in a probe: an external-content
  table fails `integrity-check` after `REPLACE INTO t`. Never REPLACE into the five tables.
- **A future table rebuild** (the 12-step ALTER: new table, copy, DROP, RENAME) drops the
  table's triggers. Any such migration must recreate them and `'rebuild'` the index.
- **Rowids are stable.** All five tables key on `id INTEGER PRIMARY KEY`, so `VACUUM` and
  `VACUUM INTO` (the backup) keep rowids; `content_rowid='id'` stays valid.

## 2. Query-time filters (R6 items not in the index)

| Change | Column(s) the query reads | Writer → surfaces |
|---|---|---|
| Disabled | `user.disabled` | `users.set_disabled` ← web `POST /admin/users/{id}` only |
| Trash / restore | `task.deleted_at` (+ `trashed_with`, bookkeeping only) | `tasks.trash`/`restore` ← web `/t/{id}/trash`, `/restore` only (no API, no MCP) |
| Comment delete | `comment.deleted_at` | `comments.delete` ← web `/c/{id}/delete`, API `DELETE /comments/{id}` |
| Homes | `task_home(task_id, project_id)` | `tasks.add_home`/`remove_home` ← web `/t/{id}/homes`, `…/remove`; API `POST /tasks/{id}/homes`, `DELETE /tasks/{id}/homes/{pid}`. `move`/`move_to_end` change only section/position |
| Project visibility | `project.visibility`, `project.owner_id` | `projects.update` ← web `POST /p/{id}`, API `PATCH /projects/{id}` |
| Archive | `project.archived_at` | `projects.archive`/`unarchive` ← web `/p/{id}/archive`, `/unarchive`, API `PATCH` `archived` |
| Completion | `task.completed_at` | `tasks.set_done` ← web `/t/{id}/complete`, API `PATCH completed`, MCP `complete_task`/`update_task`, history restore of `completed` |

**Subtasks carry their own homes.** `tasks.create` with a parent copies the parent's
`task_home` rows; `add_home`/`remove_home` cascade to `descendants`. So
`visibility.TASK_VISIBLE` applies to a subtask row directly, no parent walk.
**Trash marks each subtask:** `tasks.trash` sets `deleted_at` on every live descendant
(`trashed_with` = the parent), so `t.deleted_at IS NULL` suffices for subtasks too.
**Comments (R4):** the comment query must join `comment c JOIN task t ON t.id = c.task_id`
and require `c.deleted_at IS NULL AND t.deleted_at IS NULL AND {TASK_VISIBLE}`;
`TASK_VISIBLE` itself ignores trash.

## 3. Triggers

No triggers exist today (`grep TRIGGER` in migrations: none). Per kind, in `007_search.sql`:
`AFTER INSERT` (insert NEW), `AFTER DELETE` (`'delete'` with OLD), and

```sql
CREATE TRIGGER task_fts_au AFTER UPDATE OF title, notes ON task
  WHEN old.title IS NOT new.title OR old.notes IS NOT new.notes BEGIN
  INSERT INTO task_fts (task_fts, rowid, title, notes) VALUES ('delete', old.id, old.title, old.notes);
  INSERT INTO task_fts (rowid, title, notes) VALUES (new.id, new.title, new.notes);
END;
```

`OF` keeps completion, trash, dates, assignee and `updated_at`-only writes trigger-free (probe:
completion cost unchanged). The `WHEN` matters because several writers re-SET unchanged text:
`projects.update` always SETs `name` (a visibility or colour change), `teams.update` always SETs
name and description, and the web `POST /t/{id}` form can resend an unchanged title. `OF` cannot
be bypassed: every title/notes write is the one `tasks.update` statement. Users:
`UPDATE OF username, display_name, email`; `set_disabled/admin/theme/password` don't list them.
`migrate._statements` splits `CREATE TRIGGER … BEGIN … END;` correctly (probe: CREATE VIRTUAL
TABLE + `'rebuild'` + 3 triggers → 5 statements, applied in one transaction).

## 4. Cost to a task save (Q6)

Probe: migrations 001–006 applied through `migrate._statements`, Cairn's `db.connect` pragmas
(WAL, `synchronous=NORMAL`), 200 users, 300 projects, 25k tasks (~40-char title, ~300-char
notes, one home each), 100k comments; task FTS external-content, `unicode61
remove_diacritics 2`; 1000 random single-row UPDATEs, each its own `BEGIN IMMEDIATE…COMMIT`,
two rounds (stable). Laptop, SQLite 3.53.1, Python 3.14.6. SQL only, not the HTTP request.

| Per save (µs) | no index | FTS, no prefix | FTS, `prefix='1 2 3'` |
|---|---|---|---|
| title: median / p95 / mean | 11 / 14 / 20 | 76 / 250 / 160–260 | 163 / 580 / 425 |
| notes: median / p95 / mean | 11 / 13 / 20 | 83 / 360 / 175–230 | 183 / 790 / 420 |
| completion (trigger skipped) | 22 / 67 / 60 | 22 / 72 / 60 | 22 / 72 / 64 |
| `'rebuild'` backfill, 25k tasks | — | 0.13 s | 0.61 s |
| file size | 37.5 MB | 45.9 MB | 61.0 MB |

Tails are FTS5 automerge work landing on some commits. Even with prefix indexes a text save adds
well under 1 ms, against a web/API save that also writes activity rows and renders. The prefix
option roughly doubles write cost and index size; that trade is research 01's call. Both
`integrity-check` (with `rank=1`) and a `VACUUM INTO` copy passed after the runs.

For the gate, measure end to end too: time N `PATCH /api/v1/tasks/{id}` (title, then notes)
through the test client on the R9 database with and without `007` applied, report median and
p95 µs per save beside the SQL-only numbers above. Keep the script outside the test suite (a
bench, not an assertion; profile has no budget).

## 5. Tests

**Schema tests that 007 breaks:** `tests/test_foundation.py::test_pragmas_and_schema` asserts
every `sqlite_schema` table is STRICT; FTS5's virtual table and its shadow tables
(`*_data`, `*_idx`, `*_docsize`, `*_config`) report `strict=0` (`pragma_table_list` types
`virtual` and `shadow`). Filter on `pragma_table_list.type = 'table'`.
`test_every_foreign_key_is_indexed` sees the shadow tables but they have no FKs: passes.

**One sync oracle:** after any test that writes, run for each kind
`INSERT INTO <kind>_fts (<kind>_fts, rank) VALUES ('integrity-check', 1)`. Probe: with `rank=1`
it fails (`database disk image is malformed`) when content and index drift; without `rank` it
does not. Put it in a fixture teardown on `db` so every existing write test also proves the
triggers. `backup.check`'s `quick_check` does not look inside FTS5.

**R6 matrix**, one parametrized test: `(id, act, query, before, after)` where `act(world)`
performs the change through a named surface and the assertion is the search answer via
`/api/v1/search` (parity with MCP is R11's own test). Fixtures: `test_editing.py` `world`,
`api_for(client, browser, username)`; `test_mcp.py` `Session`/`key_for`; `conftest.Browser` for
web posts.

| Case | Surfaces to cover |
|---|---|
| task title edit | web `POST /t/{id}`, API PATCH, MCP `update_task` |
| task notes edit | web `/t/{id}/notes`, API PATCH, MCP `update_task` |
| task/subtask created | API POST, MCP `create_task`, web `/t/{id}/subtasks` |
| title restored from history | web `/t/{id}/history/{aid}/restore` |
| project renamed | web `POST /p/{id}`, API PATCH |
| project made private (other user loses task, project, comment hits) | API PATCH |
| project archived → still found, marked | API PATCH |
| person disabled / re-enabled | web `/admin/users/{id}` |
| team renamed, description changed | web `/admin/teams/{id}` |
| comment added / edited / deleted | add: API, MCP, web; edit: API, web; delete: API, web |
| task trashed (task, its subtasks and all their comments vanish) / restored | web `/t/{id}/trash`, `/restore` |
| home added to a private project / removed (owner vs other user) | API `POST`/`DELETE …/homes` |
| task completed → found, marked | MCP `complete_task` |

A person's names: no writer exists, so the test is the INSERT path (a new join is found).

**R7 upgrade:** model on `test_field_activity.py::test_upgrading_keeps_every_row_and_the_task_history`:
monkeypatch `migrate.available` to `[:6]`, migrate, fill (the fixture data via
`cli/fixtures.py`, plus a trashed task, a deleted comment, a disabled person), `monkeypatch.undo()`,
migrate again; assert applied == `["007_search.sql"]`, a `pre-v7` backup exists, the old schema
is unchanged (additive), searches find every kind with no further step, integrity-check passes.
If it compares `iterdump()`, filter the FTS rows: Python dumps virtual tables via
`writable_schema` inserts and the shadow tables as data.

**R7 restore:** model on `test_foundation.py::test_backup_checks_prunes_and_restores` and
`test_attachments.py::test_restore_says_whether_the_files_are_there` (`cli.data.Restore.main`):
record a set of searches, `backup.run`, `backup.restore` into a fresh data dir, reopen; same
answers, integrity-check passes. Second case: restore a backup taken at v6; app start
(`web/__init__.py` calls `migrate`) applies 007 and the same searches answer.
