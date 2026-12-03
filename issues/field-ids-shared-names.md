---
status: adopted:field-ids-shared-names
kind: fix
appetite: small
lane: public
---

# Key every same-named field the same way in `field_ids`

> **Candidate, not a contract.** `code cairn feature` promotes it into `spec/{slug}/GOAL.md`,
> where appetite, non-goals and R-IDs are negotiated. Body sections mirror the GOAL template so
> promotion is a move-and-fill.

## Problem

When a task shows two fields with the same name (a task in two projects whose lists each have a
"Note"), `get_task`'s `field_ids` keys the first by its bare name and the second as `Note #<id>`
(`src/cairn/web/api/shape.py`, `field_map`). Writes refuse that bare name as ambiguous
(`src/cairn/web/api/write.py`, `_field_for`), so one key the read shows is refused on write. The
refusal names the keys that work, and the docs say so, but the read and the write disagree.

Related: an option's `colour` is accepted as `null` by `create_field` on both surfaces, while the
MCP tool list's schema for it shows only the colour names.

## Why it was deferred

Found in the `mcp-field-tools` reviews (2026-12-01). Changing `field_ids` changes the read shape
for every client, which that cycle's GOAL didn't cover.

## Outcome / vision

Every key a task's `field_ids` shows can be written as shown, and the tool list describes every
argument exactly as it is taken.

## Sketch of the acceptance criteria

- **R1** — WHEN a task shows more than one field of a name, `field_ids` SHALL key each of them as
  `Name #<id>`, and SHALL NOT show the bare name.
- **R2** — The MCP tool list SHALL offer `null` for an option's `colour`, as both surfaces take it.

## Notes

- Found by: the `mcp-field-tools` blind reviews, 2026-12-01.
