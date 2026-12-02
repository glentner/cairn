# PLAN — A custom field that holds a team

> **Status:** Draft for review · **Last updated:** 2026-12-01
> **Authoritative technical design.** The *how*. Vision/contract is [`GOAL.md`](GOAL.md);
> the phased executable roadmap is [`TECH.md`](TECH.md). Backing detail is in
> [`research/`](research/). Every design element traces to a GOAL R-ID.

## 1. Summary

A new field type, `team`, sits beside `person` and works the same way: the value names one real
team by its id, so a rename or a recolour shows everywhere at once, and the list reads every
team value with its name and colour in the set read it already makes. Migration `007` lets
`field.type` say `team` and gives `task_value` a `team_id` column, without rewriting a stored row
or rebuilding a table. Four phases: the schema and the store (with the log and history), then
the web (dialog, cell, pane, picker, phone width), then `/api/v1` and the MCP's reads, and last
the MCP's writes and field tools on top of `mcp-field-tools`, so only that last phase waits on
cycle 2.

## 2. Design

### What people see

- **Making one (R1).** The "+" column dialog lists **Team** right after Person. A team field
  needs no options or settings, so choosing it opens nothing more; it is made and shown as the
  project's last column, as every type is. At phone width the eight kinds sit two to a row, each
  a 44 px target.
- **Reading one (R3).** A team value shows as the team's pill, its name on its colour: the same
  `pill <colour>` markup the owning team's view-only pill and a select option use. No value
  shows the field's empty mark ("—" in a row, "Empty" in the pane). Renaming or recolouring a
  team shows on the next render of every task holding it; no value changes.
- **Changing one (R4).** For someone who may change the task's values, the cell and the pane
  value are a button that opens a picker: every team by name, each as its pill, the current one
  ticked, and "No team" at the foot while a value is set. Choosing saves and closes. For anyone
  else the value is the plain pill with the view-only marks (B19): no button, no picker, no
  clear. Picker rows are 44 px tall at phone width, as every picker's are (B18). Two teams that
  share a name show the same pill, as they do in the owning team's select (§ 5).
- **History (R8).** Setting, changing or clearing a team value writes one line in the task's
  history, "changed Reviewed by", with the teams before and after by their current names
  ("empty" for none), marked as through the API when it came that way. Restoring it puts the
  earlier team back and logs the restore, as for every field.
- **Through the API and the MCP (R2, R5, R6).** A team value reads as `{id, name}` or `null`.
  A write takes a team's id, a `{id, …}` object, or a name exactly one team has (ignoring case
  and extra spaces), and `null` to clear. A name no team has, or two teams share, a team that
  doesn't exist, or a value of the wrong kind is refused with a sentence that says which, and
  nothing in the request changes. `create_field` makes a team field; `list_fields` reports it
  with `type: "team"` and no options.
- **Never the owning team (R7).** A team field is content, changed under `Action.TASK` like
  every value. My Tasks, the editing rule and `task.team_id` never read it, and changing the
  owning team never touches it.

### What changes in the database

`src/cairn/db/migrations/007_team_field.sql` ([01](research/01-migration.md)):

```sql
-- Cairn's schema, version 7: a custom field can hold a team.
--
-- Additive only: one more name in field.type's CHECK, one new column and its index; no stored
-- row changes.

-- SQLite can't alter a CHECK in place, and rebuilding `field` means dropping a table five
-- others reference, with foreign keys on (a migration's transaction can't turn them off). A
-- CHECK that only widens may instead be edited in the stored schema, the procedure SQLite
-- documents for loosening a constraint (lang_altertable.html, "Making Other Kinds Of Table
-- Schema Changes"): every stored row already satisfies the new one. The ALTER TABLE below
-- must follow the edit in this same transaction: it re-parses the whole schema (a malformed
-- edit fails and rolls back) and bumps the schema cookie, which the edit alone doesn't, so
-- every open connection reloads the new definition.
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
   AND instr(sql, '''team''))') > 0
   AND instr(sql, '''person''))') = 0;
DROP TABLE migration_guard;

-- A team field's value names its team, as a person field's names its person (user_id).
-- Teams are never deleted, so the reference always holds.
ALTER TABLE task_value ADD COLUMN team_id INTEGER REFERENCES team (id);
CREATE INDEX task_value_team ON task_value (team_id);
```

