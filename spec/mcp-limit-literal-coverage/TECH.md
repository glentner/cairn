---
slug: mcp-limit-literal-coverage
title: The suite holds /mcp's limit to the numbers its docs state
kind: test
appetite: small
status: in_review
branch: test/mcp-limit-literal-coverage
base: main
current_phase: done
last_updated: '2026-12-02'
phases:
- id: P1
  name: /mcp's limit tests by the documented numbers
  status: done
  satisfies:
  - R1
  - R2
  - R3
  - R4
  - R5
  depends_on: []
  parallel: true
  hammerable: false
  hill: downhill
  verify: uv run ruff check . && uv run ruff format --check . && uv run pytest -q tests/test_token_limits.py tests/test_mcp.py && ! grep -n 'limits\.MCP' tests/test_mcp.py tests/test_token_limits.py && git diff --quiet origin/main...HEAD -- src/ && git diff --quiet HEAD -- src/
review:
  last_reviewed_commit: 3f2a9eed06400956fe08bb502d1937aeb474b209
  verdict: approved
  blocked_reason: ''
  cycle: 2
---

# TECH.md — The suite holds /mcp's limit to the numbers its docs state

The **context engine and finite-state machine** for building this cycle. The YAML frontmatter
above is the resume ground-truth (read it from the cycle worktree with
`uv run --no-project --with pyyaml python "$KB/bin/factory/next_phase.py" spec/mcp-limit-literal-coverage/TECH.md`);
the per-phase checklist below is the work. `code-build` executes the next actionable phase, runs
its `verify:` command, updates state via
`uv run --no-project --with pyyaml python "$KB/bin/factory/set_phase.py" …`, and makes one atomic
code+state commit.

- **Vision / requirements (locked):** [`GOAL.md`](GOAL.md) — R-IDs are the contract.
- **Authoritative design:** [`PLAN.md`](PLAN.md).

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

---

## Phase P1 — /mcp's limit tests by the documented numbers
**Satisfies:** R1, R2, R3, R4, R5 · **Depends on:** —
**Goal:** `/mcp`'s limit is tested with twenty and five minutes written out and two real
addresses, in `tests/test_token_limits.py`, and no test reads `limits.MCP`.

- [x] `tests/test_token_limits.py`: module docstring covers `/mcp` and `limits.MCP`; add
      `mcp_miss` and `mcp_stopped` and the three tests of PLAN § 2 (R1, R2, R3) in a section
      before the cross tests.
- [x] Move the burst test from `tests/test_mcp.py`, counting against `WRONG_TRIES`; replace the
      cross tests' `limits.MCP.attempts` with `WRONG_TRIES`.
- [x] `tests/test_mcp.py`: remove `test_failed_keys_are_rate_limited_per_address_only`, the
      burst test and the unused `limits` import.
- [x] R5 plants, each alone, each shown red with `uv run pytest -q tests/test_token_limits.py`,
      reverted and confirmed with `cmp` against a saved copy: `MCP` attempts 21; `MCP` window
      600; `/mcp`'s limit keyed on the key id; on the whole credential; on one constant. Record
      the failing test names in the build report.
- [x] Full `uv run pytest` once; the browser smoke once under the foreman's lock.
- [x] Deferral ledger: walk this phase for "deferred", "follow-up", "known limitation"; each has
      an `issues/` file and a `ROADMAP.md` entry, or there are none.
- **Verify:** the `verify:` above: lint, the two test files, no `limits.MCP` read in them, and no
  change under `src/` committed or in the working tree. Stage by path (code-build Step 6).
- **Touches:** `tests/test_token_limits.py`, `tests/test_mcp.py`.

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
