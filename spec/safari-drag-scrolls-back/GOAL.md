# GOAL — Keep a list's sideways scroll while a row is dragged, in Safari as in Chromium

> **Origin spec.** The *what* and *why* — the locked contract `code-review` grades against.
> The *how* lives in [`PLAN.md`](PLAN.md) and [`TECH.md`](TECH.md) (written by `code-plan`).

- **slug:** safari-drag-scrolls-back
- **kind:** fix
- **appetite:** small · *one change to how a list's drag autoscrolls, the smoke's WebKit mark
  removed, and smoke checks for the three autoscrolls that must hold.*

## Problem

A project's list wider than its view scrolls sideways inside `.view`, with the task column, and
so each row's grip, pinned at the view's left edge (`list-wide-columns`, R6: dragging a task
"SHALL work as it does on `main`" while scrolled). In WebKit, dragging a row by its grip while
the list is scrolled sideways scrolls the list back towards its left edge as the row moves.
Smoke step 18's `drag-scrolled` check catches it, and `safari-and-touch` marked that check a
known WebKit failure that names this cycle's seed (`tests/browser/engine.py`, `DIFFER`;
`tests/browser/columns.py`, the `engine.known("drag-scrolled", …)` call).

### Measured (2026-12-03, base `4649a84`)

Probe: `.local/safari-drag-scrolls-back/probe.py` (not committed; its docstring has the run
line). It seeds step 18's County Fair (plus a 30-row section, so the list also scrolls down) and
step 24's Spring Fair on fresh copies per run, serves them on ports 8861 and 8862, and in each
engine measures four things with real pointer drags by the grip:

- **sideways**: step 18's check at 1280 by 900: the view scrolled to its right end, a row dragged
  onto another; the view's `scrollLeft` before → after.
- **edges**: the same list, a row held 10 px inside the view's left edge (scrolled right), then
  its right edge (scrolled left), 1.5 s each; `scrollLeft` before → after.
- **down**: the list at 1280 by 500, a row held 10 px above the view's bottom edge for 1.5 s;
  `scrollTop` before → after (the vertical autoscroll a long list needs).
- **board**: the board at 1024 by 800 (501 px to scroll), a card held 10 px inside its right
  edge for 1.5 s; the board's `scrollLeft` before → after.

As shipped (host a Mac, arm64; Playwright 1.65.2, WebKit 27.2, Chromium 159):

| | sideways | edge left | edge right | down | board |
|---|---|---|---|---|---|
| Chromium | 881 → 881 | 881 → **0** | 24 → **905** | 0 → 1012 | 0 → 501 |
| WebKit | 881 → **851** (another run **751**) | 881 → **131** | 24 → **160** | 0 → 500 | 0 → 501 |

The row lands where it is let go in every run. Two findings beyond the seed:

1. **WebKit's movement is SortableJS's own autoscroll, on the native drag path.** Its list
   Sortables report `nativeDraggable: true`, `supportPointer: false`: SortableJS 1.15.7 runs its
   own autoscroll on `dragover` for Safari (it assumes macOS Safari has none), on both axes, in a
   30 px zone at each edge of the scrolling box. The pinned grip sits 7 px from the view's left
   edge, inside that zone, so a drag that starts there scrolls the list left. (The seed said its
   mouse path; the measurement says the native one.)
2. **Chromium's own drag autoscroll scrolls the list sideways too**, to its end, when a row is
   held at the view's edge. That is the browser's, not SortableJS's: with the lists made with
   `scroll: false`, Chromium still scrolls sideways at the edges and still scrolls down.

Candidate options were measured the same way, merged into the list's Sortables only (never a
board's) by the probe, with no source change:

