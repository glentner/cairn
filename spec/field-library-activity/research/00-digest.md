# Research digest — field-library-activity

Three briefs, fanned out because the change touches `src/cairn/db/migrations/` (a
high-blast-radius path) and the activity log. The appetite is small, so the topics were kept to
three.

- [01-schema.md](01-schema.md): the activity log's readers and writers, and where library entries
  should live.
- [02-write-paths.md](02-write-paths.md): every route that changes the library, with what each
  change's before and after looks like.
- [03-tests.md](03-tests.md): the test fixtures, the one migration test there is, and one test per
  R-ID.

## Decisions

1. **A companion table, `field_activity`, in `006_field_activity.sql`.** Widening `activity` means
   rebuilding the table. Brief 01 probed that rebuild under `migrate.py` and found three problems.
   `PRAGMA foreign_keys = OFF` is ignored inside the migration's transaction. The obvious rebuild
   order fails on any database holding a restore row, but passes on a fresh test database, so CI
   would stay green while real upgrades fail. And it rewrites every stored row, so § 3 calls for a
   backup step of its own, which `migrate.py` has no hook for. The companion table adds one table
   and three indexes, changes no stored row, and leaves `migrate.py` alone. No reader of
   `activity` can reach it, so R7 holds by design.
2. **The columns:** `id`, `actor_id`, `at`, `field_id NOT NULL`, `option_id` (NULL for the field's
   own changes), `what`, `before`, `after` and `via_api`. Every one is a real foreign key, and each
   has an index: `(field_id, id DESC)`, a partial index on `option_id`, and `actor_id`. Fields and
   options are never deleted, so the foreign keys can never block a write. There is no `restores`
   column, because restoring is a non-goal. The change column is named `what`, not `field`, which
   would read badly next to `field_id`.
3. **The values of `what`**, stored raw as `activity` stores them:
   - `created`, on the field: `null` → `{name, type, settings}`.
   - `created`, on an option: `null` → `{label, colour}`.
   - `name`, `precision` and `unit` (`null` when there is none), on the field.
   - `label`, `colour`, and `archived` (a boolean, as a project's archive is logged), on an option.
   - `order`: the field's option ids, archived ones included, with `option_id` set to the option
     that moved.

   Briefs 01 and 02 differed on two names. Brief 01 wrote `settings.precision` and brief 02 wrote
   `option_order`. Both are settled as the bare `precision` and `order`: each row already says
   whether it is about the field or one of its options.
4. **The writer:** `activity.field(conn, who, field_id, what, before, after, *, option_id=None)`
   sits beside `task` and `project`, with the same rule that equal values write nothing. The
   routes write it inside their existing `db.write()`, after the 404, the 403 and validation. Each
   route reads its before and after values inside that transaction, so the entries hold what was
   stored (`clean_name` collapses spaces). `activity.of_field(conn, field_id)` is the reader R8
   asks for.
5. **Field creation** writes one `created` entry for the field and one for each starting option,
   in the transaction that already logs the project's `column` row. Demo data from
   `cairn fixtures` calls `cairn.db.fields` directly, so it writes no entries, as the GOAL wants.
6. **Tests:** they go in a new `tests/test_field_activity.py`, reusing `test_editing`'s `people`
   and `world`. The upgrade test follows `test_attachments.py::test_the_migration_is_additive`:
   it builds a database at schema version 5 holding real rows, a restore among them, then
   migrates it and compares. The 403 half of R6 is already covered by
   `test_every_write_route_asks_can_edit`, whose snapshot includes the new table.

## Contradictions resolved

- **Option order.** Brief 02 left open whether archived options count; brief 01 counted them. They
  are included: the dialog shows archived options in their place and `_swap` counts them, so a
  list of live options alone would log a real move as no change.
- **Creation as one entry or several.** One snapshot entry, named `created` as a project's is, with
  name, type and settings inside it. R2 asks for entries that record those values, and one entry
  does.

## Found on the way

- **A unit can't be cleared** (brief 02, pre-existing). In `update_field`, the line
  `{**fld.settings, **clean_settings(...)}` keeps the old unit when the form sends an empty one,
  because `clean_settings` leaves an empty unit out. Clearing a unit stores nothing today, so
  nothing is logged for it. This is not a logging defect, and fixing it would change what the
  library stores, so it is deferred to `issues/field-unit-clear.md`.
