---
slug: field-value-id-parse
title: Refuse, don't fail on, ids that only look like digits
kind: fix
appetite: small
status: in_review
branch: fix/field-value-id-parse
base: main
current_phase: done
last_updated: '2026-12-03'
phases:
- id: P1
  name: One reader for ids in request text
  status: done
  satisfies:
  - R1
  - R2
  - R3
  - R6
  - R7
  depends_on: []
  parallel: false
  hammerable: false
  hill: uphill
  verify: sh spec/field-value-id-parse/verify/no-spec-ids.sh && uv run --no-project python -I spec/field-value-id-parse/verify/id_reader_gate.py && uv run --no-project python -I spec/field-value-id-parse/verify/id_reader_gate.py --self-test && uv run ruff check . && uv run ruff format --check . && uv run pytest tests/test_id_text.py && uv run pytest
- id: P2
  name: Ids the frameworks hand over, past SQLite's range
  status: done
  satisfies:
  - R4
  - R5
  - R6
  depends_on:
  - P1
  parallel: false
  hammerable: false
  hill: uphill
  verify: sh spec/field-value-id-parse/verify/no-spec-ids.sh && uv run --no-project python -I spec/field-value-id-parse/verify/id_reader_gate.py && uv run --no-project python -I spec/field-value-id-parse/verify/id_reader_gate.py --self-test && uv run ruff check . && uv run ruff format --check . && uv run pytest tests/test_id_text.py && uv run pytest && uv run python -m tests.browser.smoke
- id: R1
  name: 'Review cycle 1: the contract for framework-parsed ids, in words'
  status: done
  satisfies:
  - R5
  - R7
  depends_on:
  - P2
  parallel: false
  hammerable: false
  hill: uphill
  verify: sh spec/field-value-id-parse/verify/no-spec-ids.sh && uv run --no-project python -I spec/field-value-id-parse/verify/id_reader_gate.py && uv run --no-project python -I spec/field-value-id-parse/verify/id_reader_gate.py --self-test && uv run ruff check . && uv run ruff format --check . && uv run pytest
review:
  last_reviewed_commit: e520dfec19db41e352a7834ff5b2c3e248f46dde
  verdict: changes-requested
  blocked_reason: ''
  cycle: 1
---

# TECH.md — Refuse, don't fail on, ids that only look like digits

The **context engine and finite-state machine** for building this fix. The YAML frontmatter
above is the resume ground-truth (read it from the cycle worktree with
`uv run --no-project --with pyyaml python "$KB/bin/factory/next_phase.py" spec/field-value-id-parse/TECH.md`);
the per-phase checklists below are the work. `code-build` executes the next actionable phase,
runs its `verify:` command, updates state via
`uv run --no-project --with pyyaml python "$KB/bin/factory/set_phase.py" …`, and makes one
atomic code+state commit.

- **Vision / requirements (locked):** [`GOAL.md`](GOAL.md) — R-IDs are the contract.
- **Authoritative design:** [`PLAN.md`](PLAN.md).
- **Backing research:** none (lean plan); the probes are in PLAN § 4.

## Conventions (apply to every phase)

- Commit conventions, code style, and load-bearing invariants come from the repo's `AGENTS.md` — it
  is the constitution. Walk the sections of its § Invariants that this change touches; that is the
  curated footgun checklist.
- One phase per `code-build` invocation by default; one atomic commit containing **both** the code and
  the `TECH.md` state change. The branch commit subject is code-build's (`$KB/skill/code-build.md` →
  Step 6), not restated here; branch commits are squashed away at `code-publish` per the profile's
  `landing`. Trailers follow the profile's `branch commits`.
