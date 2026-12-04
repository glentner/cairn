# PLAN — Keep a list's sideways scroll while a row is dragged, in Safari as in Chromium

> **Status:** Draft for review · **Last updated:** 2026-12-03
> **Authoritative technical design.** The *how*. Vision/contract is [`GOAL.md`](GOAL.md);
> the phased executable roadmap is [`TECH.md`](TECH.md). The lean path: no research fan-out;
> the prototype's diff is [`research/prototype.patch`](research/prototype.patch).

## 1. Summary

While a list's row or section is being dragged, `.view` is `overflow-x: hidden`: it keeps its
sideways scroll, and no autoscroll may move it on that axis, SortableJS's (Safari's) or the
browser's (Chromium's), while `overflow-y: auto` keeps the vertical one. The rule keys on
SortableJS's ghost class, which a drag sets when it starts and a press never does, so it is pure
CSS in one place. Because the sideways bar goes for the drag where scrollbars take room, the view
gains a little room after the list for the same span, so a list scrolled to its bottom doesn't
move. A board's drag is untouched. The smoke's WebKit mark goes, and steps 18 and 24 gain the
three autoscroll checks.

## 2. Design

### 2.1 The rule (`src/cairn/web/static/css/cairn.css`, after "While dragging")

```css
.view:has(.list .is-ghost) { overflow-x: hidden; }
.view::after { content: ""; display: block; height: 0; transition: height 0s 0.2s; }
.view:has(.list .is-ghost)::after { height: var(--s5); transition: none; }
```

with one comment above them saying what the three lines do and why (below).

- **Which class, and why not JavaScript (the foreman's ruling, Q1).** SortableJS 1.15.7 sets
  `chosenClass` (`is-chosen`) on the press (`_prepareDragStart`), so keying on it would hide the
  scrollbar on a press without a drag. It sets `ghostClass` (`is-ghost`) in `_dragStarted`, the
  start of a drag, on the native path (Chromium, a Mac's Safari) and the fallback path (touch,
  `forceFallback`) alike, and takes it off in `_onDrop`; the fallback's floating clone has it
  removed (`_appendGhost`). Measured: a press held half a second leaves `overflow-x: auto` in
  both engines (the gate's `press`), and every drag check passes with the rule. So no
  `onStart`/`onEnd` class is needed, and `cairn.js` doesn't change.
- **Why `.list`.** A board isn't inside `.list` (step 24 asserts there's none on a board), and
  scrolls sideways in its own `.board`, so the board keeps both axes by construction. My Tasks'
  list (`.list--mine`) doesn't scroll sideways, so the rule changes nothing there; at phone
  width no list does (`list-wide-columns` R5).
- **Why hidden, not clip.** `hidden` keeps the box a scroll container on that axis, so its
  `scrollLeft` stays (measured: 881 → 881 through every drag); `clip` beside `overflow-y: auto`
  computes to `hidden` anyway. Neither engine's autoscroll scrolls an axis that isn't
  user-scrollable: SortableJS tests `overflow-x` for `auto` or `scroll`, and Chromium's own
  stopped too (measured, the GOAL's candidates table).
- **The room after the list (the known cost, ruled).** Where scrollbars take room (Windows,
  Linux, a Mac set to always show them), the sideways bar goes for the drag and the view grows
  by its height. At the list's bottom that lowered the furthest the view can scroll, so the list
  moved down by the bar's height as the drag began (measured with 12 px bars: 1157 → 1145, a row
  479 → 491, both engines). An empty block after the list's content, `--s5` (24 px) tall only
  during a drag, more than gives that height back, so nothing moves; elsewhere it is below the
  fold, and a drag autoscrolled to the very end shows 24 px more of the view's bottom padding.
  It goes 0.2 s after the drop, not with it: WebKit lays out the block's removal before the bar's
  return, and in that gap clamped the scroll by the bar's height (measured: 1157 → 1145 after
  the drop, with no delay). Chromium needs neither the delay nor more than the bar's height,
  and is unchanged by them.

### 2.2 The checks

