# Research 01 — Where library entries live: widen `activity`, or a companion table

Read on the worktree at 34621d8. Question: under Q1 (a), hold field-library entries by
(A) widening `activity.target_kind` (a table rebuild) or (B) a new additive table.
**Recommendation: (B), a `field_activity` table in `006_field_activity.sql`.**

## Who reads and writes `activity` today

- **Writer:** only `cairn.db.activity.record` (via `task`, `project`, `task_edits`), called from
  the project, task, column, value, comment, attachment, My Tasks, API and fixtures paths.
- **Readers in `src/`:** three, all in `src/cairn/db/activity.py`.
  - `of_task` (the task pane, via `src/cairn/web/history.py` `lines`): filters
    `target_kind = 'task' AND target_id = ?`, plus project visibility on `project_id`.
  - `get(id)`: used only by the restore route (`src/cairn/web/routes/tasks.py`
    `restore_value`), which first checks the id is among the pane's `shown` lines.
  - `of_project`: `WHERE project_id = ?`, no kind filter. No route calls it; only
    `tests/test_editing.py` does.
- **Nothing deletes or updates `activity` rows** anywhere in `src/`. No other table references
  `activity`; its only FK in is its own `restores` column. No views or triggers in the schema.
- **Tests reading it raw:** `tests/test_editing.py`, `test_mcp.py`, `test_api.py`,
  `test_attachments.py` filter by kind, target or field; `tests/test_fixtures.py` and
  `tests/browser/smoke.py` (step 6 snapshot) count all rows. No library change happens in
  those count windows, so neither option moves them.

What each reader would see: under (A), `of_task` and the restore path skip field rows through
the existing `target_kind = 'task'` filter, and `of_project` skips them because their
`project_id` is NULL. So (A) breaks no reader, but R7 then depends on a WHERE clause. Under (B)
no existing query can reach a library entry, so R7 holds by construction.

## (A) Rebuild: what it costs

SQLite can't alter a CHECK, so (A) is create-new, copy, drop, rename, re-index. Probed on a
throwaway DB built by `migrate()` from 001–005, with five task rows, two of them restores,
running the statements inside `db.write()` exactly as `src/cairn/db/migrate.py` does:

1. **`PRAGMA foreign_keys = OFF` is silently ignored** inside `BEGIN IMMEDIATE`: it reads 1
   before and after. SQLite's own rebuild recipe needs FKs off, and `migrate.py` can't do that
   without changing how it runs migrations (a human-gate path).
2. **The obvious order fails, but only on real data.** `CREATE TABLE activity_new (... restores
   REFERENCES activity (id))`, copy, `DROP TABLE activity` → `IntegrityError: FOREIGN KEY
   constraint failed`. The DROP's implicit DELETE orphans the copied `restores` values. With no
   restore rows (a fresh test DB) the same script passes. CI stays green and the upgrade fails on
   any install where someone has restored a value. The transaction rolls back, so data is safe,
   but the release won't start.
3. **Two orders work.** (i) the new table references itself (`REFERENCES activity_new (id)`),
   then `ALTER TABLE ... RENAME`. Non-legacy rename rewrites it to `REFERENCES "activity" (id)`.
   (ii) Rename the old table away first, create `activity`, copy, drop `activity_old`. Both keep
   every row and `restores`, and `foreign_key_check` is empty, `integrity_check` ok, all four
   indexes recreated by name.
4. **It rewrites every stored activity row** (copy + drop). § 3 says such a migration needs *its
   own* backup step besides the automatic one. `migrate()` takes one backup
   (`backup.run(..., reason="pre-v{last}")`) before the whole pending batch, and has no hook for a
   per-migration step. Migrations are plain `.sql`. So (A) also needs a change to `migrate.py`.
5. **It still doesn't fit.** `target_id` has no FK, so a field target is unenforced. There's no
   option column, so an option's entry would need `target_kind = 'option'`, which loses R8's
   "find it from the field", or a new column. The column `field` (meaning "what changed") would
   sit next to a target that is itself a field. `project_id` means nothing for these rows.

## (B) Companion table: what it costs

