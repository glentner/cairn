# GOAL — Close the drawer on a tap on its scrim, in WebKit on touch too

> **Origin spec.** The *what* and *why* — the locked contract `code-review` grades against.
> The *how* lives in [`PLAN.md`](PLAN.md) and [`TECH.md`](TECH.md) (written by `code-plan`).
> Keep this at the right altitude: solved and bounded, but not over-specified — leave design
> freedom for the plan. Edit requirements here; do **not** silently drift them during build.

- **slug:** scrim-tap-closes-drawer
- **kind:** fix
- **appetite:** small

## Problem

Below ~1100 px the sidebar is a drawer, and while it is open the page beside it is dimmed by a
scrim (`layouts/app.html:27`, `<div class="scrim" data-close-drawer aria-hidden="true">`). A tap
on the dimmed page is the quickest way to put the drawer away. The scrim is closed only through
the drawer's listener on `document` (`cairn.js`, "The drawer", `closest("[data-close-drawer]")`).

WebKit on touch fires `click` from a tap only on an element that is itself clickable: a control,
or one with a click listener of its own; a listener on `document` doesn't count. So in Linux's
WebKit (WPE) a tap on the scrim leaves the drawer open, while a mouse click closes it. iOS Safari
has the same rule, so a real iPhone very likely does the same. Found by the safari-and-touch
cycle's Linux WebKit CI runs (pull request #40, run 47123215641): step 10's drawer stayed open
after its tap on the scrim, and a probe there showed a `div` the document listens for gets no
`mousedown` or `click` from a tap, while one with a listener of its own gets both.

**Reproduced, as far as this host can** (2026-12-03, base `e6659bc`;
`.local/scrim-tap-closes-drawer/probe.py`, untracked; its docstring gives the run line):

- **The scrim is the one delegated click target that isn't a control.** Cairn's own scripts
  have ten `data-*` hooks reached by a document-level click listener (`cairn.js`: `data-copy`,
  `data-close-dialog`, `data-picker`, `data-collapse`, `data-open-drawer`, `data-close-drawer`,
  `data-quick-add`; `palette.js`: `data-open-palette`, `data-palette-all`,
  `data-close-palette`). The templates carry them on 25 elements: 24 are `<button>`s, and the
  one other is the scrim's `<div>`.
- **macOS WebKit doesn't show it.** At the phone viewport with touch on, a tap at (370, 600)
  lands on the scrim (`elementFromPoint` says so) and closes the drawer in Playwright's Chromium
  and in its WebKit alike: Playwright's macOS WebKit clicks whatever a tap lands on. Linux's
  WebKit, in CI, is the only engine here that shows the fault, and this host has none.
- **The ruled fix holds where it can be tried:** with the scrim swapped for a
  `<button type="button" tabindex="-1" aria-hidden="true">` with the button's own styles reset
  (`--preview`), the tap still closes the drawer in both engines, and the scrim's box (the whole
  393 by 852 viewport), colour (`rgba(0, 0, 0, 0.24)`), z-index (45) and border (0) are the
  div's.

**Where it came from:** `81f4309` (spike, "Responsive and installable: phone layouts, manifest,
service worker") added the drawer, its scrim as a `div` and the document listener that closes
it; its parent `7b38903` has no scrim. `spike-0.1.0`.

## Outcome / vision

A tap on the dimmed page beside an open drawer closes it, in every engine, by touch or by mouse,
and the drawer looks and reads as it does today. The rule that makes it work is one a reader can
see: whatever a document-level click delegate acts on is a control, and the suite says so, so a
new plain element with a click hook fails a test, not a phone.

## Acceptance criteria (the contract)

- **R1** — WHILE the drawer is open on a phone, WHEN the person taps the dimmed page beside it,
  the drawer SHALL close, in Chromium and in WebKit with touch, Linux's WebKit in CI included, as
  a mouse click there does today.
- **R2** — The scrim SHALL look and behave as it does today apart from R1: the same box, colour
  and fade, shown only below ~1100 px while the drawer is open; out of the tab order and hidden
  from the accessibility tree, where the sidebar's own Close button serves.
- **R3** — Every element that a document-level click listener in Cairn's own scripts reaches
  through a `data-*` hook SHALL be a `<button>` or an `<a>` in every template that draws it, and
  the test suite SHALL fail when one isn't (Q1).
- **R4** — The row goldens (`tests/golden/rows/`, § Invariants 9) SHALL change only by the
  scrim's element.

## Non-goals (no-gos)

- A second click listener on the scrim, or any other way of closing the drawer than the one the
  close button already uses.
- Click targets reached other than through a `data-*` hook (the drawer's "going somewhere"
  rule, `#sidebar a[href], #sidebar [hx-get]`; a dialog's own backdrop), and listeners for other
  events (`pointerdown`, `keydown`).
- The safari-and-touch cycle's WebKit smoke and its CI job (pull request #40): this cycle fixes
  the product fault it found; that cycle runs it in Linux's WebKit.
- `docs/iphone.md`: it isn't on `main` yet (it comes with pull request #40). Its line for the
  scrim is that cycle's, or a follow-up once both land.

## Clarifications

- **Q1:** How is the scrim made clickable by a tap, and how is the rule kept?
  **A:** The foreman's ruling, 2026-12-03 (in the cycle's brief), a fix by construction: the
  scrim becomes a `<button type="button">` with `tabindex="-1"` and `aria-hidden="true"`, so it
  stays out of the tab order and the accessibility tree, where the sidebar's own Close button
  serves. It keeps its look (the button's own styles reset in `.scrim`) and the existing
  delegated close path, so there is no second listener. The suite pins the rule: every element a
  document-level click delegate reaches through a `data-*` hook (`data-close-drawer` and its
  siblings) is a `<button>` or `<a>` in every template that draws it.
  - Sub-note (shaper, 2026-12-03): the ruling names `cairn.js`; `palette.js` has a document-level
    click delegate of the same shape (`data-open-palette`, `data-palette-all`,
    `data-close-palette`), all on `<button>`s today. R3 reads "Cairn's own scripts", both files,
    so a new hook there is held to the same rule. The vendored scripts (`htmx`, `Sortable`,
    `idiomorph`) are not Cairn's. The readings agree.
- **Q2:** `docs/iphone.md` — add a line for the scrim?
  **A:** Only if the file is on `main`; it isn't at `e6659bc` (it comes with pull request #40),
  so the line is left to that cycle or a follow-up, and the hand-back says so (the foreman's
  brief, 2026-12-03).

## Related materials

- Seed: [`issues/scrim-tap-closes-drawer.md`](../../issues/scrim-tap-closes-drawer.md); ROADMAP
  entry "Close the drawer on a tap on its scrim, in WebKit too".
- Found by: `issues/safari-and-touch.md`, pull request #40, CI run 47123215641.
- Source: `src/cairn/web/templates/layouts/app.html` (the scrim),
  `src/cairn/web/static/js/cairn.js` ("The drawer"), `src/cairn/web/static/js/palette.js`,
  `src/cairn/web/static/css/cairn.css` (`.scrim`, under `@media (max-width: 1099.98px)`),
  `tests/browser/step10.py` (the tap on the scrim).