**Why this form.** The root cause is two facts in `001_initial.sql`: `field.type` is a `CHECK`
over seven names, which SQLite can't alter, and `task_value` keeps one column per kind of value,
none for a team. The column is plainly additive: `ADD COLUMN … REFERENCES` with a NULL default
works on the STRICT, WITHOUT ROWID table with foreign keys on, and is enforced afterwards. The
CHECK is the hard part. The usual answer, rebuilding the table, was probed nine ways through the
real `migrate()` on version-6 databases, one empty and one holding real rows of every kind
([01 § 2](research/01-migration.md)):

- Five tables reference `field` (`field_option`, `project_field`, `task_value`,
  `task_value_option`, and `field_activity` from cycle 1). `PRAGMA foreign_keys = OFF` is
  ignored inside the migration's transaction, as cycle 1's planner found.
- `DROP TABLE field` deletes every row first, which orphans the children: an FK error on real
  data, a pass on an empty test database.
- Renaming `field` away first rewrites all five children to `REFERENCES "field_old"`, even with
  `legacy_alter_table`; on an empty database it "passes" and leaves every later write to
  `field` or `task_value` failing with "no such table".
- One order survives real rows (deferred foreign keys, a TEMP copy, drop, create, re-insert),
  but it rewrites every `field` row, which § 3 says needs its own backup step, and `migrate.py`
  has no per-migration hook: a change to a human-gated file for a one-word widening.

Editing the CHECK's text in `sqlite_schema` touches no row, leaves every child table's text
alone, and passed on both databases with `foreign_key_check` empty and `integrity_check` ok.
Every stored `field` row already satisfies the wider CHECK. The guard turns a text that doesn't
match (a database whose `field` was made some other way) into a failed, rolled-back migration
instead of a silent no-op. The edit alone doesn't bump SQLite's schema cookie, so a connection
opened before it would keep the old CHECK (probed: even the migrating writer still refuses
`team` after an edit-only commit); the `ALTER TABLE` in the same transaction bumps it, and
every connection, `Database`'s per-thread readers included, reloads `field` on its next
statement. The `ALTER` also re-parses the whole schema, so an edit that left `field`'s text
malformed fails there and rolls back (probed). That is why the edit and the column ship in one
file, in that order.

**How the stored rows survive, and § 3's backup.** No stored row is rewritten, so the automatic
`pre-v7` backup that `migrate()` takes before the batch is the way back, as for every additive
migration; `migrate.py` doesn't change. If anything in the file fails, the whole transaction
rolls back to version 6, stored text included. The upgrade test (P1) builds a version-6 database
holding real rows, migrates it, and compares every row and every other table's schema.

`AGENTS.md` § Invariants § 3 gains one line under "Migrations are additive", in the same commit
(a design change): a CHECK that only widens is edited in place in `sqlite_schema`, guarded, and
followed in the same file by DDL that re-parses the schema and bumps its cookie; a table that
other tables reference is never rebuilt in a migration, because foreign keys can't be turned off
there. It points at `007_team_field.sql` as the
example rather than restating the recipe.

### The store (`src/cairn/db/fields.py`, `src/cairn/db/teams.py`)

- `TYPES` gains `"team": "Team"` after `"person"` (the dict's order is the dialog's order);
  `PICKED` gains `"team"`; `WIDTHS["team"] = 120`. The docstring's "one of seven types" says
  eight, and its storage paragraph names `team_id` (001's comment can't change; a shipped
  migration is never edited).
- `Value.team: dict | None` holds `{id, name, colour}`. `VALUES_QUERY` adds
  `LEFT JOIN team tm ON tm.id = v.team_id` and selects `tm.id AS team_id, tm.name AS team_name,
  tm.colour AS team_colour`; `values_of` fills `Value.team` from them through a `_team(r)`
  helper beside `_person`. One set read still serves the whole list (R9), and the plan is a
  `SEARCH` of `team` by its primary key per value row, never a scan
  ([02 § Plan test](research/02-web-and-log.md)).
- `_clean` gains `case "team"`: an id a team has (`SELECT id FROM team WHERE id = ?`), else
  `Invalid("That team isn't here.")`. Every team counts: there is no archive or delete (C1). The
  raw text counts as an id only when `raw.isascii() and raw.isdigit()` and it is below 2**63:
  `"²".isdigit()` is true but `int("²")` raises, and SQLite refuses a larger integer with an
  `OverflowError`; either would be a 500, not R6's refusal.
- `set_value`'s row dict, its `INSERT` columns and its `ON CONFLICT` update each gain `team_id`.
- `teams.named(conn, name) -> list[sqlite3.Row]`: the teams called `name`, ignoring case and
  extra spaces, matched with `casefold()` in Python over the (small, admin-made) team list,
  because SQLite's `NOCASE` and `lower()` fold ASCII only. Used by the API (P3), and left for
  later cycles.

