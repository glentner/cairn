# GOAL — The suite holds the token exchange to its per-address limit, at any size

> **Origin spec.** The *what* and *why*, the locked contract review grades against.
> The *how* lives in [`PLAN.md`](PLAN.md) and [`TECH.md`](TECH.md), written at the plan step.

- **slug:** token-exchange-key-id-limit-coverage
- **kind:** test
- **appetite:** small

## Problem

`POST /api/v1/auth/token` limits wrong tries per client address only, and § Invariants 4 says
so: API keys are limited by wrong tries per address, and there is no per-key-id limit, so knowing
a key's id can't hold up its owner. The module docstring of `src/cairn/web/api/token.py` says the
same.

The suite pins that with examples, and an example only reaches as far as the tries it sends.
`tests/test_token_limits.py::test_wrong_tries_from_elsewhere_dont_stop_the_right_key` sends ten
wrong tries for one key id from one address, then the right key from another, and expects a
token. A second limit keyed on the key id would fail that test only when sized at or below ten
or so; sized above the per-address limit of twenty, it leaves the whole suite green while
contradicting the invariant. The review of `token-key-id-lockout` (cycle 1, a coverage
observation) confirmed this: such a limit, planted at 21 and counting wrong tries only, passed
the suite.

The gap is pre-existing and is not a defect: the exchange on `main` has no per-key-id limit. What
is missing is a test that would notice one, whatever its size.

## Outcome / vision

The suite is the guard on § Invariants 4 at the token exchange. Whoever touches the exchange or
its limiter later, and adds a limit keyed on anything but the client's address by accident, sees
the suite go red, however large that limit is. The exchange's behaviour does not change.

## Acceptance criteria (the contract)

- **R1** — WHEN wrong tries for one key id have arrived from many other addresses, each staying
  under the per-address limit and more than twenty in all, the exchange SHALL return a token
  (200) to a right exchange for that key id from a fresh address.
- **R2** — IF the exchange would refuse a right exchange from an address that has spent none of
  its own tries, because of wrong tries for the same key id made from other addresses, THEN
  `uv run pytest` SHALL fail, whatever number of such tries the refusal takes, and whether that
  number counts wrong tries only, every try, or only the tries already refused for their address,
  for any such limit kept the way Cairn keeps limits: a `RateLimit`, or state held on a `cairn`
  module or on the app (amended 2026-12-01, see Clarifications). Review checks this by planting
  such a limit, one at a time, at 21, at 1,000 and at 1,000,000, and seeing the suite fail each
  time.
- **R3** — WITH the exchange as it is on `main`, the profile's `verify` SHALL pass.
- **R4** — The cycle SHALL change no file under `src/`; its diff against `main` touches tests,
  `spec/` and the seed's status only.
- **R5** — The tests this cycle adds SHALL together take at most 5 s of `uv run pytest` wall
  time, measured on the build's last commit on the development machine.

## Non-goals (no-gos)

- Any change to the exchange, the limiter (`src/cairn/auth/limits.py`) or any limit's size or
  window.
- `/mcp`: § Invariants 4 holds it to the same rule, but this seed covers the exchange only. A
  matching guard there is a separate seed, if one is wanted.
- Sign-in, doors and the account limit.
- Rewriting or removing the existing example tests in `tests/test_token_limits.py`; they stay as
  they are, and R1–R2 add to them.
- Dropping `RateLimit.blocked()` (`issues/rate-limit-blocked-unused.md`, the same module).
- A guard against a limit keyed on anything else but the client address, such as one count of
  wrong tries across all addresses (Q1). No seed is filed for it.

## Clarifications

- **Q0 (2026-12-01):** The seed arrived `unshaped`; its draft R-IDs were input, not a contract.
  R1 restates its first draft with the scale left to the plan; R2 restates its second as what the
  suite observably does under a planted limit, without naming how the test reaches that; R3–R4
  hold the cycle to tests only. Shaped here, pending sign-off.
- **Q1 (2026-12-01, foreman's ruling at GOAL sign-off):** R2 covers limits keyed on the key id
  only, as the seed's title and the invariant's last clause say (option A). The seed's draft R2
  reached further, to any limit keyed on something other than the client address, such as one
  count of wrong tries across all addresses; that would be a follow-up seed, and none is filed.
  Option (B), widening R2 to every limit not keyed on the address, was not taken.
- **Q2 (2026-12-01, foreman's ruling at GOAL sign-off):** The profile has no test-time baseline,
  and a test that sends many wrong tries could be slow. The tests this cycle adds take at most
  5 s of `uv run pytest` wall time together (option A), written out as R5. It is a per-cycle
  bound for these tests, not a suite budget. Option (B), no bound with review flagging a slow
  test, was not taken.

## Related materials

- Seed: `issues/token-exchange-key-id-limit-coverage.md` (found by `token-key-id-lockout` review
  cycle 1).
- Earlier contract: `spec/token-key-id-lockout/GOAL.md`. Its R3 (another address still gets a
  token while one is refused) and R5 (right exchanges cost nothing) stand; this GOAL adds a guard
  and changes no behaviour.
- § Invariants 4 in `AGENTS.md`: "API keys are limited by wrong tries, per address".
- Source: `src/cairn/web/api/token.py` (the exchange), `src/cairn/auth/limits.py` (`TOKENS`,
  20 wrong tries per 300 s), `tests/test_token_limits.py`.
- `src/cairn/auth/` is a high-blast-radius path; this cycle only reads it.
- In flight elsewhere (sort, groups, team field, subtask rows): this cycle touches none of the
  list page, `mcp.py`'s `list_tasks` or the migrations.

- **Amendment (2026-12-01, ruled by the maintainer after review cycle 1):** R2's "whatever number"
  could be read as "stored anywhere", and no finite test can close that. R2 now covers limits kept
  the way Cairn keeps limits: a `RateLimit`, or state on a `cairn` module or on the app. It covers
  three counting modes: wrong tries, every try, and refused tries. Storage elsewhere (a closure, a
  class attribute, the framework's store, a database table) is out of scope.
