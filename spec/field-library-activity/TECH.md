---
slug: field-library-activity
title: Changes to the shared field library are logged
kind: fix
appetite: small
status: in_review
branch: fix/field-library-activity
base: main
current_phase: done
last_updated: '2026-12-01'
phases:
- id: P1
  name: The field_activity table, its writer and its upgrade
  status: done
  satisfies:
  - R8
  depends_on: []
  parallel: false
  hammerable: false
  hill: uphill
  attempts: 1
  verify: uv run ruff check . && uv run ruff format --check . && uv run pytest && uv run pytest -p no:cacheprovider tests/test_field_activity.py::test_upgrading_keeps_every_row_and_the_task_history tests/test_field_activity.py::test_an_entry_belongs_to_its_field_not_a_project tests/test_field_activity.py::test_field_entries_are_read_by_index && grep -q 'Additive only' src/cairn/db/migrations/006_field_activity.sql
- id: P2
  name: Every library route logs its change
  status: done
  satisfies:
  - R1
  - R2
  - R3
  - R4
  - R5
  - R6
  - R7
  - R8
  depends_on:
  - P1
  parallel: false
  hammerable: false
  hill: uphill
  verify: uv run ruff check . && uv run ruff format --check . && uv run pytest && uv run pytest -p no:cacheprovider tests/test_field_activity.py::test_upgrading_keeps_every_row_and_the_task_history tests/test_field_activity.py::test_an_entry_belongs_to_its_field_not_a_project tests/test_field_activity.py::test_field_entries_are_read_by_index tests/test_field_activity.py::test_an_entry_records_who_when_what_and_how tests/test_field_activity.py::test_creating_a_field_logs_it_and_its_options tests/test_field_activity.py::test_renaming_and_number_settings_log_each_change tests/test_field_activity.py::test_option_changes_are_logged tests/test_field_activity.py::test_moving_an_option_logs_the_order tests/test_field_activity.py::test_a_refused_or_empty_change_logs_nothing tests/test_field_activity.py::test_library_changes_leave_task_history_as_it_was tests/test_field_activity.py::test_library_changes_write_no_project_or_task_rows tests/test_field_activity.py::test_entries_are_found_from_the_field_whichever_project_showed_it tests/test_field_activity.py::test_every_library_change_is_logged_as_its_maker tests/test_field_activity.py::test_a_library_change_and_its_entries_commit_together tests/test_field_activity.py::test_every_library_entry_is_dated_at_its_change_in_utc tests/test_editing.py::test_every_write_route_asks_can_edit && grep -q 'shared field library writes activity rows' AGENTS.md && ! grep -q 'library aren' AGENTS.md && grep -q 'field_activity' docs/architecture.md
review:
  last_reviewed_commit: 21b78dd
  verdict: changes-requested
  blocked_reason: 'F-2: entry time pinned by format only; pin it against the clock in UTC'
  cycle: 2
---

# TECH.md — Changes to the shared field library are logged

The **context engine and finite-state machine** for building this fix. The YAML frontmatter
above is the resume ground-truth (read it from the cycle worktree with
`uv run --no-project --with pyyaml python "$KB/bin/factory/next_phase.py" spec/field-library-activity/TECH.md`);
the per-phase checklists below are the work. `code-build` executes the next actionable phase,
runs its `verify:` command, updates state via
`uv run --no-project --with pyyaml python "$KB/bin/factory/set_phase.py" …`, and makes one atomic
code+state commit.

- **Vision / requirements (locked):** [`GOAL.md`](GOAL.md) — R-IDs are the contract; read
  Clarification Q1 (an entry belongs to the field).
- **Authoritative design:** [`PLAN.md`](PLAN.md), § 2 above all: the table, the `what` values, the
  route table and the test table.
- **Backing research:** [`research/00-digest.md`](research/00-digest.md) + briefs 01-03.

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
  help text, docs, or generated files it names change **in the same commit**.

---

