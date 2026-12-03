# GOAL — A browser smoke step fails only on its own checks

> **Origin spec.** The *what* and *why* — the locked contract `code-review` grades against.
> The *how* lives in [`PLAN.md`](PLAN.md) and [`TECH.md`](TECH.md) (written by `code-plan`).

- **slug:** smoke-serve-teardown
- **kind:** test
- **appetite:** small

## Problem

The browser smoke has cost CI reruns this week with failures that had nothing to do with the
step that failed. Two causes, both in the test code. Both are pre-existing; neither is a defect in
Cairn itself.

1. **A server slow to stop replaces the step's result.** `tests/browser/step10.py:141` → `serve`
   starts `cairn serve` and, in its `finally`, calls `server.terminate()` then
   `server.wait(timeout=10)` (lines 160–161). If the server takes longer than 10 s to exit,
   `TimeoutExpired` is raised from the `finally`. That replaces whatever the step raised, and turns
   a step that passed into a failure. CI saw it once, on the `list-region-refresh` PR (#25): step
   10 ran its checks, then failed with "`cairn serve` … timed out after 10 seconds". The rerun
   passed. Every step module, the full smoke (`tests/browser/smoke.py`, eleven `step10.serve`
   blocks) and `tests/bench/redraw.py` go through this one helper; it is the only place in
   `tests/browser/` that starts or stops a process this way (`git grep` on 9946ec8).
2. **A one-shot focus read fails before focus arrives.** Step 17 (`tests/browser/palette.py:310–315`)
   focuses the quick-add field, opens the palette, closes it with Esc, and reads
   `document.activeElement` once (`focused()`, line 162). If the page puts focus back a moment after
   the palette reports itself closed, the read fails with "focus didn't return to the quick-add
   field". CI failed on it twice on 2026-12-02, once on `main` after #21 and once on a docs-only
   PR; both reruns passed. The palette behaves; the check reads too early. The same pattern sits at
   other focus checks in the browser steps (listed under R5).

## Outcome / vision

- A step that passed is reported as passed, and a step that failed is reported with its own error,
  whatever the server does on the way out.
- A server that doesn't stop in time is killed, and that is said where CI shows it. If slow stops
  keep happening, the output points at what the server was still doing.
- A focus check in the browser steps waits for focus to land, the way Playwright's `expect` does,
  rather than reading it once. Step 17 passes repeatedly under CI's load.

## Acceptance criteria (the contract)

**The server's stop** (seed `issues/smoke-serve-teardown.md`)

- **R1** — IF the server `serve` started has not exited within a bounded grace after it is asked to
  stop, THEN `serve` SHALL kill it and wait for it to exit, and a step that passed SHALL still be
  reported as passed.
- **R2** — IF a step raises inside a `serve` block, THEN the step's own exception SHALL be the one
  that propagates, whether the server stops in time or is killed.
- **R3** — WHEN `serve` kills the server, it SHALL print one line, where the smoke's CI log shows
  it, naming the port and how long it waited, together with what the server was doing
  [NEEDS CLARIFICATION: Q3, how far the diagnostics go].
- **R4** — R1–R3 SHALL each be shown by a test that makes the server stop slowly on purpose (one
  that ignores the stop request, for example) and runs without a browser.

**Focus reads** (seed `issues/palette-focus-race.md`)

- **R5** — WHEN a browser step checks that focus is on an expected element, the check SHALL wait up
  to Playwright's `expect` timeout for focus to land there, and fail only if it never does. On
  9946ec8 these are the one-shot reads in scope:
  - `tests/browser/palette.py:315`: focus back on the quick-add field after Esc (step 17, the seed);
  - `tests/browser/palette.py:130`: the box focused, in `opened()`, which every palette open runs;
  - `tests/browser/palette.py:322`: focus back on a row's checkbox after the chord;
  - `tests/browser/palette.py:1014`: the box focused after All results;
  - `tests/browser/step10.py:344`: focus inside the open drawer (`#sidebar`);
  - `tests/browser/step10.py:474`: the add-task field focused after tapping the round button;
  - `tests/browser/step10.py:557`: focus back on the menu button after Esc;
  - `tests/browser/redraw.py:766`: focus on the renamed row after it moved.
- **R6** — After the change, every `document.activeElement` read left in `tests/browser/` (per
  `git grep -n activeElement -- tests/browser/`) SHALL be one of: an action rather than a check
  (`palette.py:345`, `blur()`), or a read this GOAL's Clarifications keep as a one-shot read
  [NEEDS CLARIFICATION: Q1 and Q2].
- **R7** — The profile's `verify` recipe SHALL pass, including `uv run python -m tests.browser.smoke`,
  with no step's checks loosened: each focus check still names the same element it named before.

## Non-goals (no-gos)

- No change to Cairn's behaviour: `src/` is untouched unless Q3 rules otherwise. The palette's
  focus contract (`spec/search-palette/GOAL.md`, the chord and Esc return focus) stands as written;
  this cycle only changes when the check reads it.
- Other one-shot state reads in `tests/browser/` that are not about focus are out of scope, though
  they have the same shape: `step10.py:343` (`main` inert once the drawer is visible),
  `palette.py:121` `is_open()` where asserted, `palette.py:358`, `palette.py:893`,
  `palette.py:1041`, `sorting.py:666`, `grouping.py:428`. None has failed in CI; one that does is a
  seed.
- No change to which ports the smoke binds, to how a server starts, or to the start-up wait in
  `serve` (lines 149–157).
- Not root-causing why `cairn serve` was slow to stop on #25 (gzip, open connections, the MCP
  session manager). R3's output is there so a recurrence can be diagnosed; diagnosing it is a seed.
