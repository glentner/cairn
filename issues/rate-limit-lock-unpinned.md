---
status: declined
kind: test
appetite: small
lane: public
---

# Pin that the limiter counts each key's tries under one lock

> **Candidate, not a contract.** `code cairn feature` promotes it into `spec/{slug}/GOAL.md`,
> where appetite, non-goals and R-IDs are negotiated. Body sections mirror the GOAL template so
> promotion is a move-and-fill.

## Declined (2026-12-02)

Test-only hardening against a fault built for the purpose. `allow()` checks and records each try
under its lock, which is correct, and nothing in view takes that lock away. The maintainer agreed
to decline it on 2026-12-02. Kept as the record that the question was asked; a change to how the
limiter locks reopens it.

## Problem

`RateLimit.allow()` in `src/cairn/auth/limits.py` checks how many tries a key has had in the
window and then appends the new one, both inside `with self._lock:`. Nothing in the suite
depends on that lock. Replace it with a fresh lock per call (`with threading.Lock():`), which
excludes nothing, and the whole suite still passes: the burst tests in `tests/test_mcp.py` and
`tests/test_token_limits.py` send their concurrent tries and still see the right count, because
the check and the append are rarely pre-empted between each other.

Without the lock, a thread pre-empted between the length check and the append would let a second
thread pass the same check, and the limit would admit one try past its number. Today's code is
correct; the gap is that the suite wouldn't notice if the lock were lost. This is hardening, not
a reported defect.

## Why it was deferred

Found by the review of `rate-limit-blocked-unused`, whose mutant sweep found this survivor. That
cycle only removes an unused method; `allow()` and its lock are unchanged, and its GOAL adds no
tests beyond the forms' limits. Pre-existing on `main`.

## Outcome / vision

The suite fails if `allow()`'s check and append stop being atomic per limiter.

## Sketch of the acceptance criteria

- **R1** — WHEN `allow()`'s lock no longer excludes concurrent callers, at least one test SHALL
  fail, reliably rather than by chance of scheduling (for example by widening the gap between
  the check and the append in the test, or by asserting the lock is held across both).
- **R2** — The test SHALL add no wall-clock threshold and keep the suite inside its CI budget.

## Notes

- Related: `spec/mcp-limit-literal-coverage/`; `spec/rate-limit-blocked-unused/REVIEW.md`
  (cycle 1, observations).
- Found by: `rate-limit-blocked-unused` review, cycle 1 (2026-12-01).
