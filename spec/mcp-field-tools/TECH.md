---
slug: mcp-field-tools
title: Custom fields through the MCP and /api/v1
kind: feature
appetite: big
status: in_review
branch: feature/mcp-field-tools
base: main
current_phase: done
last_updated: '2026-12-01'
phases:
- id: P1
  name: Values by id or name, options by id or label, on both surfaces
  status: done
  satisfies:
  - R1
  - R2
  - R9
  depends_on: []
  parallel: false
  hammerable: false
  hill: uphill
  verify: uv run ruff check . && uv run ruff format --check . && uv run pytest && uv run pytest -p no:cacheprovider tests/test_field_tools.py::test_values_by_id_name_and_label tests/test_field_tools.py::test_a_multi_select_takes_labels_and_replaces_the_set tests/test_field_tools.py::test_ids_keep_working_as_before tests/test_field_tools.py::test_a_key_of_digits_is_an_id_first tests/test_field_tools.py::test_a_key_of_digits_that_is_no_id_is_a_name tests/test_field_tools.py::test_a_name_two_fields_share_is_refused tests/test_field_tools.py::test_a_refused_value_changes_and_logs_nothing tests/test_field_tools.py::test_values_need_the_right tests/test_field_tools.py::test_a_value_of_the_wrong_shape_is_refused tests/test_field_tools.py::test_update_task_describes_fields tests/test_field_tools.py::test_a_key_of_other_digits_is_a_name tests/test_field_tools.py::test_a_field_in_a_home_you_cant_see_has_no_key tests/test_field_tools.py::test_every_field_ids_key_reaches_its_field tests/test_field_tools.py::test_empty_text_clears_but_a_blank_label_is_refused tests/test_field_tools.py::test_objects_read_back_are_taken tests/test_field_tools.py::test_fields_is_taken_as_sent tests/test_field_tools.py::test_a_hash_key_names_its_own_field_only tests/test_editing.py::test_every_write_route_asks_can_edit tests/test_mcp.py && grep -q 'api.fields' docs/architecture.md && grep -q 'add_field_to_project' docs/mcp.md && grep -q '/projects/{id}/fields' docs/api.md
- id: P2
  name: Listing fields and showing a library field on a project
  status: done
  satisfies:
  - R5
  - R6
  - R7
  - R9
  depends_on:
  - P1
  parallel: false
  hammerable: false
  hill: uphill
  verify: uv run ruff check . && uv run ruff format --check . && uv run pytest && uv run pytest -p no:cacheprovider tests/test_field_tools.py::test_list_fields tests/test_field_tools.py::test_add_field_to_project tests/test_field_tools.py::test_adding_a_shown_field_changes_nothing tests/test_field_tools.py::test_adding_refused tests/test_field_tools.py::test_list_and_add_describe_themselves tests/test_field_tools.py::test_options_are_listed_in_display_order tests/test_field_tools.py::test_list_fields_takes_arguments_as_sent tests/test_field_tools.py::test_add_field_to_project_takes_arguments_as_sent tests/test_editing.py::test_every_write_route_asks_can_edit tests/test_mcp.py && grep -q 'api.fields' docs/architecture.md && grep -q 'add_field_to_project' docs/mcp.md && grep -q '/projects/{id}/fields' docs/api.md
