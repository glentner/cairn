---
status: unshaped
kind: feature
appetite: small
lane: public
---

# Progress cairns in the sidebar

> **Candidate, not a contract.** `code cairn feature` promotes it into `spec/{slug}/GOAL.md`,
> where appetite, non-goals and R-IDs are negotiated. Body sections mirror the GOAL template so
> promotion is a move-and-fill.

## Problem

Identity study 2, page 7 (`spec/spike-0.1.0/cairn-2-pebble-language.pdf`) proposes a tiny stack beside each project in the sidebar that grows as its tasks close. The spike left it open, not built, until the maintainer rules on it.

## Why it was deferred

Awaiting the maintainer's ruling (design §3 → Identity → Open, not built).

## Outcome / vision

If ruled in: each project's stack shows its progress at a glance, and the capstone takes the project's colour when the last open task closes.

## Sketch of the acceptance criteria

- **R1** — WHEN a project's share of completed tasks crosses a third, two thirds and all, its sidebar stack SHALL gain a stone.

## Notes

- Waits on: the maintainer's ruling.
- Found by: the spike's design, left open (2026-11-30)
