---
slug: ci-test-shards
title: Split CI's tests into parallel shards
kind: test
appetite: small
status: in_review
branch: test/ci-test-shards
base: main
current_phase: done
last_updated: '2026-12-03'
phases:
- id: P1
  name: The --shard option, the split and its record
  status: done
  satisfies:
  - R2
  - R4
  - R5
  - R6
  - R7
  depends_on: []
  parallel: false
  hammerable: false
  hill: uphill
  verify: sh spec/ci-test-shards/verify/gate.sh lint unit shards same
- id: P2
  name: The workflow, the partition check and the docs
  status: done
  satisfies:
  - R1
  - R3
  - R8
  - R9
  depends_on:
  - P1
  parallel: false
  hammerable: false
  hill: uphill
  verify: sh spec/ci-test-shards/verify/gate.sh lint unit partition workflow mutants docs
review:
  last_reviewed_commit: fa51633
  verdict: approved
  blocked_reason: ''
  cycle: 1
---

# TECH.md — Split CI's tests into parallel shards

The **context engine and finite-state machine** for building this change. The YAML frontmatter
above is the resume ground truth (read it from the cycle worktree with
`uv run --no-project --with pyyaml python "$KB/bin/factory/next_phase.py" spec/ci-test-shards/TECH.md`);
the per-phase checklists below are the work. `code-build` executes the next actionable phase, runs
its `verify:` command, updates state via
`uv run --no-project --with pyyaml python "$KB/bin/factory/set_phase.py" …`, and makes one atomic
code+state commit.

- **Vision / requirements (locked):** [`GOAL.md`](GOAL.md) — R-IDs are the contract.
- **Authoritative design:** [`PLAN.md`](PLAN.md).
- **Prototype:** [`research/prototype.patch`](research/prototype.patch), against the GOAL commit.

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
- Gate modes are in `verify/gate.sh`'s header. The mutants mode anchors on literal lines of
  `tests/shards.py`, `tests/conftest.py` and `ci.yml` (the prototype's); a mutant that can't be
  planted fails the mode, so a reworded anchor shows at once.

---

## Phase P1 — The --shard option, the split and its record
**Satisfies:** R2, R4, R5, R6, R7 · **Depends on:** —
**Goal:** `uv run pytest --shard I/4` runs shard I of four, every collected test in exactly one of
them; `uv run pytest` alone runs what it ran before.

- [x] Red first: `tests/test_shards.py` (P1's tests) fails on the base with
  `ImportError: cannot import name 'shards' from 'tests'`, and `uv run pytest --shard 1/4` exits 4
  with `unrecognized arguments`; evidence in `.local/ci-test-shards/`.
- [x] `tests/shards.py`: the module docstring (the rule, the record command), `option`,
  `weights`, `split`, `select`; the plugin's `pytest_collection_finish` (the node ids a run
  collects, which the gate's `shards` mode reads), `pytest_runtest_logreport` (skipping
  `pytest.SubtestReport`) and `pytest_sessionfinish` (the record, on a green run); `run_pytest`
  and `record`; a `__main__` that runs `record` (P2 adds the check).
- [x] `tests/shard-times.json`, written by `uv run python -m tests.shards record` on the branch
  after `origin/main` is merged (no junit: subtests would count twice).
- [x] `tests/conftest.py`: `pytest_addoption` (`--shard`, `type=shards.option`) and
  `pytest_collection_modifyitems` (keep the shard's items, report the rest deselected); one line
  in the module docstring pointing at `tests/shards.py`.
- [x] `tests/test_shards.py`: every file in exactly one shard for several N; the shards of a
  made-up collection partition it, a file the record doesn't name included; the mean rule; the
  greedy order; `option` refuses `0/4`, `5/4`, `4`, `1/0`, `a/b`, `1/4/2`, ` 1/4`, `01/4`; pytest
  exits 4 on `--shard 5/4` naming `argument --shard`.
- **Verify:** `sh spec/ci-test-shards/verify/gate.sh lint unit shards same`.
- **Touches:** `tests/shards.py`, `tests/shard-times.json`, `tests/conftest.py`,
  `tests/test_shards.py`.

## Phase P2 — The workflow, the partition check and the docs
**Satisfies:** R1, R3, R8, R9 · **Depends on:** P1
**Goal:** CI runs *Lint* (with the partition check) and *Tests (1/4)* to *Tests (4/4)*; the
check fails on any split that drops, doubles or skips a test; `AGENTS.md` says so.

- [x] `tests/shards.py`: `WORKFLOW`, `JOB`, `matrix`, `collect`, `check`; `__main__` runs the check with no arguments; the docstring names both
  commands and `JOB`.
- [x] `tests/test_shards.py`: the matrix reader accepts `1/4`–`4/4`, `1/1` and `1/2, 2/2`; refuses
  a short, reordered, wrong-N or mixed-N matrix; refuses a tests job with `-k`, `|| true`, a plain
  `uv run pytest`, `continue-on-error`, a step or job `if:`, or an `exclude:`; refuses
  `PYTEST_ADDOPTS` anywhere; wants exactly one `tests` job.
- [x] `.github/workflows/ci.yml`: the `check` job's block replaced in place by `lint` and `tests`
  (PLAN § 2); nothing else in the file changes.
- [x] `AGENTS.md`: the two command lines under `uv run pytest`; the profile's `ci` row; the release
  gate's `uv run python -m tests.shards`; § 9's bullet. The docs mode checks these literal lines:
  `uv run pytest --shard 2/4                               # one of CI's four shards of it`,
  `uv run python -m tests.shards                           # check CI's shards run every test once`,
  `*Lint*, *Tests (1/4)* to *Tests (4/4)*, *Browser smoke (§5)* and *Container image* jobs`,
  `    - uv run python -m tests.shards`, and
  `- **CI runs every test exactly once,** in four parallel shards of whole test files`; and that
  `*Lint and tests*` is gone.
- [x] R8 is read on the PR's own CI run, by the foreman: each *Tests (I/4)* job under 5 minutes,
  the run under 15 from creation to its last job. Not a local gate; the hand-back gives the
  estimate.
- [x] Deferral ledger: walk P1 and P2 for "later", "follow-up", "not fixed here", "known
  limitation", "defer"; each needs an `issues/` seed and a `ROADMAP.md` entry.
- **Verify:** `sh spec/ci-test-shards/verify/gate.sh lint unit partition workflow mutants docs`.
- **Touches:** `tests/shards.py`, `tests/test_shards.py`, `.github/workflows/ci.yml`, `AGENTS.md`.

---

## How `code-build` drives this

1. `next_phase.py` prints the next actionable phase (statuses are authoritative; the
   `current_phase` pointer is reconciled against them).
2. Pre-flight: the cycle worktree is clean, on `branch`, and `base` is reachable.
3. Execute every `[ ]` in the phase (consult `PLAN.md` for detail).
4. Run the phase's `verify:` command — never advance on a checkbox alone.
5. Amend this file freely if reality diverges (regenerate frontmatter with `set_phase.py`; note the
   amendment in the commit body). STOP and escalate only on a **`GOAL.md` contradiction**.
6. Mark the phase `done`, advance `current_phase`, `--touch`; one `[{category}]` commit; stop and report.
