# PLAN — Custom fields through the MCP and `/api/v1`

> **Status:** Draft for review · **Last updated:** 2026-12-01
> **Authoritative technical design.** The *how*. Vision/contract is [`GOAL.md`](GOAL.md);
> the phased executable roadmap is [`TECH.md`](TECH.md). Backing detail is in
> [`research/`](research/). Every design element traces to a GOAL R-ID.

## 1. Summary

A model, or a program, gets four things it lacked: setting a task's custom-field values by the
names and labels a person sees, listing fields, showing a library field on a project, and
creating a field with its options. Each is one `/api/v1` action function that its route and its
MCP tool both call, so rights, validation and history are the API's. The write behind the
web's "+" dialog (make the field, its options, log them, show the column, log it) moves into
two helpers in `routes/fields.py` that the dialog and the API both call, so it lives in one
place. No table changes. Three phases: values first (one contract change to an existing
route), then the reads and adding a column, then creating a field with the smoke's extension.

## 2. Design

### What changes for people

- **A model over the MCP** has three new tools and one new argument:
  - `update_task(…, fields={…})` sets custom-field values;
  - `list_fields(project_id?)` lists the caller's field library, or a project's fields in
    column order;
  - `add_field_to_project(project_id, field_id)` shows a library field as a project's last
    column;
  - `create_field(project_id, name, type, options?, precision?, unit?)` makes a field and
    shows it on the project.

  The tool list describes each one: its arguments, who may call it, what it answers. The
  server's instructions gain a short paragraph on custom fields.
- **A program over `/api/v1`** has the same four, with the same rights and answers:
  `PATCH /tasks/{id}` (its `fields` now takes names and labels too), `GET /fields`,
  `GET /projects/{id}/fields`, `POST /projects/{id}/fields` and `POST /fields`.
- **In the browser**, nothing changes. The "+" dialog, the field's dialog, columns and cells
  behave exactly as today. A change made through the API shows in a task's or project's
  history marked "via API", as every API change already does. A field created through the API
  writes the same field-library entries (cycle 1's `field_activity`) as one made in the dialog.
- **`docs/api.md` and `docs/mcp.md`** describe every new route and tool and `fields`.

### What changes in the database

Nothing. No migration, no new column, no new index. The API writes the rows the web writes:
`field`, `field_option`, `project_field`, `task_value`/`task_value_option`, `activity` (a
project's `column` row, a task's `field:<id>` rows) and cycle 1's `field_activity` (`created`
for the field and each option). Every write stays inside one `with db.write() as conn:`, so
a refusal rolls back the change and its log rows together.

### Module layout

| File | Change |
|---|---|
| `src/cairn/web/routes/fields.py` | Two helpers extracted from `add_column`: `make_field` and `show_field` ([research/01](research/01-shared-create.md)). `add_column` calls them; its behaviour is unchanged |
| `src/cairn/web/api/fields.py` (new) | The field area's routes and actions, as `api/attachments.py` is the attachments': `create_field`, `add_field_to_project`, `library_for`, `columns_for`, the strict clean of a new field, `Taken`, and the shape of a field as R7 lists it. It imports `cairn.db.fields` as `fields`; `api/write.py` does too and never imports this module, so the two names never meet |
| `src/cairn/web/api/write.py` | `_set_values` resolves keys by id or name and select values by id or label, and names the key in a refusal |
| `src/cairn/web/api/schemas.py` | `TaskChanges.fields` becomes `dict[str, Any]`; new `NewField`, `NewOption`, `NewColumn`; answered `CustomField`, `FieldOption` |
| `src/cairn/web/api/__init__.py` | joins `fields.ROUTES`; maps `Taken` (the duplicate-name refusal) to 409; its docstring lists 409 |
| `src/cairn/web/mcp.py` | `update_task` gains `fields`; three new tools; `tool()` gains an `idempotent` hint and `_invalid` reads nested paths; `INSTRUCTIONS` gains custom fields; the docstring names `api.fields` |
| `src/cairn/db/fields.py` | `options_of(conn, field_ids)`: the live options of many fields in one query, for the lists |
| `docs/api.md`, `docs/mcp.md`, `docs/architecture.md` | the routes, the tools, and the map's `api/` line and MCP paragraph |

### Values by id or name, label or id (R1, R2)

`_set_values` keeps its shape: the rule first (`Action.TASK`, `VALUES`), then each key in the
one transaction. Two lookups are added before `fields.set_value`
([research/02](research/02-values-by-name.md)):

