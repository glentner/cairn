---
slug: test-app-logging-capsys
title: A test that starts the app or runs cairn leaves no trace on the tests after it
kind: test
appetite: small
status: in_review
branch: test/test-app-logging-capsys
base: main
current_phase: done
last_updated: '2026-12-03'
phases:
- id: P1
  name: Fixtures and the isolation tests
  status: done
  satisfies:
  - R1
  - R2
  - R3
  - R4
  - R6
  depends_on: []
  parallel: false
  hammerable: false
  hill: uphill
  verify: sh spec/test-app-logging-capsys/verify/gate.sh p1
- id: P2
  name: Workarounds gone, suite time, full suite
  status: done
  satisfies:
  - R5
  - R7
  - R8
  depends_on:
  - P1
  parallel: false
  hammerable: false
  hill: uphill
  verify: sh spec/test-app-logging-capsys/verify/gate.sh p2
review:
  last_reviewed_commit: 316b58589ab5c02ea79609684b2fbf2f38c11043
  verdict: approved
  blocked_reason: ''
  cycle: 1
---

# TECH.md — A test that starts the app or runs cairn leaves no trace on the tests after it

The **context engine and finite-state machine** for building this change. The YAML frontmatter
above is the resume ground truth (read it from the cycle worktree with
`uv run --no-project --with pyyaml python "$KB/bin/factory/next_phase.py" spec/test-app-logging-capsys/TECH.md`);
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
- The gate's `git grep` reads the index: stage the phase's files by path before running it
  (code-build Step 6 for staging).

---

## Phase P1 — Fixtures and the isolation tests
**Satisfies:** R1, R2, R3, R4, R6 · **Depends on:** —
**Goal:** the suite's apps leave the root logger to pytest and each test has its own cmdkit error
map; `tests/test_isolation.py` shows it, red on base.

- [x] Write `tests/test_isolation.py` (PLAN § 2, tests 1–6) first; run it against base's
  `conftest.py` and keep the log under `.local/test-app-logging-capsys/`: tests 1, 3, 4 and 6 fail
  (the `litestar` logger carrying its own handler, a closed stream, `caplog.text` empty, the error
  map carrying Cairn's four errors); run alone, the two "after" checks fail.
- [x] Add `LogsThroughPytest`, `_app_logs_through_pytest` (session) and
  `_cmdkit_error_map_per_test` to `tests/conftest.py`, with the module docstring's two sentences.
  The session fixture's docstring names `litestar.app.LoggingConfig`, why it is patched, and what
  fails if an upgrade moves it (the gate greps for the name).
- [x] See the guard fail once: drop the `loggers` field, patch a name Litestar doesn't build
  from, and patch a name that doesn't exist; each turns `tests/test_isolation.py` red. Restore,
  `cmp`.
- [x] Nothing under `src/` changes.
- [ ] For a human (review): the fixtures are short and read at a glance (ruling Q1, condition 2).
- **Verify:** `sh spec/test-app-logging-capsys/verify/gate.sh p1`: ruff; `src/` untouched against
  the base (the gate refuses a base equal to HEAD); `tests/conftest.py` contains
  `litestar.app.LoggingConfig` and `setattr(litestar.app, "LoggingConfig"`; `tests/test_bucket.py` then
  `tests/test_isolation.py`, junit `failures="0"` and `errors="0"`.
- **Touches:** `tests/conftest.py`, `tests/test_isolation.py`.

## Phase P2 — Workarounds gone, suite time, full suite
**Satisfies:** R5, R7, R8 · **Depends on:** P1
**Goal:** no test outside `conftest.py` handles this state itself; `AGENTS.md` states the suite's
time; the full suite passes.

- [x] `tests/test_bucket.py`: drop the `cairn()` helper's `basicConfig` stub, its
  `Application.exceptions` copy and their comment, and the now-unused `Application` import; drop
  the "No capsys here" comment; drop the hand-attached `caplog` handler, its removal and its
  comment in `test_secret_appears_nowhere_after_failed_copies`. Its assertions stay as they are.
- [x] Show the bucket test leans on the fixtures: with base's `conftest.py`,
  `test_secret_appears_nowhere_after_failed_copies` fails with `caplog.text` empty. Restore, `cmp`.
- [x] `AGENTS.md` Commands: `uv run pytest` line reads `# the suite (~3½ min)`.
- [x] Run the browser smoke once under the foreman's smoke lock, on this tree.
- [x] Measure: the fixture's cost on 1,000 empty tests, and the full suite's median of three on
  base and on this tree, back to back; report both in the hand-back (ruling Q3). No figure is
  committed.
- [x] Deferral ledger: walk P1 and P2's bodies and commit messages for deferral wording; each needs
  an `issues/` seed and a `ROADMAP.md` entry. None is expected.
- **Verify:** `sh spec/test-app-logging-capsys/verify/gate.sh p2`: P1's static checks;
  `git grep --untracked` in `tests/` outside `conftest.py` and `test_isolation.py` finds none of
  `Application.exceptions`, `exceptions"`, `.handlers`, `"handlers"`, `dictConfig`,
  `basicConfig`, `LoggingConfig`, `caplog.handler`, `addHandler`, `removeHandler`, `No capsys
  here`; `AGENTS.md` has `uv run pytest … # the suite (~3½ min)` and no `~30 s`; the full suite,
  junit `failures="0"` and `errors="0"`.
- **Touches:** `tests/test_bucket.py`, `AGENTS.md`.

---

## How `code-build` drives this

1. `next_phase.py` prints the next actionable phase (statuses are authoritative; the
   `current_phase` pointer is reconciled against them).
2. Pre-flight: the cycle worktree is clean, on `branch`, and `base` is reachable.
3. Execute every `[ ]` in the phase (consult `PLAN.md` for detail).
4. Run the phase's `verify:` command — never advance on a checkbox alone.
5. Amend this file freely if reality diverges (regenerate frontmatter with `set_phase.py`; note the
   amendment in the commit body). STOP and escalate only on a **`GOAL.md` contradiction**.
6. Mark the phase `done`, advance `current_phase`, `--touch`; one `[test]` commit; stop and report.
