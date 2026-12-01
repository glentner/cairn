# PLAN — Changes to the shared field library are logged

> **Status:** Draft for review · **Last updated:** 2026-12-01
> **Authoritative technical design.** The *how*. Vision/contract is [`GOAL.md`](GOAL.md);
> the phased executable roadmap is [`TECH.md`](TECH.md). Backing detail is in
> [`research/`](research/). Every design element traces to a GOAL R-ID.

## 1. Summary

Library changes get their own log table, `field_activity`, which a new migration adds beside
`activity` without touching any stored row. Each library route writes one row per value that
changed, in the transaction that makes the change, through a new `activity.field(...)` that sits
beside `activity.task` and `activity.project`. Each row belongs to a field (and to an option, for
an option's change), never to a project. A task's history and every existing row are left exactly
as they are. There are two phases: the table and its upgrade test first, then the routes, which
land with the widened § Invariants § 2.

## 2. Design

### What changes in the database

One new table, created by a new `src/cairn/db/migrations/006_field_activity.sql`. No existing
table, column, index or row changes.

```sql
-- Cairn's schema, version 6: changes to the shared field library are logged.
--
-- Additive only: one new table and its indexes; no stored row changes.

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
-- A field's history, its options' included, newest first.
CREATE INDEX field_activity_field ON field_activity (field_id, id DESC);
CREATE INDEX field_activity_option ON field_activity (option_id) WHERE option_id IS NOT NULL;
CREATE INDEX field_activity_actor ON field_activity (actor_id);
```

The table follows `001_initial.sql`'s conventions: `STRICT`, an `INTEGER PRIMARY KEY`, instants
as UTC text, and an index on every foreign key (the partial index on `option_id` has a precedent
in 005's `task_trashed_with`). A row records who made the change (`actor_id`), when (`at`), the
field (`field_id`) and option (`option_id`), what changed (`what`), the value before and after
(raw JSON, as `activity` keeps them), and whether it came through the API (`via_api`). These are
the facts a project's or a task's row records (R1). There is no `project_id` (R8), and no
`restores`, because restoring a library value is a non-goal.

What each change writes (`what`, then before → after):

| Change | Row about | `what` | before → after |
|---|---|---|---|
| Create a field (R2) | the field | `created` | `null` → `{"name", "type", "settings"}` |
| … and each option it starts with (R2) | the option | `created` | `null` → `{"label", "colour"}` |
| Rename a field (R3) | the field | `name` | old name → new name |
| Number places (R3) | the field | `precision` | int → int |
| Number unit (R3) | the field | `unit` | text or `null` → text or `null` |
| Add an option (R4) | the option | `created` | `null` → `{"label", "colour"}` |
| Rename, recolour an option (R4) | the option | `label`, `colour` | old → new |
| Archive, restore an option (R4) | the option | `archived` | `false` ↔ `true` |
| Move an option (R5) | the moved option | `order` | the field's option ids → the same ids reordered |

The values are the ones stored, read back inside the transaction, never the form's raw text.
`clean_name` collapses spaces, so saving " Stage " over "Stage" changes nothing and writes
nothing. `archived` is a boolean, as a project's archive is logged, not the archive instant. That
way archiving an option that is already archived writes nothing, even though
`fields.archive_option` rewrites its `archived_at`. `order` lists archived options too, in their
places, because the dialog shows them there and `_swap` counts them.

### Why this form

Q1 ruled that an entry belongs to the field. The log's target is a project or a task, and that
is enforced by a `CHECK` in `003_editing.sql`. There were two ways to hold field entries
([research/01](research/01-schema.md)):

- **Widen `activity`'s target.** SQLite can't alter a `CHECK`, so this means rebuilding the
  table: create a new one, copy every row, drop the old one, rename. Probed under `migrate.py`,
  it has three problems. `PRAGMA foreign_keys = OFF` is ignored inside the migration's
  transaction. The obvious rebuild order fails with a foreign-key error on any database that
  holds a restore row, yet passes on a fresh test database, so CI would stay green while real
  upgrades fail. And it rewrites every stored row, so § 3 calls for a backup step of its own,
  which `migrate.py` has no hook for. Even rebuilt, the table would fit poorly. `target_id` has
  no foreign key and there is no option column, so an option's entry couldn't be found from its
  field without another column.
- **An additive companion table** (chosen). One `CREATE TABLE` and three indexes. It changes no
  stored row, needs no change to `migrate.py`, and carries real foreign keys to the field and
  the option. No reader of `activity` can reach it: `of_task` (the task pane), `get` (restore)
  and `of_project` read only `activity`. So R7 holds by design rather than by a `WHERE` clause.

The companion table carries less risk both to existing rows and to the task pane's history.

### How the migration is made safe

- **It adds and changes nothing else.** Every existing table and row is byte-for-byte as it was,
  and the upgrade test checks this.
- **It takes a backup first.** `migrate.py` already backs up any database that holds data
  (`backup.run(..., reason="pre-v6")`) before applying a migration. Because 006 rewrites no stored
  data, § 3 asks for no extra backup step.
- **It is one transaction.** `migrate.py` applies each migration inside one `db.write()`, so a
  failure leaves the database at version 5 and unchanged.
- **The foreign keys can't block anything.** Nothing deletes a `field` or a `field_option` row,
  and a library entry is always written after the row it names exists.
- **It is tested at the old schema with real rows.** The test builds a database at version 5
  through `cairn.db` itself: users, a project, two tasks, a text and a select field shown as
  columns, values set, task, project and column `activity` rows, and a restore, which writes a
  `restores` row. It records `iterdump()` and the task pane's history lines (`history.lines`),
  migrates, and asserts four things:
  - only `006_field_activity.sql` ran;
  - a pre-v6 backup exists;
  - every row of the old tables is unchanged, and the only new schema entries are the table and
    its three indexes;
  - `history.lines` returns the same lines (ids, who, text, before, after, restorable), and the
    pane, served by an app opened on the upgraded file, shows each line's text.

### Writers and readers (`src/cairn/db/activity.py`, `src/cairn/web/routes/fields.py`)

`activity.field(conn, who, field_id, what, before=None, after=None, *, option_id=None)` writes one
row and returns its id, or returns None when before equals after, the rule `record` already
follows. `activity.of_field(conn, field_id)` returns a field's rows, options' included, newest
first (R8). The module docstring widens to say the log covers the library, in its own table.
`cairn.db.fields` stays free of logging: the code that makes a change writes its row, as § 2
says, so `cairn fixtures` writes no entries.

Each route keeps its order: 404, then `editing.require` (403), then validation, then
`with db.write() as conn:`. Inside that one transaction it reads the before value, makes the
change, reads the after value, and writes the row. A refusal or an invalid value either returns
before the write opens, or raises inside it and rolls the row back with the change (R6).

| Route (`routes/fields.py`) | Inside the existing `db.write()` |
|---|---|
| `add_column`, new-field branch | after `fields.create` and each `fields.add_option`: one `created` row for the field (from `fields.get`) and one per option (from `fields.option`); the project's `column` row stays |
| `update_field` | `old = fields.get(conn, id)`; update; `new = fields.get(conn, id)`; rows for `name`, and for a number, `precision` and `unit` (`settings.get("unit")`, so `null` when there is none) |
| `add_option` | `created` on the new option, `{label, colour}` read back |
| `update_option` | `old = fields.option(conn, id)`; update; `new = …`; rows for `label` and `colour` |
| `archive_option` | `was = old["archived_at"] is not None`; archive or restore; row `archived`, was → now |
| `move_option` | the ids from `fields.options(conn, fid, archived=True)` before and after the move; row `order` with `option_id` set to the moved option; a move past either end leaves the list equal and writes nothing. `to` other than `up`/`down` opens no transaction, as today |

`who` is `actor(request)`, as for columns and values; `via_api` is false on these routes, because
the web is the only way the library changes (GOAL non-goal).

### What a later project-history screen would read

`issues/project-history.md` gives a project's history its screen. It would read the project's
own rows from `activity` (`of_project`), merged by `at` with the entries of every field the
project shows:

```sql
SELECT fa.* FROM field_activity fa
  JOIN project_field pf ON pf.field_id = fa.field_id
 WHERE pf.project_id = :project
 ORDER BY fa.id DESC
```

That includes changes made before the project added the field, and a field no project shows
still keeps its record (Q1 (a)). Both indexes the join needs already exist. Ids can't be compared
across the two tables, so the merge breaks ties on (`at`, table, `id`). That screen is not built
here.

### Tests (`tests/test_field_activity.py`, new)

The file reuses `test_editing`'s `db`, `people` and `world`, and `test_fields`' `add_field` and
`option_ids`. It reads the new table through `activity.of_field`, or with raw SQL where a test
needs the columns. "Red on `origin/main`" names the reason the test fails there.

| R-ID | Test | Phase | On `origin/main` |
|---|---|---|---|
| R8 (migration) | `test_upgrading_keeps_every_row_and_the_task_history`: the version-5 database above, migrated | P1 | **red**: no 006, so nothing is applied |
| R8 | `test_an_entry_belongs_to_its_field_not_a_project`: `activity.field` rows for a field shown in two projects; both columns removed, then added to a third; `of_field` still returns every row; the table has no project column | P1 | **red**: no `activity.field` |
| R8 | `test_field_entries_are_read_by_index`: `EXPLAIN QUERY PLAN` of `of_field` uses `field_activity_field` (no `SCAN`, no temp B-tree), as `test_editing_queries_use_indexes` does | P1 | **red**: no table |
| R1 | `test_an_entry_records_who_when_what_and_how`: Ada renames `world.stage`; one row: Ada, `at` in the UTC form, the field, no option, `name`, JSON before and after, `via_api` 0 | P2 | **red**: no rows written |
| R2 | `test_creating_a_field_logs_it_and_its_options`: a number field with places and unit, and a select made with `"Seed\nSprout\n\nBloom\nSprout"`; `created` rows for each field and its three options, before `null`; the project's `column` row still written | P2 | **red** |
| R3 | `test_renaming_and_number_settings_log_each_change`: a rename alone, then places 0 → 2 and unit none → `h` in one save: one row per changed value, and none for the unchanged name | P2 | **red** |
| R4 | `test_option_changes_are_logged`: add, rename, recolour, archive, restore; one row each with `option_id`; add's before `null` | P2 | **red** |
| R5 | `test_moving_an_option_logs_the_order`: an option moved up past an archived neighbour; one `order` row whose before and after are the field's option ids, archived ones included | P2 | **red** |
| R6 | `test_a_refused_or_empty_change_logs_nothing`, parametrised. Refusals: 403 (Cy) on every library route; 404 (field 99999, an archived field, option 99999, `add_option` on a text field); 400 (a blank name, places `9`, colour `plaid`, a blank label); a create refused in the dialog. No-ops: same name, settings resubmitted, first option up, last option down, `to=""`, archive an archived option, restore a live one, same label, same colour. The table's row count is unchanged after each | P2 | **red**, but only because the table is missing (see § 5) |
| R7 | `test_library_changes_leave_task_history_as_it_was`: `stage` set on a task; then rename the field, rename, recolour, archive and move its options; the pane's history lines are the same lines, none names a library change, and old rows read in the new label as they do today | P2 | **green**: pins today's behaviour |
| R7 | `test_library_changes_write_no_project_or_task_rows`: `activity`'s row count is unchanged by every library change except creation's one `column` row. `test_every_change_writes_its_activity_row` and the other existing activity tests stay unchanged | P2 | **green**: pins today's behaviour |
| R8 | `test_entries_are_found_from_the_field_whichever_project_showed_it`: the same field edited from two projects' dialogs and from My Tasks; `of_field` returns all of them, and none names a project | P2 | **red** |

`tests/test_editing.py::test_every_write_route_asks_can_edit` already posts every library route
as someone without the right, and asserts a 403 and an unchanged `iterdump()`. The new table is
inside that snapshot, so the walk also checks R6's 403 half, with no edit.

### Requirement → design map

| R-ID | Design element(s) that satisfy it |
|------|-----------------------------------|
| R1 | `field_activity`'s columns; `activity.field` takes the same `Actor` as `task` and `project` |
| R2 | `add_column`'s new-field branch writes `created` for the field and each starting option, beside the `column` row |
| R3 | `update_field` compares the stored name, `precision` and `unit` before and after, one row each |
| R4 | `add_option` (`created`), `update_option` (`label`, `colour`), `archive_option` (`archived`) |
| R5 | `move_option` logs `order`, the field's option ids with archived ones included |
| R6 | rows written after 404, 403 and validation, inside the transaction a late refusal rolls back; `activity.field` skips equal values |
| R7 | a separate table that no reader of `activity` touches; no change to `activity`, `of_task`, `history.py` or any existing writer |
| R8 | `field_id NOT NULL`, no project column, `activity.of_field` and its index |

## 3. Invariant gate (AGENTS.md constitution check)

Walked against the GOAL before research and against this design after it. The change touches
§ 2, § 3, § 9 and § Conventions, and reads § 1.

- **§ 1 Visibility.** No route changes its order: 404 for an unreachable field or option comes
  before 403. `of_field` is a database function with no route, and a later screen applies
  visibility through the project it shows (the join above).
- **§ 2 Editing and the activity log.** Every library route still calls `editing.require` before
  any write; rows are written only inside the existing `db.write()`, after it.
  `test_every_write_route_asks_can_edit` needs no edit, because no route is added. Templates
  are untouched. The bullet "Every change to a project or task writes activity rows …" widens to
  the library and names `field_activity`. The known-limitation line for `field-library-activity`
  is removed in the same commit as the route changes (P2).
- **§ 3 The database.** Every write stays in `with db.write() as conn:`. The migration is a new
  numbered file. No shipped migration is edited, and no stored row is dropped or rewritten, so
  the automatic pre-migration backup is enough (the upgrade test checks that it ran). The
  table follows 001's conventions, and `test_foundation.py`'s STRICT and foreign-key-index
  checks cover it. Pragmas are untouched.
- **§ 9 Tests.** The new tests use conftest's per-test directories, and the migration test uses
  its own `tmp_path`. The people are made up, at `example.org`.
- **§ Conventions.** The design change updates § 2 in P2's commit. `docs/architecture.md`'s
  **Activity** paragraph and the `routes/fields.py` and `db/activity.py` docstrings say the
  library is logged, each in the commit that makes it true. No module is added, so the map is
  unchanged. No R or P ids appear in source.

### Deviation justifications

| Deviation | Why needed | Simpler alternative rejected because |
|-----------|-----------|--------------------------------------|
| — | — | — |

Each design choice was read against the R-IDs' wording, and none needs a row:

- R2 is met by one `created` entry holding name, type and settings, plus one per option: "entries
  recording the new field's name, type and settings".
- R3's "places" is the stored `precision` key.
- R5's "the field's option order" includes archived options, because that is the order the
  field's dialog shows.

## 4. Rabbit holes (resolved)

- **Widen `activity`, or add a table?** Add one. The rebuild fails only on databases that hold
  restore rows, cannot turn foreign keys off inside `migrate.py`'s transaction, and needs a
  backup hook `migrate.py` lacks ([research/01](research/01-schema.md)).
- **What a before value is when the db functions return nothing.** Every route reads before and
  after inside its write, the way `move_column` and `set_value` already do
  ([research/02](research/02-write-paths.md)).
- **No-ops the db layer doesn't catch.** None of `update`, `update_option`, `archive_option` or
  `move_option` skips an unchanged save. Comparing the stored values with `activity.field`'s
  equal-values rule covers every case ([research/02](research/02-write-paths.md)).
- **Archived options in the order** are included ([research/00-digest](research/00-digest.md)).
- **Testing an upgrade with real rows.** This follows
  `test_attachments.py::test_the_migration_is_additive`'s monkeypatched `available()`. Its `[:4]`
  slice keeps it valid once 006 exists ([research/03](research/03-tests.md)).
- **A unit can't be cleared**, pre-existing and not a logging defect. It is deferred to
  `issues/field-unit-clear.md` with a `ROADMAP.md` entry, both filed with this plan.
- **Adversarial design review:** not run. Trigger 3 doesn't fire, because the deliverable is a
  log and its migration, not a gate or a test harness.

Digest: [research/00-digest.md](research/00-digest.md).

## 5. Risks & open questions

- **R6's test is red on `origin/main` only because the table is missing.** Its real job is to
  catch a writer that logs before validation, or one that drops the equal-values rule. Build's
  fail-once mutation should target those two things (drop the `before == after` skip in
  `activity.field`; move `update_field`'s row ahead of `clean_name`) and show the test goes red.
- **R7's two tests pass on both trees** by design: they pin behaviour that must not change.
- **High-blast-radius path touched:** `src/cairn/db/migrations/` (P1). A CONFIRMED review finding
  there needs a human decision before landing. `src/cairn/db/activity.py` is § 2's module, behind
  the same gate.
- **Deploy.** A merge to `main` deploys it, and the server's first start runs 006 after the
  automatic backup. Only a run on that server can check it against the server's own data; the
  upgrade test stands in for that run.
- **Clearing a unit** stores nothing today and so logs nothing. A reviewer reading R3 may expect a
  `unit` row there; the cause and its seed are above.
- **Suite time** (`uv run pytest`, back to back on one host): **31.5 s and 32.1 s** before. One
  more run took 36.2 s, but the research workers were running beside it. The estimate after is
  about **34–35 s** (+2–3 s, roughly +8 %): about fifteen tests, measured in the style of
  `test_fields.py` and `test_editing.py`, where 28 tests take 7.1 s. That is a real increase, so
  it is flagged here for a human to judge. Build reports the measured figure in its last phase.

## 6. Verification strategy

Each phase's gate is the profile's lint and suite, plus the phase's new tests run by node id. A
deleted test then turns the gate red. P2's gate also checks § 2's text. Build confirms every test
marked red above is red on `origin/main` before writing the fix (code-build's fail-once step).
The smoke (`uv run python -m tests.browser.smoke`) is the cycle's end gate and CI's. It changes
no library value while it counts `activity` rows, and it never reads the new table.

No gate sees two things, and they are checklist items in P2's body for a person:

- whether § 2's widened bullet and the `docs/architecture.md` sentence read plainly, in the
  docs' own register;
- the upgrade on the server's real database at deploy, as above.

---

*Backing research: [`research/00-digest.md`](research/00-digest.md).*