- id: P3
  name: Creating a field, and the smoke drives the tools end to end
  status: done
  satisfies:
  - R3
  - R4
  - R6
  - R8
  - R9
  depends_on:
  - P2
  parallel: false
  hammerable: false
  hill: uphill
  attempts: 3
  verify: test -f src/cairn/db/migrations/006_field_activity.sql && uv run ruff check . && uv run ruff format --check . && uv run pytest && uv run pytest -p no:cacheprovider tests/test_field_tools.py::test_create_field tests/test_field_tools.py::test_creating_logs_as_the_web_does tests/test_field_tools.py::test_creating_refused tests/test_field_tools.py::test_a_field_holds_up_to_its_options tests/test_field_tools.py::test_create_field_takes_arguments_as_sent tests/test_field_tools.py::test_a_name_in_the_library_is_refused tests/test_field_tools.py::test_the_web_still_shares_names_and_drops_blank_labels tests/test_field_tools.py::test_create_field_describes_itself tests/test_field_activity.py tests/test_field_tools.py::test_the_tool_list_offers_null_only_where_it_is_taken tests/test_editing.py::test_every_write_route_asks_can_edit tests/test_mcp.py && grep -q 'create_field' docs/mcp.md && grep -q 'POST /fields' docs/api.md && grep -q '13-mcp-fields' tests/browser/smoke.py && uv run python -m tests.browser.smoke
review:
  last_reviewed_commit: 1dff8a5
  verdict: changes-requested
  blocked_reason: 'N1 schema advertises null that is refused; N2 Name #id check unpinned'
  cycle: 3
---

# TECH.md — Custom fields through the MCP and `/api/v1`

The **context engine and finite-state machine** for building this feature. The YAML frontmatter
above is the resume ground-truth (read it from the cycle worktree with
`uv run --no-project --with pyyaml python "$KB/bin/factory/next_phase.py" spec/mcp-field-tools/TECH.md`);
the per-phase checklists below are the work. `code-build` executes the next actionable phase,
runs its `verify:` command, updates state via
`uv run --no-project --with pyyaml python "$KB/bin/factory/set_phase.py" …`, and makes one atomic
code+state commit.

- **Vision / requirements (locked):** [`GOAL.md`](GOAL.md) — R-IDs are the contract; every
  Clarification (Q1–Q6) was ruled (a).
- **Authoritative design:** [`PLAN.md`](PLAN.md), § 2 above all: the lookups, the order of
  refusals, the shared helpers and the test table.
- **Backing research:** [`research/00-digest.md`](research/00-digest.md) + briefs 01–04.

## Frontmatter field reference

- `status` (top): `planned | in_progress | blocked | in_review | done` (`done` is stamped by
  `code-publish` after confirmation, just before landing — the terminal state of the retained record)
- `appetite`: `small | big` — caps phase count and build-iteration budget (circuit breaker).
- `branch`, `base`: the cycle's branch (prefix per GOAL `kind`, from the profile's `branches`) and the
  profile's `base`.
- phase `status`: `pending | in_progress | done | blocked`
- `satisfies`: GOAL R-IDs this phase delivers (traceability anchor for `code-review`).
- `depends_on`: phase ids that must be `done` first (a phase is actionable only when met).
- `parallel`: `true` only for genuinely independent, non-coupled work. Any phase touching the
  profile's `coupled core` is always `false`.
- `hammerable`: `false` marks a correctness/security phase that scope-hammering must **never** cut.
- `hill`: `uphill` → `crest` → `downhill`. A phase stuck `uphill` across builds is a raised hand.
- `attempts`: durable failed-verify counter (absent = 0), bumped by `set_phase.py --phase P<n>
  --record-attempt` on every red verify gate; `next_phase.py` warns at ≥3.
- `verify`: the exact command that proves the phase. A gate carrying `$( )` or quoting the calling
  shell would mangle is set with `set_phase.py --verify-file PATH`, not `--verify`.
- `review.cycle`: completed review passes, auto-incremented by every `set_phase.py --verdict …`.

## Conventions (apply to every phase)

- Commit conventions, code style, and load-bearing invariants come from the repo's `AGENTS.md` — it
  is the constitution. Walk the sections of its § Invariants that this change touches; that is the
  curated footgun checklist.
- One phase per `code-build` invocation by default; one atomic commit containing **both** the code and
  the `TECH.md` state change. The branch commit subject is code-build's (`$KB/skill/code-build.md` →
  Step 6), not restated here; branch commits are squashed away at `code-publish` per the profile's
  `landing`. Trailers follow the profile's `branch commits`.