- `tests/browser/engine.py`: the `"drag-scrolled"` entry leaves `DIFFER` (WebKit).
- `tests/browser/columns.py` (step 18):
  - `drag-scrolled`: the `engine.known(…)` call becomes a plain assertion that the view's
    `scrollLeft` is unchanged by the drag, in both engines; the drop and order checks stay.
  - `drag_edges`, check `drag-edges`: "Book the fiddle band" held on its own line 10 px inside
    the view's left edge (scrolled to the right end), then 10 px inside its right edge (scrolled
    to the left end), a second each; `scrollLeft` unchanged; let go on its line, it stays.
  - `drag_down`, check `drag-down`: in a 400 px-tall window scrolled to its top (with more than
    100 px to scroll, asserted), the list's first row held 10 px above the view's bottom, then
    10 px below its top; `scrollTop` rose by more than 60 px, then fell by more than 30.
  - The module docstring names the three drag checks.
- `tests/browser/board.py` (step 24), check `drag-sideways`, after `archived-column`: with the
  board by Stage at 1440 and more than 100 px to scroll (asserted), the first column's first
  card held 10 px inside the board's right edge, then its left edge; `scrollLeft` rose by more
  than 100, then fell by more than 100; let go over its column, every column's order is as it
  was. The module docstring says so.
- `tests/browser/grouping.py`: `hold(page, grip, points, read)`, beside `drag`: lift by the
  grip, hold at each point a second with the pointer moving a pixel to and fro (a drag's
  autoscroll runs on pointer events), `read()` after each, let go at the last. It asserts the
  drag started (`Sortable.dragged`), so a hold that never lifted can't pass as "didn't scroll".

### 2.3 Docs

`docs/architecture.md`'s drag paragraph gains two sentences: while a list's row or section is
dragged the view doesn't scroll sideways (`cairn.css`, keyed on the ghost class a drag sets and a
press doesn't), so neither autoscroll moves a list scrolled sideways; it still scrolls up and
down, and a board keeps both.

### Design fit

- **Seam:** the "While dragging (SortableJS's classes)" block of `cairn.css`.
- **Adds:** while a list's item is dragged, the view is hidden sideways and has a little more
  room below.
- **Cost:** +3 production lines of CSS and a seven-line comment; no script, template or Python.
- **Case analyses:** none grown. The alternatives that grew one (a list-only `scrollFn`, or
  `forceFallback` for the list but not the board) were weighed at shaping and ruled out.
- **Deleted:** none in `src/`; in `tests/`, the `drag-scrolled` WebKit mark and its `DIFFER`
  entry.

### Requirement → design map

| R-ID | Design element(s) that satisfy it |
|------|-----------------------------------|
| R1 | `overflow-x: hidden` while `.is-ghost` (§2.1); `drag-scrolled` in both engines; the gate's `sideways` |
| R2 | the same rule; `drag-edges`; the gate's `edge-left`, `edge-right` |
| R3 | `overflow-y` untouched; `drag-down`; the gate's `down` |
| R4 | the rule's `.list` scope; `drag-sideways` in step 24; the gate's `board` |
| R5 | the `DIFFER` entry and the `engine.known` call removed (§2.2) |
| R6 | the three checks in steps 18 and 24, run by the smoke in both engines with its console watch |

The rulings' checks: `press` (a press leaves the scrollbar alone) and `no-jump` (the list's
vertical position holds as a drag starts and ends, at its top and at its bottom, with
room-taking scrollbars, both engines) in the gate.

## 3. Invariant gate (AGENTS.md constitution check)

Walked from the GOAL and again against the design. Touched: § 8, § 9 and § Conventions. No
high-blast-radius path; `src/cairn/web/static/` is in the coupled core with `assets.py`, which
needs no edit (`assets.VERSION` digests `static/` itself).

- § 8 Built for every width (B18): nothing is reachable only by hover or a key; the phone keeps
  its layout (no sideways scroll there, and the room below is only during a drag); touch drags
  take the same rule (the fallback path sets the ghost class too).
- § 8 Vendored only, the service worker by `assets.VERSION`: no new asset; SortableJS unchanged.
- § 9 Tests: the checks run on the steps' own seeded data, on their own ports, 127.0.0.1 only;
  no goldens change (no HTML change).
