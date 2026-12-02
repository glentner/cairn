---
status: adopted:rate-limit-blocked-unused
kind: refactor
appetite: small
lane: public
---

# Drop the limiter's unused `blocked()`

> **Candidate, not a contract.** `code cairn feature` promotes it into `spec/{slug}/GOAL.md`,
> where appetite, non-goals and R-IDs are negotiated. Body sections mirror the GOAL template so
> promotion is a move-and-fill.

## Problem

`RateLimit.blocked()` in `src/cairn/auth/limits.py` has no callers in `src/` or `tests/`. Its
docstring says it is "for `/mcp`, where every request carries the key, so only failures are
counted", but `/mcp` (`src/cairn/web/mcp.py` → `authenticate`) and the token exchange
(`src/cairn/web/api/token.py`) both reserve a slot with `allow()` before checking a key and
hand it back with `forgive()` when the key is right. The docstring describes a design the code
no longer uses, and a check that records nothing sits beside the reserve-first one that
replaced it, ready to be picked up by mistake.

## Why it was deferred

Out of the `token-key-id-lockout` cycle's scope: that cycle's review found the limiter correct,
and `src/cairn/auth/` is a high-blast-radius path, so a change there gets its own small cycle.
Pre-existing on `main`.

## Outcome / vision

`RateLimit` has only methods something calls, and each docstring describes the code as it is
used.

## Sketch of the acceptance criteria

- **R1** — `RateLimit` SHALL have no method without a caller in `src/`.
- **R2** — WHEN the method is removed, the suite SHALL stay green, and every comment or doc that
  describes how `/mcp` and the token exchange count tries SHALL still match the code.

## Notes

- Related: `issues/token-exchange-key-id-limit-coverage.md` (the same module, test coverage).
- § Invariants 4 governs; `src/cairn/auth/` is a high-blast-radius path.
- Found by: `token-key-id-lockout` remediation build, review cycle 1 (2026-12-01).
