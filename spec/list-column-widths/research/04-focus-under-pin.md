# 04 — Focus clear of the pinned column (R9)

Scope: the absorbed seed `issues/list-wide-columns-focus-under-pin.md`, which proposed
`scroll-padding-inline-start` on `.view` once the task column has a width as one CSS value.

## The obstacle

`.view` is the scroll container; the task column's width is a var on `.list`, its descendant.
Custom properties inherit downward only, so `.view` can't read it, and `.view` sits outside
the morphed region, so the template can't draw onto it either. `scroll-padding` on `.view`
would also act on the pinned cells themselves.

`scroll-margin-inline-start` on the focused element does the same job from the other side, and
the element inherits `--task-w` from the list.

## Probe C/D (Chromium headless shell, static page; lab under `$TMPDIR`, deleted)

An 800 px view, a 2000 px list, a sticky task column 300 px wide, ten button cells a row;
scroll to the right end, focus a control after the list, Shift+Tab back to the first field cell:

| rule | cell left | pinned right | `elementFromPoint` at the cell's centre |
|---|---|---|---|
| none (main today) | 180 | 298 | not the cell (the pin) — the bug reproduces |
| `scroll-padding-left: 300px` on the view | 330 | 322 | the cell |
| `scroll-margin-left: 300px` on the cells | 348 | 340 | the cell |
| `scroll-margin-inline-start: 300px` on the cells | 348 | 340 | the cell |

Shift+Tab onto a pinned checkbox from a scrolled list scrolls to its static place with or
without the rule (26 px baseline, 0 with), so pinned controls must not carry the margin; a
programmatic `.focus()` on one doesn't scroll at all.

## Design

At 720 px and up, every descendant of a list line's cells after `task-end` (`.task-row` and
`.list__head` children other than `.list__task`, subtask rows included) gets
`scroll-margin-inline-start: calc(var(--task-w) + var(--s2))`. `--task-w` is the set width, or
the floor the list overflows at (brief 02), which is exactly the pinned column's width whenever
there is sideways scroll to do; the extra gap covers the hairline and the sticky offset. Field
handles sit in head cells after `task-end` and get it too; the task column's own handle is
pinned and doesn't.

No script measures anything; the seed's "fix by construction" holds.

## Verification

Smoke (R11): scroll the list to its right end; Shift+Tab back to the first field cell; assert
the cell's left ≥ the pinned column's right and `elementFromPoint` at its centre lands in it,
at the default task width and again after setting one; the same for a field handle in the head.
Fail-once: with the rule deleted, the check is red (it is red on `main`).