### The log and the history (`src/cairn/db/activity.py`, `src/cairn/web/history.py`)

- `activity.raw` gains `case "team": return value.team["id"] if value.team else None`. A team
  value is logged as its id, as a person's is. Without this case both sides read `None` and
  `record` writes no row at all.
- `history._value` gains `case "team": return names.team(value)`; `_Names.team` already names a
  team by its current name for the owning-team line. A restore goes `put_back` → `set_value` →
  `_clean` by id, and works unchanged once those two know the type (R8).
- The web's value route (`routes/fields.py::set_value`, `_logged`) and restore
  (`routes/tasks.py::restore_value`) need no change: they ask `editing.require(…, Action.TASK)`
  or `Action.RESTORE` and log through `activity.task`, for every type.

### The web (`src/cairn/web/templates/`, `src/cairn/web/routes/fields.py`)

- `fields/add.html`: the `glyphs` map gains `"team"` (a glyph distinct from the others; without
  a key Jinja renders an empty one silently). The kind list comes from `fields.TYPES`, so Team
  appears after Person with no other change, and the options box stays shut (it opens only for
  `*_select`).
- `components/field_value.html`: a `team` branch in the view-only half
  (`<span class="pill {{ value.team.colour | colour }}" title="…">{{ value.team.name }}</span>`)
  and the same pill inside the `.fval__pick` button in the editable half. The empty case falls
  to the existing empty mark. `components/field_cell.html` is unchanged: it opens the popover
  for `field.picked and may_value`.
- `fields/picker.html`: an `{% elif field.type == "team" %}` branch ahead of the person
  `{% else %}`, modelled on the single select: one `picker__item` per team, `role=menuitemradio`,
  `aria-checked`, `is-on` and the tick on the current one, posting `value=<team id>`; a quiet
  "No team" item posting `value=""` while a value is set. The foot's condition becomes
  `field.type in ("single_select", "multi_select")`, so neither a person nor a team field
  offers "Edit options…".
- `routes/fields.py::_picker` passes `teams=teams.everything(conn)` (by name, then id) for a team
  field. `pick` already asks `editing.require(… Action.TASK …)`.
