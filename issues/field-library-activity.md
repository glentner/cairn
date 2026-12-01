---
status: adopted:field-library-activity
kind: fix
appetite: small
lane: public
---

# Log changes to the shared field library

> **Candidate, not a contract.** `code cairn feature` promotes it into `spec/{slug}/GOAL.md`,
> where appetite, non-goals and R-IDs are negotiated. Body sections mirror the GOAL template so
> promotion is a move-and-fill.

## Problem

Every change to a project or a task writes `cairn.db.activity` rows, but changes to a field definition itself (its name, settings, and its options' labels, colours, order and archiving, in `src/cairn/web/routes/fields.py` and `src/cairn/db/fields.py`) write none. A field is shared by every project that shows it, so one person's rename changes every project's column with no record of who did it.

## Why it was deferred

The activity log was designed around projects and tasks (design §3 → Editing); the library came later in the same day.

## Outcome / vision

Every change to a field or its options is in the activity log, and is visible where a project's history is.

## Sketch of the acceptance criteria

- **R1** — WHEN a field or one of its options is created, renamed, restyled, reordered or archived, an activity row SHALL record who, when, the field, and before and after.

## Notes

- Related: `project-history.md`, which gives these rows a screen.
- Found by: the spike's end report (2026-11-30)
