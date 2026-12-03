---
status: declined
kind: test
appetite: small
lane: public
---

# The token-limit guard should see state on slotted objects

> **Candidate, not a contract.** `code cairn feature` promotes it into `spec/{slug}/GOAL.md`,
> where appetite, non-goals and R-IDs are negotiated. Body sections mirror the GOAL template so
> promotion is a move-and-fill.

## Declined (2026-12-02)

Test-only hardening against a fault built for the purpose. No class in Cairn uses `__slots__`, so
no count can hide where the guard doesn't look, and the code it guards is correct. The maintainer
agreed to decline it on 2026-12-02. Kept as the record that the question was asked; a slotted
class in Cairn's own code reopens it.

## Problem

`tests/test_token_limits.py` has an in-memory guard. It walks state held on `cairn` modules and on
`app.state`, and enters objects of Cairn's own classes through their `__dict__`. An object made
with `@dataclass(slots=True)` has no `__dict__`. So a per-key-id count kept on such an object
passes the whole suite at 1,000,000 tries, and at 1,000 refused tries.

Cairn uses `__slots__` nowhere today. Its own classes in its own style are seen: frozen
dataclasses are killed 9 of 9. That is why this was seeded rather than blocking.

The helper's docstring also claims it walks "the attributes of objects of Cairn's own classes".
That isn't true of slotted ones.

## Why it was deferred

Found by `token-exchange-key-id-limit-coverage` review cycle 3, beside fixes that cycle made. No
class in Cairn uses `__slots__` today, so no real count can hide this way yet; the gap is in the
guard, not in the code it guards.

## Outcome / vision

The walk reads `__slots__` as well as `__dict__`. The docstring says what it walks.
A count planted on a slotted dataclass, on a module or on `app.state`, turns the guard red in every
mode and at every size.

## Sketch of the acceptance criteria

- **R1** — The guard SHALL walk the state of objects of Cairn's own classes through `__slots__` as
  well as `__dict__`.
- **R2** — A per-key-id count kept on a slotted dataclass, on a module or on `app.state`, SHALL
  turn the guard red at every size it checks.
- **R3** — The helper's docstring SHALL say what it walks.

## Notes

- Found by: `token-exchange-key-id-limit-coverage` review cycle 3; see its `REVIEW.md`
  (`spec/token-exchange-key-id-limit-coverage/REVIEW.md`).
- Dropped as unreasonable or out of R2's places:
  - a `SimpleNamespace` on a module;
  - `app.opt`;
  - `functools.cache`.