- `components/team_field.html` (the owning team's select) is **not** reused or changed; it is a
  `<select name="team_id">` posting to the task, gated on `assign`.
- No CSS changes: nothing is keyed to a field type, the pill classes exist, and `.picker__item`
  and `.kind` are already 44 px under `(pointer: coarse), (max-width: 719.98px)`.
- `cli/fixtures.py` gains a team field ("Reviewed by") with a value, so `cairn fixtures` still
  makes every type (`tests/test_fixtures.py` asserts it).
- `README.md` says "custom fields of eight types".

### Rights: `rights-before-render`'s extension point

Cycle 3's PLAN is committed (`refactor/rights-before-render`, bce5944). Handlers call
`http.settle(request, tasks=…, project=…, fields=…)` once with the ids they draw, and templates
keep calling the `can_edit(id, kind)` global, which reads the settled answers.
`routes/projects.py::project_page` settles every row's task and `routes/fields.py::_value_changed`
the redrawn cell's task. The team cell is drawn by `field_value.html` and asks
`can_edit(task_id, "task")`, the key every cell asks, so it needs no new settle and no new rights
code on either side of cycle 3, and asks nothing new during render. It must not ask
`("field", …)`; only the picker's foot does, and the picker still asks during render under
cycle 3's Q1 (A). If cycle 3 lands in a different shape, the cell asks whatever the other cells
ask (GOAL → Related materials).

### `/api/v1` and the MCP (`src/cairn/web/api/`, `src/cairn/web/mcp.py`)

Written against `mcp-field-tools` as its GOAL states it; its PLAN is not committed yet
([03](research/03-api-mcp.md)). The reads and `PATCH` need nothing from it (P3); `create_field`,
`list_fields` and `update_task(fields=…)` do (P4). If its PLAN or code exists by the time P4
builds, P4 follows its shape.

- `shape.field_value`: `case "team": return {"id": …, "name": …}` beside `person`, so `GET` a
  task or a list, `get_task`, `list_tasks` and `my_tasks` all carry it, from the one set read.
- `write.py`: a team field's value goes through `_team(conn, value)` in place of `_raw`, as one
  arm of the per-type converter cycle 2 writes for labels (or an `elif` beside its select
  branch). Only `null` clears; every other value is checked by its JSON type, never by
  truthiness, so `0`, `false`, `""`, `[]` and `{}` are refused, not taken as a clear:
  - a JSON integer (not a bool) is an id; one below 1 or at or above 2**63 is answered as an id
    no team has, before SQLite sees it;
  - an object is `{id: <integer>, …}`; one whose `id` is missing or not an integer (`true`
    included), or that carries `label` (a select option's shape pasted into the wrong field), is
    the wrong kind;
  - a JSON string is a name, matched through `teams.named`; a blank one is the wrong kind.

  Every refusal raises `cairn.db.tasks.Invalid`, which `/api/v1` answers as 400 and the MCP as
  a tool error; the whole `PATCH` or `update_task` is one `db.write()`, so a refusal anywhere
  leaves nothing changed and nothing logged (R6).

  | Case | Sentence |
  |---|---|
  | an id no team has | `That team isn't here.` (from `_clean`, as the web says it) |
  | a name no team has | `No team is called "<name>".`, plus ` Give an id as a number.` when the string is all digits |
  | a name two or more teams have | `<n> teams are called "<name>"; give the one you mean by its id.` |
  | anything else (a list, a bool, a float, a blank string, an object without an integer `id` or with `label`) | `A team is its id, its {id, …} object, or its name.` |

  If cycle 2 prefixes per-key refusals with the key (its R2), these sentences take its prefix,
  and the tests assert it. If cycle 2 settles digit strings for option labels differently (a
  digit string as an id), the team arm follows that rule instead, so one string means one thing
  across a request's fields.
- `create_field` / `POST /api/v1/fields`: takes `type: "team"` because cycle 2 checks types
  against `fields.TYPES`; where it lists the seven names (a `Literal`, a docstring, the
  server's instructions), the list gains `team`. Options on a team field are refused with cycle
  2's sentence for a type without options, because `team` isn't in `fields.SELECTS`.
- `list_fields` / `GET /api/v1/fields`, `GET /api/v1/projects/{id}/fields`: a team field is
  `{id, name, type: "team"}` with no options, as a person field is.
- `update_task`'s docstring and the server's instructions say a team value is an id, an object
  or a name. No new tool and no annotation change: `update_task` already says it changes data.
- `docs/api.md` and `docs/mcp.md`: the value shapes, the write forms, the refusals, and the type
  list (eight), in the same commit.

### What `section-groups` (and `list-sort`) take from this cycle

The GOAL's Outcome names what the later list-view cycles build on. Concretely:

- **A groupable type.** `fields.TYPES["team"]` and `Field.type == "team"`, so `section-groups`
  can offer each team column as a group level (its R2: single-select, team and person columns).
- **Each value's team in the one set read.** `fields.values_of(conn, task_ids, field_ids)`,
  unchanged in signature, returns `Value.team = {"id", "name", "colour"}` for every task holding
  a team, in two set queries whatever the number of tasks (R9). Groups key on `team["id"]`, order
  by `team["name"]` ignoring case, and draw each header as the team's pill
  (`pill {{ team.colour | colour }}` with the name, the markup the cell uses). `list-sort` sorts
  by the same name, empty last.
- **"No value" as no value.** A task without a team value has no `task_value` row, so it is
  absent from `values_of`'s answer (or its `Value.team` is `None`); clearing deletes the row.
  There is no sentinel team.
- **Setting a value from a group's add-task row,** under the editing rule (R4, R7): ask
  `editing.require(conn, user, task_id, Action.TASK, VALUES)`, then, in the add's own
  `db.write()`, `fields.set_value(conn, task_id, fld, str(team_id))` and log it as
  `routes/fields.py::set_value` and `_logged` do today (`activity.raw` of
  `fields.value(conn, task_id, fld.id)` before and after, then `activity.task(conn, who,
  task_id, f"field:{fld.id}", before, after)`). The web posts an id, so names never enter that
  path.
- **No migration of their own for a team.** `task_value_team` is the index a lookup by team
  would use, should a later cycle want one.

### Requirement → design map

| R-ID | Design element(s) that satisfy it |
|------|-----------------------------------|
| R1 | `TYPES["team"]` after `person`; `add.html`'s glyph; the dialog's kind list from `TYPES`; `add_column` unchanged; `.kind` 44 px at phone width |
| R2 | `team` in `TYPES`, not in `SELECTS`; cycle 2's type checks and options refusal; `list_fields` shape (P4) |
| R3 | `Value.team` from the join; the pill in `field_value.html` (row and pane); the existing empty mark; names and colours read live from `team` |
| R4 | `PICKED`; the picker's team branch from `teams.everything`; "No team"; the foot limited to selects; the view-only branch under `can_edit(task_id, "task")`; 44 px picker rows |
| R5 | `shape.field_value`'s team arm; `write._team` (id, object, name via `teams.named`, `null`) |
| R6 | `_clean`'s unknown id; `_team`'s name, ambiguity and kind refusals as `tasks.Invalid`; one transaction per request |
| R7 | team values only under `Action.TASK` through the existing value routes and `_set_values`; nothing that reads `task.team_id` reads `task_value` |
| R8 | `activity.raw`'s team arm; `history._value` through `_Names.team`; restore through `_clean`; `via_api` from the existing actor |
| R9 | `VALUES_QUERY`'s `LEFT JOIN team` carrying id, name and colour; `task_value_team` index |

## 3. Invariant gate (AGENTS.md constitution check)

Checked against `AGENTS.md` § Invariants before research and again against this design.

- **§ 1 Visibility** — a value is set only on a task the writer can see (`editing.require` asks
  visibility first); a task's reads still go through `can_see_task`. The picker and name
  resolution list teams, which everyone signed in may already read (`/teams`), so they reveal
  nothing new. An id inside a request that names no team answers 400 with "That team isn't
  here.", like a person; a team is not a visibility-scoped object, so 404 doesn't apply.
- **§ 2 Editing and the log (human gate)** — every team write goes through a route or API
  function that already calls `editing.require(…, Action.TASK, …)` (or `RESTORE`), and logs in
  the same transaction through `activity.task`; no new unsafe route, so the route walk is
  unchanged. Templates ask the same `can_edit(task_id, "task")` the other cells ask, through
  `rights-before-render`'s settled answers. The owning team and the rule are untouched (R7).
- **§ 3 The database (human gate)** — `007` is a new numbered file; no shipped migration is
  edited. It rewrites no stored row, so the automatic backup suffices and `migrate.py` doesn't
  change. The `writable_schema` edit is the one bend (deviation table). `team_id` follows 001's
  conventions (`INTEGER`, a foreign key with an index). Writes stay inside `db.write()`; name
  resolution reads the team list inside that transaction, which is fast (a handful of rows).
- **§ 7 The MCP (human gate)** — no new tool; `update_task`, `create_field` and `list_fields`
  stay thin over the `/api/v1` functions, as the key's owner. No annotation changes.
- **§ 8 The interface** — one set of templates; the picker is the same popover fragment; 44 px
  rows and kinds at phone width; nothing reachable only by hover; no CSS, script or vendored
  file changes, so `assets.VERSION` and the service worker are untouched.
- **§ 9 Tests** — per-test data directories; made-up people at `example.org` and invented team
  names ("Program committee", "Volunteers", "Reviewers").
- **§ Conventions** — `README.md`, `docs/api.md` and `docs/mcp.md` in the commits that change
  what they describe; § Invariants § 3 in the commit that adds `007`; no module added, so
  `docs/architecture.md`'s map is unchanged; no R#/P# ids in source or tests.
- High-blast-radius paths touched: `src/cairn/db/migrations/` (new `007`) and
  `src/cairn/web/mcp.py` (docstrings and instructions). `migrate.py`, `editing.py`,
  `visibility.py` and `http.py` are not changed.

### Deviation justifications

| Deviation | Why needed | Simpler alternative rejected because |
|-----------|-----------|--------------------------------------|
| `007` widens `field.type`'s CHECK by editing `field`'s text in `sqlite_schema` under `PRAGMA writable_schema`, with a guard, instead of SQL DDL. A new technique in this repo, recorded in § 3. | SQLite can't alter a CHECK, and `field` is referenced by five tables while foreign keys can't be turned off inside `migrate.py`'s transaction. | **Rebuilding `field`:** seven of nine orders fail on real rows (two "pass" on an empty database while breaking it); the one that survives rewrites every `field` row, which § 3 says needs its own backup step, so `migrate.py` (human gate) would change too. **Storing a team field as `person` with a settings marker:** no schema change, but one type with two meanings, against "one representation per kind of value". |

Read against the R-IDs it touches: R1, R2 and R9 hold as worded (a field of type `team` exists
and its values are read in the one set read); no R-ID is narrowed. If the human gate refuses
`writable_schema`, the fallback is the deferred-FK rebuild plus a per-migration backup hook in
`migrate.py` ([01 § Fallback](research/01-migration.md)), which changes P1 only.

## 4. Rabbit holes (resolved)

- **Can `field` be rebuilt under `migrate.py`?** Only one way, and it rewrites every row; the
  CHECK is edited in place instead, with a guard and a cookie-bumping `ALTER` in the same file
  ([01 § 2](research/01-migration.md)).
- **Does an edited CHECK reach open connections?** Not by itself on SQLite 3.53: the edit
  doesn't bump the schema cookie. The `ALTER TABLE` in the same transaction does, and every
  connection, readers included, reloads (probed). The upgrade test opens a connection before
  migrating and checks it accepts `team` after ([01 § 2](research/01-migration.md)).
- **A column or a table for the value?** A column: R9 costs one join in the existing set read
  ([01 § 1](research/01-migration.md)).
- **The plan test and one-row tables.** After `ANALYZE`, SQLite scans a LEFT JOIN target with
  exactly one row; the extended test makes two teams and asserts the `SEARCH`
  ([02](research/02-web-and-log.md)).
- **Rights after cycle 3.** No new rights code: the team cell asks the key every cell asks
  ([02 § Rights](research/02-web-and-log.md)).
- **Names that aren't unique, and Unicode case.** Resolved in Python with `casefold()` inside
  the write; a JSON string is a name, an integer an id
  ([03 § Name resolution](research/03-api-mcp.md)).
- **Silent no-ops.** Two traps found by two briefs: without `activity.raw`'s team case no history
  row is written, and today's `_raw({"name": …})` clears a value instead of refusing it. Both
  are tested (R8, R6).
- **Adversarial review (ran once, against the GOAL and this design, with a lab).** It confirmed
  the migration's claims on a real v6 database (the 8-statement split, every connection
  reloading, an edit-only commit leaving even the writer refusing `team`, a malformed edit
  failing at the `ALTER` and rolling back) and found no HIGH problem in `007`. What it changed:
  - **HIGH, R9's test.** Handlers and templates run on worker threads, each with its own
    reader, so a trace on the test thread's connection counts 0 statements and the "with minus
    without" difference is 0 − 0 whatever a template does. The test now counts on every
    connection (a trace added through a patched `cairn.db.connect`), warms up first, gives every
    task a team value, runs for an editor and a view-only viewer, and asserts the difference is
    at least 2 and equal at N = 2 and N = 40 (its lab measured 3 and 3 for an editor, 2 and 2 for
    a viewer, with a person column).
  - **R6's falsy values.** `0`, `false`, `""`, `[]` and `{}` would pass an `if not value: clear`
    build; they are now refused (only `null` clears) and tested from a value that is set, so a
    silent clear shows.
  - **P3 no longer waits whole on `mcp-field-tools`.** The API's reads and `PATCH`, and the
    MCP's reads, need nothing from it; they are P3. Only `create_field`, `list_fields` and
    `update_task(fields=…)` are P4.
  - **500s instead of refusals.** `"²"` passes `isdigit()` and breaks `int()`; an id of 2**63 or
    more overflows SQLite. The team arm checks ASCII digits and bounds the id; both are tested.
    The person arm has the same `isdigit()` flaw on `main` (seeded, § 5).
  - **The fails-whole test** now alters `field`'s text in a way that still parses and asserts the
    guard's own message, so a guardless `007` can't pass it by failing elsewhere. The guard also
    checks `'person'))` is gone, and `007`'s comment and the § 3 line say the `ALTER` must
    follow the edit.
  - **Smaller tightenings:** an object carrying `label` (a select option pasted in) or
    `{"id": true}` is refused; an all-digit name gets "Give an id as a number."; R4's viewer is
    outside a listed team and the order is by name; R8 asserts the logged values are integer
    ids; R5 uses "Straße"/"STRASSE" so `casefold()` is told from `lower()`; refusals assert
    cycle 2's key prefix if it has one.

## 5. Risks & open questions

- **Open question (human gate): `writable_schema` in a migration.** Recommended: accept it, for
  the reasons in § 2 and the deviation table. Its failure modes are loud and safe: a text that
  doesn't match, or a SQLite build with `SQLITE_DBCONFIG_DEFENSIVE` on, fails the migration,
  rolls back to version 6, and the app doesn't start, with the `pre-v7` backup beside it. The
  alternative is the rebuild plus a `migrate.py` backup hook.
- **Production's SQLite is unverified.** The image is `python:3.14-slim` (Debian trixie; SQLite
  3.46.1, from memory, not checked). Nothing `007` relies on is newer than 3.46, and DEFENSIVE is
  off by default in SQLite and in Python, but no run here used that build, and a merge to `main`
  deploys. **A human check before landing**: in the image CI builds, run
  `python -c "import sqlite3; c = sqlite3.connect(':memory:'); print(sqlite3.sqlite_version, c.getconfig(sqlite3.SQLITE_DBCONFIG_DEFENSIVE))"`
  and expect a version of at least 3.35 and `False`; better, run `cairn init` on a copy of a
  version-6 database there. Listed in the last phase's human checklist.
- **The `pre-v7` backup isn't kept.** Retention deletes it after `backup_keep` scheduled runs
  (pre-existing). Seeded as `issues/migration-backup-kept.md`; not fixed here.
- **Cycle 2's surface is a GOAL, not code.** The branch builds after a rebase onto cycles 1–3,
  and only P4 needs `mcp-field-tools`. If it hasn't landed when P4 is due, P4's precondition is
  red and P4 stops there; whether to wait, or to land P1–P3 and leave the team type to
  `mcp-field-tools` (the GOAL: whichever lands second extends the other), is the foreman's call.
  If it landed in a different shape (a different converter, a refusal prefix, a test helper),
  P4 follows it and notes the amendment in its commit body.
- **The person arm's `isdigit()` 500** (`fields._clean`: `"²"` passes `isdigit()`, then
  `int()` raises, and the web route catches only `Invalid`). Pre-existing on `main`; seeded as
  `issues/field-value-id-parse.md`. The team arm doesn't repeat it.
