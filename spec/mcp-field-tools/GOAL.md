# GOAL — Custom fields through the MCP and `/api/v1`

> **Origin spec.** The *what* and *why*, the locked contract review grades against.
> The *how* lives in [`PLAN.md`](PLAN.md) and [`TECH.md`](TECH.md), written at the plan step.

- **slug:** mcp-field-tools
- **kind:** feature
- **appetite:** big · *three new tools and their routes across the coupled core (`/api/v1`, the
  MCP, both docs), on a high-blast-radius path (`src/cairn/web/mcp.py`), landing on another
  cycle's schema change.*

## Problem

A model working for someone over the MCP can make that person's tasks, but not the custom fields a
project needs. Setting up a project with a few select fields and filling in its tasks' values
takes the browser today, one dialog and one cell at a time.

Confirmation reads on `main` (63cb502):

- The MCP has twelve tools (`src/cairn/web/mcp.py`). `update_task` takes no custom-field values,
  though `PATCH /api/v1/tasks/{id}` does: `fields`, keyed by field id only, a select's option by
  its id (`docs/api.md` → Writing; `cairn.web.api.write._set_values`).
- Neither the MCP nor `/api/v1` can create a field, show one on a project, or list fields. The
  web's "+" column dialog does both creating and showing (`routes/fields.py`, `add_column`): it
  takes a project editor (`Action.PROJECT`, "its columns"), creates the field, gives its options
  colours round the twelve-colour wheel in the order typed, and shows it as the project's last
  column. It drops blank and repeated labels silently, and lets two fields share a name.
- A field may be added to a project only by someone it is "usable" for: its creator, or anyone
  who can see a project that shows it (`cairn.db.fields.usable`).
- A task's `field_ids` maps each field name it shows to the field's id; a second field with the
  same name is keyed `Name #<id>` (`cairn.web.api.shape.field_map`).

## Outcome / vision

A model with a key can set up a project's fields and fill in its tasks' values in a handful of
calls, with exactly its owner's rights and leaving the same history as someone doing it in the
browser. It finds a field and its options before it sets values, and refers to them by the names
and labels a person sees, not only by ids. `/api/v1` can do everything the MCP can, so a program
isn't second to a model.

This cycle draws no control on the web, so it has nothing to do at phone width or with the
view-only (B19) marks.

## Acceptance criteria (the contract)

"The caller" is the key's owner. "Through the API" means the history marks the change as made
through the API (`via_api`). Each new MCP tool has a `/api/v1` route that does the same thing with
the same rights and answers, and each criterion below holds for both.

- **R1** — WHEN the caller gives `update_task` a `fields` map, the MCP SHALL set each value as
  `PATCH /api/v1/tasks/{id}` does: keyed by a field's id or by a name exactly as the task's
  `field_ids` shows it; text, a number or a date as a task reads them; a single select's option
  by its id or its label, a multi select's as a list of ids or labels (replacing the set); a
  person by id; `null` clears. Each value that changes SHALL be in the task's history, through
  the API. `[NEEDS CLARIFICATION: Q6, whether PATCH gains names and labels too]`
- **R2** — IF any part of an `update_task` call or a `PATCH /api/v1/tasks/{id}` is refused (a key
  that names none of the task's fields, a label that names none of the field's live options or
  more than one, an archived option, a value of the wrong type, or no right to change the task's
  values), THEN nothing in the request SHALL change, nothing SHALL be logged, and the answer
  SHALL name the key it refused, or give the editing rule's sentence.
