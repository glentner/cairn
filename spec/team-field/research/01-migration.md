# Research 01 — Migration 007: a `team` type and a place to keep a team

Probed on SQLite 3.53.1 (uv's Python 3.14.6), in a throwaway lab outside the repo. Every
candidate ran through the real `cairn.db.migrate.migrate()` (its `db.write()` transaction, its
`_statements` split, its pre-migration backup), with `available()` patched to 001–005 from this
worktree plus `006_field_activity.sql` from `fix/field-library-activity`, then a candidate 007.
Each ran on an empty v6 database and on a seeded one. The seeded database held 3 users, 2 teams
with members, a team as project editor, 4 tasks with owning teams, 15 fields covering all seven
types (one archived, with an id gap), 6 options (one archived), 10 `project_field` rows, 11
`task_value` rows covering every column, 4 `task_value_option` rows, 4 `field_activity` rows
(one naming an option) and 5 `activity` rows, one of them a restore.

**Recommendation: (B).** Widen the CHECK by editing `field`'s stored schema text under
`PRAGMA writable_schema`, guarded so the migration fails unless the edit landed. Add
`task_value.team_id` with `ALTER TABLE … ADD COLUMN` and give it an index. No stored row
changes, and `migrate.py` stays as it is.

## 1. What the schema must change

- `field.type`'s CHECK must accept `'team'`.
- `task_value` needs a column for the team. `ALTER TABLE task_value ADD COLUMN team_id INTEGER
  REFERENCES team (id)` works on this STRICT, WITHOUT ROWID table with `foreign_keys = ON`
  inside the transaction. The FK is enforced afterwards (a value naming team 777 is refused).
  `CREATE INDEX task_value_team ON task_value (team_id)` satisfies 001's "every foreign-key
  column has an index", and the planner uses it (`SEARCH task_value USING INDEX
  task_value_team`).
- **Use a column, not a separate table.** A person value is already a column (`user_id`).
  `VALUES_QUERY` reads every single-valued type in one set query, so R9 costs one more `LEFT
  JOIN team t ON t.id = v.team_id` there and no new query. `set_value`'s one upsert and one
  delete keep covering it. A `task_value_team` table would need a third set query or a UNION,
  a second clear path in `set_value`, and a third table wherever tests and the smoke test
  count a task's values. `task_value_option` exists only because a multi-select holds many
  values. Teams are never deleted in `src/`, and there is no `ON DELETE` on the new FK, so it
  can never block or cascade.

## 2. Probe results (changing the CHECK)

| Candidate | empty v6 | seeded v6 | fk_check / integrity | Notes |
|---|---|---|---|---|
| A1 create `field_new`, copy, `DROP field`, rename | pass | **FAIL** FK constraint failed | — | DROP's implicit DELETE orphans every child row |
| A2 rename `field`→`field_old`, create, copy, drop old | "pass" | **FAIL** FK | 0 / ok (empty) | The empty db ends up **broken**: the rename rewrote all five children to `REFERENCES "field_old"`, so any write to `field` or `task_value` then errors `no such table: main.field_old` |
| A3 `defer_foreign_keys = ON` + A1 | pass | **FAIL** at COMMIT | — | rows copied into `field_new` before the DROP never pay back the deferred counter |
| A3b defer + A2 | as A2 | **FAIL** | — | same rewrite to `field_old` |
| A4 defer + TEMP hold copy, `DROP field`, `CREATE field`, re-insert | pass | **pass** | 0 / ok | Re-inserting into the parent decrements the deferred counter. Children's `sql` is untouched, and ids, rows and `field_created_by` all come through. **Every `field` row is rewritten.** |
| A4x same without defer | pass | **FAIL** FK | — | |
| A5 `legacy_alter_table = ON` + A2 | as A2 | **FAIL** | — | Legacy mode still rewrites the children's FK references (FKs are on) |
| A6 legacy + A1 | pass | **FAIL** FK | — | |
| **B** `writable_schema` edit + guard + ADD COLUMN | pass | **pass** | 0 / ok | No row touched. Children unchanged. The schema diff is exactly `field` and `task_value`, plus the new index |
| B with the replace target absent | **FAIL** `CHECK constraint failed: matched = 1` | same | — | rolls back, version stays 6 |
| B with `SQLITE_DBCONFIG_DEFENSIVE` on | — | **FAIL** `table sqlite_master may not be modified` | — | rolls back, version stays 6 |
| B, then a failing statement after the edit | — | FAIL, as intended | ok | stored text restored, and the writer still refuses `'team'` (no stale cache) |
| Recommended 007, v5→v7 in one batch (006 + 007) | pass | — | 0 / ok | one `pre-v7` backup |

No child of `field` has an `ON DELETE` action, so A's implicit DELETE could never cascade. It
can only fail.

On (B), when the edit is run alone (no other DDL in the transaction):

- The schema cookie does not move: 72→72. On 3.53 the edit does not bump the cookie by
  itself.
- A connection opened before the migration still refused `'team'` after the commit. A fresh
  connection accepted it.
- The writer accepted `'team'` after the commit, but not later in the same transaction.
  (`writable_schema = RESET` reloads at once, but it is undocumented, so don't rely on it.)

`PRAGMA schema_version = N` takes only a literal, so a static `.sql` can't bump the cookie by
hand. In 007 the `ALTER TABLE` and `CREATE INDEX` in the same transaction bump it (72→75).
After that, the writer, a separate connection opened earlier, and `Database`'s per-thread
readers all saw the new CHECK and the new column. This matters: `migrate()` itself opens a
reader (`db.version`) before migrating. **The edit must never ship without other DDL in its
transaction.**

The guard works through `sqlite3`: a TEMP table whose CHECK demands `matched = 1`, filled
from `sqlite_schema`, so a missed `replace` raises and rolls back. `writable_schema` is
restored to OFF in the file, and `legacy_alter_table` and `defer_foreign_keys` aren't used.

(c) Nothing else avoids both (a) and (b). One option is to store a team field as `person` with
a `settings` marker. That leaves the schema alone, but it gives a type two meanings and breaks
"one representation per kind of value". Triggers can't loosen a CHECK. A dump and reload
rewrites the whole database outside `migrate.py`.

## 3. Production SQLite

The `Dockerfile` builds both stages on `python:3.14-slim`, which is Debian 13 (trixie). The
official image builds CPython against Debian's `libsqlite3`, which in trixie is **3.46.1**.
That is from memory, not verified: there's no Docker here, and the sandbox refused building a
3.46.1 binary in the lab.

Nothing (B) relies on is new since 3.46:

- `writable_schema` editing, a cookie that has to be bumped by hand (the documented procedure
  has always said so), `ADD COLUMN … REFERENCES` with a NULL default, and DDL bumping the
  cookie.
- A4's deferred counter, which predates 3.46.
- The rename rewrite that sinks A2, A3b and A5, which is 3.26+.

DEFENSIVE is off by default upstream and in Python. It read `False` here, and I know of no
Debian override (unverified). If it were on, 007 would fail loudly and safely: rollback, and
the app doesn't start. **Human check before landing:** in the built image, run `python -c
"import sqlite3; c = sqlite3.connect(':memory:'); print(sqlite3.sqlite_version,
c.getconfig(sqlite3.SQLITE_DBCONFIG_DEFENSIVE))"`.

