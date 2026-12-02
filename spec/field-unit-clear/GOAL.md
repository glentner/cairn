# GOAL — A number field's unit can be cleared

> **Origin spec.** The *what* and *why*, the locked contract review grades against.
> The *how* lives in [`PLAN.md`](PLAN.md) and [`TECH.md`](TECH.md), written at the plan step.

- **slug:** field-unit-clear
- **kind:** fix
- **appetite:** small

## Problem

A number field's dialog has a "Unit (optional)" box. Once a unit has been set, it can be replaced
but never removed: emptying the box saves nothing. The dialog gets a 204, no error shows, and the
old unit stays on the field, in every project that shows it. The person is told nothing, so the
only way back to bare numbers is to make a new field and lose the values.

Confirmed on `main` (`fe476d5`): the dialog posts its whole form on every change, and a save
carrying `unit=""` over stored settings `{"precision": 2, "unit": "h"}` leaves
`{"precision": 2, "unit": "h"}`. The anchor is `update_field` in `src/cairn/web/routes/fields.py`,
which merges the cleaned settings over the stored ones; `clean_settings` in
`src/cairn/db/fields.py` leaves an empty unit out of what it returns. The suspected cause is the
seed's and stays unverified until the plan step.

The defect is **pre-existing**: it came in with custom fields (`7b71a68`), which landed on `main`
before the repo adopted the factory, and nothing on `main` has touched the merge since. Because
nothing changes in the store, `field-library-activity` correctly logs nothing for it today.

Two neighbours behave differently and stay as they are:

- **Places can't be cleared, only changed.** The dialog offers them as a select (0 to 6), so it
  always sends a value. A save that sends places as an empty value sets the field to 0 places
  today, the same as a new field with no places given; a save that sends no places at all keeps
  the stored ones.
- **Creating a field has nothing to clear.** `/api/v1` and the MCP's `create_field`, and the web's
  new-field form, already make a field with no unit when the unit given is empty or missing.
  Neither the API nor the MCP can change an existing field.

## Outcome / vision

Emptying the unit box removes the unit. The field shows bare numbers again, everywhere it appears,
and the library's log records the unit going from its old value to none, just as it records any
other change to the field.

## Acceptance criteria (the contract)

- **R1** — WHEN a person empties a number field's unit in its dialog and the change saves, the
  field SHALL have no unit: its values SHALL show without one in a project's list, a task's pane
  and the field's dialog, and `/api/v1` and the MCP SHALL list its unit as null.
- **R2** — WHEN a person clears a unit (R1), the activity log SHALL hold one entry for the field
  recording `unit` with the old unit before and null after, the same null a field created without
  a unit has.
- **R3** — A unit made only of spaces SHALL count as empty, under R1 and R2.
- **R4** — WHEN a person saves the dialog without changing the unit (renaming the field or changing
  its places), the unit SHALL stay as it was, and the log SHALL hold no entry for `unit`.
- **R5** — WHEN a save to the field carries no unit at all, the unit SHALL stay as it was.
- **R6** — WHEN a person empties a unit that is already empty, the field SHALL be unchanged and the
  log SHALL hold no entry for `unit`.
- **R7** — WHEN a save carries places as an empty value, the field SHALL have 0 places, as today;
  WHEN it carries no places at all, the places SHALL stay as they were, as today.
- **R8** — Setting or replacing a unit, a unit longer than the limit being refused with today's
  message, and the field's other settings SHALL behave as they do today.

## Non-goals (no-gos)

- **Clearing places.** A number always has 0 to 6 places; R7 keeps today's behaviour.
- **The create paths.** `/api/v1`, the MCP and the web form already create a field with no unit
  from an empty or missing one; they gain nothing here.
- **Changing a field through `/api/v1` or the MCP.** Neither can today, and neither gains it.
- **Back-filling the log.** Units that people tried and failed to clear before this ships stay as
  they are, with no entry.
- **The log's shape.** `field_activity` and what an entry records stay as
  `field-library-activity` set them; this cycle only makes a real change reach it.

## Clarifications

None open. The places behaviour (R7), the no-unit-at-all save (R5) and the create paths
(Non-goals) are what `main` does today, confirmed by a probe on `fe476d5`, and are kept as found.

## Related materials

- Seed: `issues/field-unit-clear.md`
- Logging contract: `spec/field-library-activity/GOAL.md` (R3: a changed unit is logged with its
  value before and after).
- Source: `src/cairn/web/routes/fields.py` (`update_field`), `src/cairn/db/fields.py`
  (`clean_settings`, `Field.unit`), `src/cairn/web/templates/fields/edit.html` (the dialog),
  `src/cairn/web/api/fields.py` (`_clean`, the create path).
- In flight elsewhere: this change doesn't touch the list page, `mcp.py`'s `list_tasks` or the
  migrations.
