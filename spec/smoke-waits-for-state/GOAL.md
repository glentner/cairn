# GOAL — The smoke waits for the state it checks

> **Origin spec.** The *what* and *why*, the locked contract review grades against.
> The *how* lives in [`PLAN.md`](PLAN.md) and [`TECH.md`](TECH.md), written at the plan step.

- **slug:** smoke-waits-for-state
- **kind:** test
- **appetite:** small · *the browser smoke's waits only: one way to wait for a still page, the
  checks moved onto it, a guard against the pattern. No change under `src/`.*

## Problem

The browser smoke has started failing on CI's Chromium runner at checks that pass on a re-run and
locally. Between 2026-12-03 16:30Z and 2026-12-04 07:05Z it failed nine times, on five checks,
on four pull requests and on `main`, which was red on three pushes in a row:

| When (UTC) | Run (attempt) | Step, check | What it said |
|---|---|---|---|
| 12-03 16:37 | `main` 0fff555, 47151194827 | 24 board, tick-redraws | "the board wasn't scrolled sideways" (`board.py:375`) |
| 12-03 21:59 | #47, 47211604936 (1) | 18 columns, heads-in-view | `.project__header h1` (`columns.py:486`) |
| 12-03 22:21 | `main` 4649a84, 47215372198 | 16 subtasks (WebKit) | `expect_response` 30 s timeout after jk-walks |
| 12-03 22:27 | `main` 4649a84, 47215372198 | 24 board, tick-redraws | as above |
| 12-04 04:30 | #48, 47266334730 (1) | 24 board, tick-redraws | as above |
| 12-04 04:52 | `main` 03096f5, 47268722123 | 22 widths, after reset-one | `#col-4` menu never visible, 30 s (a tap that opened nothing) |
| 12-04 06:13 | #49, 47275143808 (3) | 18 columns, heads-in-view | `.project__header h1` |
| 12-04 06:24 | #49, 47275143808 (4) | 26 graph, after value-lanes | `expect_response` 30 s timeout (a drag that sent nothing) |
| 12-04 07:05 | #51, 47285237622 (1) | 22 widths, touch | `#col-due` menu never visible, 30 s (a tap that opened nothing) |

Step 26's failure was also seen once locally under load (the safari-drag-scrolls-back review).

**What the checks share.** Every htmx swap runs in a view transition (`globalViewTransitions`, in
`base.html`), and while one runs (about 300 ms) the browser hit-tests every point to `<html>`.
The smoke's shared wait, `settle()` (`tests/browser/smoke.py:200`, its copy in `sorting.py:154`,
and `redraw.quiet`), waits for htmx's classes only: its `networkidle` resolves at once after the
page's first load, and nothing in it waits for a transition. The sixteen waits on
`getAnimations()` (`_TRANSITIONS`, `press`, `opened`, `SETTLED` and the rest) wait only for
animations that exist when they look, so a transition that starts a moment later is missed.
A check that then reads what is drawn on top reads `<html>` (step 18); a press, drag or tap
lands on `<html>` and is lost, so the request or menu the check awaits never comes (step 26, and
probably steps 22 and 16); a scroll set while the pane's transition still runs is put back to 0
when it ends, before the click the check measures (step 24). Step 24 also records the board's
scroll at the *first* `htmx:beforeRequest` after it arms a `{once: true}` listener, whatever
request that is.

**Measured** with the probe `.local/smoke-waits-for-state/probe.py` (a step run alone on ports
8911–8920, Chromium, with load injected by CDP or an init script; its docstring gives the run
line), on base 03096f5 and again on cc06a95 after safari-drag-scrolls-back landed:

- After step 18's pane opens, `settle()` returned while the pane's view transition was still
  active, and for 0–320 ms after the swap the header's `h1` hit-tests to `<html>` (a per-frame
  sampler, `window18.py`).
- A view transition that starts just after a wait on animations returns (`--starts`): step 18
  fails 2/2 on each base with exactly CI's error (`.project__header h1`, the on-top read,
  `columns.py:571` at cc06a95); step 26 fails 2/2 on each with CI's signature
  (`Page.expect_response: Timeout 30000ms`) at its first press, the 5 px wiggle that should open
  the pane (`board.py:162` via `opened`).
- A view transition held 400 ms between its swap and its animations (`--late 400`), or held until
  the next wait on animations has looked (`--held`), on 03096f5: step 26 fails 2/2 each
  (`Page.expect_request: Timeout 30000ms`, `graph.py:386`: the drag after Escape closes the pane
  pressed on `<html>`, so it sent nothing); steps 18 and 24 pass.
- Step 24 fails with CI's error ("the board wasn't scrolled sideways") under CPU throttling ×6,
  two probes at once beside three busy processes (`--cpu 6 --hogs 3`): 4 of 10 runs on 03096f5,
  1 of 10 on cc06a95 (`board.py:377`); 1 of 3 at ×4. No targeted injection fails it yet. Every
  traced failure reads alike: the check sets the board's scroll to 120 while the view transition
  of the pane that Enter opened is still running (started 200–250 ms earlier); as it ends the
  board is back at 0, and the tick's request goes out at 0.
