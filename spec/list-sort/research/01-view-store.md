# Research 01 — the view-settings store, its module, and the upgrade

Base: `main` @ 63cb502. Probes ran against SQLite 3.53.1 (Python 3.14) on a copy of
migrations 001–005 plus the SQL below.

## 1. How migrations run, and what the schema looks like

- `src/cairn/db/migrate.py:32-42` `available()` reads `NNN_name.sql` from the package, sorts,
  and refuses a gap or repeat. `migrate()` (`:50-64`) backs up first when the database holds
  data (`:55-57`, reason `pre-v{N}`), then applies **each file in its own `db.write()`
  transaction** with `PRAGMA user_version = N` set inside it (`:58-62`). `_statements()`
  (`:67-78`) splits on `sqlite3.complete_statement` boundaries, so a semicolon inside a
  comment or string is safe; a trailing comment-only buffer is dropped.
- Conventions (`001_initial.sql:3-9`): STRICT, `INTEGER PRIMARY KEY`, instants as
  `strftime('%Y-%m-%dT%H:%M:%SZ', 'now')` text, booleans 0/1, **every FK column indexed**.
  JSON columns are `TEXT NOT NULL … CHECK (json_valid(x))` (`field.settings` 001:169;
  `activity.before/after` 003:38-39; `field_activity` on `fix/field-library-activity`
  006:15-16). Join tables are `STRICT, WITHOUT ROWID` with a composite PK (`task_home`
  001:143-149, `project_field` 001:185-190).
- Shapes: `project` 001:91-101 (archived, never deleted: `src/cairn/db/projects.py:3-4`,
  `:68`); `user` 001:13-24 (disabled, never deleted: `src/cairn/db/users.py:129-133`);
  `task` 001:116-132 (soft trash `deleted_at`, `trashed_with` 005:13; `tasks.py:396-420`);
  `section` 001:106-111 (**hard-deleted**, its tasks moved to the top first:
  `src/cairn/db/sections.py:58-73`); `field` 001:164-173 (archived); a project's columns are
  `project_field` rows, removed by `fields.remove_column` (`src/cairn/db/fields.py:332-336`);
  `fields.columns()` (`:307-312`) lists only non-archived columns.
- `ON DELETE CASCADE` appears once: `team_member.team_id` (001:83). No other FK cascades, and
  no project, user or task row is ever deleted, so plain FKs on `project_id`/`user_id` never
  block anything. What can go stale is *inside* JSON values: a sort naming a field no longer
  a column, a fold naming a deleted section, an expanded id of a trashed task. None of those
  can be FKs; the read side must tolerate them (see § 3).

## 2. Shapes for migration 008