| candidate (list only) | Chromium: sideways · edges · down | WebKit: sideways · edges · down | board (both) |
|---|---|---|---|
| `scroll: false` (the seed's control) | holds · **scrolls** · scrolls | holds · holds · **lost (0 → 0)** | 0 → 501 |
| `scrollFn` that applies only the vertical step | holds · **scrolls** · scrolls | holds · holds · scrolls | 0 → 501 |
| `forceFallback: true` and the same `scrollFn` | holds · holds · scrolls | holds · holds · scrolls | 0 → 501 |
| a style: `.view` is `overflow-x: hidden` while a list's item is held (no option) | holds · holds · scrolls | holds · holds · scrolls | 0 → 501 |

**Where it came from: `list-wide-columns` (#22, `1261aa4`).** The lists' Sortables have used
SortableJS's default `scroll` since the spike (`09b58fd`, pre-factory, by `git blame -w`), and
the list has scrolled sideways inside `.view` since custom-field columns (`7b71a68`,
pre-factory). What `list-wide-columns` added is the pinned task column (`position: sticky` at the
view's left edge), which put the grip inside the autoscroll zone while scrolled, and R6's promise
that dragging works there; its smoke check ran only in Chromium. On its parent the grip scrolls
off with the row, so the step-18 drag can't be made there (confirmed by reading the parent's
CSS, not by a run: step 18's seed and helpers don't exist on that parent).

## Outcome / vision

Dragging a row in a list that scrolls sideways leaves the sideways scroll alone, in Safari as in
Chromium: the task column stays pinned, the columns you scrolled to stay in view, and the row
lands where you let it go. A long list still scrolls up and down under a row dragged near its
top or bottom edge, and a board still scrolls sideways under a card dragged near its side, as
its columns are meant to. The change is small enough to read in one place.

## Acceptance criteria (the contract)

- **R1** — WHEN a row or a section is dragged by its grip on a list scrolled sideways, in
  Chromium or WebKit, the list's sideways scroll SHALL stay where it was, and the item SHALL
  land where it is let go.
- **R2** — WHILE a row is held by its grip near the left or right edge of the view of a list
  wider than its view, in Chromium or WebKit, the list SHALL NOT scroll sideways.
- **R3** — WHILE a row is held by its grip near the top or bottom edge of the view of a list
  longer than its view, in Chromium or WebKit, the list SHALL scroll that way, as it does on
  `main`.
- **R4** — WHILE a card is held by its grip near the left or right edge of a board wider than
  its view, in Chromium or WebKit, the board SHALL scroll sideways that way, as it does on
  `main`.
- **R5** — The smoke's known-WebKit-failure mark for step 18's `drag-scrolled` check SHALL be
  gone (its `engine.DIFFER` entry and its `engine.known` call), and the check SHALL pass in both
  engines.
- **R6** — The smoke SHALL show R2 and R3 in step 18 and R4 in step 24, in both engines, with the
  console free of errors.

## Non-goals (no-gos)

- The board's autoscroll: it keeps both axes, unchanged (the maintainer's ruling below).
- How a drag looks, where the grip sits, and the SortableJS version.
- Phone widths: a list doesn't scroll sideways there (`list-wide-columns` R5).
- Firefox: not one of the smoke's engines.
- A machine check in Safari itself: Playwright's WebKit stands in for it, as in
  `safari-and-touch`; a look in Safari on a Mac is the maintainer's, at review.
- The touch-head cell and smoke step 22's touch checks (`touch-head-one-target`, in flight).

## Clarifications

- **Q:** Should a list's drag autoscroll keep the sideways axis at all, and does the board's? —
  **A:** The list's drag autoscroll goes vertical only: sideways autoscroll is off for the list.
  The board keeps autoscroll on both axes, since its columns scroll sideways by design. (Ruled
  by the maintainer, by chat to the foreman, 2026-12-03.)
  - *Sub-note (code fact the ruling didn't foresee, readings agree; 2026-12-03):* Chromium's own
    drag autoscroll also scrolls the list sideways when a row is held at the view's edge
    (Measured: 881 → 0, 24 → 905). The ruling's words are the list's, in any engine, so R2 holds
    in both.
- **Q1 — The mechanism.** Options weighed at shaping (Measured, the candidates table): **A.** a
  `scrollFn` on the list's Sortables that applies only the vertical step (fails R2 in Chromium,
  whose own autoscroll it doesn't govern); **B.** `forceFallback: true` and that `scrollFn` (holds
  in both engines, but moves the list's desktop drag onto SortableJS's fallback path); **C.** one
  style rule making `.view` `overflow-x: hidden` while a list's item is held (holds in both
  engines, no option, no JavaScript); a sideways-only `scrollSensitivity` doesn't exist in
  SortableJS. — **A:** C. The list's sideways scroll is held by CSS: `.view` is
  `overflow-x: hidden` only while a list's row or section is actually being dragged, not merely
  pressed, keyed on a state that exists only during a drag. A pure-CSS selector on a SortableJS
  drag-time class is preferred, if one is set only once a drag starts in both engines' paths;
  failing that, one class set and cleared in the list's `onStart`/`onEnd`, in one place. A press
  without a drag leaves the scrollbar alone. The plan shows which it chose and why. (Ruled by the
  foreman, 2026-12-03.)
- **Q:** Where scrollbars take room (not macOS's default), the view's sideways scrollbar goes
  for the length of a list's drag. Is that acceptable? — **A:** Yes, a known cost. The plan
  checks, with a probe line, that the list's vertical position doesn't jump when the drag starts
  or ends, in either engine. (Ruled by the foreman, 2026-12-03.)
  - *2026-12-03 (review cycle 1, the foreman's ruling on D1 and F1):* with overlay scrollbars
    nothing moves, before, during or after a drag. Where scrollbars take room, a list scrolled to
    within the bar's height of its bottom may move by up to that height when a drag starts. That
    is the same accepted cost as the bar going for the drag, and isn't worth a timer or a
    measurement in JavaScript.
- **Q:** Where did the defect come from? — **A:** Escaped from `list-wide-columns` (Measured,
  "Where it came from"). (Recorded by the foreman, 2026-12-03.)
- **Q:** Is a check in Safari itself out of scope? — **A:** Yes, as the Non-goals say; it is on
  the maintainer's own checks in Safari. (Ruled by the foreman, 2026-12-03.)

## Related materials

- Seed: [`issues/safari-drag-scrolls-back.md`](../../issues/safari-drag-scrolls-back.md)
- `spec/list-wide-columns/` (R6, the pinned task column and the sideways scroll; where the
  defect came from)
- `spec/safari-and-touch/` (the WebKit smoke, its probe and the `drag-scrolled` mark)
- `src/cairn/web/static/js/cairn.js` (`DRAG`, `sortables`), `src/cairn/web/static/css/cairn.css`
  (`.view`, `.board`, `.list__task`), `src/cairn/web/static/js/Sortable.min.js` (1.15.7, its
  `scroll` plugin)
- `tests/browser/columns.py` (step 18, `drag-scrolled`), `tests/browser/board.py` (step 24),
  `tests/browser/engine.py` (`DIFFER`, `known`)
