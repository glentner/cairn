# 00 — Digest

Two briefs, run because `src/cairn/auth/` is a high-blast-radius path (code-plan trigger 2),
sized to the small appetite.

## Decisions

1. **Only `blocked()` goes** (GOAL Q1). `reset()` and `__len__` stay: `tests/conftest.py`
   and the sweep tests call them.
2. **R3 is pinned twice.** A structural gate finds `limits.py`'s code (its syntax tree,
   docstrings dropped) identical to the base's minus `blocked()`, and every other `src/` file
   unchanged: that holds all five limiters at once. Behaviour pins cover what the suite left
   loose ([01](01-limiter-pins.md)): sign-in per address (pinned only together with the account
   limit), doors (no limit test at all), and every form limit's window and refusal words. They go
   in one new module with the numbers written out, so no existing test is edited (R4).
3. **The token exchange needs no new pin:** `tests/test_token_limits.py` already writes out
   twenty and 300 s and uses two real addresses.
4. **`/mcp` gets no new test** (GOAL non-goal). Its suite pins read `limits.MCP.attempts`, so the
   cycle relies on the structural gate for it, and the literal gap is seeded as
   `issues/mcp-limit-literal-coverage.md`: the seed the non-goal names covers only the exchange.
5. **Words** ([02](02-wording-audit.md)): every passage that says how the exchange or `/mcp`
   counts tries states all four of R2's clauses. Brief 02 offered pointing from `deploy.md` and
   `architecture.md` instead; rejected in favour of R2's literal reading (PLAN § 3, the deviation
   row). `docs/mcp.md`'s "never slowed" and `docs/deploy.md`'s "API tokens" are corrected.

## Contradictions resolved

- Brief 02's "point, don't restate" recommendation against R2's "every passage": restate, one
  sentence each (decision 5).
- Brief 01 left adding form-limit pins as a scope call; the non-goal bars new tests only for the
  exchange and `/mcp`, and the foreman's brief asks for a pin per limiter, so they are added.

## Questions checkpoint

No question about how an R-ID reads stops the plan. One mismatch is noted for the sign-off: the
non-goal sends `/mcp` limit coverage to a seed that doesn't cover `/mcp` (decision 4).
