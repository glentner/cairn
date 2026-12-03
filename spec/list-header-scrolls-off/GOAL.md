# GOAL — Keep the project header in view when the list scrolls sideways

> **Origin spec.** The *what* and *why* — the locked contract `code-review` grades against.
> The *how* lives in [`PLAN.md`](PLAN.md) and [`TECH.md`](TECH.md) (written by `code-plan`).

- **slug:** list-header-scrolls-off
- **kind:** fix
- **appetite:** small · *the lines of a project's view above and around its columns pin at the
  left the way the list's own full-width lines already do, plus checks in the wide-list browser
  step.*

## Problem

A project's list wider than its view scrolls sideways inside the view (`.view` in
`src/cairn/web/static/css/cairn.css`). Since `list-wide-columns` the task column, the column
names, section and lane heads and the add rows stay at the left as it scrolls. The project header
above the list (`.project__header` in `src/cairn/web/templates/projects/list.html`: the name, the
sharing pills, the sort and group control, attachments, "Show completed", settings) does not: it
is in the same scroller, unpinned, and slides off to the left. At the right end of a wide list
nothing of it is left to see or use.

The same is true of the other lines of a project's view that are not columns: an archived
project's notice under the header scrolls off with it, and an empty project's "A fresh project"
message is centred on the whole width of the list, so on a wide one it starts half off the
right of the view before anything has scrolled.

