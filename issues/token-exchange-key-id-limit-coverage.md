---
status: adopted:token-exchange-key-id-limit-coverage
kind: test
appetite: small
lane: public
---

# Pin that the token exchange has no per-key-id limit, at any size

> **Candidate, not a contract.** `code cairn feature` promotes it into `spec/{slug}/GOAL.md`,
> where appetite, non-goals and R-IDs are negotiated. Body sections mirror the GOAL template so
> promotion is a move-and-fill.

## Problem

The token exchange (`src/cairn/web/api/token.py`) limits wrong tries per client address only,
and § Invariants 4 says so: "there is no per-key-id limit". The suite pins that with examples:
`tests/test_token_limits.py::test_wrong_tries_from_elsewhere_dont_stop_the_right_key` sends ten
wrong tries for one key id from one address, then the right key from another, and expects a
token. That catches a second, per-key-id limit only when it is sized at or below the number of
wrong tries the test sends. One sized above the per-address limit of twenty would leave the
whole suite green while contradicting the invariant.

The review of `token-key-id-lockout` (cycle 1, a coverage observation) planted such a limit at
21, counting wrong tries only, and the suite passed. The code at that review has no such limit;
it was also checked over HTTP from many addresses.

## Why it was deferred

Not a defect: the exchange has no per-key-id limit. A test that rules one out at any size has a
different shape from the example tests that cycle added (it reasons about which limits the
exchange consults, or drives wrong tries from many addresses), so it was kept out of that
cycle's small appetite. The gap is pre-existing: the suite on `main` didn't pin it either.

## Outcome / vision

The suite fails whenever the exchange would refuse a right key because of wrong tries for its
id made from other addresses, whatever their number.

## Sketch of the acceptance criteria

- **R1** — WHEN wrong tries for one key id arrive from other addresses, well past twenty in
  all, the exchange SHALL still return a token (200) to a right exchange from a fresh address.
- **R2** — The suite SHALL fail if the exchange consults any limit keyed on something other than
  the client address.

## Notes

- Related: `issues/rate-limit-blocked-unused.md` (the same module, a tidy-up).
- § Invariants 4 governs; `src/cairn/auth/` is a high-blast-radius path, though this seed only
  adds tests.
- Found by: `token-key-id-lockout` review cycle 1, filed by its remediation build (2026-12-01).