- The last phase carries the standing last-phase items: the deferral ledger (`code-plan` Step 6.8).
- A PR body (when the profile's `landing` opens one) ends with an attribution naming the actual
  harness, model, and variant.
- A CLI/feature change obeys the profile's `same-commit rules` (§ Conventions in `AGENTS.md`): the
  help text, docs, or generated files it names change **in the same commit**.
- The gates read the index (`git cat-file`, `git grep`): stage before running `verify:`
  (code-build's staging rule, Step 6).

---

## Phase P1 — One reader for ids in request text
**Satisfies:** R1, R2, R3, R6, R7 · **Depends on:** —
**Goal:** every site in the GOAL's table reads its id (or the number's places) through
`cairn.ids.read`, and answers odd text exactly as it answers a well-formed id that names nothing.

- [x] Red first: `tests/test_id_text.py`, parametrized over the three odd inputs (`"²"`, 5000
      ASCII digits, `"9223372036854775808"`) and every site in the GOAL's table on the web
      (and `/api/v1` for `tasks.clean`). Each case records the answer to a well-formed missing
      id at that site, then requires the odd input to get the same status and body and to leave
      the database snapshot unchanged. Fold lanes (R2) and decimal places (R3) compare with
      their sentences. R6 cases: a real id, and the same id with leading zeros, still work
      where they work today. Show it red on base for the reason PLAN gives (500 /
      `ValueError` / `OverflowError`), evidence under `.local/`.
- [x] `src/cairn/ids.py`: `ID_MAX`, `read(text: str | None) -> int | None` (PLAN § 2); module
      docstring says what it is for and why. Delete `fields.parse_id` and `fields.ID_MAX` and
      point their callers at `ids.read`.
- [x] Convert each site per PLAN § 2's table: `db/fields.clean_settings`, `db/tasks.clean`,
      every `_int` call in `web/routes/tasks.py` (delete `_int`), `web/routes/fields.py`
      (delete `_int`, keep its `.strip()` at the call), `web/routes/teams.add_member`,
      `web/routes/projects._sibling` and `add_editor`, `web/routes/views.fold_view` (delete
      `_VALUE`), `db/grouping._read`, `db/views._section_of`, `web/mcp.path_id`'s text branch.
- [x] `docs/architecture.md`: the map gains `ids.py` (a module added, same commit).
- [x] No sentence changes; no spec ids in `src/` or `tests/`.
- *Amended 2026-12-03:* the reader answers digits no row id can be with `ids.NOWHERE` (−1), not
  `None`; PLAN § 2 says why. Places and lane values refuse it themselves.
- **Verify:** the frontmatter's `verify:`. The gate `id_reader_gate.py` is red on any digit
  test or integer conversion under `src/` outside `src/cairn/ids.py` that isn't on its list;
  its `--self-test` must stay green. Nothing on its list may be edited in this phase.
- **Touches:** `src/cairn/ids.py`, `src/cairn/db/{fields,tasks,grouping,views}.py`,
  `src/cairn/web/routes/{tasks,fields,teams,projects,views}.py`, `src/cairn/web/api/write.py`,
  `src/cairn/web/mcp.py`, `docs/architecture.md`, `tests/test_id_text.py`.

## Phase P2 — Ids the frameworks hand over, past SQLite's range
**Satisfies:** R4, R5, R6 · **Depends on:** P1
**Goal:** a path id, an `/api/v1` body id or an MCP argument of `2**63` or more answers as an id
that names nothing, never a 500 or "Error calling tool …".

- [x] Red first, in `tests/test_id_text.py`: path ids at `2**63` on the web (a page, an htmx
      request) and `/api/v1` (GET, PATCH, DELETE, an attachment route) answer as a missing id
      (404, same body); every `/api/v1` body id PLAN § 4 lists answers 404 `not found` and
      changes nothing; the MCP tools PLAN § 4 lists, given `2**63` as a number and as digits,
      refuse with `not found` (`assignee_id`/`team_id`: "That person isn't here." / "That team
      isn't here."); `path_id` given 5000 digits refuses with `not found`. Show red on base.
- [x] `src/cairn/web/__init__.py`: `OverflowError` in `exception_handlers`, answered exactly as
      `not_found` answers; its docstring says why an overflow is "names nothing" and what it
      assumes (PLAN § 5).
- [x] `src/cairn/web/mcp.py`: `tool`'s wrapper answers `OverflowError` with
      `ToolError(NOT_FOUND)`.
- [x] `docs/api.md` (What you can see) and `docs/mcp.md` (the `path_id` sentence and Seeing):
      an id past the largest one SQLite holds answers as a missing one (same commit).
- [x] **Deferral ledger** (last phase): walk P1 and P2's bodies and commits for "do not fix
      here", "known limitation", "follow-up", "out of scope"; each needs an `issues/` seed and
      a `ROADMAP.md` entry. PLAN's deviation rows are design choices, not deferrals.
      Walked 2026-12-03: none found; no seed needed.
- **Verify:** the frontmatter's `verify:`; run everything before the smoke without the lock,
  then the smoke alone under the shared lock.
- **Touches:** `src/cairn/web/__init__.py`, `src/cairn/web/mcp.py`, `docs/api.md`,
  `docs/mcp.md`, `tests/test_id_text.py`.

## Phase R1 — Review cycle 1: the contract for framework-parsed ids, in words
**Satisfies:** R5 (as Q3 narrows it), R7 (carried forward) · **Depends on:** P2
**Goal:** the words match what the code does, as the foreman's ruling in `REVIEW.md` (cycle 1)
settles it; no behaviour changes.

- [x] Merge `origin/main` (abea868: #31, #32), signed.
- [x] GOAL: Q3 added to Clarifications, verbatim from the ruling.
- [x] F4: `docs/api.md` and `docs/mcp.md` state Q3's rule: what answers 404 / `not found`,
      what keeps its own sentence (ids read as text), and that a framework's own refusal of
      text too long to be a number may answer first.
- [x] F3: `too_large`'s docstring says it answers 404 wherever the integer came from, before
      the route's own checks; the MCP wrapper's comment says the same.
- [x] O2: one line in `AGENTS.md` § Conventions.
- [x] O1 declined by the ruling; F1 and F2 settled by Q3, no code change.
- **Verify:** the frontmatter's `verify:` (words only: no smoke, per the ruling).
- **Touches:** `spec/field-value-id-parse/GOAL.md`, `docs/api.md`, `docs/mcp.md`,
  `src/cairn/web/__init__.py`, `src/cairn/web/mcp.py`, `AGENTS.md`.

---

## How `code-build` drives this

1. `next_phase.py` prints the next actionable phase (statuses are authoritative; the
   `current_phase` pointer is reconciled against them).
2. Pre-flight: the cycle worktree is clean, on `branch`, and `base` is reachable.
3. Execute every `[ ]` in the phase (consult `PLAN.md` for detail).
4. Run the phase's `verify:` command — never advance on a checkbox alone.
5. Amend this file freely if reality diverges (regenerate frontmatter with `set_phase.py`; note the
   amendment in the commit body). STOP and escalate only on a **`GOAL.md` contradiction**.
6. Mark the phase `done`, advance `current_phase`, `--touch`; one `[fix]` commit; stop and report.
