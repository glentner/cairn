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
- **Q1 — The mechanism.** [NEEDS CLARIFICATION: which one change makes a list's drag
  autoscroll vertical only, in both engines?] Judged on which is simplest to read and holds in
  both engines (Measured, the candidates table):
  - **A.** A `scrollFn` on the list's Sortables that applies only the vertical step. One small
    function, but it governs only SortableJS's own autoscroll: Chromium's native one still
    scrolls the list sideways at its edges, so it fails R2 in Chromium.
  - **B.** `forceFallback: true` and that `scrollFn` on the list's Sortables. Holds in both
    engines, but swaps the list's desktop drag for SortableJS's fallback (its own clone follows
    the pointer, not the browser's drag image), so the list and the board drag differently, and
    every smoke step that drags a row runs on a new path. Two options and a function.
  - **C. Recommended.** One style rule: while a list's row or section is held, `.view` is
    `overflow-x: hidden` (for instance `.view:has(.list .is-chosen)`). A box hidden on an axis
    keeps its scroll position but isn't user-scrollable on it, and both engines' autoscrolls
    (SortableJS's checks `overflow-x` for `auto` or `scroll`; Chromium's scrolls only
    user-scrollable axes) leave it alone, while `overflow-y: auto` keeps the vertical one. No
    option and no JavaScript; it holds by construction in both engines and reads as the ruling.
    Costs to weigh in the plan: SortableJS sets its chosen class on press, so a press without a
    drag hides the sideways scrollbar until release, and where scrollbars take room (not
    macOS's default) the bar goes while a row is held; a class set by the drag's `onStart` and
    cleared by `onEnd` would avoid the first.
  - (Not offered: a smaller `scrollSensitivity` on the sideways edge. SortableJS has one
    sensitivity for both axes, so it can't narrow one alone without a `scrollFn`; and moving the
    grip out of the edge zone would change the pinned column's layout and still leave Chromium's
    edge autoscroll.)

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
