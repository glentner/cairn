# REVIEW — Custom fields through the MCP and /api/v1

> Adversarial QA by `code-review`, run in an isolated, clean context (a subagent). The correctness
> pass grades the branch diff against [`GOAL.md`](GOAL.md) and the repo's `AGENTS.md` § Invariants
> **only**. It does not see `PLAN.md` or `TECH.md`. Every finding cites an **executed** command, not
> an assertion.

- **Reviewed commit:** 304f933  ·  **Base:** 6ad93c9 (stacked on `fix/field-library-activity`)  ·
  **Date:** 2026-12-01
- **Verdict:** changes-requested
- **Cycle:** 1 of ≤3. Mirrors `review.cycle` in `TECH.md`.

## Verification run

The evidence is in the worktree's gitignored `.local/review1/`.

- `uv run ruff check . && uv run ruff format --check . && uv run pytest` exits 0, with 313 passed
  and 26 subtests (`gate-exact.log`).
- The browser smoke, run by the orchestrator on this tree, passed all 13 steps.
- **Three real drives** through `bin/throwaway.sh` (`drive.py`, `drive2.py`, `drive3.py`, and
  their logs):
  - `cairn serve` with minted keys;
  - `/api/v1` over HTTP, and the MCP through FastMCP's streamable-HTTP client;
  - six invented people: owner, listed editor, admin, non-editor, assignee, and someone who can't
    see a private project.
- **A mutation sweep:** 56 mutants, 46 killed, 10 survived (`mutants/`). Every mutant was restored,
  and the tree was clean at hand-back.

## Requirement → evidence matrix

| R-ID | Verified how | Status |
|------|--------------|--------|
| R1 | Drives: names, ids, labels, dates and null through both surfaces; history `via_api=1`; multi-select replace by test | ✅ behaviour · ❌ F1, F2; survivors F4a, F4b, F4f |
| R2 | 8 refusals with identical words on both surfaces, nothing changed; the rule's sentence as 403; the all-or-nothing mutants killed | ✅ · ❌ F1; F4e |
| R3 | A listed editor (not the owner) and an admin create; last-column order; option order and colours | ✅ |
| R4 | The API's `field_activity` rows equal the "+" dialog's for the same field, `via_api` 1 versus 0 | ✅ |
| R5 | Add, then a repeat with no row and no log; API and MCP match | ✅ |
| R6 | Invisible and missing give byte-identical 404s; 403 before 400 and 409; every 400 reason matches | ✅ · ❌ F3; F4c, F4d |
| R7 | Library and column parity for 4 people; archived options excluded; no private leak | ✅ |
| R8 | 409 with `field_id`; case and space folding; another person's private name is free | ✅ |
| R9 | Annotations over HTTP; the instructions and docs cover every tool and route | ✅ (F2 concerns guidance) |

**Invariants:**
- § 1 holds, including ids in request bodies and a private home's field used as a key.
- § 2: the rule is asked before writes, both new routes join the walk, and activity is written in
  the same transaction.
- § 7: the tools are thin over `api.fields` and `api.write`.

## Findings

### [MEDIUM/CONFIRMED] F1: an object without an `id` clears a value instead of being refused

- **Where:** `src/cairn/web/api/write.py:201` (`_option_for` passes non-strings through) and
  `:232` (`_raw` turns a dict into `str(value.get("id", ""))`, which is blank, which clears).
- **Failure scenario:** `fields={"Stage": {"label": "Review"}}`, or any object sent to a text field,
  answers 200 and deletes the stored value. The history logs `→ null`. This happens through the
  API and the MCP alike (`drive3.log`).
- **Touches:** R2 ("a value of the wrong type" is refused, and nothing changes) and R1.
- **Routing (the class):** every value shape the field's type doesn't take is refused, on both
  surfaces, with nothing changed. Pin each type against the shapes it rejects: an object without
  `id`, an object with extra keys, a list where one value is expected, and a bool or number where
  text is expected. `null` remains the only clear.

