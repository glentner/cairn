---
status: adopted:field-unit-clear
kind: fix
appetite: small
lane: public
---

# Let a number field's unit be cleared

> **Candidate, not a contract.** `code cairn feature` promotes it into `spec/{slug}/GOAL.md`,
> where appetite, non-goals and R-IDs are negotiated. Body sections mirror the GOAL template so
> promotion is a move-and-fill.

## Problem

A number field's dialog has a "Unit (optional)" box. Emptying it and leaving the box saves
nothing: the old unit stays, the dialog gets a 204, and no error shows. In
`src/cairn/web/routes/fields.py`, `update_field` builds the new settings as
`{**fld.settings, **fields.clean_settings(fld.type, {**fld.settings, **data})}`. `clean_settings`
leaves an empty unit out of what it returns, so the merge keeps the stored one. A probe on `main`
(63cb502) turned `{"precision": 1, "unit": "h"}` plus a form with `unit=""` back into
`{"precision": 1, "unit": "h"}`. Once a unit has been set, it can only be replaced, never removed.

## Why it was deferred

It was found while planning `field-library-activity`, which logs changes to the library. It is
**pre-existing** on `main`, and it is not a logging defect: because nothing is stored, nothing is
logged, which is correct. Fixing it changes what the library stores, which is outside that
GOAL's R-IDs.

## Outcome / vision

Emptying the unit box removes the unit. The field shows bare numbers again, and the change is
logged as `unit` going from the old value to none.

## Sketch of the acceptance criteria

- **R1** — WHEN a person empties a number field's unit and saves, the field SHALL have no unit,
  and its values SHALL show without one.
- **R2** — WHEN a person saves the dialog without touching the unit, the unit SHALL stay as it was.

## Notes

- Related: `spec/field-library-activity/` (the library's changes are logged there, `unit`
  included).
- Found by: `field-library-activity` plan (2026-12-01).