- § Conventions: `docs/architecture.md` in the same commit as the behaviour; no spec ids under
  `src/` or `tests/` (gated); signed commits without trailers.

### Deviation justifications

| Deviation | Why needed | Simpler alternative rejected because |
|-----------|-----------|--------------------------------------|
| 1. A `.view::after` exists on every page, 0 px tall, with a delayed transition. | The room must outlast the drop by a moment for WebKit (§2.1), and a transition can only delay a property the element already has. | Room always present (`.view:has(.list)::after` at 24 px) changes every list's bottom at rest; no room at all leaves the 12 px jump at the bottom the ruling asked to check for; a JavaScript `onEnd` timer is more mechanism for the same delay. |

## 4. Rabbit holes (resolved)

- **The drag-time class.** Read in SortableJS 1.15.7's source (above) and measured by the gate's
  `press`: `is-ghost` appears only once a drag starts, in both engines.
- **The vertical jump the ruling asked about.** Measured, then designed out (§2.1): with 12 px
  bars, the rule alone moved a list at its bottom 12 px down at the drag's start (both engines)
  and, in Chromium, back up at the drop; the room below removed the first, its delay WebKit's
  clamp at the drop. At the list's top nothing moved in any variant.
- **Playwright's scrollbars.** Chromium's headless shell hides its scrollbars and a Mac's are
  overlays, so the gate styles `.view::-webkit-scrollbar` (12 px) to make them take room in both
  engines; WebKit takes the style only if it is there before the page draws, so the gate adds it
  in an init script.
- **Self-review (adversarial, lean).** Could the gate or the smoke pass while the fix is
  broken? Mutants of the prototype's rule, each graded by the gate (`verify/mutants.py`, the
  stylesheet restored and compared after each): keyed on `is-chosen` (a press hides the
  bar) → `press` red; `overflow` on both axes → `down` red; the board hidden too → `board` red;
  no room below → `no-jump` red at the bottom; no delay → `no-jump` red after the drop in WebKit;
  no rule → `sideways` (WebKit), `edge-left` and `edge-right` (both) red, as on the base. Every
  hold asserts the drag started, so a drag that never lifted can't pass a "didn't scroll"
  check; `drag-down` and `drag-sideways` assert there is room to scroll first; `no-jump`
  asserts the bar took room before the drag.

## 5. Risks & open questions

- **The 24 px of room** covers bars up to that height; a platform with a thicker sideways bar
  would still see the difference at the list's bottom. None of the engines' default bars come
  near it (12–17 px).
- **The 0.2 s delay** is a frame count in disguise: a WebKit that lays out the bar's return
  later than that would clamp again. The gate's `no-jump` runs in WebKit, so the smoke's engine
  would show it.
- **Real Safari and iPad Safari** stay the maintainer's check (a non-goal, ruled).
- **Sibling in flight:** `touch-head-one-target` changes `cairn.css`'s coarse-pointer block and
  `widths.py`; this cycle's CSS is in the drag block, 1,200 lines away, and touches neither.

## 6. Verification strategy

- Red on the base, with the cycle's tests: step 18 alone fails in Chromium at `drag-edges`
  ("held at the side, the list scrolled from 881 to 160") and in WebKit at `drag-scrolled`
  ("from 881 px to 771 px"); step 24 passes in both (R4 holds on the base, a guard). The gate
  `--expect base` prints exactly `sideways` (WebKit), `edge-left` and `edge-right` (both) as
  failing, the rest passing.
- Green: the spec-id scan, lint, the suite, the gate `--expect fixed`, then the smoke in
  Chromium and in WebKit, each alone under the shared lock.
- Fail-once: the mutant runner above, on the built tree.
- For a person, not a gate: drag a row in a wide list in Safari on a Mac, near its sides and its
  bottom, with "Show scroll bars: Always" on and off (the maintainer's Safari checks).

---

*No `research/` briefs (lean path); the prototype's diff is [`research/prototype.patch`](research/prototype.patch).*
