---
slug: subtasks-open-like-a-drawer
title: 'Subtasks open like a drawer: no view transition on a swap in place'
kind: fix
appetite: small
status: in_review
branch: subtasks-open-like-a-drawer
base: main
current_phase: done
last_updated: '2026-12-04'
phases:
- id: P1
  name: Swaps in place run no view transition; a branch opens and closes like a drawer
  status: done
  satisfies:
  - R1
  - R2
  - R3
  depends_on: []
  parallel: false
  hammerable: false
  hill: downhill
  verify: uv run ruff check . && uv run ruff format --check . && uv run pytest && uv run python -m tests.browser.smoke --steps 16-16 && uv run python -m tests.browser.smoke --steps 16-16 --engine webkit
review:
  last_reviewed_commit: ''
  verdict: ''
  blocked_reason: ''
  cycle: 0
---

# TECH.md — Subtasks open like a drawer

- **Vision / requirements (locked):** [`GOAL.md`](GOAL.md) — R-IDs are the contract.
- **Backing research:** the 2026-12-04 measurement (GOAL § Problem); lean plan, no PLAN.md.

## Design

**R1, opt-in.** `globalViewTransitions` goes off in `base.html`'s htmx config, and a swap that
navigates to another page asks for one with `transition:true` in its `hx-swap`: the sidebar's
links, a task's project chips (`task_row.html`, `task_homes.html`) and a person's team chips
(`people/person.html`). Every other swap (a branch, the pane, a row, a redraw, a dialog) runs
none by default, so nothing has to opt out and a new swap is in place unless it says otherwise.
The click-replay in `cairn.js` stays for the navigations that keep a transition; the redraw's
explicit `transition: false` and the chevron case in its comment are dead and go.

**R2.** The chevron's swap settles at once (`settle:0ms`, set in `htmx:beforeSwap` for a
chevron's request only), so `.htmx-added` is added and removed in the same task and the re-sent
row never paints faded. A task or subtask just added keeps its fade (non-goal).

**R3.** A CSS `height` transition on `.task-kids` (`--mid`, `--ease`), which `cairn.js` drives
between 0 and the height the kids take at rest; they clip vertically only while they move
(`.is-moving`), so focus rings show at rest. Opening: the chevron's swap settles at once, then
the new kids start at 0 and ease to full, and their inline height is dropped when done.
Closing: on the chevron's request the kids ease to 0 at once, and the swap waits out what is
left of the motion (`swap:<ms>`), so the closed branch lands when they are already gone. The
duration is read from the computed style, so prefers-reduced-motion's 1 ms global rule shows
the end state at once. A failed close opens the kids again. (A `grid-template-rows` 0fr→1fr on
the branch was tried first: with the task's row as a second track, the row stretched and the
kids lagged the branch's box, so the height transition is the simpler exact one.)

**Measured** (`measure.py`, Chromium, 20 tasks, medians; ms from the click): before, the change
was fully shown when the view transition finished, expand 303 (open) / 309 (close), pane 318 at
1x, 346 / 327 / 340 at 4x CPU, longest frame 33–67 ms. After, no transition: an open's rows are
in the DOM at 9 ms and painted at 22 ms (25 / 31 at 4x), then ease open over 200 ms; a close
starts moving at the click and is swapped at 206 ms (216 at 4x), as its 200 ms motion ends; the
pane is in at 7 ms (20 at 4x); longest frame 17 ms, no janky frames.

## P1 — Swaps in place run no view transition; a branch opens and closes like a drawer

- [x] Red on base: a template test (`tests/test_view_transitions.py`) that the htmx config turns
      global transitions off, and that only swaps into `#view` that push a URL ask for one.
- [x] Red on base: step 16 checks that opening and closing a branch starts no view transition,
      that its row runs no fade, and that the branch's height moves through the motion.
- [x] Config, templates, `cairn.js`, `cairn.css`; AGENTS.md § Invariants 8 gains the rule.
- [x] Goldens rewritten in their own commit if the chips' markup moves them.
- [x] Before/after click→shown numbers with the investigation's `measure.py`.
