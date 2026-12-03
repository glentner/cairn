# GOAL — The suite holds `/mcp`'s limit to the numbers its docs state

> **Origin spec.** The *what* and *why*, the locked contract review grades against.
> The *how* lives in [`PLAN.md`](PLAN.md) and [`TECH.md`](TECH.md), written at the plan step.

- **slug:** mcp-limit-literal-coverage
- **kind:** test
- **appetite:** small

## Problem

`docs/mcp.md` (lines 22–25) says twenty wrong keys from one address within five minutes get that
address a `429`, and only wrong keys count, per address: the right key costs nothing, though from
an address at its limit it waits too. § Invariants 4 and 7 say the same.

The suite checks `/mcp`'s limit only against the limiter's own settings. In `tests/test_mcp.py`,
`test_failed_keys_are_rate_limited_per_address_only` and
`test_a_burst_of_wrong_keys_cant_slip_past_the_limit` size their loops by `limits.MCP.attempts`,
and the first stands in for "another address" with `limits.MCP.reset()`. The two cross tests at
the end of `tests/test_token_limits.py`'s exchange-versus-`/mcp` block do the same. Nothing drives
`/mcp`'s window. So a change to `MCP`'s twenty or its five minutes, or a limit keyed on something
other than the client's address, leaves the suite green. A test that asks the code what to expect
agrees with whatever the code does.

The token exchange's tests already write the numbers out (`WRONG_TRIES = 20`, `WINDOW = 300`),
send two real addresses through a trusted proxy's `X-Forwarded-For`, and drive the window with a
stand-in clock. `/mcp`'s don't. Pre-existing on `main` (0c56a04); not a defect, since `/mcp`
behaves as documented today. What is missing is a test that would notice if it stopped.

## Outcome / vision

The suite fails whenever `/mcp` would count wrong keys differently from what `docs/mcp.md` says.
The guard costs a few test lines in the pattern the exchange's tests already use; a reader sees
the documented numbers written in the test, not read back from the code. `/mcp`'s behaviour does
not change.

## Acceptance criteria (the contract)

- **R1** — WHEN twenty wrong keys reach `/mcp` from one address, each SHALL get `401`, and the
  next request from that address SHALL get `429` with the documented body, even with the right
  key; the right key from a second address, sent through a trusted proxy's forwarded header,
  SHALL get `200`.
- **R2** — WHEN more than twenty requests with the right key reach `/mcp` from one address, each
  SHALL get `200`, and that address SHALL still have all twenty wrong keys before it is refused.
- **R3** — WHILE twenty wrong keys from one address are at most five minutes old, `/mcp` SHALL
  refuse that address, and SHALL hear it again once the oldest is more than five minutes old;
  the test drives this with a stand-in clock and checks both sides of the edge.
- **R4** — The tests that hold `/mcp`'s limit SHALL write twenty and five minutes out as
  literals and send real addresses: none reads `limits.MCP`'s attempts or window, and none
  stands in for a second address with `limits.MCP.reset()`.
- **R5** — The cycle SHALL change no file under `src/`. With `/mcp` as it is on `main`, the
  profile's `verify` SHALL pass; with `MCP`'s attempts planted at 21, or its window at 600 s, or
  `/mcp`'s limit keyed on anything but the client's address (the key id, the whole credential,
  or one count for everyone), `uv run pytest` SHALL fail, each plant tried alone.

## Non-goals (no-gos)

- Any change to `/mcp`, the limiter (`src/cairn/auth/limits.py`), or any limit's size or window.
- A new test harness. The exchange's pattern (literals, two addresses, the stand-in clock) is
  reused.
- A guard against a per-key-id limit at `/mcp` at any size, the counterpart of
  `token-exchange-key-id-limit-coverage`'s R2; R5's plants are at the documented size only.
- The token exchange's own tests, sign-in, doors and the account limit.
- `docs/mcp.md`'s wording. If the plan finds the docs and the code disagree, that is a seed.

## Clarifications

- **Q0 (2026-12-02):** The seed arrived `unshaped`; its draft R-IDs were input. R1 and R3 restate
  them as observable behaviour, R2 adds the docs' "only wrong keys count", R4 keeps the seed's
  "never reading them from `limits.MCP`", and R5 is the mutation check the seed's Problem names
  (twenty, the window, the key) plus the tests-only scope. Shaped under the foreman's
  pre-ruled gates, per decision 2026-12-02 (design for human understanding): one phase, the
  exchange's pattern reused.

## Related materials

- Seed: `issues/mcp-limit-literal-coverage.md`
- Docs: `docs/mcp.md` lines 22–25; `docs/api.md` lines 23–25 (the exchange's matching numbers)
- Tests: `tests/test_mcp.py` (`initialize`, the two limit tests); `tests/test_token_limits.py`
  (`WRONG_TRIES`, `WINDOW`, `Clock`, the `/mcp` cross tests)
- Code (read only): `src/cairn/web/mcp.py` `authenticate`; `src/cairn/auth/limits.py` `MCP`
- Prior art: `spec/token-exchange-key-id-limit-coverage/`; found by `spec/rate-limit-blocked-unused/`