## 4. Backups (§ 3)

- **(B) rewrites no stored data.** It changes one schema row's text (`field`'s CHECK) and adds
  a NULL column. The automatic backup is the way back: `backup.run(…, reason="pre-v7")`, a
  `VACUUM INTO` checked by `quick_check`, taken before the pending batch whenever `db.version
  > 0`. The header can honestly say "Additive only", and `migrate.py` doesn't change.
- **A4 rewrites every `field` row** (drop and re-insert, ids kept). It would count under § 3
  and need its own backup step. `migrate()` has no per-migration hook, so that means a
  change to `migrate.py` (a human gate), as cycle 1 found for its rebuild.
- **Side finding, pre-existing and out of scope:** the `pre-vN` backup lands in the same
  `backups/` directory as the scheduled ones. `backup.prune` takes the newest `keep` of
  `*.db`, so the scheduler deletes it after `backup_keep` newer runs. Nothing in the code
  enforces § 3's "(keep that backup)".

## 5. The upgrade test

Precedents:

- `tests/test_attachments.py::test_the_migration_is_additive`
- on `fix/field-library-activity`, `tests/test_field_activity.py::test_upgrading_keeps_every_row_and_the_task_history`

Follow the second, whose pattern is: patch `available` to `[:6]`, call `migrate`, then
`monkeypatch.undo()`, fill the database, migrate again. On the build branch 006 is in the
repo.

