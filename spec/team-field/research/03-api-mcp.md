# Research 03 — `/api/v1` and the MCP (R2, R5, R6, R7 API half, R8's mark)

Read on `main` at 63cb502. Cycle 2 (`feature/mcp-field-tools`) has only its GOAL committed
(a709690); no `PLAN.md` or `TECH.md` exists, committed or as a draft in its worktree. Everything
below about cycle 2 rests on that GOAL alone. Assumes the data layer: `task_value.team_id`,
`'team'` in `field.type`, `fields.TYPES["team"] = "Team"`, `Value.team = {id, name, colour}`
filled by `VALUES_QUERY`, and a `team` arm in `fields._clean` that takes an id.

## Today, and where a team slots in

- **Shape** (`src/cairn/web/api/shape.py` → `field_value`): a `match fld.type` whose fallthrough
  is `value.text`. A team field without an arm reads `null` even when set. Add
  `case "team": return {"id": value.team["id"], "name": value.team["name"]}`, beside `person`.
  `field_map`, `task_list` and `task_detail` need nothing: `values_of` already runs as two set
  queries for the whole list, so R9 holds for `GET /projects/{id}/tasks`, `/my-tasks`,
  `list_tasks` and `my_tasks` once the join is in `VALUES_QUERY`.
- **Write** (`src/cairn/web/api/write.py`): `change_task` runs everything in one
  `db.write()` (`BEGIN IMMEDIATE`, and `ROLLBACK` on any exception, `cairn/db/__init__.py`).
  `_set_values` asks `editing.require(…, Action.TASK, VALUES)` once, then turns each value into a
  string with `_raw` and calls `fields.set_value`. `_raw` stringifies: a dict becomes its `id`
  (or `""`, which clears), a list is comma-joined, a bool is refused, anything else is `str()`.
  An `Invalid` from anywhere rolls the whole PATCH back, title and earlier fields included, so
  R6's "nothing changes" is free if the team refusals are raised as **`cairn.db.tasks.Invalid`**.
  `teams.Invalid` is a different class: the API's `EXCEPTIONS` and the MCP's `tool()` don't
  map it, so it would surface as a 500 or a masked tool error.
- **Two `_raw` traps a team must avoid:** `{"name": "Ops"}` (no `id`) becomes `""` and silently
  clears; `True` passes `isinstance(value, int)`. The team arm must check the type before
  `_raw` stringifies anything, which also keeps the int/str distinction C2 needs.
- **MCP** (`src/cairn/web/mcp.py`): `get_task`, `list_tasks` and `my_tasks` return the API's
  structs through `plain()`. No change for R5's reads beyond the shape. `update_task` is already
  `destructive=True`; no annotation changes. `INSTRUCTIONS` says nothing on custom fields today;
  cycle 2's R9 adds a paragraph, and this cycle adds team to it.

## Name resolution (C2)

Rule: a JSON **integer** or `{id: <int>, …}` is an id; a JSON **string** is always a name, so a
team called "2027" can still be named. msgspec (`TaskChanges.fields: dict[…, Any]`) and
FastMCP/pydantic (`dict[str, Any]`) both keep the JSON type. Cycle 2 faces the same question
for option labels ("3" as an id or a label); one rule for both is better.

Teams can't be found by name with SQL: `COLLATE NOCASE` and `lower()` fold ASCII only. Read the
team list (small; admins make teams) in the write transaction and compare with `casefold()`.
Names are stored with their spaces collapsed (`teams.clean`), so fold the input the same way,
as cycle 2's R8 compares field names. A rename can't interleave, because the resolution runs on
the writer inside `BEGIN IMMEDIATE`.

```python
def named(conn: sqlite3.Connection, name: str) -> list[sqlite3.Row]:
    """The teams called `name`, ignoring case and extra spaces: names aren't unique."""
    wanted = " ".join(name.split()).casefold()
    rows = conn.execute(f"SELECT {_COLUMNS} FROM team t ORDER BY t.id")
    return [r for r in rows if r["name"].casefold() == wanted]
```

In `write.py`, called by `_set_values` for a team field in place of `_raw(value)`:

