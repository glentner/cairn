---
status: unshaped
kind: feature
appetite: small
lane: public
---

# Recent items and quick actions in the empty palette

> **Candidate, not a contract.** `code cairn feature` promotes it into `spec/{slug}/GOAL.md`,
> where appetite, non-goals and R-IDs are negotiated. Body sections mirror the GOAL template so
> promotion is a move-and-fill.

## Problem

The search palette opens empty, with a hint line and nothing to pick until something is typed.
Getting back to a task opened a minute ago means typing part of its title again.

## Why it was deferred

Ruled at `search`'s human gate (Q9 (a), 2026-12-01): the empty palette shows a hint line only,
and recent items and quick actions are deferred to their own seed. `search-palette` (#18) carried
the ruling as a non-goal (`spec/search-palette/GOAL.md`, Non-goals and Q9).

## Outcome / vision

The empty palette offers something to pick: the items a person opened recently, quick actions
(a new task, a project), or both. Shaping chooses.

## Sketch of the acceptance criteria

- **R1** — WHEN the palette opens with an empty box, it SHALL offer what shaping chose, and SHALL
  never show an item the person can no longer see.

## Notes

- The options ruled out at Q9, now open again: (b) recently opened items, kept in the browser;
  (c) quick actions in the empty box.
- Today's empty box is `spec/search-palette/GOAL.md` R13. The palette shows only what the search
  answers for that person, so a recent item kept in the browser has to be checked against what
  they can still see.
- Found by: the `code-roadmap` retirement of `search-palette` (2026-12-02), from its GOAL's
  non-goals.