## Phase P1 — The field_activity table, its writer and its upgrade
**Satisfies:** R8 · **Depends on:** —
**Goal:** the schema contract lands first. Version 6 adds `field_activity`, `cairn.db.activity`
can write and read it, and an upgrade from version 5 keeps every row and the task pane's history.
No route logs anything yet, so § 2's known-limitation line stays true and stays in place until
P2.

Tests first, red on the base:
- [x] Add `tests/test_field_activity.py` (module docstring: what it covers and why). Import
  `people`, `world` and `db` from `tests.test_editing` (with `# noqa: F401`, as
  `test_attachments.py` does), and helpers from `tests.test_projects` and `tests.test_fields`.
  Made-up people at `example.org` only.
- [x] `test_upgrading_keeps_every_row_and_the_task_history`: the recipe in PLAN § 2 → "How the
  migration is made safe" and [research/03](research/03-tests.md) § 2. Monkeypatch
  `migrate.available` to `available()[:5]` and migrate a fresh `Database` in `tmp_path`. Fill it
  through `cairn.db`: users, a project, two tasks, a text and a select field as columns, values
  set and logged with `activity.task`, project and column rows with `activity.project`, and one
  restore through `history.put_back`, so a `restores` row exists. Record `iterdump()` and
  `history.lines(...)` as tuples (id, who, text, before, after, restorable). Undo the patch,
  migrate, then assert:
  - only `006_field_activity.sql` ran, and `backup.listing` shows a pre-v6 backup;
  - the old schema entries are unchanged, and the new ones are exactly `field_activity` and its
    three indexes;
  - every old row is unchanged, using a filter like `test_attachments.py`'s `_new` for
    `sqlite_stat`, `ANALYZE` and the `backup_run` insert;
  - `history.lines` is equal;
  - an app on the upgraded file (`make_settings` on that data directory) serves the task's pane
    with each line's text in its history.
- [x] `test_an_entry_belongs_to_its_field_not_a_project` and
  `test_field_entries_are_read_by_index`: as PLAN § 2's test table says.
- [x] Run the three against the base tree; each is red for PLAN's reason (no 006, no
  `activity.field`, no table).

The change:
- [x] `src/cairn/db/migrations/006_field_activity.sql`: exactly PLAN § 2's table, indexes and
  comments, header included (the gate requires the phrase `Additive only`). No other migration
  changes.
- [x] `src/cairn/db/activity.py`: `field(conn, who, field_id, what, before=None, after=None, *,
  option_id=None)`, which skips equal values as `record` does and returns the id or None; and
  `of_field(conn, field_id)`, newest first. Widen the module docstring: the log also covers the
  shared field library, in `field_activity`, each row belonging to its field (and option), never
  to a project, so a task's history never reads one.
- [x] Confirm `test_foundation.py`'s STRICT and foreign-key-index checks pass on the new table,
  and `test_attachments.py::test_the_migration_is_additive` still passes (its `[:4]` slice).
- **Verify:** the frontmatter's `verify:`, which runs ruff check and format, the full pytest run,
  the three new tests by node id, and the migration's `Additive only` header. Stage per
  code-build's staging rule (Step 6) before running it. The browser smoke is the cycle's end gate.
- **Touches:** `src/cairn/db/migrations/006_field_activity.sql` (new), `src/cairn/db/activity.py`,
  `tests/test_field_activity.py` (new).

## Phase P2 — Every library route logs its change
**Satisfies:** R1, R2, R3, R4, R5, R6, R7, R8 · **Depends on:** P1
**Goal:** every library route writes its rows, and § 2 states the widened rule without its
known-limitation line. The routes and § Invariants land in one commit, as § Conventions requires.

