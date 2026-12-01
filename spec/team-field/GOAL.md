# GOAL — A custom field that holds a team

> **Origin spec.** The *what* and *why*, the locked contract review grades against.
> The *how* lives in [`PLAN.md`](PLAN.md) and [`TECH.md`](TECH.md), written at the plan step.

- **slug:** team-field
- **kind:** feature
- **appetite:** big. A new type needs a schema migration (the field table's type list and a place
  to keep a team in a value), on a human-gate path, and it reaches the web, `/api/v1`, the MCP and
  the history alike.

## Problem

A task already has one owning team, and that team decides whose My Tasks the task is in and, with
the project's editors, who may change it. Teams often have a second role on a task that has
nothing to do with ownership: the team a piece of work is for, the one that reviews it, the
workstream it belongs to. Today the only way to record that is a single select whose options
copy the team names by hand. Its labels and colours drift from the real teams, a renamed team
leaves stale options behind, and a list can't be grouped by the real team.

The custom-field library has seven types. `person` is the nearest: one value picked from a live
list (the active people), shown as the person's avatar, kept by reference so a rename shows
everywhere. There is no equivalent for teams.

Confirmation reads on `main` (63cb502):

- `src/cairn/db/fields.py`: `TYPES` (seven types), `PICKED`, `WIDTHS`; `values_of` reads a list's
  values in two set queries (`VALUES_QUERY` joins `user` for a person); `_clean` checks a person by
  id and refuses a disabled one; `set_value` stores one column per type.
- `src/cairn/db/migrations/001_initial.sql`: `field.type` is a `CHECK` over the seven names;
  `task_value` has one column per kind of value (`value_text`, `value_number`, `option_id`,
  `user_id`) and none for a team. `PRAGMA foreign_keys = ON` holds for every connection.
- `src/cairn/db/teams.py` and the schema: a team has a name (not unique), a unique slug, one of the
  twelve colours and a description. **Teams have no archive and no delete**: there is no
  `archived_at`, and nothing in `src/` deletes a team row. Only admins make, rename and recolour
  teams; everyone signed in can read the team list.
- The person field's other homes: the cell and pane (`components/field_value.html`), the picker
  (`fields/picker.html`, served by `routes/fields.py`), the library dialog (`fields/add.html`,
  fed `fields.TYPES`), the API's value shape (`web/api/shape.py` → `field_value`, a person as
  `{id, name}`) and writer (`web/api/write.py` → `_set_values`, `_raw`), the log's raw form
  (`db/activity.py` → `raw`) and the history's names (`web/history.py` → `_value`; `_Names.team`
  already names teams for the owning-team line).
- `PATCH /api/v1/tasks/{id}` already takes `fields`; the MCP's `update_task` doesn't, and neither
  surface can create a field. Both arrive with `mcp-field-tools` (queue cycle 2).

## Outcome / vision

A project can add a field such as "Reviewed by" whose value is one of the real teams, chosen from
the team list and drawn as that team's coloured pill, exactly as the owning team is drawn. It is a
custom field like any other: it lives in the shared library, a project shows it as a column, its
values follow the editing rule every value follows, and its changes are in the task's history. It
is never confused with the owning team: My Tasks and editing rights ignore it.

The value names the team, not a copy of it, so renaming or recolouring a team shows at once on
every task that holds it. Because teams can't be archived or deleted today, every held value
always names a team that exists; a later cycle that adds archiving or deleting teams settles what
a held value shows then (see Clarifications).

The later list-view cycles build on it: `list-sort` sorts by a team field, and `section-groups`
groups a section by one (see Related materials for what each takes from this cycle). The docs
that count or list the field types (`README.md`, `docs/api.md`, `docs/mcp.md`) say eight.

## Acceptance criteria (the contract)

"Team field" means a custom field of the new type; "owning team" means the task's own team, the
one My Tasks and the editing rule read. "The three surfaces" are the web, `/api/v1` and the MCP.

- **R1** — WHEN a person creates a field in the library dialog, the dialog SHALL offer Team among
  the types, beside Person, and a field created with it SHALL be a team field that the project
  shows as a column. At phone width the type choice SHALL fit and be tappable as the other types'
  are.
- **R2** — WHERE the MCP's `create_field` and its `/api/v1` route exist, they SHALL create a team
  field when given the team type, and `list_fields` (and its route) SHALL report such a field with
  that type and no options. Whichever of this cycle and `mcp-field-tools` lands second SHALL
  extend the other to meet this.
- **R3** — A team field's value SHALL show, in a list cell and in the task pane, as the team's
  pill: its name on its colour. An unset value SHALL show the field's empty mark, as every type
  does. WHEN a team is renamed or recoloured, every value holding it SHALL show the new name and
  colour on the next render, with no change to the values.
- **R4** — WHERE the viewer may change a task's custom-field values, its team field cell and pane
  value SHALL open a picker that lists every team by name, each as its pill, with the current one
  marked; choosing a team SHALL set the value, and a clear choice SHALL appear while a value is
  set. WHERE the viewer may not, the value SHALL render as the plain pill with the view-only
  marks, with no picker and no clear (B19). At phone width the picker's choices SHALL be touch
  targets of at least 44 px, as every picker's are (B18).
