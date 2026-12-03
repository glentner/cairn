# 00 — Digest

Four briefs, researched in sequence by the planner (no subagents in this run). Probes ran in
Chromium's headless shell on static pages in a throwaway lab under `$TMPDIR`; no server, so no
port was bound.

| Brief | Decision |
|---|---|
| [01 store](01-store.md) | One `widths` key, a map from column identity (`title`, `assignee`, `due`, `field:<id>`) to px, in `VIEW_KEYS`. Columns resolve one by one: own → project default → starting width. `views.effective` returns the defaults too, in its one statement; `ordering`/`grouping` lose their fallback read. Task column 200–800 px, others 72–480, clamped on write and draw. |
| [02 grid](02-grid.md) | One project `--cols` built from per-column vars; unset vars fall back by CSS's own rules (probed). An empty `auto` track after the last column takes the slack only while the task column is set (probed). The floor is re-expressed from the same vars; three `--cols` copies go. |
| [03 gesture and morph](03-gesture-and-morph.md) | The pane handle's gesture and description. A width the page set is *held* like a changed field, kept through any redraw until one drawn agrees (probed against the vendored Idiomorph). The drag survives the merge; `put`'s hold stays Sortable's. Save once on `pointerup` / arrow `keyup`, through the turns. |
| [04 focus under pin](04-focus-under-pin.md) | `scroll-margin-inline-start: --task-w + gap` on everything after `task-end`, not `scroll-padding` on `.view` (which can't see the var). Probed: fixes the Shift+Tab case that reproduces on `main`. |

## Contradictions resolved

- **Hold the redraw vs. keep the width.** 03 rejects extending `put`'s Sortable hold to column
  drags: it would not cover a stale answer landing between the drop and the save's answer.
  The held-width rule covers mid-drag, post-drop and failed saves with one mechanism.
- **Where the reset falls back.** 01's per-column merge is what makes R4's "the project's
  default for that column" reachable; a per-key override would hide the default.

## Questions raised (for the gate; none blocks the design)

- Q-A: the filler after the trailing "+" track (02 § Where the filler goes).
- Q-B: touch handle rings overlapping the edges of neighbouring names (03 § Touch).
