# REVIEW — Drop the limiter's unused `blocked()`

> Adversarial QA by `code-review`, run in an isolated, clean context (a subagent), graded against
> [`GOAL.md`](GOAL.md) and `AGENTS.md` § Invariants only. Every finding cites an executed command.

- **Reviewed commit:** 624c7b2  ·  **Base:** main (fe476d5)  ·  **Date:** 2026-12-01
- **Verdict:** changes-requested
- **Cycle:** 1 of ≤3

## Verification run

The evidence is in the worktree's gitignored `.local/review1/`.

- **Gate:** ruff check, ruff format and pytest exit 0 (619 tests). The new file passes 6 of 7 on
  base code; only the surface test fails, as intended.
- **HTTP parity.** All five limiters were driven over real HTTP on base and HEAD: 49 probe series.
  Status and body match everywhere, with the random JWT masked. Thresholds, windows and keys
  match, and readmission comes at about 300.1 s on both.
- **Code.** With docstrings stripped, HEAD's `limits.py` syntax tree equals the base's minus
  `blocked()`.
- **Mutants.** 34 mutants: 28 killed, 6 survived.
  - Five are on `/mcp`. They are seeded: the GOAL's non-goal applies, and
    `issues/mcp-limit-literal-coverage.md` covers them.
  - One is `allow()` without its lock. That code predates the diff and the diff leaves it
    unchanged.

## Requirement → evidence

| R-ID | Status |
|------|--------|
| R1 | ✅ `blocked` is gone everywhere; every remaining method has a caller |
| R2 | ✅ every claim the diff adds matches the HTTP drive |
| R3 | ✅ HTTP parity and syntax-tree equality |
| R4 | ✅ the test suite is green, only additions under `tests/`, no new skips |

## Findings

### [LOW/CONFIRMED] F1: the new test module's docstring overstates its provenance

- **Where:** `tests/test_form_limits.py:3-6`.
- **What's wrong:** the docstring says `/mcp`'s limit is pinned in `test_mcp.py`. Five `/mcp`
  mutants survive the full suite, so it isn't. The docstring also says the numbers are written
  "as the docs state them", but `docs/` states only the per-account ten.
- **Routing:** make the docstring say what is true:
  - this file pins the sign-in, per-account and door limits;
  - `/mcp`'s literals are not yet pinned (`issues/mcp-limit-literal-coverage.md`);
  - the numbers come from the limiter's documented values, as written in `limits.py`'s comment
    and, for the per-account ten, in `docs/deploy.md`.

## Observations (not findings)

The unlocked-`allow()` survivor predates this diff and has no seed. File one,
`issues/rate-limit-lock-unpinned.md`, with its ROADMAP entry, in the remediation commit.

## Human-gate triggers

None. F1 cites a test docstring.

## Review cycle 2 — approved (2026-12-01)

- **Reviewed commit:** 86bd7d7 · **Mode:** a foreman verification scoped to F1, under the
  maintainer's instruction to pace for session limits. The remediation changes no code:
  `git diff 624c7b2 86bd7d7 -- src` is empty. It changes only `tests/test_form_limits.py`'s module
  docstring, plus a new seed with its ROADMAP entry. So the cycle-1 evidence (HTTP parity,
  syntax-tree equality, the mutant sweep) still holds unchanged.
- **F1 is closed.** The docstring now claims only what the file pins, and points `/mcp`'s numbers
  to `issues/mcp-limit-literal-coverage.md`.
- **The observation is filed:** `issues/rate-limit-lock-unpinned.md`.
- **Gate:** the builder's run on 86bd7d7 exited 0, with 619 tests, the smoke at 13 of 13, and all
  five `limiter-unchanged.py` modes ok.
