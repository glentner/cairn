---
status: adopted:list-header-scrolls-off
kind: fix
appetite: small
lane: public
---

# The project header scrolls off sideways with a wide list

> **Candidate, not a contract.** `code cairn feature` promotes it into `spec/{slug}/GOAL.md`,
> where appetite, non-goals and R-IDs are negotiated. Body sections mirror the GOAL template so
> promotion is a move-and-fill.

## Problem

A project's list wider than its view scrolls sideways inside the view (`.view` in
`src/cairn/web/static/css/cairn.css`), with its task column, column names, section and lane heads
and add rows pinned at the left. The project header above it (`.project__header` in
`src/cairn/web/templates/projects/list.html`: the title, sharing, the sort and group controls,
"Show completed") is inside the same scroller and is not pinned, so it slides off to the left as
the list scrolls. Scrolled to the right end, the header shows only its last controls, cut at the
view's left edge, and the project's name is gone.

## Why it was deferred

Seen in `list-wide-columns`' review (`spec/list-wide-columns/REVIEW.md`, cycle 1, seeded
observation S2) on step 18's desktop screenshots. It was already so on `main` for a project with
field columns wide enough to scroll; `list-wide-columns` makes more lists scroll, and no R-ID of
that cycle covers the header.

## Outcome / vision

However far a project's list is scrolled sideways, its header stays where it is: the project's
name, sharing and the list's controls in view at the top of the view.

## Sketch of the acceptance criteria

- **R1** — WHILE a project's list at desktop or tablet width is scrolled sideways, the project
  header SHALL stay in view at the left of the view, no wider than the view.
- **R2** — At phone width, the header SHALL look and behave as it does on `main`.

## Notes

- Likely fix: the header sticks at the view's left edge and is capped at the view's width
  (`100cqi`), as the list's section heads and add rows already do; or the header moves out of the
  scroller. Shaping picks one.
- A browser check: scroll step 18's wide project to its right end and check that the header's
  title lies wholly inside the view.
- Related: `spec/list-wide-columns/REVIEW.md` (Screenshots), `issues/list-column-widths.md`.
- Found by: `list-wide-columns` review, cycle 1.
