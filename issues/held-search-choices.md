---
status: adopted:held-search-choices
kind: fix
appetite: small
lane: public
---

# A redraw keeps a typed search's choices, not only its text

> **Candidate, not a contract.** `code cairn feature` promotes it into `spec/{slug}/GOAL.md`,
> where appetite, non-goals and R-IDs are negotiated. Body sections mirror the GOAL template so
> promotion is a move-and-fill.

## Problem

A person types in the pane's "Blocked by" search ("Add a task it waits on…"), and its choices
show. If a redraw lands before they pick one (the answer to an edit made a moment before, such as
ticking a row), the morph keeps the typed text, because it is held, but redraws the choices
empty, because the page draws none. They have to edit the text to see the choices again.

## Why it was deferred

Found by `task-dependencies` (#27) review 1, as an observation, 2026-12-03. No R-ID covered it,
and the rule belongs in the morph's held-state rule, not in that cycle's control.

## Outcome / vision

A search the person holds keeps its results through a redraw, by the same rule that reloads an
open picker's choices. It is stated once, in the morph's held-state rule, and doesn't
special-case this one control.

## Sketch of the acceptance criteria

- **R1** — WHEN a redraw lands while a held search shows choices, the choices for its text SHALL
  show after it, as they did before.

## Notes

- Today's held rule keeps the field's text; an open popover picker is fetched again
  (`src/cairn/web/static/js/cairn.js`, `beforeNodeMorphed`). The "Blocked by" choices are a plain
  `.picker` filled by the search's own request, not a popover, so the rule doesn't reach them.
- Small. Lands with or after the next cycle that touches the morph rules.
