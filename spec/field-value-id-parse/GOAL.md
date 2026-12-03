# GOAL — Refuse, don't fail on, ids that only look like digits

> **Origin spec.** The *what* and *why* — the locked contract `code-review` grades against.
> The *how* lives in [`PLAN.md`](PLAN.md) and [`TECH.md`](TECH.md) (written by `code-plan`).

- **slug:** field-value-id-parse
- **kind:** fix
- **appetite:** small · *one family of inputs, read one way. The sites are known and listed
  below; the plan picks the one place they all read through.*

## Problem

Cairn reads ids, and one count, from text a person or a client sends. Most places do it as
`int(value) if value.isdigit() else …`. Three kinds of text pass that test and still fail:

- a digit only `isdigit()` takes, such as the superscript `"²"`: `int()` raises `ValueError`;
- more than 4300 ASCII digits: `int()` raises `ValueError` past Python's digit limit;
- ASCII digits at or above 2**63: `int()` reads them, and SQLite raises `OverflowError` when one
  is bound.

No route catches either error (they catch `cairn.db.tasks.Invalid`), so the web answers 500 and
the MCP gives "Error calling tool …", where each should give the answer a wrong id gets there.
It is a crafted value, not a data-loss risk, and it is **pre-existing** on `main`.

`team-field` fixed the custom-field value path: `cairn.db.fields.parse_id` reads an id from
text as ASCII digits within SQLite's range, and every id in a custom-field value goes through it.
The sites below still parse the old way.

**Sites on `main` @ 1e0a50d**, confirmed by `git grep` for `isdigit` and `int(` (the seed's
list, re-read; ✔ = driven through the test client on 1e0a50d, all three inputs answer 500):

| Site | What it reads | Surfaces |
|---|---|---|
| `cairn.db.fields.clean_settings` (fields.py:144) | a number field's decimal places | web (`/api/v1` and the MCP type it as an integer, which already refuses odd text) |
| `cairn.db.tasks.clean` (tasks.py:410, 421) | a task's assignee and owning team ✔ | web pane, `/api/v1` ✔ (2**63 as a JSON number) |
| `cairn.web.routes.tasks._int` (tasks.py:75), used for | a new task's section; a drop's project, section, `above` ✔, `below`; a home's `place`, project, section; a person listed on a task ✔; a **blocker** ✔ (new since the seed, `task-dependencies` #27) | web |
| `cairn.web.routes.teams.add_member` (teams.py:123) | a team's new member | web |
| `cairn.web.routes.projects._sibling` (projects.py:443) | a dropped row's neighbour | web |
| `cairn.web.routes.projects.add_editor` (projects.py:492–495) | `user:<id>` / `team:<id>` | web |
| `cairn.web.routes.views.fold_view` (views.py:122, 141) | a fold's section; a lane's value id | web |
| `cairn.db.grouping._read` (grouping.py:185) | `field:<id>` in a grouping (`[0-9]+`, unbounded) | web (list, fold), `/api/v1` list read |
| `cairn.web.mcp.path_id` (mcp.py:196) | a tool's id given as digits, or as a number ≥ 2**63 | MCP |

Ids the frameworks parse fail the same way at 2**63 and above ✔: a URL path id
(`/t/9223372036854775808` on the web, `/api/v1/tasks/9223372036854775808`) answers 500, and an
MCP tool's typed integer id (`get_task` with `task_id` 2**63, as a number or as digits) answers
"Error calling tool 'get_task'". These are outside the seed; see Q1.

