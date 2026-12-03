---
status: unshaped
kind: fix
appetite: small
lane: public
---

# A held control's request escapes hx-sync when a redraw settles over it

> **Candidate, not a contract.** `code cairn feature` promotes it into `spec/{slug}/GOAL.md`,
> where appetite, non-goals and R-IDs are negotiated. Body sections mirror the GOAL template so
> promotion is a move-and-fill.

## Problem

When a redraw settles while a held control (the pane's "Blocked by" search, an open picker) has
a request in flight, htmx re-processes the control: the morph changes its `class` (htmx's own
`htmx-request`), so its attribute hash differs, and re-processing drops the in-flight request
from htmx's records. That request can then no longer be replaced under `hx-sync`, so if its
answer arrives after a newer one it wins. Found by reading htmx's source during
`held-search-choices` (review cycle 2); not yet reproduced. It needs two redraws within one
round trip, then typing.

## Outcome / vision

A held control's newest ask is always the one that shows, however many redraws settle over it.

## Sketch of the acceptance criteria

- **R1** — WHEN a redraw settles while a held control's ask is in flight, a newer ask from that
  control SHALL still replace it (`hx-sync`), and its answer SHALL NOT show over the newer one.

## Notes

- Reproduce first: hold one ask, land two redraws, type, release the answers oldest last.
- Likely shape: the morph leaves htmx's own classes on a held node alone.
- Found by: the held-search-choices R1 builder, 2026-12-03.
