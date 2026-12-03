---
slug: field-ids-shared-names
title: Every key a task's fields are read by writes back to that field
kind: fix
appetite: small
status: in_review
branch: fix/field-ids-shared-names
base: main
current_phase: done
last_updated: '2026-12-03'
phases:
- id: P1
  name: One key map for every read and the write
  status: done
  satisfies:
  - R1
  - R2
  - R3
  - R4
  - R5
  - R7
  depends_on: []
  parallel: false
  hammerable: false
  hill: uphill
  attempts: 2
  verify: uv run ruff check . && uv run ruff format --check . && uv run pytest tests/test_field_tools.py tests/test_api.py tests/test_mcp.py && ! git diff --merge-base origin/main -U0 -- src tests | grep -E '^\+.*\b[RPQ][0-9]+\b'
- id: P2
  name: The tool list offers null for an option's colour
  status: done
  satisfies:
  - R6
  - R7
  depends_on:
  - P1
  parallel: false
  hammerable: false
  hill: uphill
  verify: uv run ruff check . && uv run ruff format --check . && uv run pytest && uv run python -m tests.browser.smoke && ! git diff --merge-base origin/main -U0 -- src tests | grep -E '^\+.*\b[RPQ][0-9]+\b'
- id: R1
  name: 'Review 1: a literal name beats a parsed #<id>'
  status: done
  satisfies:
  - R4
  - R5
  depends_on:
  - P2
  parallel: false
  hammerable: false
  hill: uphill
  verify: uv run ruff check . && uv run ruff format --check . && uv run pytest && uv run python -m tests.browser.smoke && ! git diff --merge-base origin/main -U0 -- src tests | grep -E '^\+.*\b[RPQ][0-9]+\b'
review:
  last_reviewed_commit: de74cf13d3c1320edb5d59aef262408ffe7e0c0f
  verdict: changes-requested
  blocked_reason: ''
  cycle: 1
---

# TECH.md — Every key a task's fields are read by writes back to that field

The **context engine and finite-state machine** for building this fix. The YAML frontmatter
above is the resume ground-truth (read it from the cycle worktree with
`uv run --no-project --with pyyaml python "$KB/bin/factory/next_phase.py" spec/field-ids-shared-names/TECH.md`);
the per-phase checklists below are the work. `code-build` executes the next actionable phase,
runs its `verify:` command, updates state via
`uv run --no-project --with pyyaml python "$KB/bin/factory/set_phase.py" …`, and makes one atomic
code+state commit.

- **Vision / requirements (locked):** [`GOAL.md`](GOAL.md) — R-IDs are the contract.
- **Authoritative design:** [`PLAN.md`](PLAN.md).
- **Drafted red tests:** [`research/red-tests.patch`](research/red-tests.patch).

## Conventions (apply to every phase)

- Commit conventions, code style, and load-bearing invariants come from the repo's `AGENTS.md` — it
  is the constitution. Walk the sections of its § Invariants that this change touches (§ 1, § 2,
  § 7, § 9, § Conventions; PLAN § 3).
- One phase per `code-build` invocation by default; one atomic commit containing **both** the code
  and the `TECH.md` state change. The branch commit subject is code-build's
  (`$KB/skill/code-build.md` → Step 6), not restated here; branch commits are squashed away at
  `code-publish` per the profile's `landing`. Trailers follow the profile's `branch commits`.
- The last phase carries the standing last-phase items: the deferral ledger (`code-plan`
  Step 6.8). The previous cycles' last phases carried no other project-level obligation.
- A PR body (when the profile's `landing` opens one) ends with an attribution naming the actual
  harness, model, and variant.
- An API or tool change updates `docs/api.md` / `docs/mcp.md` **in the same commit** (§
  Conventions).
- Gates: the last step of each `verify:` reads the cycle's added lines under `src/` and `tests/`
  for spec ids; stage by path per code-build Step 6.

---

## Phase P1 — One key map for every read and the write
**Satisfies:** R1, R2, R3, R4, R5, R7 · **Depends on:** —
**Goal:** every read of a task keys its fields by `shape.field_keys`, and the write resolves a
key by the same map after the id path; docs say so.

- [x] Apply `research/red-tests.patch`; show it red on the base (the plan's run is
      `.local/field-ids-shared-names/plan/red-on-base.log`; re-run it before any source edit).
- [x] `cairn.db.fields.of_tasks` (one query over `json_each`, ordered by task); `of_task` uses it.
- [x] `cairn.web.api.shape.field_keys`; `field_map(shown, values, among)`; `task(…, among)`;
      `task_list` keys each row among `of_tasks`' visible fields, and My Tasks shows them.
- [x] `cairn.web.api.write._field_for`: id path, the map, name-checked `Name #<id>`, then the
      refusal worded from the map; delete `_named` and `_key_of`; the module docstring.
- [x] Docs and descriptions (PLAN § 2 Docs): `docs/api.md` (task shape; Writing, with the one
      sentence on the old bare key), `docs/mcp.md`, the MCP's instructions, `list_fields` and
      `update_task` descriptions.
- [x] Re-run `.local/field-ids-shared-names/probe.py`: 0 of its written-back keys fail.
- [x] Count SQL statements for a project's list and My Tasks of the same tasks, base against
      branch, and record them for the report.
- **Amendment (build, 2026-12-03):** the patch's colour assertion in
      `test_create_field_describes_itself` is held for P2, whose work it checks, so P1's gate
      grades P1 alone. P1's phrases keep the earlier pins ("a field's id or its name",
      "get_task's field_ids", "(`GET /tasks/{id}`") that `test_update_task_describes_fields`
      reads; two gate runs went red on those pins before the prose kept them.
