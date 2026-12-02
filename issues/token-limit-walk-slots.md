---
status: unshaped
kind: test
appetite: small
lane: public
---

# The token-limit guard should see state on slotted objects

> **Candidate, not a contract.** `code cairn feature` promotes it into `spec/{slug}/GOAL.md`,
> where appetite, non-goals and R-IDs are negotiated. Body sections mirror the GOAL template so
> promotion is a move-and-fill.

## Problem

`tests/test_token_limits.py` has an in-memory guard. It walks state held on `cairn` modules and on
`app.state`, and enters objects of Cairn's own classes through their `__dict__`. An object made
with `@dataclass(slots=True)` has no `__dict__`. So a per-key-id count kept on such an object
passes the whole suite at 1,000,000 tries, and at 1,000 refused tries.

Cairn uses `__slots__` nowhere today. Its own classes in its own style are seen: frozen
dataclasses are killed 9 of 9. That is why this was seeded rather than blocking.

The helper's docstring also claims it walks "the attributes of objects of Cairn's own classes".
That isn't true of slotted ones.

## Outcome / vision

The walk reads `__slots__` as well as `__dict__`. The docstring says what it walks.
`plant.py sweep-new` (the review-3 harness) turns `dcslots` and `appdcslots` red in every mode and
at every size.

## Notes

- Found by: `token-exchange-key-id-limit-coverage` review cycle 3. See its `REVIEW.md`, and the
  `dcslots` and `appdcslots` plants in its `.local/review3/`.
- Dropped as unreasonable or out of R2's places:
  - a `SimpleNamespace` on a module;
  - `app.opt`;
  - `functools.cache`.
