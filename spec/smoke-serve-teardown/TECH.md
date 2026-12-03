---
slug: smoke-serve-teardown
title: A browser smoke step fails only on its own checks
kind: test
appetite: small
status: in_review
branch: test/smoke-serve-teardown
base: main
current_phase: done
last_updated: '2026-12-03'
phases:
- id: P1
  name: A server slow to stop is killed and said, never the step's result
  status: done
  satisfies:
  - R1
  - R2
  - R3
  - R4
  depends_on: []
  parallel: false
  hammerable: false
  hill: uphill
  verify: uv run ruff check . && uv run ruff format --check . && uv run pytest -rs -v tests/test_smoke_serve.py
- id: P2
  name: Focus checks in the browser steps wait for focus
  status: done
  satisfies:
  - R5
  - R6
  - R7
  depends_on:
  - P1
  parallel: false
  hammerable: false
  hill: uphill
  verify: uv run ruff check . && uv run ruff format --check . && uv run python -I spec/smoke-serve-teardown/verify/focus_reads.py && uv run python -I spec/smoke-serve-teardown/verify/late_focus.py tests.browser.palette --port 8975 && uv run python -I spec/smoke-serve-teardown/verify/late_focus.py tests.browser.step10 --port 8976 && uv run python -I spec/smoke-serve-teardown/verify/late_focus.py tests.browser.redraw --port 8977 && uv run pytest && uv run python -m tests.browser.smoke
review:
  last_reviewed_commit: a013f36919dfde55383558c31666f82a993a0f27
  verdict: approved
  blocked_reason: ''
  cycle: 1
---

# TECH.md — A browser smoke step fails only on its own checks

The **context engine and finite-state machine** for building this cycle. The YAML
frontmatter above is the resume ground-truth (read it from the cycle worktree with
`uv run --no-project --with pyyaml python "$KB/bin/factory/next_phase.py" spec/smoke-serve-teardown/TECH.md`); the per-phase
checklists below are the work. `code-build` executes the next actionable phase, runs its
`verify:` command, updates state via
`uv run --no-project --with pyyaml python "$KB/bin/factory/set_phase.py" …`, and makes one atomic code+state commit.

- **Vision / requirements (locked):** [`GOAL.md`](GOAL.md) — R-IDs are the contract.
- **Authoritative design:** [`PLAN.md`](PLAN.md).
- **Backing research:** none (lean path); probes and the adversarial pass are in PLAN § 4.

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
- No spec R, P or Q ids in anything added under `tests/`.

---

## Phase P1 — A server slow to stop is killed and said, never the step's result
**Satisfies:** R1, R2, R3, R4 · **Depends on:** —
**Goal:** `serve` in `tests/browser/step10.py` kills a server that outlives its grace, prints the
kill line and the end of `serve.log` on stderr, and never raises from its `finally`; a pytest
module shows it against a stand-in `cairn` that ignores SIGTERM.

- [x] Write `tests/test_smoke_serve.py` first (PLAN § 2, "The stop's test"): the stand-in on
  `PYTHONPATH`, an OS-assigned port, `grace=0.5`, the four tests. Show it red on the base: the
  stubborn and raising tests against the base's `serve` with `grace` dropped fail with
  `TimeoutExpired` in place of the pass and of the `ValueError`. Evidence under `.local/`.
- [x] `serve` gains `grace: float = 10`; its `finally` waits up to `grace`, then kills, waits,
  flushes stdout and prints the kill line (port, grace, log path) and the last 20 lines of
  `serve.log` to stderr. The docstring says why.
- [x] Fail once: a mutant that drops the kill (or re-raises `TimeoutExpired`) turns the tests red;
  revert to the phase's own copy, not HEAD.
- [x] Time `tests/test_smoke_serve.py` with `--junitxml`; it adds a few seconds at most.
- **Verify:** ruff, then `pytest -rs -v tests/test_smoke_serve.py`: four passed, none skipped.
- **Touches:** `tests/browser/step10.py`, `tests/test_smoke_serve.py`.

## Phase P2 — Focus checks in the browser steps wait for focus
**Satisfies:** R5, R6, R7 · **Depends on:** P1
**Goal:** the eight one-shot focus reads become waiting `expect` checks with the messages PLAN's
table gives; the kept reads stay; the whole `verify`, smoke included, is green.

- [x] Rewrite the eight sites as PLAN § 2's table says, keeping each check's element; the
  messages are the ones `verify/focus_reads.py` keys on: "the box isn't focused", "focus didn't
  return to the quick-add field", "focus didn't return to the row's checkbox", "the box isn't
  focused after All results", "focus left the open drawer", "quick-add didn't focus an add-task
  field", "focus not back on the menu button", "focus didn't follow the renamed row". `focused()`
  keeps only its two `assert not` callers. The gate also bans `expect.set_options` and any
  `timeout=` on these checks.
- [x] Stage the changed files by path, then run `verify/focus_reads.py` (it reads the index).
- [x] Fail once: a mutant that puts back one one-shot read (`palette.py:315`) turns
  `focus_reads.py` and the step-17 late-focus drive red; revert.
- [x] The late-focus drives of steps 17, 10 and 19 on ports 8975–8977 pass.
- [x] The full `pytest`, then the full smoke under the host's shared smoke lock, on the same tree.
- [x] Deferral ledger: walk P1 and P2's bodies and commit bodies for deferral phrases ("defer",
  "follow-up", "later", "not fixed here", "known limitation") and confirm each has an `issues/`
  seed and a `ROADMAP.md` entry.
- **Verify:** ruff; `focus_reads.py`; the three late-focus drives; `pytest`; the smoke.
- **Touches:** `tests/browser/palette.py`, `tests/browser/step10.py`, `tests/browser/redraw.py`.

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
