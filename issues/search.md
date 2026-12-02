---
status: adopted:search
kind: feature
appetite: big
lane: public
---

# Search everything: the index, `/api/v1` and the MCP

> **Candidate, not a contract.** `code cairn feature` promotes it into `spec/{slug}/GOAL.md`,
> where appetite, non-goals and R-IDs are negotiated. Body sections mirror the GOAL template so
> promotion is a move-and-fill.

## Problem

There is no search. Finding a task means knowing its project and scrolling; finding the comment
where something was decided means opening tasks one by one; a model over the MCP can only list
and read. The design planned FTS5 over task titles and notes "if the spike reaches search"; it
didn't. The maintainer widened the scope on 2026-12-01 to one "search everything" box over
projects, people, tasks and comments, with the same search through `/api/v1` and the MCP.

## Why it was deferred

Out of the spike's time.

## Outcome / vision

A Cmd+K (Ctrl+K) palette, also opened by a visible control that works on the phone, finds the
tasks, projects, people and comments a person can see, and goes to the one they pick. `/api/v1`
and an MCP tool answer the same search with the same results, so a program or a model finds
things as a person does. Nothing a person can't see is ever found.

## Sketch of the acceptance criteria

- **R1** — WHEN a person searches, Cairn SHALL list matching tasks they can see, and never one they can't.
- **R2** — WHEN a task's title or notes change, search SHALL find it by the new words.

## Notes

- An FTS5 table kept by triggers, behind an additive migration; the visibility rule filters results.
- Found by: the spike's design, left open (2026-11-30)
