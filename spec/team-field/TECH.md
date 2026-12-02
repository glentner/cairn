---
slug: team-field
title: A custom field that holds a team
kind: feature
appetite: big
status: in_review
branch: feature/team-field
base: main
current_phase: done
last_updated: '2026-12-01'
phases:
- id: P1
  name: Migration 007 and the team value in the store, the log and the history
  status: done
  satisfies:
  - R6
  - R7
  - R8
  - R9
  depends_on: []
  parallel: false
  hammerable: false
  hill: uphill
  attempts: 1
  verify: test -f src/cairn/db/migrations/006_field_activity.sql && grep -q 'def create_field' src/cairn/web/mcp.py && uv run ruff check . && uv run ruff format --check . && uv run pytest && uv run pytest -p no:cacheprovider tests/test_team_field.py::test_upgrading_to_7_keeps_every_row tests/test_team_field.py::test_the_migration_fails_whole_when_the_check_doesnt_match tests/test_fields.py::test_a_list_loads_its_values_in_set_queries tests/test_team_field.py::test_team_values_cost_the_same_reads_for_2_and_40_tasks tests/test_team_field.py::test_the_web_refuses_a_team_that_isnt_there tests/test_team_field.py::test_a_team_value_is_not_the_owning_team tests/test_team_field.py::test_a_team_value_is_logged_and_restored tests/test_fixtures.py tests/test_team_field.py::test_the_web_refuses_digits_no_id_can_be tests/test_team_field.py::test_a_zero_padded_id_is_that_id && grep -q 'Additive only' src/cairn/db/migrations/007_team_field.sql && grep -q 'writable_schema' AGENTS.md && uv run pytest -p no:cacheprovider tests/test_team_field.py::test_create_field_makes_a_team_field tests/test_team_field.py::test_list_fields_reports_a_team_field tests/test_team_field.py::test_update_task_sets_a_team_value tests/test_team_field.py::test_update_task_refuses_a_bad_team_value tests/test_team_field.py::test_a_team_value_through_the_mcp_is_not_the_owning_team tests/test_team_field.py::test_digits_no_id_can_be_are_refused_through_the_api_and_the_mcp tests/test_team_field.py::test_digits_that_are_a_teams_id_are_that_team_before_a_name tests/test_team_field.py::test_an_options_digits_are_its_id_before_a_label && uv run python -m tests.browser.smoke && grep -q "a team's id" docs/mcp.md
- id: P2
  name: The team field on the web
  status: done
  satisfies:
  - R1
  - R3
  - R4
  depends_on:
  - P1
  parallel: false
  hammerable: false
  hill: uphill
  attempts: 1
  verify: uv run ruff check . && uv run ruff format --check . && uv run pytest && uv run pytest -p no:cacheprovider tests/test_team_field.py::test_the_dialog_offers_team_beside_person tests/test_team_field.py::test_a_team_value_draws_the_teams_pill tests/test_team_field.py::test_the_team_picker_lists_every_team tests/test_team_field.py::test_a_viewer_who_cant_edit_sees_a_plain_team_pill && uv run python -m tests.browser.smoke && grep -q 'custom fields of eight types' README.md
- id: P3
  name: Team values through /api/v1 and the MCP's reads
  status: done
  satisfies:
  - R5
  - R6
  - R7
  - R8
  depends_on:
  - P2
  parallel: false
  hammerable: false
  hill: uphill
  attempts: 1
  verify: grep -q 'def create_field' src/cairn/web/mcp.py && uv run ruff check . && uv run ruff format --check . && uv run pytest && uv run pytest -p no:cacheprovider tests/test_team_field.py::test_a_team_value_reads_and_writes_through_the_api tests/test_team_field.py::test_a_bad_team_value_is_refused_through_the_api tests/test_team_field.py::test_a_team_value_through_the_api_is_not_the_owning_team tests/test_team_field.py::test_team_value_changes_through_the_api_are_marked tests/test_team_field.py::test_digits_no_id_can_be_are_refused_through_the_api_and_the_mcp tests/test_team_field.py::test_digits_that_are_a_teams_id_are_that_team_before_a_name tests/test_team_field.py::test_a_zero_padded_id_is_that_id tests/test_team_field.py::test_an_options_digits_are_its_id_before_a_label && grep -q "a team's id" docs/api.md && uv run pytest -p no:cacheprovider tests/test_team_field.py::test_create_field_makes_a_team_field tests/test_team_field.py::test_list_fields_reports_a_team_field tests/test_team_field.py::test_update_task_sets_a_team_value tests/test_team_field.py::test_update_task_refuses_a_bad_team_value tests/test_team_field.py::test_a_team_value_through_the_mcp_is_not_the_owning_team tests/test_team_field.py::test_digits_no_id_can_be_are_refused_through_the_api_and_the_mcp tests/test_team_field.py::test_digits_that_are_a_teams_id_are_that_team_before_a_name tests/test_team_field.py::test_an_options_digits_are_its_id_before_a_label && uv run python -m tests.browser.smoke && grep -q "a team's id" docs/mcp.md