Tests first, red on the base where PLAN says:
- [x] Add P2's nine tests from PLAN § 2's table to `tests/test_field_activity.py`, under those
  names. Read through `activity.of_field`, or raw SQL on `field_activity` when columns are needed.
  `test_a_refused_or_empty_change_logs_nothing` is parametrised over every case PLAN lists, the
  create refused in the "+" dialog among them. Each case asserts the table's row count is
  unchanged, and that the route answered as it does today (403, 404, 400, the dialog's error, or
  204/200).
  *Amended at build:* the cases run as subtests of one test (pytest's `subtests`), each reported
  on its own, over one world: every case refuses or changes nothing, so none disturbs the next,
  and 26 parametrised cases would each pay the app and its people's password hashing.
- [x] Run them on the base tree: the R1–R6 and R8 tests are red for PLAN's reason; R7's two are
  green. They pin unchanged behaviour.

The change (`src/cairn/web/routes/fields.py`, the route table in PLAN § 2):
- [x] `add_column`, new-field branch: after `fields.create` and each `fields.add_option`, write
  `created` for the field (`{"name", "type", "settings"}` read back with `fields.get`) and for each
  option (`{"label", "colour"}` read back with `fields.option`). The project's `column` row stays.
  The library-pick branch is unchanged.
- [x] `update_field`: read `old` and `new` with `fields.get(conn, field_id)` inside the write; rows
  `name`, and for a number `precision` and `unit` (`settings.get("unit")`). The `settings` merge
  is not changed (`issues/field-unit-clear.md`).
- [x] `add_option` (`created`), `update_option` (`label`, `colour` from `fields.option` read
  inside the write, `field_id` from the option row), `archive_option` (`archived`, as booleans).
  `fields.archive_option` is still called as today.
- [x] `move_option`: `order`, the ids from `fields.options(conn, fid, archived=True)` before and
  after, with `option_id` set to the moved option.
- [x] Every row is written inside the route's existing `db.write()`, after `editing.require` and
  validation. No route is added, and none changes its status codes or answers.
  `cairn.db.fields` stays free of logging.
- [x] Widen the `routes/fields.py` module docstring's sentence on what records itself in
  `cairn.db.activity`.
- [x] `AGENTS.md` § Invariants § 2: replace the bullet "**Every change to a project or task writes
  activity rows** …" with one that covers the library. The gate requires the literal phrase
  `shared field library writes activity rows`. Suggested: "**Every change to a project, a task or
  the shared field library writes activity rows** (who, when, what changed, before and after,
  `via_api`) in the same transaction as the change. A library change's row is in
  `field_activity` and belongs to its field (and option), never to a project, so a task's history
  never shows one." Remove the line "Known limitation (recorded, not fixed): changes to the shared
  field library aren't logged → `issues/field-library-activity.md`" (the gate bans `library
  aren`). Re-read § 2 from the current tree first.
- [x] `docs/architecture.md`'s **Activity** paragraph: a library change writes
  `activity.field(...)` rows in `field_activity`, which belong to the field. The gate requires
  `field_activity` in the file.
- [x] Fail-once (code-build Step 4): show `test_a_refused_or_empty_change_logs_nothing` goes red
  against two mutants, then restore. One drops `activity.field`'s equal-values skip. The other
  writes `update_field`'s row before `fields.update` validates the name. PLAN § 5 says why: on the
  base, this test is red only because the table is missing.
- [x] Human checklist (no gate sees it): § 2's new bullet and the `docs/architecture.md` sentence
  read plainly, in the docs' own register, and match the code. The upgrade on the server's own
  database happens at deploy, after `migrate.py`'s automatic backup: the maintainer's to watch.
  *Handed to the maintainer in the build's report; no gate checks it.*
- [x] Suite time against `main`, back to back on one host. The plan measured 31.5 s and 32.1 s
  before and estimated 34–35 s after. Report the figure; a real increase is the maintainer's to
  judge.
  *Measured* back to back on one host (load about 3 on 10 cores), `uv run pytest`: `main`
  31.15 s and 32.99 s, this branch 32.75 s and 35.05 s, about +1.8 s (+6 %), inside the
  estimate.
- [x] Deferral ledger: walk P1 and P2's bodies and the build's notes for "do not fix here", "known
  limitation" or "left as a follow-up". Each needs an `issues/{slug}.md` from the `ISSUE.md`
  template and a `ROADMAP.md` entry (the security lane instead for anything sensitive). The plan
  filed one: `issues/field-unit-clear.md`, with its entry, committed with the plan.
  *Walked:* P1 and P2 defer nothing else; the build's notes add no deferral.

*Amended at review cycle 1's remediation* (REVIEW.md F-1, LOW, and coverage observation FT,
routed with it). P2 reopened. The production code was correct at the reviewed commit and is
not changed: both fixes are tests, each a class over every library route.
- [x] `test_every_library_change_is_logged_as_its_maker`: one table of every library route
  (create with its options, rename, places and unit, option add, rename, recolour, archive,
  restore, move), each a subtest over one world. Bo, an editor of the project who neither owns
  it nor made its fields, makes each change; each route's entries are exactly its `what`s, with
  Bo as the actor and `via_api` 0 (no library route is under `/api/v1`).
- [x] `test_a_library_change_and_its_entries_commit_together`: over the same table, every write
  a change makes (the library's, the project's column, each entry) fails in turn after it has
  written, and the whole database is then as it was; the first attempt past the last write is
  the change, whole. It fails a change that commits its entries apart, before or after it.
- [x] Fail-once: each pin red against its mutants and green on the reviewed code. The sweep
  plants the API mark per route and per call (the reviewer's four survivors among them), the
  wrong actor per route (the field's maker, the project's owner), and a second transaction per
  route (the reviewer's among them, and one that logs before the change).
  Of 28 mutants, 25 survived the whole suite before the pins (the rename route's two API marks
  and the option add's wrong actor were already killed); the two pins alone kill all 28, each by its
  own assertion. The evidence is in the worktree's ignored `.local/remediation1/`.
- [x] The gate is P2's own plus the two new tests by node id (retune adds). P1's gate is
  unchanged; its steps are a subset of P2's.
- [x] Suite time against `main`, back to back on one host (load 6 to 7 on 10 cores):
  `main` 38.78 s and 37.43 s, this branch 39.72 s and 40.78 s. The two pins add about a
  second (18 subtests over two worlds), well inside the CI budget.

*Amended at review cycle 2's remediation* (REVIEW.md F-2, LOW: an entry's time was pinned by its
format only). P2 reopened. No production change; the migration is not touched. The fix is a
test, a class over every library route:
- [x] `test_every_library_entry_is_dated_at_its_change_in_utc`: over the same table of library
  changes, the clock is read with `cairn.db.now()` just before and just after each request, and
  every entry the change wrote has its `at` between the two. The test runs the process twelve
  hours west of UTC (`TZ`, `time.tzset()`, restored after), and first asserts that SQLite's local
  time really differs, so local time labelled UTC fails on a UTC host too.
- [x] Fail-once: the pin is green on the reviewed code and red against the review's three
  survivors (a fixed default instant, a local-time default, a fixed instant written by the
  insert) and against an hour's offset either way, each by its own bound assertion, under the
  host's zone and under `TZ=UTC`. The evidence is in the worktree's ignored
  `.local/remediation2/`.
- [x] The gate is P2's cycle-1 gate plus the new test by node id (retune adds).
- **Verify:** the frontmatter's `verify:`. It runs:
  - ruff check and format, and the full pytest run;
  - every new test by node id, and the unsafe-route walk;
  - three text checks: § 2's new phrase is there, the known-limitation line is gone, and
    `docs/architecture.md` names `field_activity`.

  Stage per code-build's staging rule (Step 6) before running it. The browser smoke is the
  cycle's end gate and CI's.
- **Touches:** `src/cairn/web/routes/fields.py`, `tests/test_field_activity.py`, `AGENTS.md`,
  `docs/architecture.md`.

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