**Measured** on `53e6290` (`.local/list-header-scrolls-off/probe.py`, Chromium; the Long Table of
`tests/browser/widths.py`, ten text columns and a number column; boxes in px from the view's left
edge, the view's content box being 32–1160 at 1440 and 32–992 at 1024):

| Width | Scrolled to | Header box | Title (h1) | Title in view |
|---|---|---|---|---|
| 1440 | left end | 32–1160 | 54–161 | yes |
| 1440 | right end (1156 px) | −1124–4 | −1102–−995 | no; the header's last 4 px show |
| 1440, a task's pane open | right end (1628 px) | −1596–−468 | −1574–−1467 | no; none of it shows |
| 1024, mouse | right end (1324 px) | −1292–−332 | in the top bar | the header is wholly gone |
| 1024, touch | right end (1348 px) | −1316–−356 | in the top bar | the header is wholly gone |
| 375, phone | (no sideways scroll) | 16–359 | in the top bar | as designed |

An archived, empty project with the same columns and a long name, at 1440: the header and the
archived notice both 32–1160 at the left end and −1096–32 at the right end; the empty state spans
32–2312 (the list's width), its mark and title centred near 1172, past the view's right edge at
the left end (screenshots `1440-bare-left.png`, `1440-bare-right.png`).

**Where it came from:** pre-factory. A project's list first grew wider than its view with custom
fields as columns (`7b71a68`, `.list--fields { min-width: calc(580px + var(--fields-w)) }`); its
parent has no field columns, so nothing there scrolls sideways. `list-wide-columns` (#22,
`1261aa4`) pinned the task column and the list's full-width lines and made more lists scroll, and
its review seeded the header (`spec/list-wide-columns/REVIEW.md`, S2); no R-ID of that cycle or of
`list-column-widths` (#34, which names it as a non-goal) covers the header.

## Outcome / vision

However far a project's list is scrolled sideways, the view reads as one page: the project's
name, sharing and controls stay at the top left where they were, any notice under them stays
readable, and only the columns move. The header pins the way the list's section heads and add
rows already do, by the same construction, so a reader of `cairn.css` finds one way the view's
lines stay at the left, not two.

## Acceptance criteria (the contract)

"Desktop and tablet width" is 720 px and up, mouse or touch (`list-wide-columns` R1). "A wide
list" is one whose columns need more than its view, as the Long Table at 1440 and 1024.

- **R1** — WHILE a wide list at desktop or tablet width is scrolled sideways to any position, its
  project header SHALL stay in view at the left, as the task column does: the header wholly
  inside the view and no wider than it, its name (where the header draws it) and each of its
  controls visible. [NEEDS CLARIFICATION: Q1, whether it first moves as far as the task column
  does or never moves.]
- **R2** — WHILE the header is pinned, each of its controls SHALL work as it does at the list's
  left end: a click at a control's centre lands on that control, and the sort and group menu
  opens beside its control.
- **R3** — WHILE a wide list of an archived project is scrolled sideways, its archived notice and
  its Unarchive button SHALL stay in view at the left, as the header does. [NEEDS CLARIFICATION:
  Q2, scope.]
- **R4** — WHEN a project with no tasks has a wide list, its empty state (the mark, the title and
  the line under it) SHALL lie wholly inside the view at either end of the sideways scroll.
  [NEEDS CLARIFICATION: Q2, scope.]
- **R5** — On a list that is not wide, and on a wide list at its left end, the header and the
  notice SHALL be drawn and move as they do on `main`: the header's box within 1 px of `main`'s
  at the same width, and, as the view scrolls down, the header scrolling up out of view with the
  page while the column names stay pinned at the top.
- **R6** — At phone width (375 px) the header, the notice and the empty state SHALL look and
  behave as they do on `main` (`list-wide-columns` R5 holds: nothing scrolls sideways).
- **R7** — The browser smoke's wide-list step SHALL show R1, R2, R3 and R4 at 1440 by 960 and at
  1024 by 800 with a mouse, and at 1024 by 800 with touch, scrolled to both ends, with the console
  free of errors. [NEEDS CLARIFICATION: Q4, which step file.]

## Non-goals (no-gos)

- Pinning the header at the top as the view scrolls down: it scrolls up with the page as today.
- Moving the header out of the view's scroller, or any change to how the view or the list scroll.
- Changing the header's contents, its controls or how it wraps.
- What an open task pane covers of the header (on `main` its right-hand controls lie under the
  pane at any scroll). [NEEDS CLARIFICATION: Q3.]
- My Tasks and any other view: they don't scroll sideways.
- Phone width (R6).

## Clarifications

- **Q1:** How far does the header move before it pins? [NEEDS CLARIFICATION: Q1]
  - (a) **Recommended.** As far as the task column and the section heads do (about the view's
    left padding), then it pins with them, so the header's left keeps its line with the list's
    pinned lines at every scroll; the same construction the list's full-width lines use
    (`list-wide-columns` R6: "stay in view at the left, as the task column does").
  - (b) Not at all: it stays exactly where it is at the left end, so the pinned list lines end
    up about 30 px left of it once scrolled.
- **Q2:** Which lines are in scope? [NEEDS CLARIFICATION: Q2]
  - (a) The header only (R1, R2); the archived notice and the empty state are filed as seeds.
  - (b) **Recommended.** The whole class, R1 to R4: the header, the archived notice and the empty
    state are the lines of a project's view that are not columns and are not yet pinned, and the
    probe found all three broken by the same cause. Fixing one leaves the next finding of the
    class for another cycle; each is a line of the same rule.
- **Q3:** With a task's pane open (1100 px and up), should the pinned header stop short of the
  pane, as the section heads and add rows do (`--pane-room`)? [NEEDS CLARIFICATION: Q3]
  - (a) **Recommended.** No, a non-goal: the header stays full width and its right-hand controls
    lie under the pane as they do on `main` at any scroll. Stopping short would rewrap a long
    name's header each time the pane opens or closes and jump the list under it; worth its own
    seed if wanted.
  - (b) Yes: the header (and the notice) stop short of an open pane, so attachments, "Show
    completed" and settings stay in reach beside it; an R-ID for it joins R1.
- **Q4:** Where do the browser checks live? `tests/browser/` is the Safari smoke cycle's.
  [NEEDS CLARIFICATION: Q4]
  - (a) **Recommended.** In step 18, `tests/browser/columns.py`, the wide-list step the seed
    names: its project already scrolls, so the checks are a few measurements and an archived,
    empty sibling project in its seed; no new step, port or `smoke.py` change. The Safari cycle
    may touch the same file; the merge is ours to take after it.
  - (b) A new step 23 (`tests/browser/header.py`, its own port) registered in `smoke.py`: no
    overlap with `columns.py`, but a `smoke.py` edit and a step's start-up cost.

## Related materials

- Seed: `issues/list-header-scrolls-off.md` (`ROADMAP.md`, "Keep the project header in view when
  the list scrolls sideways")
- Found by: `spec/list-wide-columns/REVIEW.md`, cycle 1, seeded observation S2
- Earlier contracts on the same lines: `spec/list-wide-columns/GOAL.md` (R1, R5, R6),
  `spec/list-column-widths/GOAL.md` (non-goal), `spec/list-sort/GOAL.md` R8 and
  `spec/section-groups/GOAL.md` R8 (the header's view control)
- Source: `src/cairn/web/static/css/cairn.css` (`.view`, `.project__header`, the list's pinned
  lines under "The task column"), `src/cairn/web/templates/projects/list.html`,
  `components/empty.html`
- Probe and screenshots: `.local/list-header-scrolls-off/` (not committed)