- id: P4
  name: Team fields through the MCP's field tools and update_task
  status: done
  satisfies:
  - R2
  - R5
  - R6
  - R7
  - R8
  depends_on:
  - P3
  parallel: false
  hammerable: false
  hill: uphill
  verify: grep -q 'def create_field' src/cairn/web/mcp.py && uv run ruff check . && uv run ruff format --check . && uv run pytest && uv run pytest -p no:cacheprovider tests/test_team_field.py::test_create_field_makes_a_team_field tests/test_team_field.py::test_list_fields_reports_a_team_field tests/test_team_field.py::test_update_task_sets_a_team_value tests/test_team_field.py::test_update_task_refuses_a_bad_team_value tests/test_team_field.py::test_a_team_value_through_the_mcp_is_not_the_owning_team tests/test_team_field.py::test_digits_no_id_can_be_are_refused_through_the_api_and_the_mcp tests/test_team_field.py::test_digits_that_are_a_teams_id_are_that_team_before_a_name tests/test_team_field.py::test_an_options_digits_are_its_id_before_a_label && uv run python -m tests.browser.smoke && grep -q "a team's id" docs/mcp.md
review:
  last_reviewed_commit: d5d6b7f
  verdict: changes-requested
  blocked_reason: N1-N3 pins; N4 doc clause; N5 seed text
  cycle: 2
---

# TECH.md — A custom field that holds a team

The **context engine and finite-state machine** for building this feature. The YAML frontmatter
above is the resume ground-truth (read it from the cycle worktree with
`uv run --no-project --with pyyaml python "$KB/bin/factory/next_phase.py" spec/team-field/TECH.md`);
the per-phase checklists below are the work. `code-build` executes the next actionable phase,
runs its `verify:` command, updates state via
`uv run --no-project --with pyyaml python "$KB/bin/factory/set_phase.py" …`, and makes one atomic
code+state commit.

- **Vision / requirements (locked):** [`GOAL.md`](GOAL.md) — R-IDs are the contract; read
  Clarifications C1 (no team archive or delete) and C2 (an id, the object, or a name exactly one
  team has).
- **Authoritative design:** [`PLAN.md`](PLAN.md): § 2 for the migration's text and why, the
  store, the web, rights, the API; § 6 for the test table.
- **Backing research:** [`research/00-digest.md`](research/00-digest.md) + briefs 01–03.

## Frontmatter field reference

- `status` (top): `planned | in_progress | blocked | in_review | done` (`done` is stamped by
  `code-publish` after confirmation, just before landing — the terminal state of the retained record)
- `appetite`: `small | big` — caps phase count and build-iteration budget (circuit breaker).
- `branch`, `base`: the cycle's branch (prefix per GOAL `kind`, from the profile's `branches`) and the
  profile's `base`.
- phase `status`: `pending | in_progress | done | blocked`
- `satisfies`: GOAL R-IDs this phase delivers (traceability anchor for `code-review`). R6, R7 and
  R8 hold "on all three surfaces": P1 delivers the web's half, P3 the API's, and P4 the MCP's
  writes.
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
  help text, docs, or generated files it names change **in the same commit**.
- **Landing order.** This branch builds on the queue's earlier cycles: P1 needs
  `field-library-activity`'s `006_field_activity.sql` (without it `migrate.available()` refuses a
  gap in the numbers), and P4 needs `mcp-field-tools`' `create_field`, `list_fields` and
  `update_task(fields=…)`. Each gate's first check is that precondition. A red precondition is not
  a build failure to fix here: stop, report it, and wait for the foreman's rebase onto the
  landed cycles.
