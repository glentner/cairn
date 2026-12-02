---
status: unshaped
kind: feature
appetite: small
lane: public
---

# A project's history on screen

> **Candidate, not a contract.** `code cairn feature` promotes it into `spec/{slug}/GOAL.md`,
> where appetite, non-goals and R-IDs are negotiated. Body sections mirror the GOAL template so
> promotion is a move-and-fill.

## Problem

A task's pane shows its history and lets a project editor restore a value, but a project's own changes (name, colour, visibility, sections, columns, editors, attachments) are logged with nowhere to read them.

## Why it was deferred

The spike's §5 asked only for a task's history.

## Outcome / vision

A project editor or admin opens a project's history from its header and sees every change, newest first, with the same restore a task has where restoring makes sense.

## Sketch of the acceptance criteria

- **R1** — WHEN a project editor opens a project's history, Cairn SHALL list its activity rows, newest first, with who, when, what, from and to.
- **R2** — WHEN a viewer who isn't a project editor asks for it, Cairn SHALL refuse it with the editing rule's 403.

## Notes

- The shared field library's changes are logged too, apart from a project's
  (`field_activity`, `cairn.db.activity.of_field`). Showing them "where a project's history is"
  was left to this seed by `field-library-activity` (its GOAL's Non-goals) and `mcp-field-tools`
  (the same). Shaping decides where: on each project that shows the field, or a library history
  of its own.
- Related: `spec/field-library-activity/` (the library's log).
- Found by: the spike's end report (2026-11-30)
