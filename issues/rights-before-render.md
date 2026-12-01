---
status: adopted:rights-before-render
kind: refactor
appetite: small
lane: public
---

# Settle editing rights before rendering

> **Candidate, not a contract.** `code cairn feature` promotes it into `spec/{slug}/GOAL.md`,
> where appetite, non-goals and R-IDs are negotiated. Body sections mirror the GOAL template so
> promotion is a move-and-fill.

## Problem

Templates call `can_edit(id, kind)` (`src/cairn/web/http.py`, passed in as a Jinja global in `src/cairn/web/__init__.py`), and each call reads SQLite. A long list renders a row partial per task, each asking again, so a page's queries grow with its rows, and reads happen during rendering rather than in the handler.

## Why it was deferred

Kept for the spike because one rule in one place mattered more than the query count at a committee's size.

## Outcome / vision

A handler asks the rule once per page for the targets it will render and hands the template the answers; the rule stays in `cairn.db.editing`.

## Sketch of the acceptance criteria

- **R1** — WHEN a list view renders N tasks, the number of SQLite queries spent on editing rights SHALL not grow with N.
- **R2** — WHEN the rule changes, templates SHALL need no change.

## Notes

- `tests/test_editing.py` must keep walking every unsafe route.
- § Invariants' editing section governs; `src/cairn/db/editing.py` is a high-blast-radius path.
- Found by: the spike's end report (2026-11-30)
