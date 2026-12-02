---
status: unshaped
kind: feature
appetite: small
lane: public
---

# The palette on a signed-in person's error pages

## Problem

`errors/not_found.html` and `errors/forbidden.html` extend `layouts/bare.html`, which has no
`#palette`; `src/cairn/web/static/js/palette.js:17` stands down on the bare pages. A signed-in
person who loads a stale link directly (a deleted task's URL, say) lands on a page with no
Search control, and Cmd/Ctrl+K falls through to the browser. htmx navigation inside the app is
unaffected: an htmx 404 answers an empty body (`src/cairn/web/__init__.py:153-159`), so the
shell and its palette stay.

## Outcome / vision

Decide whether a signed-in person's 403/404 page is a signed-in page that offers the palette
(render it in the app layout when there is a session), or stays bare by design.

## Notes

- Observation O2 of `search-palette` review cycle 1 (2026-12-02), from reading.