**Drift from the seed.** `cairn.web.routes.fields._list`'s `_PANE_URL` (the task id in
`HX-Current-URL`) is gone: #25 (547abf6) removed it, so it is no longer a site.
`cairn.web.routes.fields._int` already reads through `fields.parse_id`. Milestones (#28) read
the pane's `"1"`/`"0"` by exact match (`tasks.clean`), which no odd text gets past, so it is not
a site.

**Not sites**, read and set aside: `cairn.db.views._section_of` and `cairn.db.ordering`'s
`field_id` read only values Cairn stored after checking them; `cairn.db.editing._ids` reads row
ids Cairn produced; `cairn.web.history` reads `field:<id>` from logged activity; tokens'
`sub`, config and backup names are not request text; `auth/doors.py:70` and `fields.py:367`
use `isdigit` on characters, not to read an id.

## Outcome / vision

Every id or count Cairn reads from request text is read one way: ASCII digits within SQLite's
integer range. Anything else is treated exactly as an id that names nothing is treated there
today, so a person who pastes something odd gets the gentle sentence a wrong pick gets, and a
client gets the refusal a missing object gets. The family is closed by construction, so the next
route that takes an id gets it right by using the same reader, not by remembering a rule.

## Acceptance criteria (the contract)

"Odd id text" below means text that is not ASCII digits within SQLite's integer range
(0 … 2**63 − 1): at least `"²"`, 5000 ASCII digits, and `9223372036854775808` (2**63).

- **R1** — WHEN any request field in the Sites table (a web form or query, an `/api/v1` body or
  query) is given odd id text, Cairn SHALL answer exactly as it answers, at that same place, a
  well-formed id that names no row (the same status, the same sentence, or the same "no id"
  treatment where an unknown id is ignored today), never a server error, and SHALL change
  nothing it wouldn't change for that id.
- **R2** — WHERE a site never looks the id up (a fold's lane value), WHEN it is given odd id
  text, Cairn SHALL refuse it with the sentence it gives today for a lane that isn't one of the
  list's, never a server error.
- **R3** — WHEN a number field's decimal places are given, in the web's field dialog, text that
  is not ASCII digits (such as `"²"` or 5000 digits), Cairn SHALL refuse it with "Decimal places
  go from 0 to 6.", the sentence 7 gets, never a server error.
- **R4** — WHEN an MCP tool that takes an id through `path_id` is given odd id text, or a number
  at or above 2**63, it SHALL refuse it as it refuses an id that names no object, never with
  the generic "Error calling tool …".
- **R5** — `[NEEDS CLARIFICATION: Q1 — are framework-parsed ids in scope?]` WHEN a URL path id
  on the web or `/api/v1` is 2**63 or more, Cairn SHALL answer as it answers a path id that
  names no row (404); and WHEN any MCP tool's integer id argument is 2**63 or more, the tool
  SHALL refuse it as it refuses an id that names no object, never with the generic error.
- **R6** — A well-formed id, ASCII digits within range (leading zeros included, wherever they
  are taken today), SHALL keep answering at every site exactly as it does on `main` today.
- **R7** — `[NEEDS CLARIFICATION: Q2 — is "one reader" part of the contract?]` Every site in
  the Sites table SHALL read its id through one shared reader, so `git grep -n 'isdigit' src/`
  shows no `isdigit()`-gated `int()` on request text outside that reader.

## Non-goals (no-gos)

- Changing what a valid id is, or any sentence a wrong id gets today: odd text joins the answer
  that exists.
- Negative numbers, signs, whitespace, or ids written as words: each site keeps how it treats
  them today (R6), except that none may answer 500.
- Ids Cairn reads back from its own stored data (folds, sorts, the activity log, tokens).
- A general request-validation layer, or new limits on any value other than ids and the one
  count above.
- Custom-field values: `team-field` already reads them through `fields.parse_id`.

## Clarifications

- **Q1 — open.** `[NEEDS CLARIFICATION: are ids the frameworks parse, which fail the same way at
  2**63 and above (a URL path id on the web and `/api/v1`, answering 500; an MCP tool's typed
  integer id, answering "Error calling tool …"), in this cycle's scope?]`
  - **A** — **Recommended.** In scope, as R5. It is the same input class with the same
    observable failure, confirmed on 1e0a50d; a review grading "never a server error" against
    R1 would find it at once, and fixing half a class is the second-finding loop this cycle
    exists to close. It is bounded: one range rule, applied where the frameworks hand Cairn an
    id, which the plan locates.
  - **B** — Out of scope: drop R5 and file a seed (`path-id-range`) for the framework-parsed
    family, keeping this cycle to the text sites the seed named.
- **Q2 — open.** `[NEEDS CLARIFICATION: does the contract require one shared reader (R7), or
  only the observable answers (R1–R6), leaving the shape to the plan?]`
  - **A** — **Recommended.** Keep R7. The code supports it: `fields.parse_id` already reads an
    id this way, and `routes.fields._int` already wraps it; every site in the table can call one
    reader and keep its own "no such X" sentence. R7 is graded by `git grep`, and it is what
    closes the family by construction. Where the reader lives (it now sits in
    `cairn.db.fields`, which tasks, teams and projects don't otherwise need) is the plan's call.
  - **B** — Drop R7 and move "one reader" to Outcome as intent; the plan may still choose it.

## Related materials

- Seed: [`issues/field-value-id-parse.md`](../../issues/field-value-id-parse.md)
- `cairn.db.fields.parse_id`; `spec/team-field/PLAN.md` § 4 and `spec/team-field/REVIEW.md`
  (cycle 1), where the family was found.
- Earlier contracts this one leaves in place: `spec/team-field/GOAL.md` R6 (a team value that
  isn't there is refused); `spec/task-dependencies/GOAL.md` (a blocker's refusals);
  `spec/section-groups/GOAL.md` (folds and lanes); `spec/mcp-field-tools/GOAL.md` (`path_id`).
  None of their sentences change; odd text now reaches them instead of a 500.
- Source paths: the Sites table above.