One `CREATE TABLE` and its indexes. The probe applied it on the same seeded DB: existing rows
untouched, `foreign_key_check` empty. No stored row changes, so the automatic pre-migration
backup is enough and `migrate.py` doesn't change. Real FKs: `field` and `field_option` rows
are never deleted (no `DELETE FROM field`/`field_option` in `src/`), so the FKs can't block
a later change. `src/cairn/db/activity.py` gains a sibling writer (e.g. `activity.field(...)`
with the same `before == after → no row` rule and the same `Actor`). `of_task`, `get`,
`of_project` and every test query are unchanged.

## Proposed `006_field_activity.sql`

Header in the house form: `-- Cairn's schema, version 6: changes to the shared field library
are logged.` and `-- Additive only: one new table and its indexes; no stored row changes.`

```sql
-- Every change to the shared field library, one row per value changed, written in the same
-- transaction as the change. A row belongs to its field, not to any project; `option_id` names
-- the option for an option's change (NULL for the field's own). `before` and `after` are JSON.
CREATE TABLE field_activity (
    id        INTEGER PRIMARY KEY,
    actor_id  INTEGER NOT NULL REFERENCES user (id),
    at        TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    field_id  INTEGER NOT NULL REFERENCES field (id),
    option_id INTEGER REFERENCES field_option (id),
    what      TEXT    NOT NULL,
    before    TEXT    NOT NULL DEFAULT 'null' CHECK (json_valid(before)),
    after     TEXT    NOT NULL DEFAULT 'null' CHECK (json_valid(after)),
    via_api   INTEGER NOT NULL DEFAULT 0 CHECK (via_api IN (0, 1))
) STRICT;
-- A field's history, its options' included, newest first (R8; a project's history joins here).
CREATE INDEX field_activity_field ON field_activity (field_id, id DESC);
CREATE INDEX field_activity_option ON field_activity (option_id) WHERE option_id IS NOT NULL;
CREATE INDEX field_activity_actor ON field_activity (actor_id);
```

Notes: no `restores` (restoring is a non-goal). A partial FK index has precedent in 005
(`task_trashed_with`). `option_id` can't be tied to its `field_id` by FK (`field_option` has no
`UNIQUE (field_id, id)`), so the writer takes the option's `field_id` from the option row.
Naming the column `what` rather than `field` avoids `field` next to `field_id`. If the plan wants
parity with `activity.field`, that's a naming call, not a risk.

## Values of `what` (raw, as `activity` stores them)

| `what` | row | before → after |
|---|---|---|
| `created` | field (`option_id` NULL) | `null` → `{"name", "type", "settings"}` (R2) |
| `created` | each starting or added option | `null` → `{"label", "colour"}` (R2, R4) |
| `name` | field | text → text (R3) |
| `settings.precision` | number field | int → int (R3). The settings key is `precision`, not "places" (`fields.clean_settings`) |
| `settings.unit` | number field | text or `null` → text or `null` (R3). An empty unit is absent from `settings`, so log it as `null` |
| `label` | option | text → text (R4) |
| `colour` | option | token → token (R4) |
| `archived` | option | `false` ↔ `true`, a boolean like the project's `archived`, not the instant (R4) |
| `order` | field (`option_id` NULL) | option ids → option ids, archived included, as `move_option` orders them (R5) |

`via_api` is always 0 today (the web is the only way in) but is kept for R1. R6 falls out of
writing after validation inside the same `db.write()`, plus the `before == after` rule.
A move past either end leaves the order unchanged, so it writes no row.

## What a later project history reads under (B)

Its own rows from `activity` (`of_project`), merged with the library entries of the fields it
shows:

```sql
SELECT fa.* FROM field_activity fa
  JOIN project_field pf ON pf.field_id = fa.field_id
 WHERE pf.project_id = :project
 ORDER BY fa.id DESC
```

This includes changes from before the project added the field (Q1 (a)), served by
`project_field_field` and `field_activity_field`. The two streams merge on `at`. Ids aren't
comparable across tables, so break ties on (`at`, table, `id`). A field the project has removed
drops out of the join, but the project's own `column` rows in `activity` still record the add and
the removal. Visibility comes free: a viewer sees the project, so they may see its columns' fields.
