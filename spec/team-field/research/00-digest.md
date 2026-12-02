# Research digest — team-field

Three briefs, fanned out because the appetite is big and the change touches two
high-blast-radius paths: `src/cairn/db/migrations/` and `src/cairn/web/mcp.py`.

- [01-migration.md](01-migration.md): what the schema must change, and every way to widen
  `field.type`'s CHECK, probed through the real `migrate()` on version-6 databases, empty and
  holding real rows.
- [02-web-and-log.md](02-web-and-log.md): the store, the cells, the picker, the library dialog,
  the history and restore, rights after `rights-before-render`, fixtures and the smoke.
- [03-api-mcp.md](03-api-mcp.md): the API's shape and writer, name resolution (C2), the
  refusals, what to extend in `mcp-field-tools`, and what `list-sort` and `section-groups` call.

## Decisions

1. **Migration `007_team_field.sql` edits the CHECK in place; it does not rebuild `field`.**
   Five tables reference `field`, and a migration's transaction can't turn foreign keys off.
   Brief 01 ran nine rebuild orders; seven fail on a database holding real rows, and two of
   those "pass" on an empty one while leaving every child table pointing at `field_old`. Only
   one rebuild survives real rows: `defer_foreign_keys`, a TEMP copy, `DROP`, `CREATE`,
   re-insert. It rewrites every `field` row, so § 3 would want a backup step of its own, which
   means a change to `migrate.py`. The chosen form widens the CHECK by editing `field`'s text in
   `sqlite_schema` under `writable_schema`, SQLite's documented procedure for loosening a
   constraint. It rewrites no row, so the automatic `pre-v7` backup is the way back and
   `migrate.py` is untouched. A guard (a TEMP table whose CHECK demands the edit landed) fails
   and rolls back the migration if the text didn't match. The `ALTER TABLE` that follows, in
   the same transaction, bumps the schema cookie, so every open connection reloads `field`; the
   edit alone does not.
2. **A column, not a table:** `task_value.team_id INTEGER REFERENCES team (id)`, with an index.
   A person value is already a column, so the one set read gains one `LEFT JOIN team` and no
   new query (R9), and `set_value`'s single upsert and delete still cover every single-valued
   type.
3. **The store:** `team` joins `TYPES` (after `person`, so the dialog lists it beside Person),
   `PICKED` and `WIDTHS` (120, as a single select); `Value.team` is `{id, name, colour}` from
   the join; `_clean` takes a team id and refuses one no team has ("That team isn't here.").
   Teams have no archive or delete (C1), so every team counts.
4. **The web:** the cell and pane draw `pill <colour>` with the name, the markup of the owning
   team's view-only pill and of a select option. `components/team_field.html` is not reused:
   it is the owning team's `<select name="team_id">`. The picker gets its own branch, modelled
   on the single select, with "No team" as the clear; its foot ("Edit options…") is limited to
   the two selects. The dialog's glyph map gains a `team` entry. No CSS changes.
5. **Rights:** `rights-before-render`'s PLAN (bce5944 on its branch) is committed. Its
   extension point is `http.settle(request, tasks=…, project=…, fields=…)` per handler;
   templates keep calling the `can_edit(id, kind)` global, which then reads the settled
   answers. The team cell asks the same `("task", task_id)` key every other cell asks, so it
   needs no new settle and no new rights code, and must not add a `("field", …)` question.
6. **The log:** `activity.raw` keeps a team value as its id (as a person's), `history._value`
   names it through `_Names.team` by its current name, and restore goes `put_back` →
   `set_value` → `_clean` by id. Both brief 02 and brief 03 found that without `raw`'s team
   case, every change logs `null → null` and `record` writes no row.
7. **The API and the MCP:** `shape.field_value` returns `{id, name}`. `write.py` resolves a team
   value before it reaches `set_value`: a JSON integer or `{id: int, …}` is an id, a JSON
   string is always a name (so a team called "2027" can be named), and `null` clears. Names are
   matched with `casefold()` after collapsing spaces, in Python over the team list inside the
   write transaction, through a new `teams.named(conn, name)`, because SQLite folds ASCII only.
   Refusals raise `cairn.db.tasks.Invalid`, which both surfaces map to 400 or a tool error;
   `teams.Invalid` is mapped by neither.
8. **Cycle 2 has no PLAN yet** (only its GOAL, a709690). The API's reads and `PATCH` need
   nothing from it (P3). The last phase (P4) extends its surface as the GOAL states it:
   `create_field` takes `team` because it validates types against `fields.TYPES` (or gains one
   name where it lists them), refuses `options` on a team field because `team` is not in
   `fields.SELECTS`, and `list_fields` reports `type: "team"` with no options. The team resolver becomes one arm of the per-type converter cycle 2 must
   write for labels.

## Contradictions resolved

- **Where the tests live.** Brief 02 put the web tests in `tests/test_fields.py` and
  `tests/test_editing.py`; brief 03 put the API's in `tests/test_api.py` and `tests/test_mcp.py`.
  Settled: one new `tests/test_team_field.py` holds every new test, so each phase's gate names
  them by node id, and the R2 tests don't depend on a file name cycle 2 hasn't chosen. The one
  existing test extended in place is `tests/test_fields.py::test_a_list_loads_its_values_in_set_queries`.
- **Wrong-kind refusal wording.** Brief 03's sentence is kept: "A team is its id, its {id, …}
  object, or its name." The unknown-id sentence is the web's and the API's alike, raised in
  `_clean`.

## Found on the way

- **The backup before a migration isn't kept** (brief 01, pre-existing). `migrate()` writes it
  beside the scheduled backups, and `backup.prune` deletes it after `backup_keep` newer runs,
  though § 3 says to keep it. Seeded as `issues/migration-backup-kept.md`.
- **A plan-test trap** (brief 02). After `ANALYZE`, SQLite scans a LEFT JOIN's table instead of
  searching it when that table holds exactly one row. The extended plan test makes at least two
  teams and asserts the `SEARCH` on `team`.
- **The fixtures test** asserts that `cairn fixtures` makes every type in `fields.TYPES`, so it
  turns red the moment `TYPES` grows, until the fixtures add a team field.
- **Ids that only look like digits** (the plan's adversarial review). `"²".isdigit()` is true
  and `int("²")` raises, and an id at or above 2**63 overflows SQLite: a 500 at four existing
  sites in `cairn.db.fields`. The team arm avoids it; the rest is seeded as
  `issues/field-value-id-parse.md`.
- **Production SQLite is unverified.** The image is `python:3.14-slim` (Debian trixie, SQLite
  3.46.1 from memory). Nothing the migration relies on is newer, but no run here used that
  build; see PLAN § 5.
