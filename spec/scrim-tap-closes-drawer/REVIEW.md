# Review: scrim-tap-closes-drawer

## Cycle 1: foreman, at bf77629 (2026-12-03)

A foreman-scoped review: the change makes the drawer's scrim a control (`<button type="button"
tabindex="-1" aria-hidden="true">`, its own look reset) and pins the rule that every element a
document-level click delegate reaches through a `data-*` hook is a control (`src/`: +3 / −1).

- **The rule, pinned:** `tests/test_click_targets.py` reads the 10 delegated hooks from
  `cairn.js` and `palette.js` and every template that draws them: 24 buttons and the scrim's
  `div` on base (red: `<div data-close-drawer> in layouts/app.html:27`), all controls on head.
- **The scrim:** `verify/scrim.py` in Chromium and WebKit: a button out of the tab order, Tab never
  lands on it, a tap and a click each close the drawer, its box, colour, z-index and border equal
  base's, and it isn't drawn at 1280 px. Six full-page goldens change by the scrim's element only.
- **What could not be reproduced here:** the failed tap itself. Playwright's macOS WebKit taps
  click anything; Linux WebKit is where PR #40's CI saw it. That job is the first real check, then
  an iPhone.
- **Mutants:** 9 of 9 killed (the scrim back to a `div`, a non-control target in a template, an
  `<a>` with no `href`, the listener reader cut short, `palette.js` unread, each reset dropped,
  `tabindex` dropped).
- **Gate on the tree merged with main (#43):** ruff; pytest 5,305, 0 failures; the smoke alone
  under the lock, 23 of 23.
- **Scope:** the test also covers `palette.js`'s hooks, and `-webkit-tap-highlight-color` keeps an
  iPhone from flashing the page grey on the tap; both serve the GOAL.

## Foreman ruling (2026-12-03)

Approved. The tap is confirmed in Linux WebKit when PR #40 merges main, and on an iPhone by the
maintainer.
