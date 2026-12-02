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

## Review cycle 2 — changes-requested (2026-12-01)

- **Reviewed commit:** 8127fe4 · **Mode:** a fresh blind pass over the full spec-excluded diff,
  with the maintainer's ambiguous-name ruling given as contract.
- **Cycle 1's F1–F4 are closed on their main paths.** The API and the MCP answer alike on 28
  refusals, 17 kinds of 400, and every value shape.
- **Verification:** `pytest` exits 0 (459 tests). Three probe worlds on real HTTP and the MCP
  client, with four invented people. 78 mutants: 70 killed, 8 survived.
- **The branch was rebased onto `main` `3ee2c38` after this review** (`rights-before-render`
  landed). There were no conflicts.

### [MEDIUM/CONFIRMED] F5: `add_field_to_project` over the MCP takes arguments the API refuses

- **Where:** `src/cairn/web/mcp.py:507-510`. pydantic's lax `int` takes `true` as `1`.
- **Failure scenario:** `add_field_to_project(field_id=True)` adds field 1 and logs it. The API
  answers 400. The same class appears in `create_field(options=None)` (the MCP creates, the API
  gives 400), and in unknown arguments and `null` name or type, which get pydantic's words instead
  of the API's.
- **Routing (the class):** every argument of every tool this cycle adds or changes
  (`update_task`'s `fields`, `create_field`, `add_field_to_project`, `list_fields`) reaches the
  API's own conversion uncoerced. Each tool accepts exactly what its route accepts, and refuses
  in the route's words. Pin the accepted and the refused inputs on both surfaces.

### [MEDIUM/CONFIRMED] F6: "only `null` clears" is false; a blank select label clears

- **Where:** `docs/api.md:170`, `src/cairn/web/api/write.py:17` (the claim); `write.py:210` and
  `:270` (the behaviour).
- **Failure scenario:** `""` clears text, selects, dates and numbers. `"   "` as a select label
  clears the stored option and logs the clear, though it names no live option.
- **Routing:** ruled at the human gate (2026-12-01).
  - An empty string clears text, date and number values, as on `main`, and the docs say so.
  - A blank or whitespace-only select or multi-select label is refused as naming no option, with
    nothing changed.
  - `null` clears every type.
  - Pin each on both surfaces.

### [MEDIUM/CONFIRMED] F7: a name exactly as `field_ids` shows it can be refused

- **Where:** `src/cairn/web/api/write.py:183-190` (`_field_for`).
- **Failure scenario:** a field literally named `Stage #2` (where field 2 is also called Stage)
  is refused as ambiguous, and the refusal suggests the key it just refused.
- **Routing (the class):** a key that equals exactly one key the task's `field_ids` shows always
  resolves to that field. Ambiguity applies only to a bare name that more than one field
  carries. Every key a refusal suggests resolves. Pin both.

### [LOW–MEDIUM/CONFIRMED] F8: four rules the code keeps but no test pins

- **`key-sees-private-homes` (MEDIUM, guards § 1):** keys resolve only against fields in homes
  the caller can see. Pin it with a task that has a home the caller can't see: name, id and
  `Name #<id>` are each refused as missing, with nothing changed.
- **`list-options-by-id` (LOW, R7):** options are listed in display order after a move.
- **`key-unicode-digits` (LOW, R2):** a key of non-ASCII digits is a name, not an id.
- **`shape-person-object-refused` (LOW, Q6):** a person's `{id, name}` object is still taken.

### Observations (not findings)

- The test expectations for types and colours read `fields.TYPES` and `COLOURS`. Replace them
  with the contract's literal lists while in that file.
- `{"id": "5"}` objects, bool ids, and the order of 409 against 400 are unordered by the
  contract. No routing.

## Human gate (cycle 2)

- **Triggered:** F5 cites `src/cairn/web/mcp.py`.
- **The maintainer ruled the remediation on 2026-12-01:** fix all of the above, with F6 as
  routed. Cycle 3 is scoped to verifying these findings' remediation.
- **Cycle 3 is the last before escalation.**

## Review cycle 3 — changes-requested (2026-12-01)

- **Reviewed commit:** 1dff8a5 · **Mode:** scoped to F5–F8's remediation, as ruled.
- **F5, F6, F7 and F8 are closed,** each by an executed probe and, where a mutant applies, a kill.
  The fix opens no path around § 1 or § 2. Identity comes only from the authenticated scope, and
  every tool still goes through `project_or_404`, `editing.require` and `fields.usable`, in the
  same order.
- **Gate:** `pytest` exits 0 (609 tests). 22 mutants: 20 killed, 2 survived.

### [MEDIUM/CONFIRMED] N1: the tool list advertises `null` where an explicit `null` is refused

- **Where:** `src/cairn/web/mcp.py:454` (`update_task`'s `fields`) and `:548` (`create_field`'s
  `options`).
- **Failure scenario:** the schema shows `anyOf [object|array, null]` with a default of `null`. A
  client that sends unused arguments as `null` has every `update_task` call refused with
  `fields: Expected object, got null`. That breaks R9.
- **Routing:** the tool list advertises for each argument exactly what the route accepts. An
  argument that may be left out is shown as optional, without `null` and without a `null`
  default. Pin the served schema.

### [LOW/CONFIRMED] N2: the `Name #<id>` name check is unpinned

- **Where:** `src/cairn/web/api/write.py`, `_named`'s `Name #<id>` branch. Mutant
  `key-hash-any-name` survives.
- **Routing:** pin that `"<other name> #<id>"` is refused as naming none of the task's fields, on
  both surfaces.

### Observations folded into the same change

- **`docs/mcp.md:88-89` and `docs/api.md:160` overclaim** "every key `field_ids` shows reaches its
  field". An all-digit name equal to another shown field's id loses to the id. State the id-first
  rule in both docs.
- **The docs' list of what `""` clears** should include datetime.
- **`add-field-from-param` (survivor):** msgspec's lax conversion takes `"3.0"` as an id where
  `int()` doesn't. Both surfaces take it alike today. It is exotic numeric text, so it gets no
  routing and no seed.

## Human gate (cycle 3)

- **Triggered:** N1 cites `src/cairn/web/mcp.py`.
- **The three-cycle limit is reached.** The maintainer ruled on 2026-12-01, as an explicit
  override of a fourth review: fix N1, N2 and the docs, then the foreman verifies by re-running
  the reviewer's own probes and survivor, plus the full verify, with no fourth blind pass. The
  verification is recorded below.

## Foreman verification of cycle 3's remediation — approved (2026-12-01)

- **Verified commit:** f07811f (`d4034ee` plus the seed below). **Mode:** the maintainer's override
  of a fourth review. The foreman re-ran the reviewer's own evidence rather than starting a new
  blind pass.
- **N1 is closed.** The reviewer's `probe_cycle3.py`, re-run through `bin/throwaway.sh`, gives
  36 checks with 0 off contract. `new.schema-advertises-null-that-is-refused` passes: `fields` is
  served as `{"type": "object"}` with no null and no default, and an explicit `null` is refused
  in the API's words. The same holds for `options`.
- **N2 is closed.** The reviewer's mutant `key-hash-any-name`, planted by the foreman, is killed
  by the new test: exit 1, `tests=16`, `E AssertionError: Venue #2`. The file was restored, and
  `git diff --quiet` passes.
- **Docs:** `docs/api.md` and `docs/mcp.md` state the id-first rule and list datetime among what
  `""` clears.
- **Full verify:** `ruff check`, `ruff format --check` and `pytest` exit 0, and the browser
  smoke passes all 13 steps.
- **Deferred:** `issues/field-ids-shared-names.md` (with its ROADMAP entry) holds the read-side
  `field_ids` key that writes refuse, and the option `colour` schema that omits `null`. Fixing
  either changes the read shape, which this GOAL doesn't cover.
- **The human gate** (`mcp.py`, cycles 1–3) needs the maintainer's sign-off before publish.

## Human-gate sign-off (2026-12-01)

The maintainer signed off on publishing after cycle 3's foreman verification. That covers the
`mcp.py` triggers of cycles 1–3 and the deferral to `issues/field-ids-shared-names.md`.