- **The key.** A key of digits that is the id of one of the task's shown fields is that field,
  so every request that works today means the same thing. Otherwise the key is looked up in
  the task's `field_ids`, built by `shape.field_map` from the same `fields.of_task` list that
  `get_task` and the update's answer show, `Name #<id>` included. Otherwise it is refused with
  today's sentence, `fields: <key> isn't one of this task's fields.`
- **A select's value.** An `int` or an `{id, …}` object is an option id, as today. A string of
  digits that is the id of one of this field's options is that id, as today. Any other string
  is a label: compared with spaces collapsed and case ignored, against the field's live
  options. One match gives its id. No match is refused, and if an archived option has that
  label the answer says it's archived. Two matches are refused with a request for the id. A
  multi select takes a list of either form, mixed, and replaces the set.

A refusal while setting a key's value is re-raised as `fields: <key>: <reason>`, the key as the
caller sent it: `fields: Stage: no option is labelled "Bloom".`,
`fields: Hours: That isn't a number.` A person stays an id. Because labels become ids before
`set_value`, the type checks, the multi-select replace and the `field:<id>` history rows are
the ones a browser edit writes. The MCP's `update_task` passes `fields` into
`schemas.TaskChanges` with the rest of its arguments; it is already marked destructive, which
fits values that overwrite and clear.

### Listing fields (R7)

A field is listed as

```json
{"id": 12, "name": "Stage", "type": "single_select", "precision": null, "unit": null,
 "options": [{"id": 31, "label": "Seed", "colour": "sky"}, …]}
```

`precision` and `unit` are a number's (`unit` null when it has none) and null otherwise;
`options` are a select's live options in order, and `[]` otherwise. `GET /fields` (and
`list_fields()`) is `fields.library(conn, me.id)`, by name: the fields the caller made and those
a project they can see shows. `GET /projects/{id}/fields` (and `list_fields(project_id)`) is
`project_or_404`, then `fields.columns`, in column order. A list's options come from one
`options_of` query for all its fields, not one query per field.

### Adding a library field (R5, R6)

`POST /projects/{id}/fields` with `{field_id}`, and `add_field_to_project`:

1. `project_or_404`: a project the caller can't see is "not found";
2. inside one `db.write()`: `editing.require(…, Action.PROJECT, COLUMNS)`, a 403 with the web's
   sentence, "Only this project's editors can change its columns.";
3. `fields.usable(conn, me.id, field_id)`, else "not found", as for a field that doesn't exist;
4. `show_field`: `fields.add_column`, and only when it added, the project's `column` row.

It answers with the project's fields as listed above (201). A field the project already shows
changes nothing and logs nothing, and the answer is the same list. The 404 for the field comes
after the 403 for the project. Someone who can't edit the project learns nothing about the field
id they sent; an editor gets "not found" for a field outside their library.

### Creating a field (R3, R4, R6, R8)

`POST /fields` with `{project_id, name, type, options?, precision?, unit?}`, and
`create_field(…)` with the same arguments. `project_id` is required (Q2): every field is born
on a project.

1. msgspec checks the body's shape (unknown keys, wrong JSON types), a 400 as on every route;
2. `project_or_404(project_id)`;
3. inside one `db.write()`: `editing.require(…, Action.PROJECT, COLUMNS)`;
4. the API's clean, each refusal a 400 with the reason:
   - `type` is one of `fields.TYPES`, listed in the answer when it isn't. The check reads the
     dict at run time, so `team-field`'s eighth type joins without touching this code;
   - `name` through `fields.clean_name` (blank, over 60);
   - `precision` and `unit` through `fields.clean_settings` (0 to 6 places, a unit of 8 or
     fewer), and refused on a type that isn't a number;
   - `options` refused on a type without them; each item a label or `{label, colour}`;
     labels through `clean_name(…, "An option")`; a repeat (spaces collapsed, case ignored)
     refused; a colour one of `COLOURS`; more than 100 refused before anything is written. An
     item with no colour takes `COLOURS[i % 12]`, by its place in the list, as the dialog does;
5. a name already in the caller's library, compared with spaces collapsed and case ignored, is
   refused with 409: `There's already a field named "Stage" in your library (id 12): add that
   one to the project instead.` The API's answer also carries `"field_id": 12`;
6. `make_field`: `fields.create`, each option in order, cycle 1's `_created` (one `created`
   entry for the field and one per option), `fields.add_column`, and the project's `column`
   row. Every row carries `via_api`.