- **R3** — WHEN one of a project's editors creates a field there with a name, a type and, for a
  select, its options, Cairn SHALL add it to the shared library and show it as the project's last
  column, with its options in the order given and the colours given, and SHALL answer with the
  field as R7 lists it. The type is one of today's seven; a number takes places and a unit as
  the web's dialog does. `[NEEDS CLARIFICATION: Q2, whether creating also shows it; Q5, how
  options are given]`
- **R4** — WHEN a field is created through the API, the field library's log SHALL hold the
  entries the web's creation writes (the field, and each option it starts with), and the
  project's history its new column, each through the API.
- **R5** — WHEN one of a project's editors adds a field from their library to the project, Cairn
  SHALL show it as the project's last column, record the new column in the project's history
  through the API, and answer with the project's fields as R7 lists them. IF the project already
  shows the field, THEN nothing SHALL change and nothing SHALL be logged.
- **R6** — IF the caller can't see the project, or the field isn't in their library, THEN creating
  or adding SHALL answer "not found", as for one that doesn't exist. IF they can see the project
  but may not edit it, THEN it SHALL answer 403 with the sentence the web gives. IF a value can't
  be stored (a blank or over-long name, an unknown type, options on a type without them, an
  unknown colour, a blank or repeated label, more options than a field holds, places or a unit
  the web would refuse), THEN it SHALL answer 400 with the reason. In each case nothing SHALL be
  created, shown or logged. `[NEEDS CLARIFICATION: Q5, which labels and colours are refused]`
- **R7** — The caller SHALL be able to list the fields in their library and the fields a project
  they can see shows, in its column order. Each field carries its id, name and type, a number's
  places and unit, and a select's live options in order, each with its id, label and colour.
  `[NEEDS CLARIFICATION: Q4, which lists]`
- **R8** — IF the caller creates a field with a name already used in their library, THEN Cairn
  SHALL refuse it, create nothing, and name the existing field's id in its answer.
  `[NEEDS CLARIFICATION: Q3, how a duplicate name answers]`
- **R9** — The MCP's tool list SHALL describe the new tools well enough to use them without the
  docs: their arguments, who may call them, and what they answer. The tools that create and add
  SHALL be annotated as changing data but not destructive, the listing tool as read-only, and
  the server's instructions SHALL say how custom fields work. `docs/mcp.md` and `docs/api.md`
  SHALL describe every new tool and route, and `update_task`'s `fields`.

## Non-goals (no-gos)

- **The web.** The "+" dialog, the field's dialog, columns and value cells behave exactly as they
  do today, including the web letting two fields share a name (R8 is the API's and the MCP's).
- **Editing a field after it is made** through the API or the MCP: renaming it, changing its
  places or unit, adding, renaming, recolouring, reordering or archiving its options. These stay
  web-only.
- **Removing or moving a column** through the API or the MCP. Adding one is the whole of it.
- **Archiving a field** (`issues/archive-fields.md`).
- **New field types.** This cycle takes today's seven types. `team-field` adds a `team` type
  later and extends `create_field`, R1's values and R7's listing to it.
- **People by name.** A person value stays an id, as `list_people` gives it.
- **Who may make or show a field.** The editing rule stays as the web has it: a project's
  editors and admins, and the library is what `fields.usable` says.
- **A screen for the field library's log.** That is `issues/project-history.md`'s.

## Clarifications

Open questions for the gate. Each R-ID marked with a question is written as its **Recommended**
answer; the ruling commit rewrites it if another answer wins.

- **Q1 (open)** `[NEEDS CLARIFICATION: names of the tools, their arguments and the routes]`
  - **(a) Recommended.** The directive's names, in the MCP's `verb_noun` style beside
    `create_task` and `add_link`:
    - `update_task(…, fields={key: value})`, `PATCH /api/v1/tasks/{id}` as today;
    - `create_field(project_id, name, type, options?, precision?, unit?)`, `POST /api/v1/fields`
      with the same keys in its body (201);
    - `add_field_to_project(project_id, field_id)`, `POST /api/v1/projects/{id}/fields` with
      `{field_id}`;
    - `list_fields(project_id?)`, `GET /api/v1/fields` and `GET /api/v1/projects/{id}/fields`.

    One body shape per route; types by their stored names (`text`, `number`, `date`,
    `datetime`, `single_select`, `multi_select`, `person`).
  - **(b)** Name the project side "columns", as the web's code does: `add_column(project_id,
    field_id)`, `POST /api/v1/projects/{id}/columns`. Closer to the code, further from the
    directive and from the API's docs, which call a project's columns its fields.
- **Q2 (open)** `[NEEDS CLARIFICATION: whether creating a field also shows it on a project]`
  - **(a) Recommended. Always, and `project_id` is required.** Exactly the web's "+" dialog and its
    rule (the project's editors). Every new field is on a project from birth, so it is in the
    library of everyone who can see that project. `add_field_to_project` is for showing a
    library field on a further project.
  - **(b) Optional.** Without `project_id` the field goes only to the caller's own library. The
    web has no such way in, so this needs a new rule for who may make a bare field (anyone
    signed in), and leaves fields no project shows.
  - **(c) Never.** Create, then add. Two calls per field, and the same new rule as (b).
- **Q3 (open)** `[NEEDS CLARIFICATION: how a duplicate name answers]`
  - **(a) Recommended. Refused.** A name that a field in the caller's library already has,
    ignoring case and extra spaces, is refused (409), nothing is made, and the answer names the
    existing field's id so the caller can add it instead. A re-run of a setup script then can't
    make a second "Stage".
  - **(b) Get or create.** The same name and type answers with the existing field (and shows it
    on the project, under Q2 (a)); a different type is refused. Convenient for re-runs, but it
    silently ignores options and colours that differ from the stored ones.
  - **(c) Allowed, as on the web.** R8 is dropped. A re-run makes duplicates, which a task's
    `field_ids` then shows as `Name #<id>`.
