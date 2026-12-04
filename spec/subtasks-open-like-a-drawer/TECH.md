---
slug: subtasks-open-like-a-drawer
title: 'Subtasks open like a drawer: no view transition on a swap in place'
kind: fix
appetite: small
status: in_progress
branch: subtasks-open-like-a-drawer
base: main
current_phase: P1
last_updated: '2026-12-04'
phases:
- id: P1
  name: Swaps in place run no view transition; a branch opens and closes like a drawer
  status: pending
  satisfies:
  - R1
  - R2
  - R3
  depends_on: []
  parallel: false
  hammerable: false
  hill: uphill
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

**R3.** A `.task-branch` is a one-column grid of two rows, the task and its kids
(`auto 1fr`); `.is-shut` makes it `auto 0fr`, and `grid-template-rows` transitions over
`--mid`. The kids clip vertically only while they move (`.is-moving`), so focus rings and
popovers show at rest. Opening: after the chevron's swap settles, the new branch starts shut and
opens. Closing: on the chevron's request the branch shuts at once, and the swap waits out what
is left of the motion (`swap:<ms>`), so the closed branch lands when the kids are already gone.
The duration is read from the computed style, so prefers-reduced-motion's 1 ms global rule
shows the end state at once. A failed close opens the branch again.

## P1 — Swaps in place run no view transition; a branch opens and closes like a drawer

- [ ] Red on base: a template test (`tests/test_view_transitions.py`) that the htmx config turns
      global transitions off, and that only swaps into `#view` that push a URL ask for one.
- [ ] Red on base: step 16 checks that opening and closing a branch starts no view transition,
      that its row runs no fade, and that the branch's height moves through the motion.
- [ ] Config, templates, `cairn.js`, `cairn.css`; AGENTS.md § Invariants 8 gains the rule.
- [ ] Goldens rewritten in their own commit if the chips' markup moves them.
- [ ] Before/after click→shown numbers with the investigation's `measure.py`.