- **Verify:** the frontmatter `verify:`.
- **Touches:** `src/cairn/db/fields.py`, `src/cairn/web/api/shape.py`,
  `src/cairn/web/api/write.py`, `src/cairn/web/mcp.py` (text only), `docs/api.md`,
  `docs/mcp.md`, `tests/test_field_tools.py`.

## Phase P2 — The tool list offers null for an option's colour
**Satisfies:** R6, R7 · **Depends on:** P1
**Goal:** `create_field`'s option `colour` schema lists the twelve colours and null, and says
null takes the next colour; the full gate is green.

- [x] `cairn.web.mcp.Option.colour` / `Colour`: `str | None`, the enum with null, the
      description; `docs/mcp.md` where it describes an option's colour.
- [x] `test_create_field_describes_itself`: the patch's colour assertion (held from P1) applied
      and green.
- [x] Deferral ledger: walk P1 and P2's bodies and commit messages for deferral phrases; each
      has an `issues/` seed and ROADMAP entry, or there are none.
- **Ledger (build, 2026-12-03):** no deferral phrase in either phase's body or commit; no seed
      filed. `docs/api.md` also says an option's `null` colour takes the next one, as
      `docs/mcp.md` does.
- **Verify:** the frontmatter `verify:` (the profile's full verify, the smoke under the shared
  lock), with the spec-id scan.
- **Touches:** `src/cairn/web/mcp.py`, `docs/mcp.md`, `tests/test_field_tools.py`.

## Phase R1 — Review 1: a literal name beats a parsed #<id>
**Satisfies:** R4, R5 · **Depends on:** P2
**Goal:** review cycle 1's F1 and F2 (`REVIEW.md`), fixed by the foreman's ruling of 2026-12-03:
one precedence rule, a literal name always beats a parsed `#<id>` suffix, in the write and in
`docs/api.md`; keys long only against what a read shows.

- [x] Merge `origin/main` (53e6290) first, signed.
- [x] Regression tests, red on de74cf1's source on both surfaces
      (`.local/field-ids-shared-names/build/r1-red-on-de74cf1.log`): a shared name that reads
      as another field's `Name #<id>` is refused (F1); a name like a unique field's
      `Name #<id>` keeps its name and writes its field (F2); a key read before the task gains a
      home writes the same field after (F2, visibility). Pins, green on both: a field named with
      its own id keeps its name (M3); an archived field is in no read (M8); names like shown
      keys are keyed in turn (the fixed point).
- [x] `shape.field_keys`: long when shared, digits naming another visible field's id, or equal
      to a long key the map shows; a least fixed point in a four-line loop.
- [x] `write._field_for`: integer id, a shown key, a literal name (shared: refused naming
      keys), and only then a name-checked `Name #<id>`; the module docstring.
- [x] `docs/api.md`: the key rule and the write's order, with the precedence rule once.
- [x] Mutants (`.local/field-ids-shared-names/build/mutants-r1.log`): 11 killed, 1
      equivalent (a lone literal name at step 3 is always reached earlier, by the id path or
      the map).
- [x] The reviewer's sweep (92 tests) green, and `compare.py` re-run: every changed write is a
      key R1 makes a shared name's `Name #<id>` (`build/r1-compare-classified.txt`).
- **Verify:** the frontmatter `verify:` (the profile's full verify, the smoke alone under the
  shared lock), with the spec-id scan.
- **Touches:** `src/cairn/web/api/shape.py`, `src/cairn/web/api/write.py`, `docs/api.md`,
  `tests/test_field_tools.py`.

---

## How `code-build` drives this

1. `next_phase.py` prints the next actionable phase (statuses are authoritative; the
   `current_phase` pointer is reconciled against them).
2. Pre-flight: the cycle worktree is clean, on `branch`, and `base` is reachable.
3. Execute every `[ ]` in the phase (consult `PLAN.md` for detail).
4. Run the phase's `verify:` command — never advance on a checkbox alone.
5. Amend this file freely if reality diverges (regenerate frontmatter with `set_phase.py`; note
   the amendment in the commit body). STOP and escalate only on a **`GOAL.md` contradiction**.
6. Mark the phase `done`, advance `current_phase`, `--touch`; one `[fix]` commit; stop and report.
