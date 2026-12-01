# 02 — The web and the history (R1, R3, R4, R7 web half, R8, R9)

Read on `feature/team-field` at `main` (63cb502). Assumes the migration lets `field.type` be
`'team'` and adds `task_value.team_id INTEGER REFERENCES team (id)` (another brief). Line numbers
are the base's.

## Per-file changes

**`src/cairn/db/fields.py`**
- `TYPES` (l. 32): add `"team": "Team"` right after `"person"`. The dict's order is the dialog's
  order, so this puts Team beside Person (R1). Update the docstring's "one of seven types" (l. 3).
- `PICKED` (l. 42): add `"team"`. `Field.picked` then gives the cell its popover
  (`field_cell.html:9`) and `_picker` stops returning 404 (`routes/fields.py:356`).
- `WIDTHS` (l. 52): `"team": 120`, the same as `single_select`. `.fval__pick .pill` (css l. 1147)
  already shortens a long name.
- `Value` (l. 106): `team: dict[str, Any] | None = None  # id, name, colour`.
- `VALUES_QUERY` (l. 380): add `tm.id AS team_id, tm.name AS team_name, tm.colour AS team_colour`
  and `LEFT JOIN team tm ON tm.id = v.team_id`. Ids, names and colours then come back in the
  same one set read (R9), with no second query. `values_of` (l. 409): `team=_team(r) if
  r["team_id"] else None`, plus a `_team(r)` helper beside `_person` (l. 430).
- `_clean` (l. 508): `case "team":` takes an id. Use `SELECT id FROM team WHERE id = ?`, which is
  how `db/tasks.py:348` already checks a task's `team_id`, and refuse with "That team isn't
  here." Teams have no `disabled` and no archive (C1), so every team counts.
- `set_value` (l. 457–466): add `"team_id": None` to the row dict, add `team_id` to the INSERT's
  column and value lists, and add `team_id = excluded.team_id` to the ON CONFLICT update.
- `src/cairn/db/teams.py` gives `everything(conn)`: every team ordered by name `COLLATE NOCASE,
  id`, with `id, name, slug, colour, description` and a correlated `size`. It also gives
  `get(conn, id)`. Nothing looks a team up by name (`by_*`), and names are not unique. Looking a
  team up by name for the API (C2) belongs to the API brief. The web always posts an id.

**Plan test (R9).** I checked this in a lab on a migrated database with `team_id` added and
ANALYZE run. With the join, the plan reads `SEARCH v USING PRIMARY KEY (task_id=? AND
field_id=?)` and `… SEARCH tm USING INTEGER PRIMARY KEY (rowid=?) LEFT-JOIN`, with no new scan.
**Pitfall:** when a LEFT JOIN target table has exactly one row after ANALYZE, SQLite chooses
`SCAN tm LEFT-JOIN`. I saw this with 1 team, and with 1 user it gives `SCAN u` on the base. Zero
teams, or two or more, give SEARCH. So when `test_a_list_loads_its_values_in_set_queries`
(`tests/test_fields.py:406`) adds `"team"` to `kinds`, it must create at least 2 teams before
`ANALYZE`. It should also assert that a `SEARCH tm USING INTEGER PRIMARY KEY` step is present, so
the join is proven used and not just unscanned.

**`templates/components/field_value.html`**
- View-only branch (after l. 24): `{% elif field.type == "team" and value.team %}<span
  class="pill {{ value.team.colour | colour }}" title="{{ value.team.name }}">{{ value.team.name
  }}</span>`. Its gate is `may_value = can_edit(task_id, "task")` (l. 8), and the `fval--still`
  class carries the view-only marks (B19).
- Picker button (after l. 63): the same pill, inside `.fval__pick`. When the value is empty, the
  existing `{% else %}` already draws `empty_mark` ("—" in a row, "Empty" in the pane), as R3
  asks.