- `tests/bench/redraw.py` gets R1–R3 through `serve`; no other change to the bench.

## Clarifications

- **Q1 (open):** `palette.py:359` and `palette.py:674` assert focus is *not* on an element
  (`assert not focused(...)`). A late focus can't make these fail; at worst they pass early.
  [NEEDS CLARIFICATION: what happens to negative focus reads?]
  - (a) **Recommended**: keep them as one-shot reads, named in R6, since they can't fail a passing
    step, which is this GOAL's outcome.
  - (b) Hold for a bound and assert focus never lands there: a stronger check, at about the bound's
    cost per check.
  - (c) Rewrite them as waits for "not focused", which pass at once: the same check in a new form.
- **Q2 (open):** `redraw.py:363` and `redraw.py:369` read `[focused, value, caret]` before and after
  a held tick, and assert the two are equal: focus is *kept* across a redraw, read after the
  change has settled. [NEEDS CLARIFICATION: is the kept-focus pair in scope?]
  - (a) **Recommended**: keep both as one-shot reads, named in R6. The check is that focus never
    left; a wait would pass a redraw that drops focus and then restores it, which is what step 19
    is there to catch.
  - (b) Make the `after` read wait for focus like R5's reads, and keep the value and caret
    comparison.
- **Q3 (open):** R3's "what the server was doing" when it was killed. The data directory, and with
  it `serve.log`, is temporary, so CI sees only what the smoke prints.
  [NEEDS CLARIFICATION: how far do R3's diagnostics go?]
  - (a) **Recommended**: the kill line names the port and the wait, and the smoke prints the last
    lines of that server's `serve.log` with it. Test code only; `src/` untouched.
  - (b) As (a), and `cairn serve` also logs what it is still waiting on at shutdown (open
    connections, the MCP session manager). This touches `src/`, so it is more than a test change
    and may round the appetite up.
  - (c) The kill line only; nothing from `serve.log`.

## Related materials

- Seed: [`issues/smoke-serve-teardown.md`](../../issues/smoke-serve-teardown.md)
- Seed, folded in: [`issues/palette-focus-race.md`](../../issues/palette-focus-race.md)
- Source: `tests/browser/step10.py` (`serve`), `tests/browser/palette.py` (step 17, `opened()`,
  `focused()`), `tests/browser/redraw.py`, `tests/browser/smoke.py`, `tests/bench/redraw.py`
- Earlier contract: `spec/search-palette/GOAL.md` (focus returns after the palette closes)
- CI: the slow stop on PR #25; the focus failures on 2026-12-02, after #21 and on a docs-only PR
