# 00 — Digest

Four briefs, researched in sequence by the planner (no subagents in this run), revised after the
foreman's adversarial review (findings F1–F11, rulings 2026-12-03). Probes ran in Chromium's
headless shell on static pages in throwaway labs under `$TMPDIR`; no server, so no port was
bound.

| Brief | Decision |
|---|---|
| [01 store](01-store.md) | One `widths` key, a map from column identity (`title`, `assignee`, `due`, `field:<id>`) to integer px, in `VIEW_KEYS`. Columns resolve one by one: own → project default → starting width. `views.effective` returns the defaults too, in its one statement, defaults ordered before own rows; `ordering`/`grouping` lose their fallback read. Task column 288–1200 px, others 80–480, clamped on write and draw. |
| [02 grid](02-grid.md) | One project `--cols`, declared on each line so a subtask's `--indent` comes off its title (probed, F1); unset variables fall back by CSS's own rules and an empty `auto` track after "+" takes the slack once the task column is set (probed). The 640 px rule sets variables only; its narrowed case is forced in the browser check (F4). |
| [03 gesture and morph](03-gesture-and-morph.md) | A range input was evaluated and can't carry it (probed: the list's variable still reverts; unset columns read as held; `change` per keydown). The handle is a separator span, as the pane's; a width the page set is held through any redraw by a named sibling rule, retired on agreement or refusal, integers only. Touch rings stacked menu > handle > sort; others' minimum 80 px. |
| [04 focus under pin](04-focus-under-pin.md) | One `focusin` listener on `#view` measures the line's pin and scrolls by the shortfall (probed: 16/16 pass, wide and pane, unset and set, rows, subtasks and head handles; `main` fails). The first draft's `scroll-margin` is dropped (F2). |

## Contradictions resolved

- **Hold the redraw vs. keep the width.** 03 rejects extending `put`'s Sortable hold to column
  drags: it would not cover a stale answer landing between the drop and the save's answer.
- **Where the reset falls back.** 01's per-column merge is what makes R4's "the project's
  default for that column" reachable; a per-key override would hide the default.
- **A variable for the pin vs. the pin as drawn.** 02 keeps `--task-w` for the list's floor
  only; 04 measures the pin, because with the pane open the pin is wider than the floor.

## Questions raised

- Q-A (the filler after "+"): accepted by the foreman.
- Q-B (touch rings): superseded by F5's stacking and 80 px minimum.
- New: GOAL Q7's premise doesn't hold on `main` (02 § The narrowed view); its ruling is kept as
  a rule, and the check forces the case.
