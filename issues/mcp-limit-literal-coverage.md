---
status: adopted:mcp-limit-literal-coverage
kind: test
appetite: small
lane: public
---

# Pin `/mcp`'s limit by its stated numbers

> **Candidate, not a contract.** `code cairn feature` promotes it into `spec/{slug}/GOAL.md`,
> where appetite, non-goals and R-IDs are negotiated. Body sections mirror the GOAL template so
> promotion is a move-and-fill.

## Problem

`docs/mcp.md` says twenty wrong keys from one address within five minutes get that address a
`429`, and only wrong keys count. The suite checks `/mcp`'s limit only against the limiter's own
settings: `tests/test_mcp.py` (`test_failed_keys_are_rate_limited_per_address_only`,
`test_a_burst_of_wrong_keys_cant_slip_past_the_limit`) and the two cross tests in
`tests/test_token_limits.py` size their loops by `limits.MCP.attempts`, and "another address"
in `test_mcp.py` is stood in for by `limits.MCP.reset()`. So a change to `MCP`'s twenty, or to
its window, or a limit keyed on something other than the address, would leave the suite green.
The token exchange's tests write the numbers out (`WRONG_TRIES = 20`, `WINDOW = 300`) and send
two real addresses; `/mcp`'s don't.

## Why it was deferred

Found while planning `rate-limit-blocked-unused`, whose GOAL rules out new tests of `/mcp`'s
limits. That cycle holds `/mcp`'s behaviour by a structural gate instead (`limits.py`'s code is
unchanged from its base apart from the removed method), which proves nothing changed in that
cycle but doesn't guard later ones. Pre-existing on `main`: no test there pins these numbers.

## Outcome / vision

The suite fails whenever `/mcp` would count tries differently from what `docs/mcp.md` says.

## Sketch of the acceptance criteria

- **R1** — WHEN twenty wrong keys arrive at `/mcp` from one address within five minutes, the
  next request from that address SHALL get `429` with the documented body, and a request from a
  second real address (sent through a trusted proxy's forwarded header) SHALL not; the test
  writes twenty and five minutes out, never reading them from `limits.MCP`.
- **R2** — The refusal SHALL hold at exactly five minutes after the oldest wrong key and lift
  just after, driven by a stand-in clock as in `tests/test_token_limits.py`.

## Notes

- Related: `spec/token-exchange-key-id-limit-coverage/` (the exchange's per-key-id case);
  `spec/rate-limit-blocked-unused/` (where this was found).
- § Invariants 4 and 7 govern; the seed adds tests only.
- Found by: `rate-limit-blocked-unused` plan, research brief 01 (2026-12-01).
