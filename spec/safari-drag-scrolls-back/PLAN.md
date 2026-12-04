# PLAN — Keep a list's sideways scroll while a row is dragged, in Safari as in Chromium

> **Status:** Draft for review · **Last updated:** 2026-12-03
> **Authoritative technical design.** The *how*. Vision/contract is [`GOAL.md`](GOAL.md);
> the phased executable roadmap is [`TECH.md`](TECH.md). The lean path: no research fan-out;
> the prototype's diff is [`research/prototype.patch`](research/prototype.patch).
>
> **Amended 2026-12-03 (review cycle 1, F1 and D1; the foreman's ruling in `REVIEW.md`):** the
> design is the one rule alone. The two `.view::after` rules and their 0.2 s delay are gone: a
> row held at the bottom of a list scrolled to its bottom autoscrolled into their room, and the
> list snapped back 24 px after the drop with overlay scrollbars, the default (9 px with bars
> that take room). Where bars take room, a list within the bar's height of its bottom may move by
> up to that height when a drag starts: the accepted cost (the GOAL's dated note). The text below
> is amended to match; the prototype patch is the first build's record.

## 1. Summary

While a list's row or section is being dragged, `.view` is `overflow-x: hidden`: it keeps its
sideways scroll, and no autoscroll may move it on that axis, SortableJS's (Safari's) or the
browser's (Chromium's), while `overflow-y: auto` keeps the vertical one. The rule keys on
SortableJS's ghost class, which a drag sets when it starts and a press never does, so it is pure
CSS in one place. Where scrollbars take room, the sideways bar goes for the drag, and a list
scrolled to within its height of the bottom may move by up to that height as the drag starts;
with overlay scrollbars nothing moves. A board's drag is untouched. The smoke's WebKit mark goes, and steps 18 and 24 gain the
three autoscroll checks.

## 2. Design

### 2.1 The rule (`src/cairn/web/static/css/cairn.css`, after "While dragging")

```css
.view:has(.list .is-ghost) { overflow-x: hidden; }
```

with one comment above it saying what it does and why (below).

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
- **The bar's going (the known cost, ruled).** Where scrollbars take room (Windows, Linux, a
  Mac set to always show them), the sideways bar goes for the drag and the view grows by its
  height. At the list's bottom that lowers the furthest the view can scroll, so a list scrolled
  to within the bar's height of its bottom moves down by up to that height as the drag begins
  (measured with 12 px bars: 1157 → 1145, both engines). With overlay bars, the default on a
  Mac, nothing moves. The first build added room after the list to give the height back; review
  cycle 1 found a held row autoscrolled into it and the list snapped back after the drop (F1),
  and the ruling took the one rule alone.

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
    lifted again and held 10 px below its top (two lifts: P1's amendment); `scrollTop` rose by
    more than 60 px, then fell by more than 60.
  - `press_holds`, check `press-holds` (review cycle 1, O1): a grip pressed and held still half
    a second, then let go; the view's `overflow-x` is as before the press throughout.
  - The module docstring names the drag checks and the press.
- `tests/browser/board.py` (step 24), check `drag-sideways`, after `archived-column`: with the
  board by Stage at 1440 and more than 100 px to scroll (asserted), the first column's first
  card held 10 px inside the board's right edge, then lifted again and held inside its left
  edge (two lifts since review cycle 2, N1, as `drag_down`); `scrollLeft` rose by more than 100,
  then fell by more than 100; let go there, the card is back in its column and every column
  holds the cards it did. The module docstring says so.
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
- **Adds:** while a list's item is dragged, the view is hidden sideways.
- **Cost:** one production line of CSS and a five-line comment; no script, template or Python.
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

The rulings' checks: `press` (a press leaves the scrollbar alone; also step 18's `press-holds`,
added in review cycle 1) and `no-jump` in the gate (with overlay bars the list's vertical
position holds as a drag starts and ends, at its top and its bottom, and a row held at the
bottom edge and let go there leaves the view where the drag left it; with bars that take room
the top holds and the bottom moves by no more than the bar's height; both engines).

## 3. Invariant gate (AGENTS.md constitution check)

Walked from the GOAL and again against the design. Touched: § 8, § 9 and § Conventions. No
high-blast-radius path; `src/cairn/web/static/` is in the coupled core with `assets.py`, which
needs no edit (`assets.VERSION` digests `static/` itself).

- § 8 Built for every width (B18): nothing is reachable only by hover or a key; the phone keeps
  its layout (no sideways scroll there, so the rule changes nothing); touch drags
  take the same rule (the fallback path sets the ghost class too).
- § 8 Vendored only, the service worker by `assets.VERSION`: no new asset; SortableJS unchanged.
- § 9 Tests: the checks run on the steps' own seeded data, on their own ports, 127.0.0.1 only;
  no goldens change (no HTML change).
- § Conventions: `docs/architecture.md` in the same commit as the behaviour; no spec ids under
  `src/` or `tests/` (gated); signed commits without trailers.

### Deviation justifications

| Deviation | Why needed | Simpler alternative rejected because |
|-----------|-----------|--------------------------------------|
| — | None (review cycle 1 removed the first build's one row, the `.view::after` room and its delay). | — |

## 4. Rabbit holes (resolved)

- **The drag-time class.** Read in SortableJS 1.15.7's source (above) and measured by the gate's
  `press`: `is-ghost` appears only once a drag starts, in both engines.
- **The vertical jump the ruling asked about.** Measured (§2.1): with 12 px bars, the rule
  moves a list at its bottom 12 px down at the drag's start (both engines) and, in Chromium,
  back up at the drop; at its top nothing moves; with overlay bars nothing moves anywhere. The
  first build's room below hid the first and caused a 24 px snap-back with overlay bars (F1);
  the amended ruling accepts the first.
- **Playwright's scrollbars.** Chromium's headless shell hides its scrollbars and a Mac's are
  overlays, so the gate styles `.view::-webkit-scrollbar` (12 px) to make them take room in both
  engines; WebKit takes the style only if it is there before the page draws, so the gate adds it
  in an init script.
- **Self-review (adversarial, lean).** Could the gate or the smoke pass while the fix is
  broken? Mutants of the prototype's rule, each graded by the gate (`verify/mutants.py`, the
  stylesheet restored and compared after each): keyed on `is-chosen` (a press hides the
  bar) → `press` red; `overflow` on both axes → `down` red; the board hidden too → `board` red;
  the first build's room after the list put back (no delay) → `no-jump` red (the overlay snap);
  no rule → `sideways` (WebKit) red; and keyed on `is-chosen` turns step 18's `press-holds` red
  too. Every
  hold asserts the drag started, so a drag that never lifted can't pass a "didn't scroll"
  check; `drag-down` and `drag-sideways` assert there is room to scroll first; `no-jump`
  asserts the bars took no room (overlay) or some (room) before the drag.

## 5. Risks & open questions

- **The bar's height at the bottom.** Where bars take room, a list within that height of its
  bottom moves by up to it as a drag starts (ruled acceptable; the gate bounds it).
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