- **Q4 (open)** `[NEEDS CLARIFICATION: whether list_fields lists the library, a project's fields,
  or both]`
  - **(a) Recommended. Both, by one optional argument.** Without `project_id`, the caller's
    library (the fields they made and those a project they can see shows, by name); with it,
    that project's fields in column order. A model finds a field to add, and a project's fields
    before setting values, with one tool.
  - **(b) The library only,** each field naming the projects the caller can see that show it.
    One shape, but a project's column order is lost.
  - **(c) A project's only.** A field to add from elsewhere can't be found without the web.
- **Q5 (open)** `[NEEDS CLARIFICATION: how select options are given, and which colours]`
  - **(a) Recommended.** `options` is a list in display order. Each item is a label, or
    `{label, colour}`. A colour is one of the twelve the web offers: `sky`, `lilac`, `rose`,
    `peach`, `butter`, `mint`, `sage`, `teal`, `lavender`, `coral`, `sand`, `slate`. An option
    given without one takes the next colour round the wheel, as the web's dialog does. A blank
    or repeated label (ignoring case) is refused with the reason, not dropped silently as the
    dialog does; up to the 100 a field holds. Options on a type without them are refused.
  - **(b)** Every option is `{label, colour}`, colour required. Stricter, and a model then has
    to choose twelve colours to make twelve options.
- **Q6 (open)** `[NEEDS CLARIFICATION: whether PATCH /api/v1/tasks/{id} also takes names and
  labels]`
  - **(a) Recommended. Yes, one semantics.** `fields` keys may be ids or names as `field_ids`
    shows them, and a select's value an option's id or label, on both the MCP and the API. The
    MCP stays thin over the API's functions (§ Invariants § 7), and a program isn't second to a
    model. Ids keep working exactly as today.
  - **(b) The MCP only.** The tool turns names and labels into ids before calling the API, which
    stays id-only. The API and the MCP then differ in what `fields` takes.

## Related materials

- Seed: `issues/mcp-field-tools.md`
- Source: the maintainer's directive of 2026-12-01 (custom fields through the MCP)
- Depends on `field-library-activity` (cycle 1, landing first): its `activity.field(…)` and
  `field_activity` table are how R4 logs a created field and its options. Its non-goal ("no new
  ways to change the library") is met here: this cycle adds creating a field through the API,
  and its R1 ("whether it came through the API") holds for it.
- Extended by `team-field` (cycle 4), which adds a `team` type to `create_field`, `list_fields`
  and the values `update_task` sets.
- Shares `src/cairn/web/mcp.py`, `src/cairn/web/api/` and `docs/` with `list-sort` and
  `section-groups` (cycles 5 and 6), which add sort and group to `list_tasks`; no requirement
  overlaps.
- Not related: `rights-before-render` (cycle 3); this cycle renders nothing.
- Invariants: `AGENTS.md` § Invariants § 1 (ids inside a request answer like missing), § 2 (one
  editing rule, activity in the same transaction), § 7 (the MCP's tools are thin over
  `/api/v1`), and the high-blast-radius path `src/cairn/web/mcp.py`.
- Source paths: `src/cairn/web/mcp.py`, `src/cairn/web/api/` (`write.py`, `read.py`,
  `schemas.py`, `shape.py`), `src/cairn/web/routes/fields.py`, `src/cairn/db/fields.py`,
  `src/cairn/web/filters.py` (`COLOURS`), `docs/api.md`, `docs/mcp.md`
