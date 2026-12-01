# GOAL — Changes to the shared field library are logged

> **Origin spec.** The *what* and *why*, the locked contract review grades against.
> The *how* lives in [`PLAN.md`](PLAN.md) and [`TECH.md`](TECH.md), written at the plan step.

- **slug:** field-library-activity
- **kind:** fix
- **appetite:** small

## Problem

Every change to a project or a task writes rows to the activity log (who, when, the target, what
changed, before and after, and whether it came through the API). Changes to the shared field
library write none. A field is defined once and shown by every project that adds it as a column,
so when one person renames a field, changes a number field's places or unit, or adds, renames,
recolours, reorders or archives one of its options, every project showing it changes, and nobody
can tell who did it or what it was before. A task's history names options by their current
labels, so after an option is renamed even the old task rows read in the new words, with no
record that a rename happened.

Confirmation reads on `main` (63cb502):

- `cairn.db.activity` writes rows only for `project` and `task` targets; its callers are the
  project, task, column, value, comment and attachment paths.
- In `src/cairn/web/routes/fields.py`, adding, removing and moving a column, and setting a task's
  value, write activity. The library's own changes don't: `update_field` (name, number places and
  unit), `add_option`, `update_option` (label, colour), `archive_option` (archive and restore) and
  `move_option`. Creating a field from the "+" column dialog logs only the new column on that
  project, not the field itself, its type, settings or starting options.
- `src/cairn/db/fields.py` writes no activity; that matches the log's design, where the code
  making a change writes its row.
- The web is the only way the library changes today. `/api/v1` and the MCP have no tool that
  creates or edits a field or an option, and nothing sets a field's `archived_at`.

The gap is **pre-existing**. The library landed in the spike's custom-fields commit (7b71a68);
the activity log landed three commits later (2df2c08), which put the editing rule on the library
routes but logged only columns and values. (The seed says the library came after the log; the
history shows the reverse, with the same result.) It is recorded as a known limitation in
`AGENTS.md` § Invariants § 2.

## Outcome / vision

Whoever changes the field library leaves the same trail as someone who changes a project or a
task: the log says who changed which field or option, when, from what to what, and which way the
change came in. The record is there for a history screen to show later; showing it is
`issues/project-history.md`'s work. `AGENTS.md` § Invariants states the widened rule and drops
its known-limitation line.

## Acceptance criteria (the contract)

"The library" means the fields and their options; a project's columns and a task's values are
already logged and stay as they are. "Entry" means what the activity log holds for one change.

- **R1** — Every entry for a library change SHALL record who made it, when, the field it is
  about (and the option, for an option's change), what changed, the value before and after, and
  whether it came through the API, the same facts a project's or a task's entry records.
- **R2** — WHEN a person creates a field, the activity log SHALL hold entries recording the new
  field's name, type and settings, and each option it starts with, in addition to the new column
  on the project it was created from.
- **R3** — WHEN a person renames a field, or changes a number field's places or unit, the activity
  log SHALL hold an entry for each value that changed, with its value before and after.
- **R4** — WHEN a person adds an option to a select field, renames or recolours an option, or
  archives an option or restores an archived one, the activity log SHALL hold an entry for that
  option with the value before and after (nothing before, for a new option).
- **R5** — WHEN a person moves an option up or down its field's list, the activity log SHALL hold
  an entry with the field's option order before and after the move.
- **R6** — IF a library change is refused (no right to edit the field, a field or option the
  person can't reach, or an invalid value), or a save changes nothing (the same name, a move past
  either end of the list), THEN the activity log SHALL gain no entry for it.
- **R7** — A task's history in its pane SHALL show exactly the lines it shows today; no library
  entry appears in it. Changes to projects, columns, tasks and values SHALL be logged as before.
- **R8** — A library entry SHALL belong to the field it is about, not
  to any one project, so it can be found from that field whichever projects show it, now or later.

## Non-goals (no-gos)

- **A screen for these entries.** No screen shows a project's activity today: a task's pane shows
  the task's own history, and nothing reads a project's rows. Showing library entries "where a
  project's history is" belongs to `issues/project-history.md`, which gives a project's history
  its screen; that seed is not absorbed here.
- **Restoring a library value from its entry**, as a task's history can. Logging only.
- **New ways to change the library.** `/api/v1` and the MCP can't change a field or an option
  today and don't gain that here. R1's "whether it came through the API" holds for any way in
  that exists; for the library that is the web alone.
- **Archiving a field.** The schema has a column for it, but no route sets it, so there is no
  change to log. Whoever adds one logs it under R1.
- **Who may change the library.** The editing rule (`Action.FIELD`) stays as it is.
- **Back-filling history.** Changes made before this ships stay unrecorded.
- **The demo data** that `cairn fixtures` writes is not a person's change and needs no entries.

## Clarifications

- **Q1 (2026-12-01, resolved: a):** How does a library entry sit in a log built around projects
  and tasks? **Ruled (a), at the human gate: about the field.** R8 stands as written; the schema
  changes, and the plan meets the human gate. A field belongs to no single project. Today the log's target is a project or a task, and
  the schema enforces that (`003_editing.sql`), so the answer decides whether this fix changes
  the schema, a human-gate path (`src/cairn/db/migrations/`, beside `cairn.db.activity`).
  - **(a) Recommended. About the field.** One entry per change, tied to the field (and option)
    and to no project. A later project history lists the entries of the fields that project
    shows, including changes made before it added the field, and a field no project shows still
    keeps its record. Needs a schema change; the plan picks the way under § Invariants § 3
    (widening the existing log's target means rebuilding its table, which needs its own backup
    step; an additive companion doesn't). Stays within a small appetite, but the plan runs
    research and the change meets the human gate. R8 as written.
  - **(b) Copied to each project.** One project entry for each project that shows the field when
    it changes. No schema change, and a project's existing rows pick them up. But a field no
    project shows logs nothing, a project that adds the field later sees none of its past, and
    one change becomes as many rows as projects show it. R8 would become: "an entry SHALL be
    written for each project that shows the field at the time of the change".
  - **(c) Under the project it was edited from.** The project whose list opened the field's
    dialog; none when it was opened from My Tasks. No schema change, but the record depends on
    where the dialog was opened, and changes from My Tasks go unlogged, which R2–R5 forbid.

## Related materials

- Seed: `issues/field-library-activity.md`
- Related seed, not absorbed: `issues/project-history.md` (a project's history on screen)
- Design: `spec/spike-0.1.0/DESIGN.md` § 3 → Data model (`activity`, `field`, `field_option`)
  and § 3 → Editing (the activity log); frozen
- Invariants: `AGENTS.md` § Invariants § 2 (editing and the activity log) and § 3 (the database)
- Source: `src/cairn/db/activity.py`, `src/cairn/web/routes/fields.py`, `src/cairn/db/fields.py`,
  `src/cairn/db/migrations/003_editing.sql`, `src/cairn/web/history.py`
- Where the gap came from: 7b71a68 (custom fields) and 2df2c08 (the editing rule and the activity
  log), both from the spike, before the factory