```python
def _team(conn: sqlite3.Connection, value: Any) -> str:
    """A team field's value as `fields.set_value` takes it: an id, the `{id, …}` object, or
    a name exactly one team has (C2); `null` clears."""
    if isinstance(value, dict):
        value = value.get("id")
        if isinstance(value, bool) or not isinstance(value, int):
            raise Invalid(WRONG_TEAM)
    if value is None:
        return ""
    if isinstance(value, bool) or not isinstance(value, int | str):
        raise Invalid(WRONG_TEAM)
    if isinstance(value, int):
        return str(value)  # `fields._clean` refuses an id no team has
    found = teams.named(conn, value)
    if not found:
        raise Invalid(f'No team is called "{value}".')
    if len(found) > 1:
        raise Invalid(f'{len(found)} teams are called "{value}"; give the one you mean by its id.')
    return str(found[0]["id"])
```

**Refusals (R6), all 400 / tool error, nothing changed:**

| Case | Sentence | Raised in |
| --- | --- | --- |
| Id no team has | `That team isn't here.` (as "That person isn't here.") | `fields._clean`, shared with the web |
| No team has the name | `No team is called "Reviewers".` | `write._team` |
| Two or more share it | `2 teams are called "Ops"; give the one you mean by its id.` | `write._team` |
| Wrong kind (list, bool, float, object without id) | `WRONG_TEAM = "A team is its id, its {id, …} object, or its name."` | `write._team` |

Cycle 2's R2 says a refusal names the key it refused. Today only the unknown-key message does
(`fields: 12 isn't one of this task's fields.`). Cycle 2 will most likely wrap per-key failures,
for example `fields: Reviewed by: <sentence>`. Keep the team sentences bare so that wrapper
prefixes them. If cycle 2 ends up doing it another way, follow its form.

## Against cycle 2's surface (GOAL only)

- **`create_field` / `POST /api/v1/fields`:** the GOAL fixes "types by their stored names", with
  `fields.create` already refusing anything outside `fields.TYPES` ("Pick a kind of field.").
  If cycle 2 validates only through `TYPES`, and through `fields.SELECTS` for "options on a type
  without them", then the team type needs no new code: adding it to `TYPES` and keeping it out
  of `SELECTS` makes `create_field(type="team")` work and `options` refused. Where it may fork:
  a pydantic `Literal[...]` of seven names on the tool's `type` argument, a seven-name list in
  its docstring, or `INSTRUCTIONS`. Extend each by one name. Better still, have cycle 2 build the
  `Literal` from `fields.TYPES` (send that note to its planner). Precision and unit on a team
  field behave as they do on a person field.
- **`list_fields` / `GET /api/v1/fields`, `/projects/{id}/fields`:** a team field is
  `{id, name, type: "team"}` with no options (absent or `[]`, whichever cycle 2 gives a person
  field). Its shaper, likely a new `shape.field(...)`, should key options on
  `fld.type in fields.SELECTS`, not `!= "person"`.
- **Value resolution (cycle 2 Q6):** labels need `conn` and `fld`, so cycle 2 must replace the
  bare `_raw(value)` in `_set_values` with a per-type converter (by `fld.type`: label → option
  id, labels → ids, else `_raw`). Make `_team` one arm of it. If cycle 2 keeps `_raw` and adds a
  separate select branch, add `elif fld.type == "team"` beside it. Field keys by name are cycle
  2's and need nothing from this cycle.
- **Tests to extend:** `tests/test_mcp.py` (`TOOLS` set, `session_for`, `unchanged`, `history`,
  and `world` from `tests/test_editing.py`, which already has two teams, Program committee (Bo)
  and Volunteers (Di)), `tests/test_api.py` (`bo_api`, `people`,
  `test_task_detail_has_people_comments_and_typed_fields`, the `test_patch_validation`
  parametrize), and whatever file cycle 2 adds for `create_field` / `list_fields`.

## History mark (R8, API half)

`via_api` needs no new work. `write.actor(request)` (`web/http.py`) sets it from the
`/api/` path, the MCP's `Caller.who` is `Actor(…, via_api=True)`, and `_set_values` passes `who`
to `activity.task(…, f"field:{fld.id}", before, after)`. One dependency: **`activity.raw` needs
`case "team": return value.team["id"] if value.team else None`.** Without it, a team value
falls to `value.text` (None), `record` sees `before == after` and **writes no row at all**. The
R8 test below catches that.

## Docs (same commit as the code)

- `docs/api.md` → Routes, the value-shape sentence ("a person's `{id, name}`") gains "a team's
  `{id, name}`". Writing: `fields` gains "a team's id, `{id, …}`, or a name exactly one team
  has (ignoring case)". Add the two name refusals beside "people, teams or sections that aren't
  there". Any type list cycle 2 adds for `POST /fields` gains `team`, and any count says eight.