It answers 201 with the new field as listed above.

### One write, shared with the web

```python
def make_field(conn, who, project_id, *, name, kind, settings, options, created_by) -> int: ...
def show_field(conn, who, project_id, field_id) -> bool: ...
```

`make_field` takes options as `(label, colour)` pairs. The web builds them from `_labels` and the
wheel, so its behaviour and its log rows stay as cycle 1 left them. The API builds them from its
strict clean. Neither helper asks the rule. The codebase asks it at the route or the action
(`write.add_task`), and `test_every_write_route_asks_can_edit` walks routes. A helper that asked
it too would make the web ask twice, and would put the API's 403 after its own 400s. The
pieces that differ by ruling stay with their surface: the web drops blank and repeated labels
silently and allows a shared name; the API refuses both (Q3, Q5).

### Refusals across both surfaces

| Refusal | `/api/v1` | MCP |
|---|---|---|
| A project the caller can't see, a field outside their library, a task they can't see | 404 `{"error": …}`, as today | tool error `not found` |
| No right | 403, the rule's sentence | tool error, the same sentence |
| A value that can't be stored | 400, the reason | tool error, the same reason |
| A name already in the library | 409, the sentence naming the id, and `field_id` | tool error, the same sentence |

The 409 is a `Taken(tasks.Invalid)` raised by the API's action, carrying the existing field's
id. `api/__init__.py` maps it to `409 {"error": …, "field_id": 12}`: Litestar picks a
handler by walking the exception's class chain, so `Taken`'s handler wins over `Invalid`'s 400.
The MCP's `tool()` already passes an `Invalid`'s sentence through, so it needs no new arm. A
`ClientException(409)` would have been masked on the MCP as "Error calling tool"
([research/03](research/03-mcp-api-surface.md) § 1). `tool()`'s `_invalid` regex widens to
nested paths, so a body error reads `options[1].label: …` on both surfaces, as `refused`
already writes it on the API.

### The MCP's descriptions (R9)

Each tool's docstring says what it does, who may call it and what it answers; each argument has
a description, as today's tools have. `create_field` and `add_field_to_project` are marked as
changing data but not destructive; `list_fields` read-only. A plain `@tool` already sends `destructiveHint: false` (MCP's default
is true). `tool()` gains an `idempotent` keyword, and `add_field_to_project` sets it: a repeat
changes nothing (R5). `create_field` doesn't, because its repeat is a 409. The MCP's `type`
and `colour` arguments are strings whose schema lists `fields.TYPES` and `COLOURS` as an
`enum`, checked by Cairn at run time rather than by pydantic. So a wrong value gets the API's
sentence on both surfaces, and `team-field` widens the enum by adding a key to `TYPES`.
`options` is `list[str | Option]`, `Option` a TypedDict (`label`, optional `colour`) that keeps
unknown keys, so msgspec refuses them in the API's words ([research/03](research/03-mcp-api-surface.md) § 2).
`INSTRUCTIONS` gains:

> Custom fields: a project shows fields from a shared library as columns. list_fields finds
> them; create_field makes one on a project, add_field_to_project shows a library field on
> another. A task's values are set with update_task(fields=…), by a field's id or its name as
> the task's field_ids shows it; a select's option by id or label. Making or adding a column is
> for the project's editors, and admins; a task's values are its content.

and the "Changing" list gains "A project's columns (creating a field there, adding one): its
editors, and admins." with "custom-field values" among a task's content.

### Tests

One new file, `tests/test_field_tools.py`, drives each criterion through both surfaces with a
`surface` parameter ("api" through the test client's bearer token, "mcp" through FastMCP's
in-process client, as `tests/test_mcp.py` does). A `surface` fixture wraps `test_editing.api_for` and
`test_mcp.Session` behind one small adapter that answers `(ok, data, error, status)`; tests
assert the error's text on both surfaces and the status on the API. A `fields_world` fixture
adds, on `test_editing`'s `world`, a number with places and a unit, a date, a person, a multi
select with an archived option and two live options sharing a label, and a private project of
Ada's with a field only it shows ([research/04](research/04-tests-and-smoke.md) § 1). "Red on the base" names why the
test fails on `main` + cycle 1.

