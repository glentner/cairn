---
status: adopted:safari-and-touch
kind: test
appetite: small
lane: public
---

# Run the smoke in WebKit, and check touch and the iPhone install

> **Candidate, not a contract.** `code cairn feature` promotes it into `spec/{slug}/GOAL.md`,
> where appetite, non-goals and R-IDs are negotiated. Body sections mirror the GOAL template so
> promotion is a move-and-fill.

## Problem

The §5 smoke (`tests/browser/smoke.py`, `tests/browser/step10.py`) runs only in Chromium. Cairn's design leans on Safari (B18: installed to an iPhone's home screen; `ui-rounded` in the wordmark), and three things have never been exercised there: WebKit's rendering and events, drag-to-reorder by touch (SortableJS on the handle), and *Add to Home Screen* with the manifest and icons.

## Why it was deferred

Out of the spike's time; Playwright's WebKit build wasn't installed on the machine it was built on, and a real iPhone install can't run in CI.

## Outcome / vision

CI runs the smoke in Chromium and WebKit; touch reorder has a test; the iPhone install has a short manual checklist in `docs/`.

## Sketch of the acceptance criteria

- **R1** — WHEN CI runs, the smoke SHALL pass in both Chromium and WebKit.
- **R2** — WHEN a row's handle is dragged by touch at a phone viewport, the row SHALL move and its new position SHALL be saved.

## Notes

- Playwright's WebKit is not Safari; the home-screen install stays a manual check.
- Not a check for `light-dark-fallback.md` (declined): Playwright's WebKit is current and has
  `light-dark()`, so this run would not show that gap.
- Found by: the spike's end report (2026-11-30)