| | (a) row per (project, user-or-NULL, key), JSON value | (b) row per (project, user), one JSON object | (c) typed columns |
|---|---|---|---|
| Per-setting override (Q3) | natural: a missing personal key falls to the default | merge in Python or `json_patch`; "own" per key is implicit | NULL = follow default, per column |
| Reset some keys only | `DELETE … WHERE key IN (…)` | read-modify-write, or `json_remove` | `UPDATE … SET sort = NULL` |
| Later cycles, no migration | new key, no DDL | new member, no DDL | **a migration per setting** |
| Fold toggle cost | one-row upsert of that key | rewrite the whole object (folds + expanded + sort) | n/a (folds don't fit a column) |
| Default uniqueness | NULL user breaks `UNIQUE` (below) | same problem | same |

**NULL is not unique.** Probed: with `UNIQUE (project_id, user_id, key)`, two `user_id NULL`
rows for the same key both insert, and `ON CONFLICT (project_id, user_id, key) DO UPDATE` never
fires for NULL, so every default "upsert" adds a row. A `WITHOUT ROWID` PK refuses NULL outright.
A `user_id = 0` sentinel breaks the FK to `user` (FKs are on: `src/cairn/db/__init__.py:24`).
Two fixes work: two partial unique indexes on one table (probed: `ON CONFLICT (project_id, key)
WHERE user_id IS NULL DO UPDATE` is accepted), or **two tables**. Two tables are simpler: plain
`WITHOUT ROWID` PKs, plain upsert targets, and they mirror the rule split (a default is an
editor's change with an activity row; a personal row needs no rights and logs nothing).

**Key CHECK.** A CHECK listing allowed keys can't be widened later without rebuilding the table
(SQLite has no `ALTER … CHECK`), which is a rewrite migration under § Invariants 3. So the
CHECK guards only the key's *form* (lowercase letters and `_`, probed); the key set lives in
Python. `json_valid(value)` stays.

Recommended: (a), split into two tables.

## 3. The module: `src/cairn/db/views.py`

Plain SQL, connection first, `cairn.db.now()` for `updated_at`, like `projects.py`/`users.py`.
Two kinds of key, as Python constants:

- **view keys** (`VIEW_KEYS = ("sort",)`): have a project default; "Reset to the project's view"
  deletes the person's rows for exactly these.
- **state keys** (later: folds, expanded): personal only, never in `view_default`, never reset.

Functions:

- `effective(conn, project_id, user_id) -> View`: one query, personal rows plus defaults the
  person hasn't overridden; returns values and which keys are the person's own (R10 needs
  "own" for `sort`). Probed plan: three PK/index searches, no scan.
- `defaults(conn, project_id) -> dict[str, Any]`: for the editor's control and activity's
  `before`.
- `set_own(conn, project_id, user_id, key, value)`: upsert.
- `clear_own(conn, project_id, user_id, keys)`; `reset(conn, project_id, user_id)` is
  `clear_own(…, VIEW_KEYS)`.
- `set_default(conn, project_id, key, value) -> Any` (returns `before`): upsert, or delete when
  `value` is the setting's own default (manual), so "no row = manual" is the one representation
  (R12). The route writes the activity row, as every route does today (`activity.py:5-8`).
- `sort_keys(conn, project_id) -> set[str]` and `parse_sort(raw, allowed) -> Sort`.

**Sort value:** the JSON string `"manual"`, or `{"key": K, "dir": "asc"|"desc"}` with K one of
`due`, `title`, `assignee`, `team`, `start`, `created`, `completed`, `field:<id>` (the
`field:<id>` form matches activity's, `activity.py:26`). A personal `"manual"` row is needed:
it's how a person clears a sort the project default has (R10). Use the same tokens for R13's
API parameter.

**Validation (R13).** `allowed` = the built-in keys plus `field:<id>` for each
`fields.columns(conn, project_id)`; `parse_sort` raises `ValueError` whose text is built only
from the raw input (e.g. ``sort: "field:99" is not one of this project's columns``), never from a
field lookup, so it reads the same whether field 99 exists elsewhere. The route validates on
`db.read` before entering the write. **Read side:** an effective sort whose key is no longer
in `allowed` (column removed, field archived) renders as manual, without error, and the row
stays (re-adding the column revives it). GOAL is silent here; this matches
`section-groups` R9. Visibility (R14) is the route's: `project_or_404` before any call.

## 4. Activity for R11

`activity.project(conn, who, project_id, field, before, after)` (`activity.py:84-92`) writes
`target_kind='project'`, `project_id` set, `via_api` from the `Actor`, before/after through
`json.dumps`; equal values write nothing (`:53-54`). Existing project `field` names: `created`,
`name`/`icon`/`colour`/`visibility`, `archived`, `section`, `section_order`, `editors`,
`column`, `column_order`, `attachment` (`src/cairn/web/routes/projects.py:155-296`,
`routes/fields.py:137-191`, `api/write.py:194-214`). Recommend
`activity.project(conn, who, project_id, "sort", before, after)` with before/after the sort
values above (`"manual"` for no sort), so manual→manual logs nothing.

Nothing renders project rows: `src/cairn/web/history.py` renders only a task's history
(`activity.of_task` filters `target_kind = 'task'`, `activity.py:130`) and returns `None` for an
unknown field (`history.py:166`). `activity.of_project` is called only by tests, which assert
supersets (`tests/test_editing.py:505-506, 584`; `tests/test_mcp.py:422-423`). A new key breaks
nothing.

## 5. The upgrade test

Precedents: `tests/test_attachments.py:780-824` (monkeypatch `migrate.available` to a prefix,
migrate, add rows, compare `_schema` and `iterdump` before and after; FK-index check
`:815-821`) and, on `fix/field-library-activity`, `tests/test_field_activity.py:45-82`, which
fills the old schema through `cairn.db` functions, migrates, then opens the app on the file.

For this cycle, find the store's migration by name, not number (it is 008 only if `team-field`
lands a 007 first):

```text
store = next(m for m in migrate.available() if m.name.endswith("_view_settings.sql"))
below = [m for m in migrate.available() if m.version < store.version]
monkeypatch.setattr(migrate, "available", lambda: below); migrate.migrate(...); monkeypatch.undo()
fill: users, two projects (one with sections, one without), tasks in and out of sections,
      a completed task, a subtask, a task in two projects, a trashed task, moved positions
snapshot: for each project, [(id, section_id, position)] from tasks.for_project(completed=True),
          and SELECT * FROM task_home ORDER BY task_id, project_id
applied = migrate.migrate(...)  ->  names == [store.name]; a "pre-v{store.version}" backup exists
assert snapshots equal; old schema entries unchanged; new tables empty;
views.effective(...) == {} for every (project, user) -> manual
then GET /p/{id} through create_app(settings): row order as before, grips present for an editor
```

## 6. Write cost and locking

Every write is `with db.write() as conn:`, one `BEGIN IMMEDIATE` behind a lock
(`src/cairn/db/__init__.py:97-111`; § Invariants 3). A personal sort change or fold toggle is
one PK upsert: sub-millisecond, nothing slow inside. Validate (column lookup, visibility) on
`db.read` first. Reads stay on the `query_only` per-thread connection. The per-person route asks
no editing rule (R9), so it joins `ALLOWED` in `tests/test_editing.py:694-706` with its reason;
the default-view route calls `editing.require(…, Action.PROJECT, …)`. The new module goes into
`docs/architecture.md`'s map in the same commit (§ Conventions).

## Recommendation

`src/cairn/db/migrations/008_view_settings.sql` (number per landing order):

```sql
-- Cairn's schema, version 8: how each person sees a project's list, kept on the server.
--
-- Additive only: two new tables and their indexes; no stored row changes. A project with no
-- rows here shows the manual order, as every project did before.

-- A project's default view, set by its editors: one row per setting, `value` JSON. No row
-- means the setting's own default (for `sort`, the manual order).
CREATE TABLE view_default (
    project_id INTEGER NOT NULL REFERENCES project (id),
    key        TEXT    NOT NULL CHECK (key GLOB '[a-z]*' AND key NOT GLOB '*[^a-z_]*'),
    value      TEXT    NOT NULL CHECK (json_valid(value)),
    updated_at TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    PRIMARY KEY (project_id, key)
) STRICT, WITHOUT ROWID;

-- One person's own settings for one project, each overriding the default on its own, and
-- their own list state (folds, expanded rows). A setting with no row follows view_default.
CREATE TABLE view_personal (
    project_id INTEGER NOT NULL REFERENCES project (id),
    user_id    INTEGER NOT NULL REFERENCES user (id),
    key        TEXT    NOT NULL CHECK (key GLOB '[a-z]*' AND key NOT GLOB '*[^a-z_]*'),
    value      TEXT    NOT NULL CHECK (json_valid(value)),
    updated_at TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    PRIMARY KEY (project_id, user_id, key)
) STRICT, WITHOUT ROWID;
CREATE INDEX view_personal_user ON view_personal (user_id);
```

Effective view (probed: PK and index searches only):

```sql
SELECT key, value, 1 AS own FROM view_personal WHERE project_id = :project AND user_id = :me
UNION ALL
SELECT d.key, d.value, 0 FROM view_default d
 WHERE d.project_id = :project
   AND NOT EXISTS (SELECT 1 FROM view_personal p
                    WHERE p.project_id = d.project_id AND p.user_id = :me AND p.key = d.key)
```

Module `src/cairn/db/views.py`: `VIEW_KEYS`, `effective`, `defaults`, `set_own`, `clear_own`,
`reset`, `set_default`, `sort_keys`, `parse_sort`. Activity: `"sort"`, before/after as sort
values. No row anywhere means manual.

## For later cycles

**section-groups** (no migration):

- `group`: a **view key** (add to `VIEW_KEYS`; reset drops it; default + personal; activity
  `"group"` on a default change). Value: `"none"`, `"team"`, `"assignee"` or `"field:<id>"`;
  no default row means none; a personal `"none"` overrides a grouped default. A value no longer
  groupable reads as none (its R9).
- `section_folds`: a **state key**, personal only, not reset. Value: JSON array of folded
  section ids (the loose block has no id today: `components/section.html:7`). Ids of deleted
  sections are ignored at render.
- `group_folds`: a **state key**, personal only, not reset. Value: JSON array of
  `"<section id|none>/<group key>/<value id|none>"` strings (a lane belongs to its section, its
  Q5); folds for another group key are simply unmatched.
- No index needed: every read is the (project, user) PK prefix. Each toggle is a
  read-modify-write of one small array inside one `db.write()`.

**subtask-rows** (no migration):

- `expanded`: a **state key**, personal only, never in `view_default` (its non-goal: no project
  default), not reset (fold-like state; confirm at that cycle's plan, since list-sort Q3 says
  reset drops "all" own settings and section-groups narrowed it to sort and group). Value: JSON
  array of task ids. The route checks the task's visibility first and answers 404 (its R7);
  render ignores ids not drawn (trashed, moved out, hidden). To keep the array bounded, the
  write may drop ids no longer live in the project
  (`json_each` against `task_home`/`task.deleted_at`) or cap its length. If arrays ever grow
  large, rows keyed per task would need a new table, so prune from the start.