### [MEDIUM/CONFIRMED] F2: a field name read from a project's list can write a different field

- **Where:** `write.py:163` resolves names against the task detail's keys (`fields.of_task`).
  `list_tasks` keys `field_ids` by that project's columns only. `list_fields`'s description
  (`mcp.py:302`), `update_task`'s `fields` description (`mcp.py:379-380`) and `docs/mcp.md:85`
  don't say which `field_ids` to use.
- **Failure scenario:** a task lives in two projects, and each shows a different text field named
  "Note" (ids 5 and 6). `list_tasks(Beta)` gives `{"Note": 6}`. Then
  `update_task(fields={"Note": …})` writes field 5 (`drive.log` X1).
- **Touches:** R1 (a name as the task's `field_ids` shows it) and R9 (the descriptions guide a
  model).
- **Routing:** ruled at the human gate (2026-12-01).
  - A bare name that more than one field on the task carries is refused as ambiguous, naming the
    keys that do work: the id, or `Name #<id>`. Nothing changes.
  - Every description and doc that tells a caller which names to use names `get_task`'s
    `field_ids`.
  - Pin it on both surfaces, with the two-project setup above.

### [LOW/CONFIRMED] F3: the MCP and the API answer `create_field` differently on malformed arguments

- **Where:** `mcp.py:207-213` (the `Option` TypedDict) and `mcp.py:471` (`precision`). FastMCP's
  pydantic layer coerces and validates before the API's check runs.
- **Failure scenario:** `precision: true` creates a field over the MCP but is a 400 through the
  API. `{"label": "A", "colour": null}` is a 201 through the API, but over the MCP it is refused
  with pydantic's raw text. `options: [5]` gets pydantic's words over the MCP (`drive2.log`).
- **Touches:** the GOAL's "same rights and answers" for each tool and its route, and R6.
- **Routing (the class):** every `create_field` argument reaches the API's own validation
  uncoerced, and every refusal reads in the API's words on both surfaces. Pin the reviewer's
  three cases, plus each argument's wrong-type case.

### [LOW/CONFIRMED] F4: survivors on stated rules (the shipped code is right; no test pins it)

Each item survives the full suite (`mutants/sweep-full.log`):
- **a.** `write.py:179`: a key of digits is always taken as an id, so a field named "2026" can't be
  reached by name (R1).
- **b.** `write.py:181`: keys matched ignoring case would accept "venue" for "Venue" (R1's
  "exactly").
- **c.** `api/fields.py:146`: the repeated-label check is exact-case only (Q5). The test passes only
  because its second label is already lower-case.
- **d.** `api/fields.py:136`: refusing exactly 100 options breaks Q5's "up to 100".
- **e.** `write.py:170`: a refusal under an id key names the field, not the key sent (R2).
- **f.** `write.py:203`: an option-id string with surrounding spaces (`" 1 "`) must keep working
  (Q6, "as today").

**Routing:** pin each rule. In each pin, the expectation comes from the GOAL's wording.

### Coverage observations (not findings)

- **Moving `editing.require` after the value writes in `_set_values` survives.** The writes roll
  back, so the only visible change is which refusal answers first. This is unpinned at base too.
  Fold a pin into F1's work: a non-editor sending an invalid value gets 403.
- **`docs/api.md:132-133` claims a refusal for a unit on a non-number field,** but no test pins it.
  Fold a pin into F3's work.

## Human-gate triggers

- **Triggered.** F2 and F3 cite `src/cairn/web/mcp.py`, which is on the high-blast-radius list.
- **The maintainer ruled the remediation on 2026-12-01:**
  - refuse id-less objects as the wrong type;
  - refuse ambiguous names, and point the docs at `get_task`;
  - send `create_field`'s arguments to the API's own validation;
  - pin F4;
  - then a second review.
- **The gate holds until publish:** the maintainer signs off again in `REVIEW.md` after review
  cycle 2.
