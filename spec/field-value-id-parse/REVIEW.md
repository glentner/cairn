# Review: field-value-id-parse

## Cycle 1: blind, at e520dfe (2026-12-03)

One fresh reviewer worked from:
- the GOAL;
- the rubric, without Verdict & loop;
- the mutation guide;
- the diff against 1e0a50d, with `spec/` excluded.

It ran the gate (pytest 5,192, exit 0), and ran both of the cycle's checks without reading them.
It probed every site in the Sites table, the API and MCP edges, and values that are never looked
up, comparing each odd input with a well-formed missing id, and checked the snapshot after each.
It planted 12 reader bypasses in a scratch clone and the gate caught all 12. Of 15 behaviour
mutants, 14 were killed; one (`views._section_of` restored) is equivalent on reachable input.
Evidence is in `.local/review1/`.

| ID | Grade | Where | Finding |
|---|---|---|---|
| F1 | HIGH, CONFIRMED (MEDIUM if Q1's gloss governs) | `web/mcp.py` tool wrapper; `web/__init__.py` overflow handler | A `section_id` of 2**63 in MCP `create_task`/`update_task`, or in three `/api/v1` bodies, answers "not found" / 404, where 999999 gets "That section isn't in this project." / 400. The catch answers before the site's own check. |
| F2 | MEDIUM, CONFIRMED | framework decoding (pydantic, msgspec) | A 5000-digit string for an MCP typed id, or a 5000-digit JSON number in an API body id, gets the framework's parse refusal, not the missing-id answer. No 500; it predates the change. |
| F3 | LOW, CONFIRMED | `web/__init__.py` overflow handler, `routes/fields.py` `_back_to` | `GET /f/<id>/edit?p=2**63` answers 404, where an unknown `p` is ignored (200). Main answered 500. |
| F4 | LOW, CONFIRMED | `docs/api.md`, `docs/mcp.md` | "404 / not found, except `assignee_id` and `team_id`" is incomplete: other fields keep their own sentences, and F2's inputs aren't "not found". |
| O1 | observation | the reader gate | It reads the index, so an unstaged bypass passes locally; it isn't run by CI. |
| O2 | observation | `AGENTS.md` | No mention of `cairn.ids` or the overflow arms, though both edges are on the high-blast-radius list. |

**Requirements.** R1–R4, R6 and R7 met; R1 partial for an API JSON number (F2); R5 met for path
ids and MCP numbers, except `section_id` (F1) and long digit strings (F2).

**Scope.** `views._section_of` reads through `ids.read` though the GOAL lists it as not a site;
harmless and equivalent.

## Foreman ruling (2026-12-03)

Changes requested: words only, no behaviour change.

F1 and F3 are one class: an integer the framework parsed and the store can't hold reaches a
blanket answer before any site's own check. Fixing either by construction means normalising
every framework-typed integer at three edges (Litestar params, msgspec bodies, MCP arguments),
and the cheapest single point, the database binding, would silently rewrite written values. Both
cost more than a crafted id past 2^63 − 1 is worth, and both answers are already honest
refusals with nothing written. So the contract is narrowed instead, by a new Clarification:

- **Q3 (foreman, 2026-12-03):** where a framework parses the integer (a URL path or query value,
  an `/api/v1` JSON number, an MCP typed argument), an integer at or past 2**63 names nothing,
  and Cairn answers it with the uniform not-found refusal (404, or MCP's `not found`), not a
  site's own sentence. Where the framework itself refuses the text before Cairn sees it (pydantic
  or msgspec range and size limits), that refusal stands. The site sentences R1 binds are for
  ids Cairn reads from text, through `ids.read`. This settles F1, F2 and F3.

Required:
- **F4:** `docs/api.md` and `docs/mcp.md` state Q3's rule as it is: what answers 404 / `not
  found`, what keeps its own sentence (ids read from text), and that a framework's own range
  refusal may answer first.
- **F3:** the overflow handler's docstring says what it does: an integer too large to store
  names nothing and answers 404, wherever a framework parsed it; it doesn't claim to match a
  site's own answer.
- **O2:** one line in `AGENTS.md` § Conventions: read an id from request text with
  `cairn.ids.read`, never `int()` or `isdigit`; an integer too large to store answers as not
  found at the two edges (`web/__init__.py`, `web/mcp.py`).
- **O1:** declined. A CI test over every `int(` under `src/` would tax every future change with
  an allowlist; the `AGENTS.md` line and the shared reader carry R7 forward.

A cycle-2 check by the foreman, not a blind review: the change is words only.

## Cycle 2: foreman, at def1518 (2026-12-03)

The fix merged `main` at abea868 (13cafa6), then changed words only (def1518). Under `src/` the
diff from the merge is the `too_large` docstring and the MCP wrapper's comment; no code line
moved. The gate on the merged tree: both checks and the self-test ok, ruff clean, pytest 5,198
by junitxml, 0 failed, 1 skipped (`systemd-analyze` absent here; CI runs it).

- **Q3** is in GOAL's Clarifications as ruled.
- **F4:** `docs/api.md` and `docs/mcp.md` now say what answers 404 / `not found` (a number too
  large to store, before the field's own check), what keeps its own answer (ids read as text),
  and that a decoder's or argument check's refusal may come first. The builder checked each
  sentence against the running program.
- **F3:** the handler's docstring says it answers 404 wherever the integer came from, and needn't
  match a route's answer for a missing id; the MCP comment says the same.
- **O2:** `AGENTS.md` § Conventions has the line.

**Verdict: approved.**
