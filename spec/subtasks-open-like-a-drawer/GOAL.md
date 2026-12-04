# GOAL — Subtasks open like a drawer: no view transition on a swap in place

> **Origin spec.** The *what* and *why* — the locked contract `code-review` grades against.
> The *how* lives in [`TECH.md`](TECH.md).

- **slug:** subtasks-open-like-a-drawer
- **kind:** fix
- **appetite:** small · *htmx's swap config, the chevron's swap in `cairn.js`, a CSS height
  transition on a task's branch, and step 16's checks. No schema, no API, no change to how
  subtasks are fetched.*

## Problem

Opening a task's subtasks in the list stutters instead of sliding open, and the app as a whole
feels less snappy than it was. A measured investigation (2026-12-04, 20 tasks, one with 5
subtasks) found two causes, neither in the server (2–4 ms):

1. **The global view transition** (`globalViewTransitions` in `base.html`). Every htmx swap
   snapshots the page and cross-fades all of it for about 250 ms, so the rows below the parent
   show in their old and new places and then snap. Click to fully shown: about 315 ms with
   transitions, 9 ms without (377 against 39 ms at 4× CPU; WebKit alike). Opening the pane shows
   the same picture (about 300 against 33 ms).
2. **A cut-off fade.** The chevron's answer is the task's whole branch, its row included, and the
   branch takes `.htmx-added`'s 200 ms fade; htmx removes the class at settle (20 ms), so the row
   flashes near-transparent and pops back.

## Requirements

- **R1** — A swap that changes part of the page in place (a branch opening or closing, the pane
  opening or closing, a row or list redrawn, any htmx swap that isn't a page navigation) SHALL
  NOT run a view transition. A navigation to another page MAY keep one.
- **R2** — A row that is re-sent unchanged (the parent in an expand) SHALL NOT fade or flash.
- **R3** — Opening and closing a task's subtasks SHALL move like a drawer: the subtask rows'
  height animates open and closed, the rows below move with it rather than jump, and
  prefers-reduced-motion shows the end state at once.

The existing click-replay during view transitions (`cairn.js`, "View transitions") stays correct
for whatever transitions remain; only what becomes dead is removed.

## Non-goals

- The list's redraw-and-morph design.
- Other animations (a task or subtask just added still fades in).
- The board or the graph beyond R1.
- Fetching subtasks differently (sending them hidden with the list, toggling on the client).

## Clarifications

- 2026-12-04, the maintainer: R1–R3 as above; for R1 choose the simplest construction and say
  which in TECH; for R3 a CSS height transition on the inserted branch to open, and to close
  animate on the client before or while the request goes.