- Step 22's tap (the column-name menu by touch, `widths.menu_of`; failed on `main` and on #51) is
  not reproduced: it passes under CPU throttling ×6 (8 runs) and ×20 (3), `--late 400` (2) and
  `--held` (2); with a view transition animating at every tap (`tap22.py vt`) each of the 12
  taps still opened its menu, since the page replays a click that lands on `<html>`; and no POST
  was in flight at any tap (`tap22.py log`). Whether the lost tap is the test's (acting before
  the page is still) or the app's (a real tap that sometimes opens nothing) is not settled by
  this evidence; nothing found so far points at the app. Step 16 (WebKit) was not tried.
- Load alone (CPU throttling ×4–6, busy processes, 40 ms latency, slowed animations) failed
  neither step 18 nor step 26 in about fifteen runs each on this machine: the window is narrow
  here and wide on a runner.
- The whole Chromium smoke, alone under the smoke lock on this machine, as the sum of its 26
  steps' own times (a `time` around the lock also counts the wait for it): 402.0 s on 03096f5,
  416.6 s on cc06a95. CI's *Browser smoke (§5)* job: 9 min 34 s (#47) to 9 min 51 s (#49).

**Where it came from.** `settle()` came in with the 0.1.0 smoke (`3e488c3`, pre-factory), the day
view transitions were made global (`f330fae`); each failing check then leaned on it as "the
page is still":
step 18's pane-open read (`list-wide-columns`, `1261aa4`) and its `h1` check
(`list-header-scrolls-off`, `37280ac`), step 24's scroll check (`board-view`, `5cb355e`), step
26's tray drag (`graph-view`, `4649a84`). It is the test's defect, not the app's: the escape is
`pre-factory`.