```text
build v6 via migrate (available[:6]); undo the patch
fill through cairn.db: users, 2 teams, a field of each of the 7 types (one archived),
  select options (one archived), columns, values in every task_value column, multi-select
  values, field_activity rows (cycle 1's writer), task history with a restore
snapshot: _schema(conn); per table, SELECT <its columns now> ... ORDER BY its key
  (not iterdump: task_value's dump rows gain a trailing NULL and its CREATE line changes)
open a second sqlite3 connection now (it must see the new CHECK after)
applied = migrate(); assert names == ["007_team_field.sql"]; a "pre-v7" backup exists
schema: every pre-existing entry equal except field and task_value;
  field == before.replace("'person'))", "'person',\n" + " " * 49 + "'team'))");
  task_value gains only team_id; new entries == {"task_value_team"}
rows: every table's pre-migration columns equal; task_value.team_id all NULL
PRAGMA foreign_key_check empty; integrity_check "ok"; every FK of task_value has an index
  that starts with it (the attachments test's loop)
fields.create(type="team") succeeds on the writer and the early connection;
  a bogus type is still refused; a value naming a missing team is refused
task histories read the same (cycle 1's _lines), and the app opened on the file renders them
optional: DEFENSIVE on the writer -> migrate raises, version stays 6, schema unchanged
```

## Proposed `007_team_field.sql`

```sql
-- Cairn's schema, version 7: a custom field can hold a team.
--
-- Additive only: one more name in field.type's CHECK, one new column and its index; no stored
-- row changes.

-- SQLite can't alter a CHECK in place, and rebuilding `field` means dropping a table five
-- others reference, with foreign keys on (a migration's transaction can't turn them off). A
-- CHECK that only widens may instead be edited in the stored schema, the procedure SQLite
-- documents for loosening a constraint (lang_altertable.html, "Making Other Kinds Of Table
-- Schema Changes"): every stored row already satisfies the new one. The edit doesn't bump the
-- schema cookie; the ALTER TABLE below, in the same transaction, does, so every open
-- connection reloads the new definition.
PRAGMA writable_schema = ON;
UPDATE sqlite_schema
   SET sql = replace(sql, '''multi_select'', ''person''))',
                          '''multi_select'', ''person'',' || char(10) ||
                          '                                                 ''team''))')
 WHERE type = 'table' AND name = 'field';
PRAGMA writable_schema = OFF;

-- The migration fails, and rolls back whole, unless the edit landed.
CREATE TEMP TABLE migration_guard (matched INTEGER NOT NULL CHECK (matched = 1));
INSERT INTO migration_guard
SELECT count(*) FROM sqlite_schema
 WHERE type = 'table' AND name = 'field'
   AND instr(sql, '''team''))') > 0;
DROP TABLE migration_guard;

-- A team field's value names its team, as a person field's names its person (user_id).
-- Teams are never deleted, so the reference always holds.
ALTER TABLE task_value ADD COLUMN team_id INTEGER REFERENCES team (id);
CREATE INDEX task_value_team ON task_value (team_id);
```

It splits into 8 statements under `_statements`. The resulting `field` schema text reads
exactly like a fresh `CREATE TABLE` with `'team'` on its own aligned line. 001's comment on
`task_value` ("person in user_id") will need a matching note in the code's docs, since a
shipped migration is never edited.

**Fallback if the human gate refuses `writable_schema`:** A4, which is the order shown in §2:
`PRAGMA defer_foreign_keys = ON`, then `CREATE TEMP TABLE field_hold AS SELECT …`, `DROP TABLE
field`, `CREATE TABLE field (…'team')`, `INSERT … SELECT … ORDER BY id`, drop the hold, and
recreate `field_created_by`. It passed on both databases, but it needs § 3's own backup step,
which means a `migrate.py` change.
