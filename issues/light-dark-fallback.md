---
status: unshaped
kind: fix
appetite: small
lane: public
---

# Colours for browsers without CSS `light-dark()`

> **Candidate, not a contract.** `code cairn feature` promotes it into `spec/{slug}/GOAL.md`,
> where appetite, non-goals and R-IDs are negotiated. Body sections mirror the GOAL template so
> promotion is a move-and-fill.

## Problem

Every colour token in `src/cairn/web/static/css/` is written as `light-dark(<light>, <dark>)` (43 uses), picked by `color-scheme` on `:root`. Browsers without `light-dark()` (Safari before 17.5, Chrome before 123, Firefox before 120) drop each declaration whole, so the page renders with no colours at all: default black text on white, no tints, no pills.

## Why it was deferred

Found while writing the spike's end report; pre-existing in `main` since the theme setting landed (`ff1fadb`). The spike tested only current Chromium.

## Outcome / vision

An older browser shows the light theme, complete; the dark theme and the person's choice keep working where `light-dark()` exists.

## Sketch of the acceptance criteria

- **R1** — WHEN a browser lacks `light-dark()`, every colour token SHALL resolve to its light value.
- **R2** — WHEN a browser has `light-dark()`, the System, Light and Dark choices SHALL render as they do today.

## Notes

- A plain light declaration before each `light-dark()` one is the usual fallback; an `@supports not (color: light-dark(#000, #fff))` block is the other.
- Related: `safari-and-touch.md` (a WebKit run would catch this).
- Found by: the spike's end report (2026-11-30)
