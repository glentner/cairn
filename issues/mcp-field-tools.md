---
status: adopted:mcp-field-tools
kind: feature
appetite: big
lane: public
---

# Custom fields through the MCP and `/api/v1`

> **Candidate, not a contract.** `code cairn feature` promotes it into `spec/{slug}/GOAL.md`,
> where appetite, non-goals and R-IDs are negotiated. Body sections mirror the GOAL template so
> promotion is a move-and-fill.

## Problem

A model setting up a project over the MCP can make its tasks but none of its custom fields.
`update_task` takes no custom-field values, though `PATCH /api/v1/tasks/{id}` does (`fields`,
keyed by field id). Neither the MCP nor `/api/v1` can create a field, show one on a project, or
list the fields there are: only the web's "+" column dialog can (`src/cairn/web/routes/fields.py`).

## Why it was deferred

The spike's API and MCP covered tasks, comments and attachments; fields were web-only.

## Outcome / vision

A model with a key can set up a project's fields and fill in its tasks' values, with the same
rights and the same history as someone doing it in the browser.

## Sketch of the acceptance criteria

- **R1** — `update_task` SHALL take custom-field values with `PATCH /api/v1/tasks/{id}`'s
  semantics: by field id or name, select options by label, `null` to clear, refused whole.
- **R2** — `create_field`, `add_field_to_project` and `list_fields` SHALL exist on the MCP, each
  with a `/api/v1` route to match, through the web's editing rule, and logged.

## Notes

- Related: `field-library-activity.md` (the library's log, which a created field writes to).
- Found by: the maintainer, 2026-12-01.
