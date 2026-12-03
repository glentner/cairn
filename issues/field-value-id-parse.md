---
status: adopted:field-value-id-parse
kind: fix
appetite: small
lane: public
---

# Refuse, don't fail on, ids that only look like digits

> **Candidate, not a contract.** `code cairn feature` promotes it into `spec/{slug}/GOAL.md`,
> where appetite, non-goals and R-IDs are negotiated. Body sections mirror the GOAL template so
> promotion is a move-and-fill.

## Problem

Several places turn form or tool text into an id with `int(value) if value.isdigit() else …`.
Three kinds of text pass that test and still fail:

- a digit only `isdigit()` takes, such as the superscript `"²"`: `int()` raises `ValueError`;
- more than 4300 ASCII digits: `int()` raises `ValueError` past Python's digit limit;
- ASCII digits at or above 2**63: `int()` reads them, and SQLite raises `OverflowError` when one
  is bound.

No route catches either error (they catch `cairn.db.tasks.Invalid`), so the web answers 500,
and the MCP a generic error that names nothing, where each should give the sentence a wrong id
gets.

`team-field` fixed the custom-field value path: `cairn.db.fields.parse_id` reads an id from
text, and every id in a value goes through it (the web's value and toggle routes and the list
hint beside them; the person, select and team arms; `/api/v1`'s and the MCP's field keys, option
ids and team ids). These sites still parse ids the old way. They are read from the code, not
driven:

- `cairn.db.fields.clean_settings`: a number field's places;
- `cairn.db.tasks.clean`: a task's assignee and owning team, from the web's form;
- `cairn.web.routes.fields._list`: the task id in `HX-Current-URL` (`_PANE_URL`, then
  `int(match[1])`), which a huge id turns into a 500;
- `cairn.web.routes.tasks._int`, `cairn.web.routes.teams.add_member`, and
  `cairn.web.routes.projects` (`_sibling`, the editor picker);
- `cairn.web.mcp.path_id`: a tool's id given as digits.

## Why it was deferred

Found while planning `team-field`, by its adversarial design review; its blind review then found
the 4300-digit case on the team arm. That cycle fixed every id in a custom-field value, which
its team arm shares a parse with. The sites above are outside its GOAL. Pre-existing on `main`;
a crafted value, not a data-loss risk.

## Outcome / vision

Every id or count Cairn reads from text is parsed one way, through `fields.parse_id` or a helper
beside it: ASCII digits within SQLite's integer range. Anything else gets the same gentle refusal
a wrong id gets today.

## Sketch of the acceptance criteria

- **R1** — WHEN a number field's places, a task's assignee or owning team, a team's new member,
  a project's editor, a dropped row's neighbour, or an MCP tool's id is given text that isn't
  ASCII digits within SQLite's integer range, Cairn SHALL refuse it with the sentence it gives
  for a wrong value there (or treat it as no id where it does today), never a server error, on
  every surface that takes it.

## Notes

- Related: the sites above; `cairn.db.fields.parse_id`; `spec/team-field/PLAN.md` § 4 and
  `spec/team-field/REVIEW.md` (cycle 1).
- Found by: `team-field` plan (adversarial design review), widened by its review.
