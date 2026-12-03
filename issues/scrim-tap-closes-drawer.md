---
status: adopted:scrim-tap-closes-drawer
kind: fix
appetite: small
lane: public
---

# A tap on the drawer's scrim doesn't close it in WebKit on touch

> **Candidate, not a contract.** `code cairn feature` promotes it into `spec/{slug}/GOAL.md`,
> where appetite, non-goals and R-IDs are negotiated. Body sections mirror the GOAL template so
> promotion is a move-and-fill.

## Problem

On a phone the sidebar is a drawer, and the page behind it is dimmed by a scrim
(`src/cairn/web/templates/layouts/app.html:27`, `<div class="scrim" data-close-drawer
aria-hidden="true">`). A tap on the scrim is meant to close the drawer. It does so only through
the document's click listener in `src/cairn/web/static/js/cairn.js` (the drawer's, around `:745`,
`event.target.closest("[data-close-drawer]")`); the scrim has no listener of its own.

WebKit on touch fires `click` from a tap only on an element that is itself clickable: a control,
or one with a click listener of its own. A listener on `document` or `body` doesn't count. So in
Linux's WebKit (WPE) a tap on the scrim does nothing, while a mouse click works, and iOS Safari
very likely behaves the same, since it has the same rule.

The scrim is the one element Cairn reaches through a document-level click delegate that isn't a
control: every other `data-*` click target is a `<button>`.

## Why it was deferred

Found by the safari-and-touch cycle's Linux WebKit CI runs (pull request #40, run 47123215641):
step 10's drawer stayed open after a tap on the scrim. That cycle adds tests, not product fixes,
so it reported the fault to the foreman (`spec/safari-and-touch/TECH.md`, its P2 note, on that
branch). Pre-existing on `main`, since the spike's phone layouts.

## Outcome / vision

A tap on the dimmed page beside an open drawer closes it, in every engine, by touch or mouse,
and no element the page's delegates act on can again be one a touch browser won't click.

## Sketch of the acceptance criteria

- **R1** — WHEN the drawer is open and the scrim is tapped, the drawer SHALL close, in Chromium
  and in WebKit on touch.
- **R2** — Every element a document-level click delegate reaches through a `data-*` hook SHALL be
  a control a touch browser clicks.

## Notes

- Playwright's WebKit on macOS clicks whatever a tap lands on, so it can't reproduce this; Linux's
  WebKit in CI does.
- Related: `issues/safari-and-touch.md`, `spec/safari-and-touch/` (on its branch).
- Found by: `safari-and-touch`, 2026-12-03.
