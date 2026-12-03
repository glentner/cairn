# PLAN — The suite holds `/mcp`'s limit to the numbers its docs state

> **Status:** Draft for review · **Last updated:** 2026-12-02
> **Authoritative technical design.** The *how*. Vision/contract is [`GOAL.md`](GOAL.md);
> the phased executable roadmap is [`TECH.md`](TECH.md). Lean path: no `research/`.

## 1. Summary

`/mcp`'s limit tests move into `tests/test_token_limits.py`, beside the exchange's, and use what
that file already has: `WRONG_TRIES = 20`, `WINDOW = 300`, two real addresses through a trusted
proxy, and the stand-in clock. One new test drives `/mcp`'s window. The cross tests there stop
reading `limits.MCP.attempts`. Nothing under `src/` changes. One phase.

## 2. Design

Both doors take an API key and state the same numbers (`docs/api.md` 23–25, `docs/mcp.md`
22–25), so one file holds both doors' limit tests, with one copy of the numbers.

**`tests/test_token_limits.py`** (the file's settings already trust any proxy):

- Module docstring: say it holds the exchange's and `/mcp`'s limits, and that the numbers are
  never read back from `limits.TOKENS` or `limits.MCP`.
- A new section, "`/mcp`'s limit, by the same numbers", before the cross tests, with two small
  helpers in the shape of `miss`/`stopped`: `mcp_miss(client, key, address)` sends a wrong
  secret through `initialize(client, bearer(…))` and asserts `401` with `NO_MATCH`;
  `mcp_stopped(client, key, address)` sends the right key and returns whether it got `429`
  (asserting `SLOW_DOWN`), else asserts `200`. Three tests:
  1. *twenty wrong keys stop that address only* (R1): `WRONG_TRIES` misses from `B`, each a
     `401`; then `B` is stopped with the right key, and `A` is not.
  2. *right keys cost nothing* (R2): `WRONG_TRIES + 5` right keys at `/mcp` from `A`, each `200`,
     and as many right exchanges from `A` (carried over from `test_mcp.py`'s test); then
     `WRONG_TRIES` misses from `A` are all `401`, and only then is `A` stopped.
  3. *the stop holds through five minutes and lifts just after* (R3): `WRONG_TRIES` misses from
     `B` at t = 0; stopped at `WINDOW`, not stopped at `WINDOW + 0.001`. The `clock` fixture
     already patches `limits.time`, which `/mcp`'s `limits.MCP` uses.
- `test_a_burst_of_wrong_keys_cant_slip_past_the_limit` moves here from `test_mcp.py` as
  `test_a_burst_of_wrong_keys_at_mcp_cant_slip_past_the_limit`, counting against `WRONG_TRIES`
  and taking the `key` fixture instead of `key_for(…)`. Otherwise unchanged.
- The two cross tests' `range(limits.MCP.attempts)` become `range(WRONG_TRIES)`.

**`tests/test_mcp.py`**: `test_failed_keys_are_rate_limited_per_address_only` and the burst
test are removed (replaced by the above), and so is the now-unused `from cairn.auth import
limits`. `initialize` stays where it is; `test_token_limits.py` already imports it.

### Design fit

- **Seam:** `tests/test_token_limits.py`'s literals, addresses (`A`, `B`), `Clock` and
  `miss`/`stopped` pattern.
- **Adds:** nothing new to hold: `/mcp`'s tests read like the exchange's, two helpers mirror two
  existing ones.
- **Cost:** 0 production lines. Tests roughly +55 / −50 (two tests move, one is new).
- **Case analyses:** none grown.
- **Deleted:** the `limits.MCP.reset()` stand-in for a second address, and every test read of
  `limits.MCP.attempts`.

### Requirement → design map

| R-ID | Design element(s) that satisfy it |
|------|-----------------------------------|
| R1   | test 1: twenty `401`s from `B`, then `429` + `SLOW_DOWN` with the right key at `B`, `200` at `A` |
| R2   | test 2: `WRONG_TRIES + 5` right keys (and right exchanges) at `A` cost nothing; twenty misses still heard |
| R3   | test 3: on the stand-in clock, stopped at `WINDOW`, heard at `WINDOW + 0.001` |
| R4   | literals `WRONG_TRIES`/`WINDOW` throughout; no `limits.MCP` in `tests/test_mcp.py` or `tests/test_token_limits.py`; two real addresses |
| R5   | test-only diff; plants (below) each turn `uv run pytest` red |

How each R5 plant is caught: attempts 21 → test 1's `B` is heard after twenty misses; window
600 s → test 3's `B` is still stopped at `WINDOW + 0.001`; keyed on the key id → test 1's `A`,
same key, is stopped; keyed on the whole credential → test 1's right key at `B` is a fresh
count and is heard; one count for everyone → test 1's `A` is stopped. (Attempts 19 or a window
under 300 s turn tests 1 and 3 red too.)

## 3. Invariant gate (AGENTS.md constitution check)

Walked before and after the design: § 4 (Auth: API keys limited per address, right key costs
nothing), § 7 (MCP: wrong keys count per address), § 9 (Tests).

- § 4, § 7 — read only. The tests state those invariants with the documented numbers; no file
  under `src/` changes. The high-blast paths (`auth/limits.py`, `web/mcp.py`) are touched only by
  build's temporary plants, reverted and confirmed with `cmp`.
- § 9 — per-test data directory and limit reset come from `conftest.py` as before; addresses are
  documentation ranges (192.0.2.0/24, 198.51.100.0/24); names stay made up.
- Conventions — one copy of the numbers (point to a rule, don't restate it); no R-IDs in code.

### Deviation justifications

| Deviation | Why needed | Simpler alternative rejected because |
|-----------|-----------|--------------------------------------|
| —         | —         | — |

## 4. Rabbit holes (resolved)

- *Where the tests live.* Rewriting them in place in `test_mcp.py` would need its settings to
  trust proxies, a second copy of `WRONG_TRIES`/`WINDOW` and of `Clock`, and an import from
  `test_token_limits.py`, which already imports `initialize` from `test_mcp.py` (a cycle).
  Moving them next to the exchange's tests needs none of that.
- *Does the stand-in clock reach `/mcp`?* Yes: `limits.MCP` is a `RateLimit` in
  `cairn.auth.limits`, whose `time` the fixture patches; `authenticate` calls it in a worker
  thread, which reads the same module global.
- *Adversarial design review (trigger 3).* Considered, not run. The deliverable is test
  assertions, but its green-direction risk is exactly what R5's plants test at build, with each
  plant's red recorded; the foreman's brief asks for no review unless a trigger clearly fires.
  Flagged at the hand-back for the foreman to overrule.

## 5. Risks & open questions

- Test 2's right exchanges spend no `/mcp` tries today by construction (separate limits); kept
  only because `test_mcp.py`'s test checked it and dropping a check is a coverage loss.
- Time: about 75 extra in-process requests; well under a second.

## 6. Verification strategy

P1's `verify:` is the profile's lint plus the two test files, a grep that no `limits.MCP` read
remains in them, and a check that `src/` is unchanged from the merge base. Build then shows each
R5 plant red, reverts it, confirms with `cmp`, and runs the full suite once; the browser smoke
runs once under the foreman's lock to close the profile's `verify` (no file it drives changes).

No gate sees whether the tests read clearly as the docs' numbers; the reviewer reads them.
