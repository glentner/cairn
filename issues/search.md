---
status: unshaped
kind: feature
appetite: big
lane: public
---

# Search tasks

> **Candidate, not a contract.** `code cairn feature` promotes it into `spec/{slug}/GOAL.md`,
> where appetite, non-goals and R-IDs are negotiated. Body sections mirror the GOAL template so
> promotion is a move-and-fill.

## Problem

There is no search: finding a task means knowing its project and scrolling. The design planned FTS5 over task titles and notes "if the spike reaches search"; it didn't.

## Why it was deferred

Out of the spike's time.

## Outcome / vision

A search box finds tasks by words in their title and notes, showing only tasks the person can see.

## Sketch of the acceptance criteria

- **R1** — WHEN a person searches, Cairn SHALL list matching tasks they can see, and never one they can't.
- **R2** — WHEN a task's title or notes change, search SHALL find it by the new words.

## Notes

- An FTS5 table kept by triggers, behind an additive migration; the visibility rule filters results.
- Found by: the spike's design, left open (2026-11-30)
