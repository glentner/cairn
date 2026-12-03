# 04 — Focus clear of the pinned column (R9)

Scope: the absorbed seed `issues/list-wide-columns-focus-under-pin.md`, which proposed
`scroll-padding-inline-start` on `.view` once the task column has a width as one CSS value.
Rewritten after the adversarial review (F2): the CSS design of the first draft doesn't close R9.

## Why CSS can't (F2)

- `.view` is the scroll container and the task column's width is a variable on `.list`, its
  descendant: custom properties inherit downward only, and `.view` sits outside the morphed
  region, so the view can't carry it.
- The first draft put `scroll-margin-inline-start: --task-w + gap` on the cells instead. The
  review's probes (`wide.html`, `pane.html`, `probe3/5/6.py`) showed Chromium ignores an
  element's scroll margin when the element is already inside the scrollport — which a cell under
  the pin is — so Shift+Tab from one field cell to its neighbour still lands under the pin.
- With the pane open, the list's scroll area runs on past the list by the pane's width, the
  task column's `1fr` takes the extra room, and the pin is wider than `--task-w` (the list's
  floor), so even a margin that applied would be short.

The pinned column's width is a fact of layout, not of a variable, wherever the slack goes.

## Design

One `focusin` listener on `#view`, at 720 px and up: when the focused element is in a list line
(`.list__head` or `.task-row`, subtask rows included) and not inside its `.list__task`, it
measures that same line's pinned `.list__task` right edge against the element's left, and if
the element starts left of the pin's edge plus the gap, scrolls the view left by the shortfall.
Nothing else: no variable, no margin, one measurement per focus. It reads the layout the
browser drew, so it holds at the default width, at a set one, with the pane open, in a subtask
row and on a head handle alike.

## Probe F2 (re-run; Chromium headless shell; static pages from the review's `wide.html` and
`pane.html`, the margin rule removed, a head line with handles and a subtask row added)

For each case: scroll the view to its right end, focus the control after the target without
scrolling, scroll to the end again, Shift+Tab onto the target; pass = the target is focused, its
left ≥ its line's pin right, and `elementFromPoint` at its centre is the target. `pre` is the
target's left minus the pin's right before the Shift+Tab (negative: under the pin or off view).

| page | rule | task width | first field cell | subtask's first field cell | Assignee handle | first field handle |
|---|---|---|---|---|---|---|
| wide (900 px view) | none (`main`) | unset | FAIL (196 < 264) | FAIL | FAIL | FAIL |
| wide | none | 300 px | FAIL (196 < 304) | FAIL | FAIL | FAIL |
| wide | listener | unset | ok (272 ≥ 264) | ok | ok | ok |
| wide | listener | 300 px | ok (312 ≥ 304) | ok | ok | ok |
| pane (1300 px view, 480 px scroll-padding) | none | unset | FAIL (400 < 528) | FAIL | FAIL | FAIL |
| pane | none | 300 px | FAIL (176 < 304) | FAIL | ok* | FAIL |
| pane | listener | unset | ok (536 ≥ 528) | ok | ok | ok |
| pane | listener | 300 px | ok (312 ≥ 304) | ok | ok | ok |

\* the browser's own scroll happened to clear the pin there, which is why each check prints its
precondition. The listener ran synchronously in `focusin` and the browser's focus scroll did
not undo it; with the pane open and the task column unset, the pin is 528 px from the view's
edge, not the 260 px `--task-w` would give — the review's point.

## Verification

Browser step (R11): scroll the list to its right end; Shift+Tab back to the first field cell;
assert the cell's left ≥ its line's pinned cell's right and `elementFromPoint` at its centre
lands in it, at the default task width and at a set one, with the chevrons' column showing;
again with the pane open; on a subtask row's first field cell; on the Assignee handle and the
first field's handle in the head. Each prints its precondition. Fail-once: with the listener
removed, the checks are red (they are red on `main`).