| R-ID | Test | Phase | On the base |
|---|---|---|---|
| R1 | `test_values_by_id_name_and_label[api|mcp]`: text by name, a number by id, a date, a single select by label and by id, a person by id, `null` clears; each a `field:<id>` row, `via_api` 1 | P1 | **red**: a name key is a 400; `update_task` has no `fields` |
| R1 | `test_a_multi_select_takes_labels_and_replaces_the_set[api|mcp]` | P1 | **red** |
| R1 | `test_ids_keep_working_as_before`: the API's id-keyed body, a digit-string option id and the `{id}` object, as `test_editing` sends them | P1 | **green**: pins today |
| R1 | `test_a_key_of_digits_is_an_id_first[api|mcp]`: a shown field named with the digits of Venue's id: that key sets Venue, and the digit-named field is reached by its own id; a select label of digits that isn't an option id is a label | P1 | **red**: a name key is a 400 |
| R2 | `test_a_refused_value_changes_and_logs_nothing[case-surface]`: an unknown name, an unknown label, two live options with one label, an archived option by label and by id, a wrong type, each with a title edit beside it; `iterdump()` and the `activity` count unchanged, and the answer names the key | P1 | **red**: no message names the key |
| R2 | `test_values_need_the_right[api|mcp]`: Cy, who sees the task but may not change it: the rule's sentence, nothing changed | P1 | **red** on mcp (no `fields`); green on api, a pin |
| R7 | `test_list_fields[api|mcp]`: the library by name, with options in order and colours, a number's places and unit; a project's in column order; a private project's field missing for someone who can't see it | P2 | **red**: no route, no tool |
| R5 | `test_add_field_to_project[api|mcp]`: last column; the project's `column` row via API; the answer is the project's fields | P2 | **red** |
| R5 | `test_adding_a_shown_field_changes_nothing[api|mcp]` | P2 | **red** |
| R6 | `test_adding_refused[case-surface]`: Ada's private project (404 for Bo); Ada's private field, and a missing field, added by Bo to his own Inbox (404); Bo on Conference, which he sees but doesn't edit (403, the web's sentence); nothing changed or logged | P2 | **red** |
| R3 | `test_create_field[api|mcp]`: a select with labels and `{label, colour}` items, colours given and round the wheel, in order; a number with places and unit; last column; the answer as R7 lists it | P3 | **red** |
| R4 | `test_creating_logs_as_the_web_does[api|mcp]`: `field_activity` holds `created` for the field and each option, the project's history its column, every row `via_api` 1; the same `what`/before/after the dialog writes for the same field | P3 | **red** |
| R6 | `test_creating_refused[case-surface]`: 404, 403, and each 400 R6 lists (blank and 61-character names, an unknown type, options on text, an unknown colour, a blank label, a repeated label in other case, 101 options, 7 places, a 9-character unit, places on text); nothing created, shown or logged | P3 | **red** |
| R8 | `test_a_name_in_the_library_is_refused[api|mcp]`: `"  stage "` against "Stage", and a name from another visible project's field; 409 naming the id; nothing made | P3 | **red** |
| — | `test_the_web_still_shares_names_and_drops_blank_labels`: the dialog's non-goal behaviour, pinned | P3 | **green**: pins today |
| R9 | `test_update_task_describes_fields`: `update_task`'s `fields` is listed with a description naming ids, names, labels and `null`; `docs/api.md` and `docs/mcp.md` say keys may be names and values labels | P1 | **red** |
| R9 | `test_list_and_add_describe_themselves`: both tools listed with descriptions naming their arguments, who may call them and what they answer; `list_fields` `read_only_hint`, `add_field_to_project` `destructive_hint` false and `idempotent_hint` true; both named in `docs/mcp.md`, both routes in `docs/api.md` | P2 | **red** |
| R9 | `test_create_field_describes_itself`: the same for `create_field` (`destructive_hint` false, no idempotent hint), its `type` and `colour` enums from `fields.TYPES` and `COLOURS`; `initialize_result.instructions` covers custom fields; `POST /fields` and 409 in `docs/api.md` | P3 | **red** |

