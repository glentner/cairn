# Research 03 — Tests: where the library-activity tests sit

Read on the worktree's base (main at 63cb502). Paths are repo-relative.

## 1. Infrastructure today

- `tests/conftest.py`: `settings` (a per-test `tmp_path / "data"`, backups interval 0), `db`
  (`Database(settings.database)` + `migrate(db, settings.backups)`), `client` (Litestar
  `TestClient` on `create_app(settings)`), autouse `_fresh_rate_limits`, and `Browser` /
  `browser`: `browser.post(url, data, htmx=True)` carries `x-csrftoken` from the `cairn_csrf`
  cookie (fetched from `/login` on first need). § Invariants § 9 holds by construction.
- `tests/test_editing.py` and `tests/test_fields.py` each override `db` as
  `client.app.state.db` (the app's own database) and define `people` (made-up Ada, an admin, Bo,
  Cy[, Di] at example.org). Helpers come from `tests/test_projects.py`: `PASSWORD`, `HTMX`,
  `sign_in(browser, username)`, `make_project(db, owner, name, visibility=…)`,
  `make_editor(db, project_id, user)`, `make_task(db, owner, project_id, title, section_id)`.
- `test_editing.py::world`: Ada's public "Conference" with sections, a text field `venue`, a
  single-select `stage` with option `draft` (all via `fields.create/add_option/add_column`
  inside `db.write()`), two tasks (`owned`, by Bo's team; `stray`, by no one). Also
  `snapshot(db)` = `list(db.read.iterdump())`, `api_for(...)`, `edit_controls`, `main_part`.
- `test_fields.py`: `add_field(browser, project, name, kind, **extra)` (posts the "+" dialog,
  returns the id), `option_ids(db, field)` (label → id, archived included), `set_value`,
  `stored_rows`. `tests/samples.py` is attachment payloads only; not relevant here.
- Activity is read two ways. Raw SQL, e.g. `test_every_change_writes_its_activity_row`:
  `SELECT field, via_api, actor_id FROM activity WHERE target_kind = ? AND target_id = ?`, then
  asserting `{actor_id} == {ada.id}` and `(field, via_api)` sets. Or `activity.of_task(db.read,
  viewer, task)` / `activity.of_project(db.read, project)` (`test_restore_a_previous_value`,
  `test_review.py`, `test_mcp.py`). Task-pane history is asserted on the HTML:
  `pane = browser.get(f"/t/{id}", headers=HTMX).text; history = pane.split('class="history"')[1]`,
  then strings like `"<strong>Bo</strong> changed Venue"` and `history.count("via API")`. Lines
  come from `cairn.web.history.lines(conn, viewer, task, shown_fields)`, which iterates
  `activity.of_task` only (`target_kind = 'task'`) and names options by their *current* label.
- Other activity coverage: `test_attachments.py::test_every_change_is_in_the_activity_log`,
  `test_api.py` (~l.509), `test_mcp.py` (task rows, `of_project`), `test_review.py`,
  `test_fixtures.py` (demo data writes activity rows).
- **The unsafe-route walk** (`test_editing.py::test_every_write_route_asks_can_edit`) posts every
  non-GET route as Bo with `field_id = w.venue`, `option_id = w.draft` and a generic form
  (`name`, `label`, `type`, `to` …) and requires: `can_edit` asked, a 403, and
  `snapshot(db) == before` plus unchanged `PRAGMA data_version`. `iterdump` includes any new
  table, so a library entry written before `editing.require` fails the walk: entries must be
  written inside the existing `db.write()` after the check. No new route is planned, so the
  walk's `values`/`bodies` need no change.
- Automatic schema checks that will cover a new table: `test_foundation.py::
  test_pragmas_and_schema` (STRICT on every table, `db.version == len(available())`) and
  `test_every_foreign_key_is_indexed` (every FK column leads some index; an `actor_id`,
  `field_id`, `option_id` each need one).

## 2. Migration tests

One exists: `test_attachments.py::test_the_migration_is_additive`. It monkeypatches
`migrate.available` to `available()[:4]`, applies 001–003 by hand (`migrate._statements` +
`PRAGMA user_version`), inserts a user and a project, calls `migrate.migrate(db, tmp_path /
"backups")`, asserts only `004_attachments.sql` ran, the old schema entries are byte-identical,
`iterdump` rows are unchanged except lines its `_new()` filter admits (new tables,
`sqlite_stat`, `ANALYZE`, `INSERT INTO "backup_run"`), STRICT + `INTEGER PRIMARY KEY`, and FK
indexes. Its `[:4]` slice keeps it valid after 006 lands. Nothing tests 005.

`src/cairn/db/migrate.py`: `available()` reads `cairn.db.migrations` (and refuses gaps),
`pending(db)` compares `db.version` (`PRAGMA user_version`), and `migrate(db, backups)` calls
`backup.run(db, backups, reason=f"pre-v{N}", check_blobs=False)` **only when `db.version > 0`**,
then applies each pending file in its own write. So a pre-change DB that already holds data gets
a backup; the test must pass a backups dir and can assert one appeared (`backup.listing`).

Recipe for the R8 migration test (in a new `tests/test_field_activity.py`, or beside the 004 test):

```python
up_to_5 = migrate.available()[:5]
monkeypatch.setattr(migrate, "available", lambda: up_to_5)
with Database(tmp_path / "cairn.db") as database:
    migrate.migrate(database, tmp_path / "backups")   # fresh: 001-005, no backup (version 0)
    monkeypatch.undo()                                 # or setattr back to the real list
    # Populate through cairn.db at v5: users.create (example.org), a project, two tasks,
    # fields.create + add_option + add_column, then task edits logged with activity.task /
    # activity.task_edits / activity.project, a field value set and logged, and one restore
    # (history.put_back, which writes a row with `restores`).
    before_rows = list(database.read.iterdump())
    before_lines = [(l.id, l.who, l.text, l.before, l.after, l.restorable)
                    for l in history.lines(database.read, ada, task, fields.columns(database.read, proj))]
    applied = migrate.migrate(database, tmp_path / "backups")
    assert [m.name for m in applied] == ["006_<name>.sql"]
    assert backup.listing(tmp_path / "backups")        # the pre-v6 backup was taken
    # rows unchanged except the new table, sqlite_stat/ANALYZE, backup_run; lines identical.
```

Check `fields.create` and friends stay activity-free (GOAL: routes write entries), or the v5
population would hit a missing table.

## 3. Proposed tests (new file `tests/test_field_activity.py` unless noted)

The new file reuses `test_editing.py`'s `db`/`people`/`world` (import, as `test_editing`
imports from `test_projects`) and reads the new table with one raw-SQL helper, e.g.
`entries(db, field_id)` → rows newest-last. On main every "gains" test fails with
`sqlite3.OperationalError: no such table` (or zero rows if the helper tolerates it).

