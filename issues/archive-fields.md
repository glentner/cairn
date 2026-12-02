---
status: unshaped
kind: feature
appetite: small
lane: public
---

# Archive a custom field

> **Candidate, not a contract.** `code cairn feature` promotes it into `spec/{slug}/GOAL.md`,
> where appetite, non-goals and R-IDs are negotiated. Body sections mirror the GOAL template so
> promotion is a move-and-fill.

## Problem

A field's options can be archived, but a field can't be: once made it stays in the shared library forever, offered to every project. Removing it from a project hides the column there only.

## Why it was deferred

Out of the spike's scope.

## Outcome / vision

An admin, or whoever the rule names, archives a field: it leaves the library's pickers and every project's columns, its values stay stored, and unarchiving brings them back.

## Sketch of the acceptance criteria

- **R1** — WHEN a field is archived, it SHALL no longer be offered for new columns and SHALL not show as a column, and its stored values SHALL be kept.
- **R2** — WHEN it is unarchived, its columns and values SHALL return as they were.

## Notes

- Needs an additive migration (`field.archived_at`), like options' in `002_option_archive.sql`.
- Who may archive a shared field is a question for shaping.
- Log it: every change to the library writes a `field_activity` entry
  (`spec/field-library-activity/` R1), and that GOAL's Non-goals leave archiving a field to
  whoever adds it, to log under its R1.
- Found by: the spike's end report (2026-11-30)