- **Two teams with the same name** draw identical pills in the picker and the cell, as they do in
  the owning team's select today. The GOAL doesn't ask to tell them apart; accepted, not seeded.
- **A team field's value can name the owning team.** Allowed and meaningless to the rule: it
  grants nothing (R7's test sets a value naming the viewer's own team and checks it grants no
  right).

## 6. Verification strategy

All new tests go in one new file, `tests/test_team_field.py`, reusing `tests/test_editing.py`'s
`people` and `world` fixtures (two teams: Program committee with Bo, Volunteers with Di) and
`tests/test_mcp.py`'s session helpers. One existing test is extended in place:
`tests/test_fields.py::test_a_list_loads_its_values_in_set_queries`. Each R-ID's test fails on
the base, because the base has no `team` type ("Pick a kind of field."), no `007`, and no team
arms; none is a pin, since every R-ID is new behaviour. R7's second half (changing the owning
team leaves the value) can only be written once a team value can exist, so it is red on the base
for the same reason.

| R-ID | Phase | Test (`tests/test_team_field.py` unless named) | Asserts |
|---|---|---|---|
| — (§ 3) | P1 | `test_upgrading_to_7_keeps_every_row` | a v6 database holding real rows of every kind (fields of all seven types, one archived; options, one archived; columns; values in every `task_value` column; multi-select rows; `field_activity` rows; task history with a restore), with a second connection opened through `cairn.db.connect` before migrating (which loads the schema): `migrate` applies exactly `007_team_field.sql` and writes a `pre-v7` backup; every table's pre-migration columns are equal row for row; every schema entry is equal except `field` (old text with exactly the one replacement) and `task_value` (gains `team_id`), plus `task_value_team`; `foreign_key_check` empty, `integrity_check` ok; both connections accept a `team` field and refuse a bogus type; a value naming a missing team is refused |
| — (§ 3) | P1 | `test_the_migration_fails_whole_when_the_check_doesnt_match` | with `field`'s stored text altered so the replace can't match but the text still parses (`'person' ))`), `migrate` raises `CHECK constraint failed: matched = 1`, the version stays 6, and the schema is unchanged |
| R9 | P1 | `tests/test_fields.py::test_a_list_loads_its_values_in_set_queries` (extended) | with a team column, two or more teams and `ANALYZE`: no scan outside `json_each`, and a `SEARCH` of `team` by its primary key |
| R9 | P1 | `test_team_values_cost_the_same_reads_for_2_and_40_tasks` | statements counted on **every** connection (a trace added through a patched `cairn.db.connect`), after one warm-up request; every task holds a team value; for an editor and for a view-only viewer, the project page's count with the team column minus without it is at least 2 and the same at N = 2 and N = 40; `values_of` gives each value `{id, name, colour}` |
| R6 (web) | P1 | `test_the_web_refuses_a_team_that_isnt_there` | from a task whose team value is set, `POST /t/{id}/fields/{fid}` with an id no team has, `"0"`, `"²"` and `"9223372036854775808"` each answer 400 "That team isn't here." (never a 500), with the value and the log unchanged |
| R7 (web) | P1 | `test_a_team_value_is_not_the_owning_team` | Bo may set a team value exactly where he may set the Stage select (owned: yes; stray: 403 with the rule's sentence); setting `owned`'s value to Volunteers doesn't put `owned` in Di's My Tasks or let Di change it; `task.team_id` is unchanged; changing `owned`'s owning team leaves its team value as it was |
| R8 (web) | P1 | `test_a_team_value_is_logged_and_restored` | set, change, clear on the web: three rows whose logged `before`/`after` are integer team ids (or null), and three history lines naming the field and the teams by current name ("empty" for none), still right after a rename; restoring puts the team back and logs the restore |
| R1 | P2 | `test_the_dialog_offers_team_beside_person` | the dialog's kinds list Team right after Person; posting it makes a `team` field shown as the project's last column |
| R3 | P2 | `test_a_team_value_draws_the_teams_pill` | row and pane show `pill <colour>` with the name, the owning team's pill markup for the same team; unset shows "—"/"Empty"; after a rename and recolour the next render shows both while the `task_value` row is unchanged |
| R4 | P2 | `test_the_team_picker_lists_every_team` | as Bo (on one team only), the picker lists every team, by name order, each as its pill, ticks the current one, offers "No team" only while set, offers no "Edit options…"; choosing posts and stores |
| R4 (B19) | P2 | `test_a_viewer_who_cant_edit_sees_a_plain_team_pill` | for Cy: the plain pill with `fval--still`, no `popovertarget`, no clear, `edit_controls == []`, and the picker route answers 403 |
| R1, R4 (B18) | P2 | smoke step 4 and `tests/browser/step10.py` | desktop: the dialog makes "Reviewed by" (Team) and the row picks "Program committee"; phone (393 × 852): the dialog's Team kind and every team picker row are at least 44 px tall, with no sideways scroll |
| R5 | P3 | `test_a_team_value_reads_and_writes_through_the_api` | reads `{id, name}` or `null` on `GET` task and list, `get_task`, `list_tasks`; `PATCH` writes by id, by object, and by a name in another case (a team "Straße" named "STRASSE"); `null` clears; a rename shows in the next read |
| R6 | P3 | `test_a_bad_team_value_is_refused_through_the_api` (parametrized) | from a set value, with a title change in the same `PATCH`: a name no team has, an all-digit name, a name two teams share in different case, an id no team has, `0`, 2**63, `false`, `true`, `1.5`, `""`, `[]`, `[id]`, `{}`, `{"name": …}`, `{"id": true}`, an option's `{id, label}`: the sentence (with cycle 2's key prefix if it has one), a 400 never a 500, and nothing changed or logged |
| R7 | P3 | `test_a_team_value_through_the_api_is_not_the_owning_team` | the rights split of R7 through `PATCH`; owning team, My Tasks unchanged |
| R8 | P3 | `test_team_value_changes_through_the_api_are_marked` | the history lines from `PATCH` are marked through the API, log integer ids, and name the teams |
| R2 | P4 | `test_create_field_makes_a_team_field`, `test_list_fields_reports_a_team_field` | through the MCP and `/api/v1`: a team field is made and listed with `type: "team"` and no options; options on it are refused with nothing made |
| R5–R8 (MCP writes) | P4 | `test_update_task_sets_a_team_value`, `test_update_task_refuses_a_bad_team_value` (parametrized as P3's), `test_a_team_value_through_the_mcp_is_not_the_owning_team` | `update_task(fields=…)` by id, object and name; the same refusals and rights split as `PATCH`; history marked through the API |

Each phase's `verify:` is the lint, the whole suite, and its own tests by node id, so a test that
build forgets to write fails the gate (pytest answers "not found"). P2's adds the smoke. P3's
adds the `docs/api.md` check. P4's is the profile's full verify plus its tests and the
`docs/mcp.md` check.

**What no gate can see** (checklist items in the phase bodies):

- P2: a person looks at the smoke's step-4 shot and a phone shot of the team picker, light and
  dark: the pills read as the owning team's do, and the Team kind sits beside Person.
- P4: the production-SQLite check in § 5, in the image CI builds, before landing.

**Timing.** On the base (this host): `uv run pytest` 37.5 s for 224 tests; the smoke 56.5 s
(13 steps). This cycle adds about twenty tests, two of them parametrized over some sixteen bad
values, and two that build and migrate small databases (about 0.3 s each); it extends smoke
steps 4 and 10 by one field and a few phone checks. Estimate: pytest about 41 s, smoke about
59 s. Not a real increase; P4 measures and reports both against `main`.

---

*Backing research: [`research/00-digest.md`](research/00-digest.md).*