- All new tests live in `tests/test_team_field.py` (module docstring: what it covers and why).
  Import `people`, `world` and `db` from `tests.test_editing` (with `# noqa: F401`, as
  `tests/test_attachments.py` does) and helpers from `tests.test_projects`, `tests.test_fields`
  and `tests.test_mcp`. Made-up people at `example.org` and invented team names only.

---

## Phase P1 — Migration 007 and the team value in the store, the log and the history
**Satisfies:** R6, R7, R8, R9 (their web halves) · **Depends on:** —
**Goal:** the schema contract lands first. Version 7 lets a field be a team and a value hold
one; `cairn.db.fields` stores, reads (with name and colour, in the one set read), refuses and
logs a team value; the history names it and restores it. The web's existing value route can set
one by id, so the rights split, the refusal and the history are proven on the web here. No new
template yet.

Tests first, red on the base (PLAN § 6 has each one's assertions):
- [x] `test_upgrading_to_7_keeps_every_row`: monkeypatch `migrate.available` to
  `available()[:6]`, migrate a fresh `Database` in `tmp_path`, undo the patch. Fill it through
  `cairn.db` with real rows of every kind (PLAN § 6), including a restore and `field_activity`
  rows through `activity.field`. Snapshot `sqlite_schema` and, per table, its pre-migration
  columns ordered by key (not `iterdump`: `task_value`'s dump rows gain a column). Open a second
  connection with `cairn.db.connect` before migrating, which loads the schema (say so in the
  test: a connection that never loaded it proves nothing about reloading). Then `migrate()` must apply exactly
  `["007_team_field.sql"]` and leave a `*-pre-v7.db` backup; compare rows; compare schema (only
  `field`, with the exact replacement, and `task_value` differ; `task_value_team` is the one new
  entry); `foreign_key_check` empty, `integrity_check` "ok"; the writer and the early connection
  both accept a `team` field and refuse a bogus type; a value naming a missing team id is
  refused by the foreign key.
- [x] `test_the_migration_fails_whole_when_the_check_doesnt_match`: a v6 database whose stored
  `field` text is altered under `writable_schema` in the test so the replace can't match but the
  text still parses (`'person' ))`); `migrate()` raises with `CHECK constraint failed: matched =
  1`, `user_version` stays 6, and the schema is as it was.
- [x] Extend `tests/test_fields.py::test_a_list_loads_its_values_in_set_queries`: add `"team"`
  to its kinds, make **at least two** teams before `ANALYZE` (one row makes SQLite scan a LEFT
  JOIN target), and assert a `SEARCH` step on the team table by its integer primary key besides
  the existing no-scan check.
- [x] `test_team_values_cost_the_same_reads_for_2_and_40_tasks`: count statements on **every**
  connection (monkeypatch `cairn.db.connect` before the app opens its readers and add a trace
  callback there; handlers and templates run on worker threads with their own readers, so a
  trace on the test's `db.read` sees nothing), warm up with one request, give every task a team
  value, and for an editor and a view-only viewer assert the column's cost (page with the team
  column minus without) is at least 2 and equal at N = 2 and N = 40.
- [x] `test_the_web_refuses_a_team_that_isnt_there`, `test_a_team_value_is_not_the_owning_team`,
  `test_a_team_value_is_logged_and_restored`, as PLAN § 6 says (R6's inputs include `"0"`, `"²"`
  and `"9223372036854775808"`, each a 400, never a 500; R8 asserts the logged values are integer
  ids). The web posts to `POST /t/{id}/fields/{fid}` with `value=<team id>` (no
  template change is needed for that).

Then the code:
- [x] `src/cairn/db/migrations/007_team_field.sql`, exactly PLAN § 2's text (header,
  `writable_schema` edit, guard, `ADD COLUMN`, index). Never ship the edit without the `ALTER`
  in the same file: the `ALTER` is what bumps the schema cookie.
- [x] `src/cairn/db/fields.py`: `TYPES`, `PICKED`, `WIDTHS`, `Value.team`, `VALUES_QUERY` and
  `values_of` (`_team` beside `_person`), `_clean`'s `team` case ("That team isn't here."),
  `set_value`'s `team_id`; the module docstring says eight types and names `team_id`. The team
  arm takes an id only when `raw.isascii() and raw.isdigit()` and it is below 2**63.
- [x] `src/cairn/db/activity.py::raw` and `src/cairn/web/history.py::_value`: the team cases.
- [x] `src/cairn/cli/fixtures.py`: a team field ("Reviewed by") shown by the symposium, with a
  value, so `tests/test_fixtures.py` stays green now that `TYPES` has eight entries.
- [x] `AGENTS.md` § Invariants § 3: one line under "Migrations are additive" (PLAN § 2 → "What
  changes in the database"), pointing at `007_team_field.sql`; it must contain the word
  `writable_schema`. A design change, so it lands in this commit.
- **Verify:** the frontmatter's P1 line: the 006 precondition, lint, the whole suite, the tests
  above by node id, `tests/test_fixtures.py`, the migration's header and the § 3 line.
- **Touches:** `src/cairn/db/migrations/007_team_field.sql`, `src/cairn/db/fields.py`,
  `src/cairn/db/activity.py`, `src/cairn/web/history.py`, `src/cairn/cli/fixtures.py`,
  `tests/test_team_field.py`, `tests/test_fields.py`, `AGENTS.md`.
- **Amendment (build, 2026-12-01).** Three things the plan didn't foresee, each forced by P1's
  own change:
  - The store's writer and its set read now name `task_value.team_id`, so neither runs on a
    database older than version 7. The upgrade test therefore writes its version-6 values as
    version 6 wrote them (plain `INSERT`s, one per value column, each logged as `activity.raw`
    logs it) and writes the value restore as `history.put_back` does; the rest of the fill goes
    through `cairn.db` as planned.
  - The same breaks `tests/test_field_activity.py::test_upgrading_keeps_every_row_and_the_task_history`
    (the stacked cycle's 5→6 upgrade): its fill now writes values as version 5 wrote them, and
    its upgrade is pinned to `available()[:6]`, since with 007 shipped an unpatched `migrate`
    applies 006 and 007. Touches widen to that file. The gate's first run was red on it
    (attempt 1); it was fixed here and the gate re-run from the start.
  - `tests/test_fields.py::test_spike_step_4_every_type_edited_in_the_list` asserts the list
    shows every type in `fields.TYPES`, so it gains a team column ("Crew"), set and changed by
    id through the value route and cleared; `stored_rows` reads `team_id`. P2 adds the pill.

- **Remediation (review cycle 1, 2026-12-01).** Reopened for F1 (a value of more than 4300
  digits answered 500: `int()`'s digit limit) on the web and in the store, and F4
  (`writable_schema = OFF` unpinned). Touches widen to `src/cairn/web/routes/fields.py`,
  `ROADMAP.md` and `issues/field-value-id-parse.md`.
  - [x] `cairn.db.fields.parse_id` reads an id from text: ASCII digits, leading zeros allowed, at
    most SQLite's largest integer, the length checked before `int()`; `None` for anything else.
    The person, select, multi-select toggle and team arms use it and refuse what it can't read
    as they refuse an id no row has, so the person and select 500s `main` has go too.
    `routes/fields._int` (the list hint beside a value, and the dialog's field) uses it.
  - [x] `test_the_web_refuses_digits_no_id_can_be`: 5000 digits, `"²"` and 2**63, for a single
    select, a person, a multi select (set and toggle) and a team: the type's sentence, a 400,
    and nothing changed; a list hint of those digits doesn't fail a set.
  - [x] `test_upgrading_to_7_keeps_every_row` reads `writable_schema` on the one writer before and
    after the migration, and asserts the writer after is the connection the migration ran on.
  - [x] The seed `issues/field-value-id-parse.md` and its `ROADMAP.md` entry, corrected in place
    (this cycle's own, not on `main`): the value path is fixed; what it still holds is a
    number's places, a task's assignee and owning team, three routes and the MCP's `path_id`;
    the MCP sentence says the MCP sets values and fails with a generic error.
  - Gate: P1's own plus the new test and P4's additions (P4's amendment says which run stood in).

- **Remediation (review cycle 2, 2026-12-01).** Reopened for N3 (`parse_id`'s leading-zero
  strip unpinned) and N5 (two slips in the seed). Pins and text only; no production code.
  - [x] `test_a_zero_padded_id_is_that_id`: a person's and a team's id padded to 24 characters
    set that value on the web and through `/api/v1`.
  - [x] `issues/field-value-id-parse.md` names `cairn.db.tasks.clean` (not `clean_changes`) and
    adds `routes/fields._list`'s `HX-Current-URL` task id, which a huge id turns into a 500.
  - Gate: P1's cycle-1 gate plus the new test (P4's cycle-2 amendment says which run stood in).

## Phase P2 — The team field on the web
**Satisfies:** R1, R3, R4 · **Depends on:** P1
**Goal:** a person can make a team field in the dialog, see each value as the team's pill in the
list and the pane, and change it from a picker of every team, at desktop and phone widths; a
viewer who may not change the task sees the plain pill with the view-only marks.

Tests first, red on the base:
- [x] `test_the_dialog_offers_team_beside_person`, `test_a_team_value_draws_the_teams_pill`,
  `test_the_team_picker_lists_every_team`, `test_a_viewer_who_cant_edit_sees_a_plain_team_pill`,
  as PLAN § 6 says. R3's test compares the team value's pill class with the owning team's
  view-only pill for the same team (`components/team_field.html`'s `pill <colour>`).
- [x] Smoke step 4 (`tests/browser/smoke.py`): append `("Reviewed by", "team", {}, [TEAM])` to
  `FIELDS`; the step's return line says "8 types"; check the row shows "Program committee".
- [x] `tests/browser/step10.py` (phone, 393 × 852): seed a team field with a value; in the sheet
  open its picker and assert every `.picker__item` is at least 44 px tall and `no_sideways`;
  open the "+" dialog and assert the Team `.kind` is visible, at least 44 px tall, and the
  dialog has no sideways scroll. Each new check prints its `ok …` line.

Then the code:
- [x] `src/cairn/web/templates/fields/add.html`: the `glyphs` map's `team` entry.
- [x] `src/cairn/web/templates/components/field_value.html`: the team pill in the view-only
  branch and inside the `.fval__pick` button (PLAN § 2 → The web). No `can_edit` question other
  than the existing `can_edit(task_id, "task")`.
- [x] `src/cairn/web/templates/fields/picker.html`: the team branch, "No team", and the foot's
  condition `field.type in ("single_select", "multi_select")`.
- [x] `src/cairn/web/routes/fields.py::_picker`: `teams=teams.everything(conn)` for a team field.
- [x] `README.md`: "custom fields of eight types".
- [ ] **For a human (no gate sees it):** look at the smoke's step-4 shot and a phone shot of the
  team picker (`uv run python -m tests.browser.smoke --shots .local/shots`), light and dark: the
  team pills read as the owning team's do, and Team sits beside Person in the dialog. Note the
  result in the phase's commit body.
  *Open, for the human:* the builder took the shots (`.local/shots/`) and looked at the light
  ones; the result is in P2's commit body. The dark look, and the desktop team cell (the
  step-4 shot's 1440 px viewport ends at the Stage column), are still the human's.
- **Verify:** the frontmatter's P2 line: lint, the whole suite, the tests above, the smoke
  (steps 4 and 10 included), and the README.
- **Touches:** `src/cairn/web/templates/fields/add.html`,
  `src/cairn/web/templates/components/field_value.html`,
  `src/cairn/web/templates/fields/picker.html`, `src/cairn/web/routes/fields.py`, `README.md`,
  `tests/test_team_field.py`, `tests/browser/smoke.py`, `tests/browser/step10.py`.
- **Amendment (build, 2026-12-01).** At phone width the list's column head, which holds "+",
  is folded away, so `step10.py` asks for the field dialog as that button does
  (`htmx.ajax` into `#dialog`). Both new size checks wait for the popover's and the dialog's
  opening animations first: the gate's first run measured a picker row at 43.8 px mid-scale
  (attempt 1), a checker bug fixed here, and the gate re-run from the start.

## Phase P3 — Team values through /api/v1 and the MCP's reads
**Satisfies:** R5, R6, R7, R8 (their `/api/v1` halves, and the MCP's reads) · **Depends on:** P2
**Goal:** a program reads a team value as `{id, name}` on `GET` a task or a list (and a model on
`get_task`, `list_tasks`, `my_tasks`), writes one through `PATCH` by id, object or unique name,
is refused clearly and atomically otherwise, and leaves history marked as through the API. None
of this needs `mcp-field-tools`: `PATCH` already takes `fields`.

Tests first, red on the base (for these rows the base is P2's tree: no team arm in `shape` or
`write`):
- [x] `test_a_team_value_reads_and_writes_through_the_api` (R5),
  `test_a_bad_team_value_is_refused_through_the_api` (R6),
  `test_a_team_value_through_the_api_is_not_the_owning_team` (R7),
  `test_team_value_changes_through_the_api_are_marked` (R8), as PLAN § 6 says. R6's parameters
  are PLAN § 6's full list, each started from a set value with a title change in the same
  `PATCH`, each asserting a 400 (never a 500), the sentence, and `snapshot(db)` unchanged. If
  `mcp-field-tools` landed with a key prefix on refusals, assert it.

Then the code:
- [x] `src/cairn/db/teams.py::named` (PLAN § 2 → The store).
- [x] `src/cairn/web/api/shape.py::field_value`: the team arm.
- [x] `src/cairn/web/api/write.py`: `_team`, PLAN § 2's rules and four sentences, all raised as
  `cairn.db.tasks.Invalid`; only `null` clears. If `mcp-field-tools` already replaced `_raw`
  with a per-type converter, `_team` is its team arm; otherwise an arm beside `_raw` in
  `_set_values`.
- [x] `docs/api.md`: the team value's read shape and its write forms (containing the phrase
  `a team's id`), and the refusals. If `docs/mcp.md` describes value shapes, it changes here too.
- **Verify:** the frontmatter's P3 line: lint, the whole suite, the tests above, and the docs
  phrase.
- **Touches:** `src/cairn/db/teams.py`, `src/cairn/web/api/shape.py`,
  `src/cairn/web/api/write.py`, `docs/api.md`, `tests/test_team_field.py`.
- **Amendment (build, 2026-12-01).** `mcp-field-tools` hasn't landed on this branch, so
  `_team` is an arm beside `_raw` in `_set_values` and the refusals carry no key prefix. An
  integer, in range or not, goes on to `fields.set_value`, whose team arm (P1) already answers
  "That team isn't here." before SQLite sees an id of 2**63 or more, so the sentence lives in one
  place; the four id parameters (99999, 0, -3, 2**63) were green on P2's tree for that reason.
  `docs/mcp.md` doesn't describe value shapes, so it doesn't change here.
- **Amendment (rebase onto `mcp-field-tools`, 2026-12-01).** The branch now stacks on
  `mcp-field-tools`, whose `_set_values` keys values by id or name, checks each value's shape
  per type (`TAKES`, `READ_BACK`, `_one`) and prefixes every refusal with `fields: <key>: `. P3's
  standalone `_team` is gone; the team type is one arm of that structure, as this phase body
  said it would be:
  - `_by_id` turns a team's name into its id (`_team_for`), as it turns a select's label into
    its option's id; `_one` checks the shape, with `team` in `TAKES` and `READ_BACK`
    (`{id, name}`, like a person's) and in `WHOLE` (a float is no id).
  - PLAN § 2's conditional applies: cycle 2 settled digits as an id first (an option's digits,
    a field key's digits), so digits that are a team's id are that team, and other digits are
    a name. The " Give an id as a number." hint goes, since digits that are an id now work.
  - The wrong-kind sentence is cycle 2's per-type one, "this field takes a team's id or name,
    or null to clear it.", in place of "A team is its id, its {id, …} object, or its name."
    The name sentences and "That team isn't here." stay, each after the key prefix.
  - Only `null` clears a team: `""` and a blank name are refused, where cycle 2 keeps `""` as
    a clear for text, number, date, date-and-time and person.
  - An object carrying a key besides `id` and `name` is refused, as a person's is (P3 took any
    key but `label`).
  The R6 test asserts the prefix and the new sentence, and R5's writes add digits that are a
  team's id. `docs/api.md` folds the team forms into cycle 2's `fields` paragraph.

- **Remediation (review cycle 1, 2026-12-01).** Reopened for F1 through `/api/v1`, F2 (the
  2**63 bound on digits unpinned) and F3 ("digits are an id first" unpinned).
  - [x] `write.py`'s `_digits` goes: a field key, a `Name #<id>` key, an option's digits and a
    team's digits go through `fields.parse_id`, so digits no id can be are a key, a label or a
    name, and are refused in those words after the key.
  - [x] `BAD_VALUES` gains `"9223372036854775808"`: a name no team has, through `PATCH` and
    `update_task`.
  - [x] `test_digits_that_are_a_teams_id_are_that_team_before_a_name`: a team called the digits of
    another team's id; the digits name the team with that id, on both surfaces.
  - [x] `test_digits_no_id_can_be_are_refused_through_the_api_and_the_mcp`: the three texts for
    each id-taking type (and a multi select's list, and a field key): the sentence after the
    key, the same on both surfaces, and nothing changed, the title included.
  - [x] P3's own `grep -q "a team's id" docs/api.md` was red on the reviewed commit: P4 rewrapped
    the paragraph so the phrase broke across lines, and P4's gate doesn't grep `api.md`. The
    gate's first run stopped there (attempt 1); the paragraph is rewrapped so the phrase sits on
    one line, the docs' words unchanged, and the gate re-run from the start.
  - Gate: P3's own plus the new tests and P4's additions.

- **Remediation (review cycle 2, 2026-12-01).** Reopened for N1 (the `Name #<id>` key's parse
  unpinned), N2 ("an option's digits are its id before any label" unpinned), N3 through
  `/api/v1`, and N4. Pins and docs only; no production code.
  - [x] `test_digits_no_id_can_be_are_refused_through_the_api_and_the_mcp` also sends
    `Stage #<digits>` as a key: refused as none of the task's fields, on both surfaces.
  - [x] `test_an_options_digits_are_its_id_before_a_label`: an option labelled with another
    option's id; the digits name the option with that id, on both surfaces.
  - [x] `docs/api.md`: an id given as text is ASCII digits, and other digits are no id.
  - Gate: P3's cycle-1 gate plus the new tests.

## Phase P4 — Team fields through the MCP's field tools and update_task
**Satisfies:** R2, R5, R6, R7, R8 (their MCP write halves) · **Depends on:** P3
**Goal:** `create_field` and its route make a team field, `list_fields` and its routes report one
with `type: "team"` and no options, and `update_task(fields=…)` sets, refuses and logs a team
value exactly as `PATCH` does. Written against `mcp-field-tools` as landed; if it landed in a
different shape than its GOAL, follow its shape and say so in the commit body. If it hasn't
landed, the gate's first check is red: stop and report (PLAN § 5).

Tests first, red on P3's tree:
- [x] `test_create_field_makes_a_team_field`, `test_list_fields_reports_a_team_field` (R2),
  `test_update_task_sets_a_team_value` (R5, R8: history marked through the API),
  `test_update_task_refuses_a_bad_team_value` (R6, P3's parameters through the MCP, with
  `unchanged(db)`), `test_a_team_value_through_the_mcp_is_not_the_owning_team` (R7), as PLAN § 6
  says.

Then the code:
- [x] `create_field`, `list_fields` and their routes: wherever `mcp-field-tools` lists the seven
  type names (a `Literal`, a docstring, the server's instructions), add `team`; options on a team
  field take its refusal for a type without options.
- [x] `src/cairn/web/mcp.py`: `update_task`'s and `create_field`'s docstrings and the server's
  instructions say a team value is an id, an object or a name. No new tool, no annotation change.
- [x] `docs/mcp.md` (containing the phrase `a team's id`) and `docs/api.md`: the type list
  (eight) for `create_field` / `POST /api/v1/fields`, and `update_task`'s team values. Same
  commit as the code.
- [x] **The smoke this cycle extends** (written in P2, re-run by this gate): step 4 at desktop
  width (a Team field made in the dialog and picked in the row) and step 10 at phone width
  (393 × 852: the Team kind and the team picker's rows at least 44 px, no sideways scroll).
- [x] **Deferral ledger.** Walk every earlier phase's body and commit message (after the plan's
  last commit) for "do not fix here", "known limitation", "left as a follow-up", "deferred";
  each needs an `issues/` file and a `ROADMAP.md` entry. This plan filed two,
  `issues/migration-backup-kept.md` and `issues/field-value-id-parse.md`; confirm both entries
  are in `ROADMAP.md`.
- [x] **Times.** Run `uv run pytest` and `uv run python -m tests.browser.smoke` on this tree and
  on `main`, and quote both pairs in the commit body (the plan's base: 37.5 s and 56.5 s on the
  planning host). A real increase is a question for the human, not a fix here.
- [ ] **For a human (no gate sees it), before landing:** in the container image CI builds, run
  `python -c "import sqlite3; c = sqlite3.connect(':memory:'); print(sqlite3.sqlite_version, c.getconfig(sqlite3.SQLITE_DBCONFIG_DEFENSIVE))"`;
  expect a version of at least 3.35 and `False` (PLAN § 5). A merge to `main` deploys.
  *Open, for the human:* no Docker on the build host; the foreman runs it from CI's image
  before landing.
- **Verify:** the frontmatter's P4 line: the `mcp-field-tools` precondition, lint, the whole
  suite, the tests above, the smoke, and the docs phrase.
- **Touches:** `mcp-field-tools`' field routes and schemas, `src/cairn/web/mcp.py`,
  `docs/api.md`, `docs/mcp.md`, `tests/test_team_field.py`.
- **Amendment (build, 2026-12-01).** `mcp-field-tools` landed close to the shape this phase
  assumed, and this phase follows it where it differs:
  - Its routes check a type against `fields.TYPES` at run time and its tool's type enum is
    `list(TYPES)`, so `create_field`, `POST /fields` and `list_fields` took a team field once
    P1 added the type; the code change here is the words (`Kind`'s description, the
    instructions, `list_fields`' and `update_task`'s descriptions, `schemas.CustomField`, both
    docs). `tests/test_field_tools.py` writes the contract's type list out, so it gains `team`
    (its `TYPES` and the unknown-type sentence): this cycle's contract change.
  - The rebase put the team arm into its shared converter (P3's rebase amendment), which
    `update_task` reaches through `write.change_task`. So the value tests are pins on P3's
    rebased tree: their red-on-base comes from the descriptions and docs they also assert,
    and their teeth from seven mutants of the team arm and the rule, each killed.
  - Its tests run both surfaces through one `surface` fixture; the R2 tests use it. The value
    tests go through the MCP, since P3's run the same values through `PATCH`.
  - Times: against `mcp-field-tools`' tip (this cycle's own share), on the foreman's word,
    with the plan's `main` figures quoted beside them.

- **Remediation (review cycle 1, 2026-12-01).** Reopened for F1 and F2 through the MCP: the
  fixes are P3's (`update_task` reaches the same converter), and the new API tests run both
  surfaces, so this phase adds their node ids to its gate.
  - [x] P1, P3 and P4 share `tests/test_team_field.py`, `fields.py` and `write.py`, so they commit
    together. The gate ran once on the final tree: P4's `verify:` byte for byte (the
    preconditions, lint, the whole suite, the node ids and the smoke, standing in for those
    steps in P1's and P3's retuned gates), then the steps only P1's or P3's run (the 006
    precondition, their node-id runs and their greps), each once.
  - [x] Each pin seen red against its mutant and green without it, on the reviewed tree with the
    new tests and on the fixed one: the 2**63 bound dropped (F2), a name tried before an id
    (F3), and `PRAGMA writable_schema = OFF` deleted (F4). The new F1 tests are red on the
    reviewed tree, 9 of 9.

- **Remediation (review cycle 2, 2026-12-01).** Reopened for N1 and N2 through the MCP: the new
  tests run both surfaces, so its gate adds `test_an_options_digits_are_its_id_before_a_label`
  (N1's rows ride in a test it already runs).
  - [x] P1, P3 and P4 share `tests/test_team_field.py` and commit together. The gate ran once
    on the final tree, as in cycle 1: P4's `verify:` byte for byte, then the steps only P1's or
    P3's run, each once.
  - [x] Each pin seen red against the review's surviving mutant and green without it, on HEAD
    with the new tests: the `Name #<id>` key back to a bare `int()` (N1), a label tried before
    an option's id (N2), and the zeros counted toward an id's length (N3).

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