- The last phase carries the standing last-phase items: the deferral ledger (`code-plan` Step 6.8),
  and the suite's time against `main`, which the previous cycle's last phase reported.
- A PR body (when the profile's `landing` opens one) ends with an attribution naming the actual
  harness, model, and variant.
- A CLI/feature change obeys the profile's `same-commit rules` (§ Conventions in `AGENTS.md`): the
  help text, docs, or generated files it names change **in the same commit**. Here: a tool lands
  with its `docs/mcp.md` row, a route with its `docs/api.md` row, and `api/fields.py` with
  `docs/architecture.md`'s map.
- The coupled core is `src/cairn/web/api/` with `src/cairn/web/mcp.py`, `docs/api.md` and
  `docs/mcp.md`: every phase touches all four, so no phase is parallel.
- `src/cairn/web/mcp.py` is on § Invariants' high-blast-radius list: a CONFIRMED review finding
  there needs a human decision before landing.

---

## Phase P1 — Values by id or name, options by id or label, on both surfaces
**Satisfies:** R1, R2, R9 (`update_task`'s `fields` and its docs) · **Depends on:** —
**Goal:** the one contract change to an existing route lands first. `PATCH /api/v1/tasks/{id}`
takes `fields` keyed by a field's id or its name as the task's `field_ids` shows it, and a
select's option by id or label. `update_task` takes the same map. A refusal names the key and
changes and logs nothing. Nothing in this phase needs cycle 1's code.

Tests first, red on the base:
- [x] Add `tests/test_field_tools.py` (module docstring: what it covers and why both surfaces).
  Import `db`, `people` and `world` from `tests.test_editing`, as cycle 1's test file does, and
  `Session`/`session_for`/`unchanged`/`history` from `tests.test_mcp`. Build the `surface`
  fixture (params `"api"`, `"mcp"`) and `fields_world` as PLAN § 2 → Tests says. Made-up people
  at `example.org` only.
- [x] The seven P1 tests in PLAN § 2's table, by those names. `test_ids_keep_working_as_before`
  is a pin and is green on the base; run the rest on the base and see each go red for PLAN's
  reason.

The change:
- [x] `src/cairn/web/api/schemas.py`: `TaskChanges.fields: dict[str, Any] | UnsetType`, its
  comment saying keys are ids or names and select values ids or labels.
- [x] `src/cairn/web/api/write.py`: in `_set_values`, the key lookup (a digit key naming a shown
  field's id first, then `shape.field_map(shown, {})`'s names, else today's sentence) and the
  option lookup for both select types (PLAN § 2 → Values). Re-raise a value's `Invalid` as
  `fields: <key>: <reason>`. Keep the rule first and everything in `change_task`'s one write.
  Update the module and function docstrings.
- [x] `src/cairn/web/mcp.py`: `update_task` gains `fields: dict[str, Any] | None`, with a
  description naming ids, names, labels, lists for a multi select and `null`; pass it through
  `_given` into `schemas.TaskChanges`. Its docstring mentions values. Keep `destructive=True`.
- [x] `docs/api.md` (Writing: `fields` by id or name, labels, the refusal naming the key) and
  `docs/mcp.md` (`update_task`'s row and a sentence on values), in this phase's commit.
- **Verify:** the frontmatter's `verify:` (lint, the suite, P1's tests by node id, the route walk).
- **Touches:** `src/cairn/web/api/schemas.py`, `src/cairn/web/api/write.py`,
  `src/cairn/web/mcp.py`, `docs/api.md`, `docs/mcp.md`, `tests/test_field_tools.py`.

**Remediation, review cycle 1 (2026-12-01): reopened for F1, F2, F4a, F4b, F4e, F4f and the
rule-order observation** (R1, R2, R9; `REVIEW.md`; F2's routing ruled at the human gate).
- [x] F1, the class: every value shape a field's type doesn't take is refused on both surfaces,
  naming the key, with nothing changed. `write._raw` checks the shape per type: text and dates
  take text only; a number takes a number or its text; a select's option or a person takes an
  id (a number or its digits) or the object a task reads back (`{id, label}`, `{id, name}`),
  with an integer `id` and no other keys; a multi select takes a list of those (or ids
  comma-joined, as before); `null` is the only clear. Pinned per type in
  `test_a_value_of_the_wrong_shape_is_refused` (22 shapes as subtests, both surfaces).
- [x] The rule-order observation: `test_values_need_the_right` also sends a wrong shape and an
  unknown key as Cy, and gets the rule's 403.
- [x] F2, as ruled: a bare name more than one of the task's fields has is refused, naming
  `Name #<id>` for each, and nothing changes; `Name #<id>` or the id reaches either field
  (`test_a_name_two_fields_share_is_refused`, the two-project setup, both surfaces).
  `update_task`'s `fields` description and docstring, `list_fields`' description,
  `INSTRUCTIONS`, `docs/mcp.md` and `docs/api.md` name `get_task`'s `field_ids` (the task's
  own, `GET /tasks/{id}`) as the keys to use (`test_update_task_describes_fields`).
- [x] F4a (a digits name that is no id: `test_a_key_of_digits_that_is_no_id_is_a_name`), F4b
  (a key in another case: `name-in-another-case`), F4e (a refusal under an id key names that
  key: `refused-under-its-id`), F4f (an option id with spaces around it: in
  `test_ids_keep_working_as_before`).
- **Verify:** retuned (adds; replaces nothing): P1's own steps and nodes, the three new nodes,
  and P2's additions (`tests/test_mcp.py`, its three doc checks).

## Phase P2 — Listing fields and showing a library field on a project
**Satisfies:** R5, R6 (adding), R7, R9 (the two tools) · **Depends on:** P1
**Goal:** `GET /api/v1/fields`, `GET /api/v1/projects/{id}/fields`,
`POST /api/v1/projects/{id}/fields`, `list_fields` and `add_field_to_project`, with the web's
column write shared through `show_field`.

Tests first, red on the base:
- [x] The five P2 tests in PLAN § 2's table, in `tests/test_field_tools.py`.
- [x] `tests/test_editing.py`: add the body
  `("POST", f"{v1}/projects/{{project_id:int}}/fields"): {"field_id": w.venue}` and assert the
  route is in `checked`. `tests/test_mcp.py`: `TOOLS` gains `list_fields` and
  `add_field_to_project`; `test_refusals_carry_the_rule` gains Bo's `add_field_to_project` on
  Conference.

The change:
- [x] `src/cairn/web/routes/fields.py`: extract `show_field(conn, who, project_id, field_id) ->
  bool` from `add_column`'s library branch; `add_column` calls it. Its behaviour, and its 400
  "Pick a field to add.", are unchanged.
- [x] `src/cairn/db/fields.py`: `options_of(conn, field_ids) -> dict[int, list[Row]]`, live
  options in position order, one query (`json_each`, as `VALUES_QUERY` does).
- [x] `src/cairn/web/api/schemas.py`: `NewColumn{field_id}`; answered `FieldOption{id, label,
  colour}` and `CustomField{id, name, type, precision, unit, options}` (PLAN § 2 → Listing).
- [x] `src/cairn/web/api/fields.py` (new; module docstring): the shape of a field,
  `library_for`, `columns_for`, `add_field_to_project` in PLAN's order (`project_or_404` →
  the rule inside the write → `usable` else 404 → `show_field`), and the three routes with
  `cairn.web.http`'s decorators. `ROUTES` joins in `src/cairn/web/api/__init__.py`.
- [x] `src/cairn/web/mcp.py`: `tool()` gains `idempotent`; `list_fields(project_id=None)`
  read-only and `add_field_to_project` idempotent, each with a docstring saying what it does,
  who may call it and what it answers, and described arguments. The module docstring names
  `api.fields`.
- [x] Docs in this commit: `docs/api.md` (the three routes' rows, and what a field carries),
  `docs/mcp.md` (the two tools' rows; the Rights list names a project's columns),
  `docs/architecture.md` (the `api/` line, and the MCP paragraph names `api.fields`, as the
  gate checks).
- **Verify:** the frontmatter's `verify:`. Its text checks are `api.fields` in
  `docs/architecture.md`, `add_field_to_project` in `docs/mcp.md` and `/projects/{id}/fields`
  in `docs/api.md`.
- **Touches:** `src/cairn/web/routes/fields.py`, `src/cairn/db/fields.py`,
  `src/cairn/web/api/{fields,schemas,__init__}.py`, `src/cairn/web/mcp.py`, the three docs,
  `tests/test_field_tools.py`, `tests/test_editing.py`, `tests/test_mcp.py`. The smoke's tool
  count changes to 14 here, so a smoke run between phases stays green.

## Phase P3 — Creating a field, and the smoke drives the tools end to end
**Satisfies:** R3, R4, R6 (creating), R8, R9 (`create_field`, the instructions) · **Depends on:** P2
**Goal:** `POST /api/v1/fields` and `create_field`, sharing the dialog's write through
`make_field`, logged in cycle 1's `field_activity`, refusing a name already in the library with
409. The smoke's step 13 drives every new tool over HTTP.

Precondition: this phase calls cycle 1's `_created`. Rebase onto `main` once
`fix/field-library-activity` has landed (the gate's first check is its migration's file).

Tests first, red on the base:
- [x] The six P3 tests in PLAN § 2's table. `test_the_web_still_shares_names_and_drops_blank_labels`
  is a pin and is green on the base.
- [x] `tests/test_editing.py`: the body
  `("POST", f"{v1}/fields"): {"project_id": w.conference, "name": "x", "type": "text"}`, and the
  route asserted in `checked`. `tests/test_mcp.py`: `TOOLS` gains `create_field`;
  `test_refusals_carry_the_rule` gains Bo's `create_field` on Conference.

The change:
- [x] `src/cairn/web/routes/fields.py`: extract `make_field(conn, who, project_id, *, name, kind,
  settings, options, created_by) -> int` from `add_column`'s new-field branch (create, options
  in order, `_created`, `show_field`). `add_column` builds `(label, COLOURS[i % 12])` pairs from
  `_labels` and calls it. Its behaviour and cycle 1's log rows are unchanged.
- [x] `src/cairn/web/api/schemas.py`: `NewOption{label, colour?}`, `NewField{project_id, name,
  type, options: list[str | NewOption] = [], precision?, unit?}`, both
  `forbid_unknown_fields`.
- [x] `src/cairn/web/api/fields.py`: `Taken(Invalid)` carrying `field_id`; the strict clean
  (type from `fields.TYPES`; `clean_name`; `clean_settings`, and places or unit refused off a
  number; options refused off a select, labels cleaned, repeats ignoring case, colours from
  `COLOURS` or `COLOURS[i % 12]`, more than `OPTIONS_MAX` refused before any write); the
  library check (409); `create_field` in PLAN's order; the `POST /fields` route.
  `src/cairn/web/api/__init__.py`: `taken()` answers `409 {"error", "field_id"}`; `Taken` joins
  `EXCEPTIONS`; the docstring lists 409.
- [x] `src/cairn/web/mcp.py`: `create_field(project_id, name, type, options=None,
  precision=None, unit=None)`, a plain `@tool`. `type` and each option's `colour` are strings
  with a schema `enum` from `fields.TYPES` and `COLOURS`; `options` is `list[str | Option]`,
  `Option` a TypedDict that keeps extra keys. `_invalid` reads nested paths
  (`` " - at `\$\.([^`]+)`$" ``). `INSTRUCTIONS` gains PLAN § 2's custom-fields paragraph and
  the "Changing" line.
- [x] Docs in this commit: `docs/api.md` (`POST /fields`, the options' forms and colours, the
  409 among the refusals), `docs/mcp.md` (`create_field`'s row; the custom-fields sentence).
- [x] `tests/browser/smoke.py` step 13: PLAN § 2 → The smoke, items 1–7, the tool count 15,
  screenshot `13-mcp-fields`, and the step's summary line naming what it did.
- [x] For a person (no gate sees these): read `list_tools()`'s output and `INSTRUCTIONS` as a
  model would; read the changed paragraphs of `docs/api.md` and `docs/mcp.md` in the docs'
  register; look at `13-mcp-fields` (the Booking and Room columns, the mint "Booked" pill).
  Build read the tool list and `INSTRUCTIONS` as a model would (one fix: `Option`'s
  docstring no longer carries a developer note into the schema) and the changed docs
  paragraphs. Still open for a person: the `13-mcp-fields` screenshot, in the smoke's
  output folder from the foreman's green run.
- [x] Deferral ledger: walk P1–P3's bodies and commit bodies for "do not fix here", "known
  limitation", "left as a follow-up" and the like; each needs an `issues/{slug}.md` and a
  `ROADMAP.md` entry. This plan files none.
- [x] Suite time: `uv run pytest` on `main` and on this tree, back to back on one host; report
  both, against PLAN § 5's estimate (+8–12 s), and the smoke's step 13 time.
- **Verify:** the frontmatter's `verify:`. It is the profile's full verify (the smoke last),
  with cycle 1's file present, P3's tests and cycle 1's `tests/test_field_activity.py` by path,
  and text checks for `create_field` in `docs/mcp.md`, `POST /fields` in `docs/api.md` and
  `13-mcp-fields` in the smoke. The smoke binds 127.0.0.1:8791–8793; if the sandbox refuses the
  bind, say so and leave it to CI's *Browser smoke (§5)* job, never work around it.
- **Touches:** `src/cairn/web/routes/fields.py`, `src/cairn/web/api/{fields,schemas,__init__}.py`,
  `src/cairn/web/mcp.py`, `docs/api.md`, `docs/mcp.md`, `tests/test_field_tools.py`,
  `tests/test_editing.py`, `tests/test_mcp.py`, `tests/browser/smoke.py`.

**Amendment (2026-12-01): the gate's three reds, and the breaker override.** P3's `verify:`
went red three times (`attempts: 3`). Lint, the suite and P3's tests were green each time, and
every red was the browser smoke:
1. step 13: the smoke's own `call()` helper took the tool's name as a keyword, which collided
   with `create_field`'s `name` argument. Fixed in the run (the name is positional-only);
2. step 13: the column headers render in small capitals, so their inner text read `BOOKING`
   and `ROOM`. Fixed in the run (the check reads the text content);
3. step 1: another cycle's smoke held port 8791 at the same time; nothing in this phase.

The foreman then ran the smoke alone on the host, on this tree uncommitted: all 13 steps
passed, step 13 with 15 tools, Booking made, a second Stage refused, Room added twice, values
set by name, label and id, both lists, and Bo refused. None of the reds was in P3's design, so
the circuit breaker was overridden rather than the phase re-shaped: approved by the human at
the gate, 2026-12-01.

**Suite time (2026-12-01).** `uv run pytest`, `main` (63cb502) and this tree alternated over
two rounds on one host (load 5.6–7.3): `main` 224 tests in 35.35 s and 32.96 s (mean 34.2 s);
this tree 313 tests (and 26 subtests) in 51.00 s and 49.85 s (mean 50.4 s), **+16.2 s, about
+47 %**, against PLAN § 5's +8–12 s plus cycle 1's 2–3 s. Alone, `tests/test_field_tools.py`
is 77 items in 12.5 s and cycle 1's `tests/test_field_activity.py` 12 tests in 2.6 s. Accepted
by the human at the gate, 2026-12-01. Step 13's own time was not measured.


**Remediation, review cycle 1 (2026-12-01): reopened for F3, F4c, F4d and the unit observation**
(R3, R6; `REVIEW.md`).
- [x] F3, the class: every `create_field` argument reaches the API's own conversion as sent.
  Each argument keeps its described type for the tool list but skips pydantic's validation
  (`SkipValidation`), and `msgspec.convert(…, strict=False)` converts them as Litestar converts
  the route's body, so both surfaces take digits for a number and a null colour, and refuse the
  rest in the API's words. Pinned by `test_create_field_takes_arguments_as_sent` (the reviewer's
  three cases and each argument's wrong type, 12 subtests, both surfaces). The `Option`
  TypedDict's `extra="allow"` is gone: nothing reaches pydantic's validation to drop a key.
- [x] F4c (a repeated label in capitals: `repeated-label-in-capitals`), F4d (exactly 100
  options: `test_a_field_holds_up_to_its_options`), and the observation (a unit on a text field:
  `unit-on-text`), each from the GOAL's or the docs' words.
- **Verify:** retuned (adds; replaces nothing): P3's own gate with the two new nodes.

**Amendment (2026-12-01): the remediation is one commit.** P1's and P3's fixes share
`src/cairn/web/mcp.py`, `tests/test_field_tools.py` and both docs, which the coupled core
binds to the API in one commit, so the two reopened phases commit together
(`[feature] Build mcp-field-tools R1: …`). The gates ran once on the final tree: P3's gate in
full (lint, format, the suite, its nodes, the smoke) stands in for P1's lint, format and suite;
P1's own nodes and P2's doc checks ran once beside it. Every new pin was shown red against the
reviewed behaviour or its mutant, and green here, from the worktree's ignored scratch.

**Suite time after the remediation (2026-12-01).** `uv run pytest`, `main` (ce24e7c, which
now holds cycle 1) and this tree alternated over two rounds on one host (load 5.2–6.1):
`main` 239 tests in 40.17 s and 37.45 s (mean 38.8 s); this tree 338 tests (121 subtests) in
55.37 s and 55.75 s (mean 55.6 s), **+16.8 s, about +43 %**, against the +16.2 s (+47 % over
the older `main`) accepted at the gate. The two shape and argument matrices run as subtests in
one world per surface: the remediation's 22 new tests and 68 subtests take 4.77 s run alone.


**Remediation, review cycle 2 (2026-12-01): P1, P2 and P3 reopened for F5–F8 and the
observation** (`REVIEW.md` → Review cycle 2; F6 ruled at the human gate).
- [x] F5, the class (P1, P2, P3): `update_task`'s `fields`, and every argument of
  `create_field`, `add_field_to_project` and `list_fields`, reach the API's own conversion as
  sent. `tool(as_sent=…)` in `mcp.py` registers a FastMCP middleware entry: the arguments in
  the order sent are `sent()`, each parameter is `Raw` (`SkipValidation`), and one not sent is
  `MISSING`, so pydantic neither coerces (`true` is no id), drops a null, nor refuses an
  unknown argument in its own words. A body converts as Litestar converts the route's
  (`strict=False`); a project id taken in a route's path is a number or its digits, else
  "not found", as the URL would be. `list_fields`, like its GET routes, reads nothing else.
  Pinned by `test_list_fields_takes_arguments_as_sent`,
  `test_add_field_to_project_takes_arguments_as_sent`, `test_fields_is_taken_as_sent` and
  seven more cases in `test_create_field_takes_arguments_as_sent`, accepted and refused, both
  surfaces.
- [x] F6, as ruled (P1): `""` clears a text, number, date or person value, as on `main`; a blank
  or whitespace-only label of a single or multi select names no option and is refused; `null`
  clears every type (`test_empty_text_clears_but_a_blank_label_is_refused`). The person case
  keeps `main`'s behaviour, which the ruling didn't name.
- [x] F7 (P1): a key exactly as `field_ids` shows it reaches that field, even when it reads like
  another field's `Name #<id>`; only a bare name two fields have is refused, and each key the
  refusal suggests reaches its field (its `Name #<id>`, or its id when another field holds that
  text). `test_every_field_ids_key_reaches_its_field`, with an alias-like name and a shadowed
  `field_ids` key.
- [x] F8 (P1, P2): `test_a_field_in_a_home_you_cant_see_has_no_key` (§ 1: name, id and
  `Name #<id>` of a field shown only in a private home are refused, nothing changed),
  `test_options_are_listed_in_display_order`, `test_a_key_of_other_digits_is_a_name`,
  `test_objects_read_back_are_taken`.
- [x] The observation (P3): the types and colours expectations are the contract's literal
  lists in `tests/test_field_tools.py`.
- [x] Docs: `docs/api.md` (Writing: `""` and `null`, blank labels, every `field_ids` key,
  private homes, the person object) and `docs/mcp.md` (the same, and the four tools' arguments
  taken as their routes take them).
- **Verify:** P1's and P2's gates add the new nodes; P3's keeps its own, which already name the
  changed tests. One commit, as in cycle 1 (the fixes share `mcp.py`, `write.py`'s callers, the
  tests and both docs); P3's gate ran in full on the final tree, with P1's and P2's distinct
  nodes and doc checks once beside it.

**Suite time, cycle-2 remediation (2026-12-01).** On `main` 3ee2c38 rebased, one host: the
reviewed tree's suite was 418 tests (121 subtests) in 65.35 s (the rebase check), this tree's
436 tests (173 subtests) in 60.77 s (the gate's run). The new cases run as subtests in one world
per surface; the remediation adds no measurable time. `main` itself was not re-timed this round.


**Remediation, review cycle 3 (2026-12-01): P1 and P3 reopened for N1, N2 and the docs**
(`REVIEW.md` → Review cycle 3; ruled at the human gate, verified by the foreman, no fourth review).
- [x] N1 (P1, P3): the tool list offers null exactly where an explicit null is taken.
  `update_task`'s `fields` and `create_field`'s `options` are optional, typed without null, and
  carry no default in the schema (`Field(default_factory=…)`; `fields` is keyword-only, so it
  can follow the defaulted arguments). Behaviour is unchanged: an explicit null is still refused
  in the API's words. Every argument of the four `as_sent` tools was checked:
  `create_field`'s `precision` and `unit` and `list_fields`' `project_id` take null and offer it;
  the rest offer none. Pinned by `test_the_tool_list_offers_null_only_where_it_is_taken`, which
  reads the tool list over HTTP as a client does and sends each argument as null.
- [x] N2 (P1): `test_a_hash_key_names_its_own_field_only` ("Venue #<Stage's id>" and the
  reverse are refused, nothing changed, both surfaces).
- [x] Docs: `docs/api.md`, `docs/mcp.md` and `write.py`'s docstring state the id-first rule
  instead of "every key `field_ids` shows reaches its field", and add a date and time to what
  `""` clears; `update_task`'s `fields` description says both too.
- **Verify:** P1's and P3's gates add the new nodes. One commit, as before; P3's gate ran in full
  on the final tree, P1's and P2's distinct steps once beside it.

---

## How `code-build` drives this

1. `next_phase.py` prints the next actionable phase (statuses are authoritative; the
   `current_phase` pointer is reconciled against them).
2. Pre-flight: the cycle worktree is clean, on `branch`, and `base` is reachable.
3. Execute every `[ ]` in the phase (consult `PLAN.md` / `research/` for detail).
4. Run the phase's `verify:` command — never advance on a checkbox alone.
5. Amend this file freely if reality diverges (regenerate frontmatter with `set_phase.py`; note the
   amendment in the commit body). STOP and escalate only on a **`GOAL.md` contradiction**.
6. Mark the phase `done`, advance `current_phase`, `--touch`; one `[{category}]` commit; stop and report.