- Do not reuse `components/team_field.html`. That is the owning team's `<select
  name="team_id">`: it posts to `/t/{id}`, it is gated on `"assign"`, and it reads `detail`.
  `test_the_team_sees_content_controls_but_not_assignment_controls` (`tests/test_editing.py:464`)
  asserts that `name="team_id"` is absent from the pane of someone on the team. Reuse its markup
  instead, `pill {{ colour | colour }}` (l. 5), which is also what the select-option pill draws.
  Team colours come from the same twelve, so no new CSS is needed. Renames and recolours show on
  the next render because the value is a join (R3).
- `components/field_cell.html` needs no change: the popover opens for `field.picked and
  may_value`.

**`templates/fields/picker.html`**
- Today the last `{% else %}` (l. 35) is the person branch, so a team field would fall into it.
  Add `{% elif field.type == "team" %}` ahead of it, modelled on the single select (l. 21–34):
  `current = value.team.id if value and value.team else none`; one `picker__item` per `team in
  teams`, with `name="value" value="{{ team.id }}"`, `role="menuitemradio"`, `aria-checked`,
  `is-on`, a pill and `.picker__tick`; `hx-post="{{ url }}" hx-swap="none"
  hx-on::after-request="closePopover(this)"`. When `current` is set, add a quiet item that posts
  `value=""`, labelled "No team" to match `team_field.html:9`.
- The foot condition (l. 50), `field.type != "person"`, would show a team field "Edit options…".
  Change it to `field.type in ("single_select", "multi_select")`.
- On a phone, `.picker__item` is already `min-height: 44px` under `(pointer: coarse),
  (max-width: 719.98px)` (css l. 1968). The team rows get that for free (R4, B18).
- Teams with the same name draw identical pills here. The GOAL doesn't rule on this, so the plan
  should choose, e.g. `title="{{ team.description }}"`, or accept it.

**`src/cairn/web/routes/fields.py`**
- `_picker` (l. 353): `"teams": teams.everything(conn) if fld.type == "team" else []`, plus the
  import. `pick` (l. 338) already does `editing.require(... Action.TASK, VALUES)`.
- `set_value` (l. 370) and `_logged` (l. 410) work unchanged once `activity.raw` knows the team.
  `_value_changed` redraws the cells through `fields/changed.html`.
- `_add_dialog` (l. 97) passes `types=fields.TYPES`. `add_column` (l. 125) makes the field and
  adds the column. A team needs no settings and no options: `clean_settings` returns `{}`, and
  `SELECTS` excludes it.

**`templates/fields/add.html`**: the `glyphs` dict (l. 4) needs a `"team"` key, for example `"⚑"`
or `"◆"`. Jinja's default `Undefined` would otherwise render an empty glyph with no error. At
phone width, `.kinds` (`minmax(128px, 1fr)`, css l. 1242) gives 8 kinds as 2 columns × 4 rows,
and `.kind` is 44 px tall (l. 1968). The options textarea opens only for `value$="_select"` (css
l. 1269), so Team doesn't show it (R1).

**CSS**: nothing in `static/css/cairn.css` is keyed to a field type. No `.fval--person` or
`.fcell--person` rules exist, and `.fval--team` and `.fcell--team` would be emitted but unused.
No change is needed.

## Rights (cycle 3, `refactor/rights-before-render`)

The PLAN is committed on that branch at **bce5944**, together with TECH and `research/00–03`.
The extension point is **`http.settle(request, tasks=…, project=…, fields=…)`**, called once per
handler. It writes every answer into the per-request cache that the `can_edit(id, kind)` global
reads. Templates keep calling `can_edit(task_id, "task")`, which then hits the cache. Settles
already happen in `routes/projects.py::project_page` (every row id) and in
`routes/fields.py::_value_changed` (the redrawn cell's task). The picker still asks during render
(Q1 A).

A team cell is drawn by `field_value.html`/`field_cell.html` and asks the same key, `("task",
task_id)`, that every other cell asks. In either world it therefore needs **no new settle and no
new rights code**: before cycle 3 the global reads SQLite once per row, and after it the global
reads the cache. The cell must not add `can_edit(field.id, "field")`, which the "Edit options…"
foot asks. Cycle 3's test, which fails when a row template asks during render, will catch any
other question.

## The log and the history (R8)

- `db/activity.py::raw` (l. 107): add `case "team": return value.team["id"] if value.team else
  None`. Without it the fall-through returns `value.text`, which is `None`, so every team change
  would log `null → null`. The log keeps the team **id**, the same way a person's id is kept.
- `web/history.py::_value` (l. 196): add `case "team": return names.team(value)`.
  `_Names.team` (l. 67) already looks up the current name and caches it. `None` never reaches it
  because `_value` returns "empty" first. `_describe` (l. 160) already words a `field:` row as
  "changed {field}".
- Restoring, `history.put_back` (l. 229–240): it turns the logged int into `str(value)` →
  `fields.set_value` → `_clean` "team" by id, then logs `was → now` with `restores=`. This works
  once `_clean` and `raw` know the team. The route is `routes/tasks.py::restore_value` (l. 735),
  gated on `Action.RESTORE`. A team can't be deleted (C1), so the restore can always find it.
- Web call sites that log values are `routes/fields.py:379/412` (set) and `history.py:233–240`
  (restore). `fixtures.py:216` writes values with no log, as it does today.

## R7: the owning team stays separate

`task_value` is read only by `db/fields.py`, with one pane call at `routes/tasks.py:98`. My Tasks
(`db/tasks.py::_my_tasks_query`, l. 78–83) reads `task.team_id` and `team_member`. `_HOLDS`
(`db/editing.py:109`) walks `task.team_id` up through parents. `tasks.update` (l. 343) writes only
`task.team_id`. None of them reads `task_value.team_id`, and changing the owning team never
touches `task_value`. Pin this with tests rather than code.

## Fixtures and the smoke

- `cli/fixtures.py:175–216` has one field of every type. `tests/test_fixtures.py:36–37` asserts
  that the made types `== set(fields.TYPES)`, so it **fails until fixtures add a team field**,
  e.g. `make_field("for_team", "Reviewed by", "team")` with a value of `program` on `"call"`
  (teams are made at l. 86–95). `tests/samples.py` makes files only, and `conftest.py` makes
  neither teams nor fields.
- `tests/browser/smoke.py`: `FIELDS` (l. 70) drives step 4 (l. 461), which adds each type through
  the dialog, picks in the row with `pick()` (l. 217), and checks the stored count and the row
  text. Append `("Reviewed by", "team", {}, [TEAM])`. The team comes from step 2 (l. 388). Update
  the return line "7 types" (l. 525). Step 6's `snapshot()` (l. 555) already includes
  `task_value`, so removing a member is already shown to change no value.
- `tests/browser/step10.py` (phone, 393×852): `seed` (l. 112–121) makes a select and a number.
  `committee` exists at l. 105. Add a team field with a value, then in the sheet open its picker
  and assert that every `.picker__item` box is at least 44 px tall and `no_sideways`. Also open
  `fields/new` and assert that the Team `.kind` is visible and at least 44 px tall.

## Docs

`README.md:14` says "custom fields of seven types" and should say eight. `docs/api.md:105` (read
shape) and `:125` (write) name a person's shape and need the team beside it; that is the API
brief's to word. `docs/mcp.md` on `main` doesn't list the types (`mcp-field-tools` has a GOAL
only).

## Tests (each red on the base)

| R | File → test | Asserts | Red on base because |
|---|---|---|---|
| R1 | `test_fields.py::test_spike_step_4_every_type_edited_in_the_list` (extend) and a new `test_a_team_field_is_offered_and_made` | The dialog lists "Team" (`input[value=team]`); `add_field(..., "team")` lands as a column with `type == "team"` | `fields.create` refuses the unknown type ("Pick a kind of field.") |
| R3 | `test_fields.py::test_a_team_field_shows_the_team_pill` | The cell and pane show `pill {colour}` with the name, and "—"/"Empty" when unset; after `teams.update` renames and recolours, the next GET shows the new values while `task_value` is unchanged | No `team` branch; the value can't be stored |
| R4 | `test_fields.py::test_a_team_picker_lists_every_team` | `/pick` lists every team as a pill and marks the current one `is-on`; "No team" appears only when set; no "Edit options…"; a viewer without rights (Cy in `test_editing` world) gets the plain pill with `fval--still`, no `popover`, and `edit_controls == []` | `_picker` returns 404 (not `PICKED`) |
| R4 (B18) | `tests/browser/step10.py` | Team picker items and the Team kind are at least 44 px at 393 px wide | No team field |
| R7 | `test_editing.py::test_a_team_field_is_not_the_owning_team` | Bo (on `committee`) sets a team field on `stray` to `committee`: `stray` stays out of Bo's My Tasks, `can_edit(bo, stray, TASK)` stays False and the value route returns 403 for Bo, `task.team_id` is unchanged; then changing `owned`'s owning team leaves its team-field value as it was. The set and clear routes refuse exactly when the stage route does | No type to set |
| R8 | `test_editing.py::test_restore_a_team_value` | Set A, then B, then clear. The history reads "changed Reviewed by" A→B, B→empty, using current names after a rename. Restoring puts B back and logs a `restores` row | `raw` logs null→null and `_value` returns the id as a string |
| R9 | `test_fields.py::test_a_list_loads_its_values_in_set_queries` (extend) | With `"team"` in `kinds` and at least 2 teams, there is no non-`json_each` SCAN and a `SEARCH tm USING INTEGER PRIMARY KEY` step exists. The `Value.team` from `values_of` carries `{id, name, colour}` | No `tm` join and no `Value.team` |
| — | `test_fixtures.py` (existing) | Made types `== set(TYPES)` | Goes red as soon as TYPES grows, until fixtures follow |