**The sweep** (`.local/smoke-waits-for-state/sweep.py`, mechanical and over-inclusive), across
`tests/browser/` at cc06a95 (safari-drag-scrolls-back's new checks included): 44 checks that read
the page right after an action or a fixed wait, of which 5 assert a state the action brings
about (`columns.py:569`, `palette.py:848`, and weakly the drag-started reads `board.py:205` and
`grouping.py:286`, and `widths.py:335`), 12 assert on purpose that nothing happened or moved in
a fixed time (a held redraw, a refused key, a drag that held the view still) and are right to
sleep, and 27 read something synchronous with their action; 1 `{once: true}` request listener
with no filter (`board.py:370`); 15 `expect_response`/`expect_request` predicates that match a
URL by substring. Beneath all of them: 251 `settle()`/`quiet()` calls and 16 `getAnimations()`
waits, none of which waits for a view transition.

## Outcome / vision

A check in the smoke waits for what it asserts, and acts only on a page that is still. "Still"
is one thing, defined in one place that every step uses: nothing htmx sent is out, swapping or
settling, and no view transition is pending or running. A new check written the obvious way,
`settle()` then act or read, can't fall into the gap, and the smoke stays red for a real
regression and green on a slow runner.

## Acceptance criteria (the contract)

- **R1** — The smoke SHALL have one wait for a still page, which every step's settle uses: it
  returns only when nothing htmx sent is out, swapping or settling, and no view transition is
  pending or running. The waits that look only at existing animations (`_TRANSITIONS`, `press`,
  `opened` and the rest of the sixteen) SHALL wait for that too.
- **R2** — WHEN a check asserts a state that an action brings about, it SHALL wait for that state
  up to a bound (Playwright's `expect`, or one shared poll), not read it once; IF the state
  never comes, THEN the check SHALL fail naming what it expected and what it last saw; a tap,
  press or drag whose answer never comes SHALL also say what lay under its point and whether a
  view transition was running, so the next failure on a runner tells the test's race from the
  app's.
- **R3** — A listener or capture that stands for "the request this action sends" SHALL match that
  request's method and path, so no other request can satisfy it: step 24's `{once: true}`
  `htmx:beforeRequest` listener, and each of the sweep's substring predicates that another
  request in flight could match.
- **R4** — On the branch, steps 18, 24 and 26 SHALL pass 5 runs of 5 under each of the
  probe's injections (`--starts`, `--late 400`, `--held`), and step 24 SHALL pass 10 of 10 under
  `--cpu 6 --hogs 3`, two at once; base's failures under the same runs are recorded beside them.
  [NEEDS CLARIFICATION: Q3, where the injection lives]
- **R5** — Real regressions SHALL still fail: with the header's `h1` truly covered, the board's
  scroll truly reset by the tick, or the graph's drop truly sending nothing (each made by a
  one-line mutation), steps 18, 24 and 26 SHALL each fail.
- **R6** — [NEEDS CLARIFICATION: Q2, the guard] The suite SHALL fail when `tests/browser/` waits on
  `getAnimations()` outside the shared wait, or arms a `{once: true}` request listener.
- **R7** — The whole Chromium smoke's time SHALL be measured alone under the smoke lock on one
  machine, as the sum of its steps' own times, base cc06a95 (416.6 s) against the branch's head,
  and both recorded; CI's *Browser smoke
  (§5)* job, and each WebKit half, on the pull request SHALL stay inside the 15-minute envelope
  (profile row `ci envelope`).

## Non-goals (no-gos)

- No change under `src/`. Whether a press, drag or tap that lands during a view transition should
  be replayed, as a click already is (`cairn.js`, "View transitions"), is the app's question,
  asked in Q4, not answered here.
- No retries: no rerun-on-failure, no raised timeouts, no `--retries` in CI.
- The checks that assert, after a fixed wait, that nothing happened (a held redraw, a refused
  key, a swipe that lifted nothing) keep their wait: absence has no state to wait for.
- `.github/workflows/ci.yml` (ci-apt-install-stall's). safari-drag-scrolls-back's checks
  (`columns.py` step 18's drag, `board.py`'s `drag-sideways`, `grouping.py`'s `hold`) landed in
  cc06a95 and are merged here; they keep their sampling during a hold, and only their settles
  change, through R1.
- Steps 22 and 16 are fixed only by the shared wait (R1); they get no repro of their own unless
  Q1 says so.

## Clarifications

- **Q:** The seed (`issues/smoke-step18-header-flake.md`) was filed for later on 2026-12-03
  rather than chased. Why now? — **A:** It has since recurred and spread: four smoke failures on
  four pull requests overnight (steps 18 twice, 24, 26), and three red pushes on `main` (steps
  24 twice, 22, and WebKit's 16). A second hit of a class is fixed by construction, so the class
  is fixed now, not the one check (the foreman, 2026-12-04).
- **Q1 (scope)** [NEEDS CLARIFICATION: how much of the sweep this cycle converts] — (a) the three
  named checks only, each made to wait; (b) the root by construction: R1's one wait under every
  settle and the sixteen animation waits, plus R3's listener and the substring predicates a
  request in flight can actually meet, plus the five positive one-shot reads; (c) (b), plus
  every one of the sweep's 44 candidates rewritten to a wait. **Recommended: (b).** The fix
  lives in one place and covers all 251 settles, which is what "by construction" means here;
  (a) leaves the next check to fall in, and (c) rewrites 39 reads that aren't races.
- **Q2 (guard)** [NEEDS CLARIFICATION: what stops the pattern coming back] — (a) none: the shared
  wait and its docstring; (b) a small test that fails on the two mechanical forms, a
  `getAnimations()` wait outside the shared wait and a `{once: true}` request listener in
  `tests/browser/`; (c) (b) plus an AST lint that flags any read of the page right after an
  action. **Recommended: (b).** Both forms are greppable and were the bug; (c) is the sweep's
  heuristic, and its 39 hits that aren't races say it can't be a gate.
- **Q3 (reproducing)** [NEEDS CLARIFICATION: where the injected load lives] — (a) the probe stays
  in `.local/` and its results go in the PLAN, rerun by the builder and the reviewer from the
  run line; (b) the smoke gains an option (`--late-transitions MS`, an init script, Chromium and
  WebKit alike) that holds every view transition, so anyone can run the whole smoke the way a
  slow runner draws it, and the branch passes the whole smoke under it; (c) (b), plus a CI job
  that runs it. **Recommended: (b), without (c).** A whole-smoke run under the injection is the
  regression test for the class and the honest sweep; it costs CI nothing until someone asks.
  (c) adds a ten-minute job to a 15-minute envelope.
- **Q4 (the app)** [NEEDS CLARIFICATION: is input lost during a transition a defect] — A click
  that lands on `<html>` during a view transition is replayed (`cairn.js`, "View transitions");
  a press that starts a drag, a tap, and a pointer drag on the graph or board are not, and a
  board scrolled while the pane's transition runs is put back when it ends (step 24's trace). A
  person fast enough on a slow device loses the input or the scroll. (a) out of scope here: file
  a `fix` seed for each, and the smoke waits for a still page, as a person's eye does; (b) fix
  them in this cycle (kind `fix`, appetite big). **Recommended: (a).**

## Related materials

- Seed: `issues/smoke-step18-header-flake.md`
- Evidence notes: the foreman's `.local/smoke-flake-step24.md` in this worktree (not committed)
- Probe: `.local/smoke-waits-for-state/probe.py`, `window18.py`, `sweep.py` (not committed)
- Checks (at cc06a95): `tests/browser/columns.py:561-575`, `tests/browser/board.py:361-378`,
  `tests/browser/graph.py:221-235` and `:556-566`; the waits: `tests/browser/smoke.py:200`,
  `tests/browser/sorting.py:154`, `tests/browser/redraw.py:261`
- The app's transitions: `src/cairn/web/templates/base.html` (`htmx-config`),
  `src/cairn/web/static/js/cairn.js` ("View transitions")
- CI runs: 47151194827, 47211604936, 47215372198, 47266334730, 47268722123, 47275143808,
  47285237622
