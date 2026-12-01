---
status: unshaped
kind: feature
appetite: small
lane: public
---

# Keyboard shortcuts in the list

> **Candidate, not a contract.** `code cairn feature` promotes it into `spec/{slug}/GOAL.md`,
> where appetite, non-goals and R-IDs are negotiated. Body sections mirror the GOAL template so
> promotion is a move-and-fill.

## Problem

The design's stretch keys (`j`/`k` move, `x` completes, `n` adds, `Esc` closes) were not built beyond `Esc`.

## Why it was deferred

A stretch goal in the spike.

## Outcome / vision

The list can be worked from the keyboard without leaving its place.

## Sketch of the acceptance criteria

- **R1** — WHEN focus is in the list and not in a field, `j` and `k` SHALL move the selection, `x` SHALL complete or reopen the selected task, and `n` SHALL open quick-add.

## Notes

- Never steal a key from a field being typed in; touch stays first (B18).
- Found by: the spike's design, left open (2026-11-30)
