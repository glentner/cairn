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

The design's stretch keys are built: in a project's list or My Tasks, `j` and `k` move a
selection through the drawn rows, Enter opens the selected row, `x` completes it (or the open
task), `n` focuses the add-task row of its section, and Esc closes the pane
(`src/cairn/web/static/js/cairn.js:6`–`:24` and `:27`–`:104`, there since the spike). What is
left:

- **Nothing shows the keys.** No help sheet, no hint in the page, and no line in `docs/`; a
  person finds them only by reading the source.
- **Only `j`, `k` and Esc are pinned.** `tests/browser/subtasks.py:233`–`:243` walks the drawn
  rows with `j` and `k`, and several steps press Esc; no browser test presses `x`, `n`, or Enter
  on a selected row.
- **No key reaches what the list gained since.** Expanding or folding a task's subtask rows
  (subtask-rows) and folding a section or a group (section-groups) have no key from a selected
  row; they need a pointer, or Tab to their buttons.

Cmd+K (Ctrl+K) belongs to the search palette (`issues/search-palette.md`), in flight; it is not
part of this seed.

## Why it was deferred

A stretch goal in the spike, which built the keys but no way to find them and no test for most of
them. The keys for subtask rows and folds were outside the cycles that added those.

## Outcome / vision

The list can be worked from the keyboard without leaving its place, and a person can find out
how: the keys are listed somewhere they will look, every key is pinned by a browser test, and the
list's newer structure (subtask rows, folded sections and groups) answers to keys too.

## Sketch of the acceptance criteria

- **R1** — WHEN a person asks for the keys (`?`, or a control shaping chooses), Cairn SHALL list
  every key the page answers to.
- **R2** — The browser suite SHALL press `x`, `n` and Enter on a selected row and check what
  each does, beside the existing `j`/`k` walk.
- **R3** — WHEN a row with subtasks is selected, a key SHALL expand or fold them; shaping decides
  the keys, and whether sections and groups fold by key too.

## Notes

- Never steal a key from a field being typed in; touch stays first (B18). The existing handler
  already skips fields, open dialogs and popovers, and modified keys (`cairn.js:98`–`:104`); new
  keys keep that rule, and must not take Cmd+K or Ctrl+K from the palette.
- Re-triaged 2026-12-02 against `main` at #16: the design's four keys and Esc had shipped with
  the spike; this seed now holds only the remainder.
- Found by: the spike's design, left open (2026-11-30)