`tests/test_editing.py::test_every_write_route_asks_can_edit` fails on a new unsafe API route
until the walk has a body for it ("give this test a body for it"). P2 adds the body for
`POST /projects/{id}/fields` and P3 for `POST /fields`, each asserting the route is in
`checked`. Both actions ask the rule before any 400, 409 or "already shown" no-op, so Bo
(who sees Conference but doesn't edit it) gets the walk's 403. `tests/test_mcp.py`'s `TOOLS`
gains the new names in the phase that adds them, and `test_refusals_carry_the_rule` gains Bo's
refusals for the two new write tools.

### The smoke (step 13)

Step 13 already connects FastMCP's own client over HTTP with a key minted in the browser. It
takes 1.1 s in CI today. P3 extends its `work` on step 12's public `Speaker travel` project
(no columns yet) and its task `Book the trains`, reusing the seven fields step 4 put in Mara's
library ([research/04](research/04-tests-and-smoke.md) § 4):

1. `create_field(project_id=travel, name="Booking", type="single_select",
   options=["Pending", {"label": "Booked", "colour": "mint"}])`: the options in order,
   `sky` (the wheel's first) and `mint`;
2. `create_field(…, name="  stage ", type="text")`: a tool error naming step 4's Stage id;
3. `add_field_to_project(travel, Room)`, twice: `[Booking, Room]` both times;
4. `update_task(trains, fields={"Booking": "Booked", "Room": "Platform 4"})`, then
   Booking by its option id and back by label;
5. `list_fields()` holds Booking and Stage; `list_fields(travel)` is `[Booking, Room]` with
   option ids, labels and colours;
6. with Bo's key (`self.key`): `create_field` on Speaker travel is refused with the editors'
   sentence;
7. in the browser, `/p/{travel}` shows the Booking and Room column headers and a
   `span.pill.c-mint` "Booked" in the task's Booking cell; screenshot `13-mcp-fields`. The
   task's `field:<id>` rows and Booking's `field_activity` rows are all `via_api = 1` (`peek`).

The tool count check goes from 12 to 15. The step is estimated at 2–3 s longer, on a 6 m 45 s
smoke job. This cycle draws no UI, so there is no phone-width step: the column and its pills
are the ones the web already draws at every width, and step 10 already checks them at phone
width.

### Requirement → design map

| R-ID | Design element(s) that satisfy it |
|------|-----------------------------------|
| R1 | `write._set_values`'s key and label lookups; `TaskChanges.fields: dict[str, Any]`; `update_task`'s `fields` |
| R2 | resolution inside `change_task`'s one write; `fields: <key>: …` refusals; the rule asked first |
| R3 | `api/fields.create_field` → the strict clean → `routes/fields.make_field` |
| R4 | `make_field` calls cycle 1's `_created` and logs the column, with the API's `Actor` (`via_api`) |
| R5 | `api/fields.add_field_to_project` → `routes/fields.show_field` |
| R6 | the order 404 → 403 → 400/409, all inside or before the one write |
| R7 | `library_for`, `columns_for`, `fields.options_of`, `schemas.CustomField` |
| R8 | the library check inside the write, 409 with the id |
| R9 | tool docstrings, argument descriptions, annotations, `INSTRUCTIONS`, `docs/mcp.md`, `docs/api.md` |

## 3. Invariant gate (AGENTS.md constitution check)

Walked against the GOAL before research and against this design after it. The change touches
§ 1, § 2, § 7, § 9 and § Conventions, and `src/cairn/web/mcp.py` on the high-blast-radius list.
§ 3 is read only: no migration, every write in `db.write()`.

- **§ 1 Visibility.** Every read goes through `project_or_404`, `fields.usable` (whose SQL is
  `project_visible`) and `fields.of_task` (the caller's visible homes). Ids inside a request
  answer like missing: a body's `project_id`, a `field_id` outside the library, a key naming no
  field of the task. The library and a project's list never show a private project's field to
  someone who can't see it.
- **§ 2 Editing and the log.** Each new unsafe route calls `editing.require` before writing,
  inside its write; the walk in `tests/test_editing.py` gets a body for each and fails red until
  it does. The rule is the web's (`Action.PROJECT`, "its columns"; `Action.TASK` for values); a
  key carries its owner's rights because the MCP's tools call the API's actions as the key's
  owner. Every change writes its rows in the same transaction, with `via_api`.
- **§ 7 The MCP.** Each tool is thin: it converts its arguments to the API's Struct and calls
  the API's action or read, as `create_task` does. `create_field` and `add_field_to_project`
  say in their annotations that they change data and aren't destructive.
- **§ 9 Tests.** Per-test data directories from `conftest`; the smoke's new step binds nothing
  new; made-up names only (field names like "Stage", "Hours"; people at `example.org`).
- **§ Conventions.** Each tool or route lands with its `docs/mcp.md` / `docs/api.md` change in
  the same commit; `api/fields.py` lands with `docs/architecture.md`'s map. No R or P ids in
  source. No § Invariants text changes: the rules are the same ones, applied to new routes.

### Deviation justifications

| Deviation | Why needed | Simpler alternative rejected because |
|-----------|-----------|--------------------------------------|
| — | — | — |

Each choice was read against the R-IDs it touches. Three readings the sign-off should see,
none of which narrows an R-ID:

- **R1's labels ignore case and extra spaces.** R1 says "by … its label"; R8 compares names that
  way, and two live options differing only in case would be the "more than one" R2 refuses.
- **R3/R6: places or a unit on a type that isn't a number are refused**, where the dialog
  ignores them. R6 refuses "options on a type without them"; the same reasoning (refuse, don't
  drop silently: Q5) is applied to places and unit. It adds a refusal no R-ID forbids.
- **R1's key lookup: an id wins.** A key of digits that names a shown field's id is that field,
  even if another shown field is named with those digits. "Ids keep working exactly as today"
  (Q6 (a)) decides it.

## 4. Rabbit holes (resolved)

- **What to share with the dialog** → the write, not the parse: `make_field` and `show_field`
  in `routes/fields.py`, called by both; the rule stays at each route
  ([research/01](research/01-shared-create.md)).
- **Names and labels without changing what ids mean** → id first, then the task's own
  `field_ids`; digit strings stay ids when they name one
  ([research/02](research/02-values-by-name.md)).
- **409 on two surfaces** → `Taken(Invalid)` with its own handler; `tool()` unchanged except
  the widened path regex ([research/03](research/03-mcp-api-surface.md)).
- **Tool schemas for `options` and `type`** → strings with a schema `enum`, checked at run
  time; `options` a TypedDict union that reaches msgspec as plain JSON; `TaskChanges.fields`
  must become `dict[str, Any]` for the MCP to pass string keys at all
  ([research/03](research/03-mcp-api-surface.md)).
- **The walk and the tool count** → two `bodies` entries, the rule asked first in each
  action, `TOOLS` and the smoke's count raised in step with the tools
  ([research/04](research/04-tests-and-smoke.md)).
- **Adversarial design review:** not run. Trigger 3 doesn't fire: the deliverable is an API
  and its tools, not a gate or a test harness.

Digest: [research/00-digest.md](research/00-digest.md).

## 5. Risks & open questions

- **High-blast-radius path:** `src/cairn/web/mcp.py` (P1–P3). A CONFIRMED review finding there
  needs a human decision before landing.
- **Landing order.** The plan is written against `main` + `fix/field-library-activity`. Build
  rebases onto cycle 1 once it lands; until then P3's `make_field` has no `_created` to call.
  P1 and P2 don't touch cycle 1's code.
- **Shared files with later cycles.** `list-sort` and `section-groups` add arguments to
  `list_tasks` in `mcp.py` and `api/read.py`; `team-field` extends `create_field`'s types,
  `list_fields` and values. The type check reads `fields.TYPES`, and the value lookups go by
  type in one function, so `team-field` extends one place each.
- **`list_tasks`' `field_ids` can differ from `get_task`'s** for two shown fields of one name
  (the project's column order against all homes). Keys resolve against the task's own
  `field_ids`, which the docs say. R8 stops the API from making such a pair.
- **Suite time.** `uv run pytest` on the base (`main` at 63cb502, 224 tests), back to back on
  one host: **35.0 s, 33.2 s and 30.8 s**. The new file adds about 25 tests, about 50 items
  with both surfaces, at the 0.15–0.19 s an API or MCP test costs today
  ([research/04](research/04-tests-and-smoke.md) § 5): **+8–12 s, to about 41–45 s, roughly
  +25–35 %**. Cycle 1 adds 2–3 s of its own before this lands. That is a real increase, so it
  is flagged here for a human to judge; CI's *Lint and tests* job runs 1 m 45 s today, far
  inside the 15-minute envelope. The smoke grows by an estimated 2–3 s. Build reports the
  measured figures in P3.

## 6. Verification strategy

Each phase's gate is the profile's lint and suite, plus its new tests by node id, so a deleted
test turns the gate red. P3's gate is the profile's full verify, the smoke included, with its
extended step 13. Build confirms every test marked red above is red on the base before writing
the change (code-build's fail-once step).

No gate sees three things, and they are checklist items for a person in P3's body:

- whether the tool descriptions and `INSTRUCTIONS` read well to a model: a person reads the tool
  list as `list_tools` returns it;
- whether `docs/api.md` and `docs/mcp.md` read plainly, in the docs' own register;
- the smoke's two new screenshots: the column and its coloured pills as the API made them, and
  the history lines via API.

---

*Backing research: [`research/00-digest.md`](research/00-digest.md).*
