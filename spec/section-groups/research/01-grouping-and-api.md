# Research 01 — The grouping model and its API/MCP surface

Topic: GOAL R1, R2, R3 (data), R4, R9, R10, R11. Anchors are on `main` (63cb502) unless a
branch is named; `list-sort` and `team-field` names come from their plans and goals, not code.

## 1. Groupable keys, parsing and a home

- `fields.columns(conn, project_id)` (`src/cairn/db/fields.py:307`) returns `Field(id, name,
  type, settings)` for the project's live columns in order; archived fields are already left out
  (`f.archived_at IS NULL`, :312). `TYPES` (:32) has seven types; `team-field` adds an eighth.
  The goal and the queue call it `team`; its PLAN isn't written yet, so the exact type name and
  value attribute are queue drift to read after rebase.
- Groupable field types: `single_select`, `person`, and `team`. Not `multi_select` (in `SELECTS`
  and `PICKED`, :41-42, so neither constant fits). Proposed: a new `fields.GROUPABLE =
  ("single_select", "person", "team")` beside `PICKED`, so the type list lives in the field module.
- R2 choices, in this order: `("none", "None")`, `("team", "Owning team")`, `("assignee",
  "Assignee")`, then `(f"field:{f.id}", f.name)` for each column with `f.type in GROUPABLE`, in
  column order. Two columns with one name: use `shape.field_map`'s rule (`src/cairn/web/api/shape.py:41`,
  the second gets ` #<id>`) so the chooser never shows two identical items.