- `docs/mcp.md` → the `create_field` and `list_fields` rows and the `update_task` `fields` text
  that cycle 2 writes, plus Validation, with one example (`"No team is called …"`).
- `README.md` "custom fields of seven types" → eight (the web part of the plan owns it, but GOAL
  names it).
- AGENTS § Conventions: an API change updates `docs/api.md`, and a tool change `docs/mcp.md`, in
  the same commit.

## What later cycles call (no changes to `list_tasks` now)

- `fields.values_of(conn, task_ids, field_ids) -> dict[int, dict[int, Value]]`, unchanged
  signature, with `Value.team: dict | None = {"id", "name", "colour"}`. `list-sort` sorts by
  `value.team["name"].casefold()`, with empty last. `section-groups` groups by `value.team["id"]`,
  orders by name, draws the header pill from name and colour, and uses `None` for "No value". It
  costs one read for the list and none per row.
- `shape.field_value(fld, value)`, so `section-groups` R10's `{key, id, name}` group can reuse
  the team arm.
- Pre-filling from a group's add row: `editing.require(conn, me, task_id, Action.TASK, VALUES)`
  then `fields.set_value(conn, task_id, fld, str(team_id))`, then `activity.task(...,
  activity.raw(...))`, exactly as `write._set_values` does. Better: split the loop body into
  `write.set_value(conn, me, who, task_id, fld, value)` so they call one function.
- `teams.named(conn, name)` above, for any later by-name lookup. `teams.everything(conn)` is
  already the picker's ordered list.

## Tests, one per R-ID

- **R5**, `tests/test_api.py`, beside the typed-fields test. Ada adds a team field "Reviewed by"
  as a column and sets Volunteers. Then `GET /api/v1/tasks/{id}` → `fields["Reviewed by"] ==
  {"id": volunteers, "name": "Volunteers"}`. Unset → `None`. `GET /projects/{id}/tasks` gives
  the same. PATCH by id, by `{"id": …, "name": "x"}`, and by `"volunteers"` (lower case) each
  read back the team, and `null` clears. After `teams.update` renames it, the read shows the new
  name. Fails on base: `fields.create(type="team")` raises "Pick a kind of field.". With only the
  data layer in, the read is `null` (no shape arm) and the name is refused by `_clean`.
- **R6**, `tests/test_api.py`, in the parametrize: `{"title": "Renamed", "fields": {RB:
  "Nobody"}}` → `No team is called`. Two teams "Ops" and "ops" → `2 teams are called`.
  `[volunteers]`, `True`, `1.5` and `{"name": "Volunteers"}` → `A team is its id`. `99999` →
  `That team isn't here.` Each is a 400 with the title still "Keep me" and the field still
  unset. Also in `tests/test_mcp.py` through `update_task(fields=…)`, where `unchanged(db) ==
  before`. Fails on base: the team type is absent. With only the data layer, the `{"name": …}`
  case clears the value instead of refusing it, and a name gives `_clean`'s message, not C2's.
- **R7**, `tests/test_mcp.py` with `world` plus a team column "Reviewed by". Bo (owning team of
  `owned`) sets it to Volunteers: allowed, and `owned`'s `team` stays Program committee. Bo's
  `my_tasks` is unchanged, and Di's `my_tasks` doesn't gain `owned`. Bo on `stray` → "Only the
  assignee, the owning team and the project's editors can change this task's fields.", with
  nothing changed. Di can't set `owned`'s value although the value names her team. Ada changing
  the owning team leaves the field's value as it was. Fails on base: no team type. The
  owning-team assertions guard against a build that writes `task.team_id`.
- **R8 (mark)**, `tests/test_mcp.py`, in the R7 test: `history(db, w.owned)` ends with
  `("field:<id>", True, volunteers)`. Via PATCH too, with `via_api` true. Fails on base: no type.
  It also fails if `activity.raw` lacks the team arm (no row is written).
- **R2**, in cycle 2's tools test file, written against its GOAL's surface:
  `create_field(project_id=w.conference, name="Reviewed by", type="team")` →
  `type == "team"`, no options. `list_fields(project_id=…)` lists it last with `type == "team"`
  and no options. `create_field(…, type="team", options=["A"])` is refused with cycle 2's
  options sentence and `unchanged(db)`. The same through `POST /api/v1/fields` (201) and
  `GET /api/v1/projects/{id}/fields`. It can fail on base only once this branch is rebased on
  cycle 2: there, `"team"` gets cycle 2's unknown-type refusal. If cycle 2 hasn't landed when
  this builds, R2's test waits for the rebase (GOAL: whichever lands second extends the other).
