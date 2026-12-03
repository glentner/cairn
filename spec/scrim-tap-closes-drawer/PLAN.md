# PLAN — Close the drawer on a tap on its scrim, in WebKit on touch too

> **Status:** Draft for review · **Last updated:** 2026-12-03
> **Authoritative technical design.** The *how*. Vision/contract is [`GOAL.md`](GOAL.md);
> the phased executable roadmap is [`TECH.md`](TECH.md). Evidence is in [`research/`](research/):
> the red tests and the prototype's production diff. Every design element traces to a GOAL R-ID.

## 1. Summary

The scrim becomes a `<button>` (the foreman's ruling, GOAL Q1), so WebKit on touch counts it as
clickable and the tap reaches the drawer's existing listener on `document`. The button keeps the
div's look through a reset in `.scrim`, and stays out of the tab order and the accessibility
tree. One new test pins the rule for every hook a document click listener reads, so a plain
element with a click hook fails the suite. One phase; lean path, no research fan-out.

## 2. Design

1. **`src/cairn/web/templates/layouts/app.html`:** the scrim's `<div class="scrim"
   data-close-drawer aria-hidden="true"></div>` becomes `<button class="scrim" type="button"
   tabindex="-1" aria-hidden="true" data-close-drawer></button>`. `type="button"`: it is in no
   form, but says so. `tabindex="-1"` keeps it out of Tab; `aria-hidden` keeps it out of the
   tree, where the sidebar's own Close button (`components/sidebar.html`) serves both. The close
   path is unchanged: `cairn.js` → "The drawer"'s listener on `document` finds
   `[data-close-drawer]` and calls `closeDrawer()`. No listener is added.
2. **`src/cairn/web/static/css/cairn.css`,** `.scrim` in the `max-width: 1099.98px` block: one
   comment line and one declaration line resetting what a button brings of its own: `margin: 0;
   padding: 0; border: 0; appearance: none; -webkit-tap-highlight-color: transparent`. The last
   keeps iOS from flashing a grey highlight over the whole page on the tap, which a `div` never
   drew (a button is a tap target to iOS; the div wasn't). Everything else (`display`, the fixed
   inset, z-index 45, the colour, the fade, `pointer-events`) is the div's rule as it stands.
   Outside that block the global `.scrim { display: none }` still hides it. No `font` or
   `color` reset: it holds no text.
3. **`tests/test_click_targets.py`** (new; `research/red-tests.patch`): reads Cairn's own
   scripts (`cairn.js`, `palette.js`; not the vendored ones), finds each click listener on
   `document` (or `document.body`, or `window`), and takes the `data-*` hooks its body reaches
   with `closest("…")`. A body runs from the listener's line to the first later line that closes
   at the same indent. It then parses every template with `html.parser` and asserts that each
   element carrying a hook is a `<button>`, or an `<a>` with an `href`, and that each hook is
   drawn by some template (so a misread can't pass on nothing). A first test asserts the reading
   finds `data-close-drawer` in `cairn.js` and `data-close-palette` in `palette.js`, so a reader
   that misses listeners goes red rather than passing on fewer hooks. The module docstring says
   why (WebKit's rule), which is the rule's one full statement.
4. **`AGENTS.md` § Invariants 8,** the B18 bullet: one sentence that an element a document-level
   click listener reaches through a `data-*` hook is a `<button>` or an `<a href>`, pointing at
   `tests/test_click_targets.py` for why and the check (§ Conventions: a design change updates
   § Invariants in the same commit; point to a rule, don't restate it).
5. **Goldens:** six of the 42 (`tests/golden/rows/*-full.*.html`, the full pages) draw the
   scrim; each changes by its element only. Rewritten with `CAIRN_GOLDEN=write uv run pytest
   tests/test_row_html.py` in a commit of their own (§ Invariants 9).

Not changed: `cairn.js` (its comment, "closes on the scrim, its close button, Esc, …", stays
true), `tests/browser/step10.py` (its tap on the scrim at (370, 600) still passes and is the
check the safari-and-touch cycle runs in Linux's WebKit), `docs/` (no page names the scrim on
`main`; `docs/iphone.md` comes with pull request #40, GOAL Q2).

### Design fit

- **Seam:** the drawer's markup in `layouts/app.html` and its delegated close path in
  `cairn.js`; the test suite's static checks (as `tests/test_field_reach.py` reads templates and
  `cairn.js`).
- **Adds:** one rule: what a document click listener acts on through a hook is a control.
- **Cost:** about 3 production lines added and 1 changed (`src/`: the template line, a CSS
  comment and declaration line); tests, goldens and spec apart.
- **Case analyses:** none grown. The by-construction choice is the ruling's: make the target a
  control rather than add a per-element listener, so the one delegate keeps serving every hook.
- **Deleted:** none. The scrim was the only special case (the one non-control target), and it
  stops being one.

### Requirement → design map

| R-ID | Design element(s) that satisfy it |
|------|-----------------------------------|
| R1   | 1 (a control, so a tap clicks it in WebKit on touch, and the delegate closes the drawer); `verify/scrim.py` drives the tap and a mouse click in Chromium and WebKit; Linux's WebKit runs `tests.browser.step10`'s tap in pull request #40's CI |
| R2   | 1 (`tabindex="-1"`, `aria-hidden`), 2 (the reset); `verify/scrim.py` checks box, colour, z-index, border, padding, margin, the fade's end states, Tab and the wide layout against the base's values |
| R3   | 3, and 4 for the manual; `tests/test_click_targets.py` red on the base for the scrim's `div` |
| R4   | 5; `verify/goldens_scrim.py` |

## 3. Invariant gate (AGENTS.md constitution check)

Walked before the design and again after it. Touched: § 8 (the interface), § 9 (tests), §
Conventions. No high-blast-radius path. `static/` is coupled core with `assets.py` and the
service worker: this changes CSS only, `assets.VERSION` follows the file's digest as for every
CSS change, and the worker's precache list doesn't change.

- § 8, built for every width (B18): one set of templates still; the scrim is drawn only where it
  was; the close button's 44 px target is untouched; nothing new on hover or a key. A touch now
  reaches the scrim in every engine, which is the point.
- § 8, vendored scripts only: no script added.
- § 9, goldens: rewritten by the command, in a commit of their own.
- § 9, the smoke binds 127.0.0.1 only: `verify/scrim.py` serves through `step10.serve`, on
  127.0.0.1:9253, outside the smoke's ports.
- § Conventions: a design change updates § Invariants in the same commit (design 4); no spec
  ids in `src/` or `tests/` (`verify/no-spec-ids.sh`); public repo: nothing internal named.

### Deviation justifications

| Deviation | Why needed | Simpler alternative rejected because |
|-----------|-----------|--------------------------------------|
| —         | —         | — |

Two readings of the ruling, both narrower than it allows and in its direction (GOAL Q1's
sub-note covers the first): the test reads `palette.js` as well as `cairn.js`, and an `<a>`
counts only with an `href`, since without one it is no link and WebKit doesn't treat it as
clickable. Neither changes what passes today (every hook is on a `<button>`).

## 4. Rabbit holes (resolved)

- **Can the fault be shown on this host?** No. Playwright's macOS WebKit clicks whatever a tap
  lands on: the base's `div` closes the drawer on a tap in WebKit and Chromium alike
  (`.local/scrim-tap-closes-drawer/probe.py`, GOAL § Problem). What this host can show is the
  shape of the defect, the one hooked element that isn't a control, and the test does that.
  Linux's WebKit, in pull request #40's CI, is the first run of the real tap; it is named as
  unproven here (§ 5).
- **Does a button change the look?** The `--preview` probe and `verify/scrim.py` on the
  prototype (`research/prototype.patch`): same box (the viewport), colour, z-index, no border,
  padding or margin, in Chromium and WebKit; the fade's end states unchanged.
- **Adversarial pass** (Step 5, by the planner, appetite small): attacks on the new test and the
  two gate scripts, and what each changed:
  - A listener written on `document.body` or `window`, or with single quotes, would be missed:
    the reader takes all three, either quote. A listener whose handler is a named function
    defined elsewhere, or a `closest(CONSTANT)`, is still missed (none today); § 5.
  - A reader that finds nothing would pass vacuously: the first test pins two known hooks, one
    per script, and the second asserts the set is non-empty and that every hook is drawn.
  - An `<a>` without `href` would pass a tag-only check: it now counts as not a control.
  - A hook drawn by Python or by script rather than a template is outside the check: none is
    today (grep of `src/**/*.py` and both scripts); § 5.
  - A hook on a child inside a `<button>` is clicked fine but fails the test: a strict-direction
    false red, accepted (move the hook to the button).
  - `verify/scrim.py`'s tap passes on the base in WebKit (macOS), so its tap row alone can't
    show the fix: its first row (a control) is the one red on the base, and the docstring says
    so.
  - The tap highlight reset has no gate (iOS only): a human item in TECH.

## 5. Risks & open questions

- **Unproven here:** that Linux's WebKit (and iOS Safari) fire `click` on a tapped `<button>` with
  no listener of its own. The ruling, and the safari-and-touch probe's finding that a control
  gets the tap, say it does; pull request #40's WebKit job is its first run once this lands and
  that branch merges `main`.
- The reader of `test_click_targets.py` sees listeners by text: a handler passed by name, or a
  selector held in a constant, escapes it. Today there are none; a future one is a code-review
  matter, and the test's docstring names what it reads.

## 6. Verification strategy

- Red on the base: `tests/test_click_targets.py` (1 of 2 red: `<div data-close-drawer> in
  layouts/app.html:27`), `verify/scrim.py` (its first row: a `div`), `verify/goldens_scrim.py`
  (the six goldens aren't rewritten). Logs in `.local/scrim-tap-closes-drawer/logs/`.
- Green on the prototype: all three, and `tests/test_row_html.py` with the goldens rewritten.
- The phase gate: no spec ids, ruff, the new test and the goldens test, `verify/goldens_scrim.py`,
  `verify/scrim.py` (port 9253), `tests.browser.step10` (port 9254), the full suite, then the
  smoke alone under the shared lock. The prototype's full suite isn't run separately: the
  phase's full verify on the same change stands in.
- Mutants (build): the scrim back to a `div`; a `<span data-collapse>` in a template; an `<a
  data-copy>` without `href`; the reader cut to the listener's first line; `palette.js` dropped
  from the scripts read; `border: 0` and `padding: 0` dropped from `.scrim`; `tabindex` dropped.
  Each must turn a check red.
- **No gate sees:** the tap in Linux's WebKit and on an iPhone (pull request #40's CI and a
  device); iOS's tap highlight. A human item in TECH.