| R | test | does | main → after |
|---|------|------|--------------|
| R1 | `test_an_entry_records_who_when_what_and_how` | Ada renames `world.stage` via `/f/{id}`; one entry: actor Ada, `at` matches `^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$`, field id, option NULL, change name, JSON before/after, `via_api == 0` | no table → passes |
| R2 | `test_creating_a_field_logs_it_and_its_options` (`test_fields.py` style, via `add_field`) | number field with precision/unit, and a select with `"Seed\nSprout\n\nBloom\nSprout"`; entries for name, type, settings, each of the 3 options (before null); the project's `column` row still there | no table → passes |
| R3 | `test_renaming_and_number_settings_log_each_change` | rename; precision and unit from their defaults (0, no unit) to 2 and "h" in one save; one entry per changed value, before/after right | no rows → passes |
| R4 | `test_option_changes_are_logged` | add, rename, recolour, archive, restore an option; one entry each, `option_id` set, add's before null | no rows → passes |
| R5 | `test_moving_an_option_logs_the_order` | move "Urgent" up; one entry whose before/after are the field's option-id order (archived included, as `fields.options(..., archived=True)`) | no rows → passes |
| R6 | `test_a_refused_or_empty_change_logs_nothing` (parametrised or one walk) | each case compares `snapshot(db)` before/after (or entry count): 403 Cy on `/f`, `/f/options`, `/o`, `/o/archive`, `/o/move`, and on `/p/{x}/fields` create; 404 field id 99999, an archived field (`archived_at` set by SQL), option 99999, `add_option` on a text field; 400 name `"  "`, precision `"9"`, colour `"plaid"`, blank option label; no-ops: same-name save (204), settings resubmitted unchanged, first option up, last option down, `to=""`, archive an archived option, restore a live one, same label/colour | passes on main for refusals (no table → helper must treat "no table" as zero, or compare `snapshot`); the no-op cases are the ones that bite after |
| R7 | `test_library_changes_leave_task_history_as_it_was` | set `stage` on `owned`, rename/recolour/archive/move options and rename the field; the pane's `history__line` count and `history.lines` ids are unchanged, no line names a library change; old rows read in the new label (pins today's current-label behaviour) | passes both |
| R7 | keep `test_every_change_writes_its_activity_row` unchanged; add `assert not` library rows in `activity` (`SELECT count(*) FROM activity WHERE field LIKE 'field_%'` or similar) only if the plan names fields | passes both |
| R8 | `test_an_entry_belongs_to_the_field_not_a_project` | field shown in two projects, then in none (`remove_column`); entries have no project, are found by field id, survive removal and a later `add_column` elsewhere | no table → passes |
| R8 | `test_upgrading_keeps_every_row_and_history` | the migration recipe in § 2 | 006 missing → passes |
| R8 | `test_field_entries_query_uses_an_index` | `EXPLAIN QUERY PLAN` of the by-field read, no `SCAN`/`TEMP B-TREE` (as `test_editing_queries_use_indexes`) | no table → passes |

R6's 403 for each library route is already enforced by the unsafe-route walk (snapshot
equality); the R6 test adds 404, 400 and no-op cases the walk doesn't reach.

## 4. Cost

`uv run pytest -q tests/test_fields.py tests/test_editing.py --durations=5`: 28 tests, 28
passed, **7.1 s wall** for the process (uv start and collection included). Slowest calls 0.17–0.28 s
(`test_spike_step_11`, the route walk, the activity-row test); fixture setup with password hashing
up to 0.23 s. Ten to fifteen tests in this style should add roughly 1.5–3 s to the suite; the
migration test runs without the app and should be among the cheapest.