- **R5** — Through `/api/v1` and the MCP, a task's reads (`GET` a task or a list; `get_task`,
  `list_tasks`) SHALL return a team field's value in the shape a person field's takes, `{id,
  name}`, or `null` when unset. Writing (`PATCH` `fields`; `update_task`'s `fields` once
  `mcp-field-tools` gives it them) SHALL take a team's id or that `{id, …}` object, and `null` to
  clear. [NEEDS CLARIFICATION: C2, whether a team's name is also taken.]
- **R6** — IF a write names a team that doesn't exist, or gives a team field a value of the wrong
  kind, THEN the request SHALL be refused with a message saying so, and nothing in that request
  SHALL change, on all three surfaces.
- **R7** — Setting or clearing a team field's value SHALL be allowed exactly where the task's other
  custom-field values may be changed, and refused exactly as they are where not, on all three
  surfaces. It SHALL NOT change the task's owning team, whose My Tasks the task is in, or who may
  edit the task; changing the owning team SHALL NOT change any team field's value.
- **R8** — WHEN a team field's value is set, changed or cleared, on any of the three surfaces, the
  task's history SHALL show one line naming the field and the team before and after by their
  current names ("empty" for none), marked as through the API when it came that way; restoring
  that line SHALL put the earlier team back and log the restore, as for every field.
- **R9** — WHEN a project's list shows one or more team field columns, the database reads spent
  on their values SHALL not grow with the number of tasks, and each value read SHALL carry the
  team's id, name and colour, so a list (and the later sort and grouping) draws pills without a
  read per row.

## Non-goals (no-gos)

- **Archiving or deleting a team.** Neither exists on `main`, and this cycle adds neither. (C1.)
- **More than one team per value.** One team, as a person field holds one person; a multi-team
  field is a later type if anyone asks.
- **Any change to the owning team**, My Tasks, or the editing rule. R7 holds them still.
- **Sorting and grouping by a team field.** `list-sort` and `section-groups` own those; this cycle
  only gives them what R9 says.
- **A filter, or a team's page listing the tasks whose team field names it.**
- **Converting an existing single select whose options copy team names** into a team field. A
  project that wants one makes a new team field and sets its values.
- **`create_field`, `list_fields` and `update_task`'s `fields` themselves.** They are
  `mcp-field-tools`'s; this cycle makes them accept the team type (R2, R5).

## Clarifications

- **C1** — [NEEDS CLARIFICATION: what does an archived or deleted team show in a team field?]
  Teams can't be archived or deleted on `main`, and with foreign keys on, the database already
  refuses to delete a team a value still names.
  - **(a) Recommended:** settle nothing new here. This cycle adds neither; the GOAL records that a
    value names the team by reference (R3) and that the cycle which adds team archiving or
    deleting states the rule, following the archived-option precedent: a task holding it keeps
    showing it, and the picker stops offering it.
  - (b) Settle the display now for a team that is gone: the value shows a muted "Removed team" and
    the history says "a removed team", though nothing can reach that state yet.
  - (c) Add team archiving in this cycle, with that precedent. Widens scope past one type.
- **C2** — [NEEDS CLARIFICATION: through `/api/v1` and the MCP, may a team field's value name a
  team by its name?] `mcp-field-tools` takes select options by label; team names aren't unique
  (slugs are).
  - **(a) Recommended:** yes, matching how that cycle takes option labels: an id, the `{id, …}`
    object, or a name that exactly one team has (ignoring case); a name two teams share, or none
    has, is refused naming the problem (R6).
  - (b) Ids and the `{id, …}` object only, as a person field takes today.
  - (c) Ids, the object, or the team's slug.

## Related materials

- Seed: [`issues/team-field.md`](../../issues/team-field.md)
- Source: the maintainer's list-view request of 2026-12-01, item 1 (a team as a custom field's
  value).
- Queue, landing order: `field-library-activity` (1), `mcp-field-tools` (2),
  `rights-before-render` (3), this cycle (4), `list-sort` (5), `section-groups` (6),
  `subtask-rows` (7).
- **Depends on `mcp-field-tools`** for `create_field`, `list_fields` and `update_task`'s `fields`.
  If it lands first, this cycle extends them (R2, R5); if this lands first, that cycle takes the
  team type as one more type.
- **`field-library-activity`** logs the library's changes; a team field's creation is logged by
  its rule like any other type's, with no work here. Its migration and `list-sort`'s view-settings
  store also add migrations: whichever lands later takes the next free number.
- **`rights-before-render`** settles editing rights once per page; the team cell asks the same
  rule the other cells ask, in whatever form that cycle leaves it.
- **What `list-sort` takes:** a team field sorts by its team's name, empty last, from the values
  R9 reads.
- **What `section-groups` takes:** a team field it can name as a section's group level; each
  value's team id, name and colour in the one set read (R9), to order groups by name and draw
  each header as the team's pill; "no value" as no value, for its "No value" group; and setting a
  team field's value under the editing rule (R4, R7), so a group's add-task row can pre-fill it.
- Anchors: `src/cairn/db/fields.py` (`TYPES`, `PICKED`, `WIDTHS`, `VALUES_QUERY`, `_clean`),
  `src/cairn/db/teams.py`, `src/cairn/db/migrations/001_initial.sql` (`field`, `task_value`,
  `team`), `src/cairn/web/templates/components/field_value.html`,
  `src/cairn/web/templates/fields/picker.html`, `src/cairn/web/templates/fields/add.html`,
  `src/cairn/web/routes/fields.py`, `src/cairn/web/api/shape.py`, `src/cairn/web/api/write.py`,
  `src/cairn/db/activity.py`, `src/cairn/web/history.py`,
  `src/cairn/web/templates/components/team_field.html` (the owning team's pill).
- `AGENTS.md` § Invariants 2 (editing and the log), 3 (the database: migrations are additive), 7
  (the MCP), 8 (the interface). The migration and `src/cairn/web/mcp.py` are high-blast-radius
  paths, so the plan runs research.