- Proposed module: `src/cairn/db/grouping.py`, parallel to list-sort's `ordering.py` rather than
  inside it (ordering is list-sort's code; a sibling keeps this cycle's diff out of it and
  `docs/architecture.md`'s map gains one line).

```text
GROUPABLE (in fields)                      single_select, person, team
Group(key, field: Field | None)            key "none" | "team" | "assignee" | "field:<id>"
Group.NONE; str(group) -> canonical key; group.grouped -> key != "none"
choices(columns) -> list[(key, label)]     R2, the chooser and the docs' list
parse(text, columns) -> Group              raises tasks.Invalid (below)
resolve(stored, columns) -> Group | None   stale or malformed -> None, never an error, no write
current(conn, project_id, user_id, columns) -> (Group, own)
lane_of(group, row, values) -> Lane | None the task's value; None is "No value"
place(group, lane, places) -> tuple        the lane's order key (section 3)
split(group, rows, values, places) -> list[(Lane | None, rows)]
```

- **parse.** Exact, lowercase strings: `none`, `team`, `assignee`, or `field:` plus ASCII digits
  naming a column of a groupable type. Use a regex `field:([0-9]+)`, not `str.isdigit()`, which
  accepts non-ASCII digits that `int()` then reads (`field:٣` would become 3). Canonicalise (store
  `str(group)`, so `field:007` never reaches the store). Anything else raises
  `Invalid(f'group: "{text}" isn\'t one of this list\'s groupings.')`, list-sort's sentence with
  its noun swapped (its research 04 § 1). The set is built only from the request text and the
  live columns, so an unknown id, another project's field, a private project's field, an archived
  field, a hidden column and a multi-select column all read identically (§ Invariants 1, R11).
- **resolve.** The stored JSON value; not a `str`, or not in the live choices, gives `None`. The
  row stays, so re-adding the column brings the grouping back (list-sort deviation row 3).
- **current.** Mirrors `ordering.current`: one `views.effective` read. It costs one extra
  primary-key-prefix read beside `ordering.current`'s. Taking an already-read `View` as an
  optional argument would share it; worth it only if the plan wants the count flat.

## 2. Each task's group value: already on the rows

- Owning team and assignee: `_ROW_COLUMNS` (`src/cairn/db/tasks.py:31-43`) already carries
  `t.team_id, tm.name AS team_name, tm.colour AS team_colour` and `t.assignee_id,
  u.display_name AS assignee_name, u.colour AS assignee_colour`; `LIST_QUERY` (:49-63) joins
  `user` and `team` by primary key. An avatar is the colour plus the `initials` filter on the
  name (`components/person_chip.html:3-4`), so no new column or join is needed.
- Field values: `fields.values_of` (`fields.py:400`) in two set queries whatever the list's
  length. Per type: single select `Value.option = {id, label, colour}` (`_look`, :426), with
  no position; person `Value.person = {id, display_name, colour}` (`_person`, :430). The team
  field gives `{id, name, colour}` per team-field R9; assume a `Value.team` attribute until its
  plan names it. `VALUES_QUERY` (:380) does not filter archived options or disabled people, so
  such values still arrive.
- Option order needs `fields.options(conn, field_id, archived=True)` (:215), one small query,
  only when grouping by a select. list-sort reads the same thing for a select sort; share it when
  sort and group name the same field.
- **Query count per page.** None or team or assignee: +0. Person or team field: +0 (the list's
  `columns_context`, `src/cairn/web/routes/projects.py:83-91`, already reads values for every
  column; the API's `tasks_of_project` reuses list-sort's values read). Single select: +1. Plus
  `current`'s view read. That is constant per page, with no rights asks (R14).

## 3. Group order (R4) and the algorithm

- Lane order keys (`place`), with "No value" as `(1,)` after every `(0, …)`:
  - single select: `(0, index of the option in options(archived=True), option id)`. Archived
    options keep their place, as in list-sort's select sort. An archived option's lane exists
    while a task holds it.
  - team, assignee, person field, team field: `(0, name.casefold(), id)`. The id tie-break keeps
    two teams or people with one name as two adjacent lanes in a stable order. Lane identity is
    the id, never the name.
- Algorithm, for the list and the API alike:
  1. `rows = ordering.ordered(conn, rows, sort, columns, values)`, the flat view sort (list-sort);
  2. bucket by section, as `list_context` (`projects.py:66-70`) and `tasks_of_project`
     (`src/cairn/web/api/read.py:131-134`) already do, stably;
  3. within each section, stable-sort by `place(lane_of(row))`, then cut runs into lanes.
- Stability gives R4 exactly. Under the manual sort `ordered` returns rows in the incoming
  order, which `LIST_QUERY` gives as `(h.section_id, h.position)`, so each lane holds its tasks
  in their order within the section. Under any other sort each lane holds them in sort order,
  ties in manual order. Only lanes with at least one row are produced (R1, Q2), and loose tasks
  (section `None`) are split the same way (Q4).
- Naming: the list context already uses `groups` for `(section, rows)` pairs (`projects.py:70-74`,
  `section.html:31`, `list.html:101`; `routes/mine.py:63` too). Call the new level **lanes** in
  code (`Lane`, `lanes`), so nothing silently changes meaning.

## 4. `/api/v1` and the MCP (R10, R11)

- Base: `project_tasks` (`read.py:121-123`) and `tasks_of_project` (:126-135) then
  `shape.task_list` (`shape.py:100`). `list_tasks` (`src/cairn/web/mcp.py:196-201`). Errors:
  `tasks.Invalid` becomes 400 `{"error": …}` (`src/cairn/web/api/__init__.py:42-47`) and a
  `ToolError` with the same text (`mcp.py:144-145`). `project_or_404` runs first, so a bad group
  on an invisible project is still 404.
- Proposed: `tasks_of_project(conn, me, project_id, *, completed=False, sort=None, group=None)`.
  A given `group` is parsed after `project_or_404` and after `sort`, and is never stored. `None`
  means `grouping.current` for the caller (Q3), and `"none"` means ungrouped. The final order is
  a stable sort of `ordered` rows by `(section rank, lane place)`.
- Per-task member. msgspec's `UNSET` pattern already exists (`schemas.py:96`, `email`):

```text
class Group(Struct): key: str; id: int; name: str
Task.group: Group | None | UnsetType = UNSET      # after section, schemas.py:160-161
```

  - grouped, with a value: `{"key": "field:7", "id": 3, "name": "Review"}`. The name is the
    option label, team name or display name; the id is the option, team or user id.
  - grouped, "No value": `"group": null`, as R10 words it.
  - ungrouped (`none`, or a stale grouping), and every other read (`my_tasks`, `get_task`,
    `TaskDetail`): no `group` member. Their JSON doesn't change, and an agent can tell "ungrouped"
    from "No value". **Recommended** over always sending `{key, id: null, name: null}`, which
    contradicts R10's "null".
  - `shape.task_list` gains an optional `lanes: dict[int, Group | None] | None`, passed per task
    through `task(**extra)` (`shape.py:52-60`).
- Narrow edit list, given the queue: `mcp-field-tools` changes only `update_task`, three new
  tools, `tool()` and `INSTRUCTIONS` in `mcp.py`, and doesn't touch `read.py` or `list_tasks`
  (its PLAN § 5). list-sort touches `list_tasks` (signature, docstring, call),
  `project_tasks`' parameters and `tasks_of_project`'s body. This cycle adds to the same spots:
  - `mcp.py`: `list_tasks` gets `group: Annotated[str | None, Field(description=…)] = None` (forms,
    default, "none"), one docstring sentence (order, `group` member) and the pass-through. It
    stays `read_only=True`, with `INSTRUCTIONS` and the aliases untouched.
  - `read.py`: `project_tasks` gets `group: FromQuery[str | None] = None`; `tasks_of_project`'s
    body changes; `ROUTES` stays.
  - `schemas.py` (`Group`, `Task.group`), `shape.py` (`task_list`'s `lanes`).
  - `docs/api.md`: the row at :76, and a paragraph after list-sort's sort paragraph covering
    forms, default, order, the `group` member and the 400. `docs/mcp.md`: the row at :60,
    pointing to `docs/api.md`. `docs/architecture.md`: `db/grouping.py`.

## 5. The project default and the activity row

- `POST /p/{id}/view/default` (list-sort) takes `group` beside `sort`. Parse both before
  writing, so a bad one is a 400 and nothing is written. In one write: `views.set_default(…,
  "group", value, unset="none")`, then `activity.project(conn, who, pid, "group", before, after)`
  with canonical strings (`"none"` for no row), then `drop_own(…, ["sort", "group"])` for the
  editor. Equal values write no row (`activity.py:10`).
- Rendering: no work. `activity.of_project` (`activity.py:141`) is read only by tests
  (`tests/test_editing.py:505,582`, `tests/test_mcp.py:422`). The task history (`web/history.py`,
  `LABELS` :23) reads `target_kind = 'task'` rows only (`activity.py:131`). A `group` key needs
  no label until a project history page exists. list-sort's `sort` row is in the same position.

## 6. Edge cases worth a test

- **Disabled person** (assignee or person field): the lane shows, by name and avatar, since rows
  and `VALUES_QUERY` don't filter `disabled`. Its add row can't work, because
  `tasks.py:298,337` and `fields._clean` (:534) refuse a disabled person. The same holds for an
  archived option's lane (`_option_id`, :503). Treat both as "may not set the grouped value": no
  add row (R6). This belongs to the R6 brief; here, test the lane and its place.
- **Same name twice** (two teams, two people, two option labels): two lanes, ordered by id,
  each with its own count and fold key.
- **A task in two projects**: values belong to the task, so a field both show groups it alike.
  `field:<id>` shown only in project A is a 400 on project B's list and stale in B's store.
- **Show completed**: completed rows join their lanes and the counts, on the list and with
  `completed=true`.
- **Subtasks**: `LIST_QUERY`'s `t.parent_id IS NULL` (`tasks.py:59`) keeps them out of grouping.
  A subtask carrying another value stays under its parent.
- **Stale default plus own `none`**: ungrouped, and "Reset" then follows the default, still
  ungrouped while stale.
- **Section-less project**: loose tasks lane alone (Q4).

## Recommendations

1. New `cairn.db.grouping` (sibling of `ordering`), with `fields.GROUPABLE`; `parse`, `resolve`,
   `current` mirror list-sort's; a regex for `field:<id>`; canonical strings in the store.
2. One `Invalid` sentence for every bad group: `group: "<as sent>" isn't one of this list's
   groupings.`
3. Order: flat `ordered`, then section, then lane place, all stable. Lane place is option index
   (archived included) or `(casefold name, id)`, with "No value" last.
4. No new query for team, assignee, person or team-field lanes; one `options(archived=True)` for
   a select, shared with a select sort.
5. API `group` member: omitted when ungrouped, `null` for "No value", `{key, id, name}`
   otherwise.
6. Code vocabulary "lane", to avoid the existing `groups` context key.
7. The `group` activity row needs no history renderer.

## Open questions

- **Q-a: a stale own grouping, with a usable project default.** list-sort falls through to the
  default (its deviation row 3, which claims R9 "rules the same"). R9 read literally says "render
  ungrouped". *Recommend:* fall through as list-sort does, so one rule covers sort and group,
  with a deviation row stating R9 holds whenever the resolved grouping is stale. Ask the foreman
  at plan sign-off.
- **Q-b: the team field's type name and value attribute.** *Recommend:* assume `team` and
  `Value.team = {id, name, colour}`, and re-read `team-field`'s landed code before P1.
- **Q-c: should the API also return lane headers (counts)?** *Recommend:* no. R10 asks only for
  per-task `group`, and a client counts consecutive tasks.
- **Q-d: does a `group` request param refuse `""`?** *Recommend:* yes, the same 400, since an
  omitted param is `None`, not `""`.
