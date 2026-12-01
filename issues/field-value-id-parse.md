---
status: unshaped
kind: fix
appetite: small
lane: public
---

# Refuse, don't fail on, ids that only look like digits

> **Candidate, not a contract.** `code cairn feature` promotes it into `spec/{slug}/GOAL.md`,
> where appetite, non-goals and R-IDs are negotiated. Body sections mirror the GOAL template so
> promotion is a move-and-fill.

## Problem

`src/cairn/db/fields.py` turns form text into an id with `int(raw) if raw.isdigit() else …` in
four places: `clean_settings` (a number's places), `toggle_option`, `_option_id` (a select's
option) and `_clean`'s person arm. `str.isdigit()` is true for characters `int()` refuses, such
as the superscript `"²"`, so `int()` raises `ValueError`, which no route catches (they catch
`cairn.db.tasks.Invalid`): a 500 where the person should get "That person isn't here." or "That
isn't one of this field's options." A run of ASCII digits at or above 2**63 passes both, and
SQLite then raises `OverflowError`, another 500. The same text reaches these functions through
`/api/v1`'s `PATCH` `fields` (`write._raw` passes strings through) and the MCP once it sets
values.

## Why it was deferred

Found while planning `team-field`, by its adversarial design review. That cycle's new team arm
checks `raw.isascii() and raw.isdigit()` and bounds the id, but changing the four existing sites
is outside its GOAL. Pre-existing on `main`; a crafted value, not a data-loss risk.

## Outcome / vision

Every id or count `cairn.db.fields` reads from text is parsed one way, ASCII digits within
SQLite's integer range, and anything else gets the same gentle refusal a wrong id gets today.

## Sketch of the acceptance criteria

- **R1** — WHEN a field value, an option toggle or a number's places is given text that isn't
  ASCII digits within SQLite's integer range, Cairn SHALL refuse it with the sentence it gives
  for a wrong value of that kind, never a server error, on the web, `/api/v1` and the MCP.

## Notes

- Related: `src/cairn/db/fields.py` (`clean_settings`, `toggle_option`, `_option_id`, `_clean`),
  `src/cairn/web/api/write.py` (`_raw`), `spec/team-field/PLAN.md` § 4.
- Found by: `team-field` plan (adversarial design review).
