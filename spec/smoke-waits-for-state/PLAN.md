# PLAN — The smoke waits for the state it checks

> **Status:** Draft for review · **Last updated:** 2026-12-04
> **Authoritative technical design.** The *how*. Vision/contract is [`GOAL.md`](GOAL.md);
> the phased executable roadmap is [`TECH.md`](TECH.md). The lean path: no research fan-out;
> the shaping probe is committed as [`verify/probe.py`](verify/probe.py) at P2.

## 1. Summary

One new module, `tests/browser/waits.py`, is the smoke's only way to wait for a still page. An
init script that every watched context gets counts each view transition from the moment it is
asked for until it has finished (the moment `getAnimations()` can't see), and remembers the
page's last pointer inputs. `still(page)` polls until nothing htmx sent is out, swapping or
settling, no transition is pending or running, and no animation that ends is running; `settle`
is that, a 50 ms pause, and that again. Both copies of `settle`, `redraw.quiet`, `SETTLED` and
the sixteen `getAnimations()` waits go, replaced by it. On top of it the five checks that read
an action's result once wait for it (`until`), the acts whose answer is awaited say what lay
under their point when it never comes (`answered`), and the loose request predicates match a
method and a whole path (`sent`). A test keeps `getAnimations()` and one-shot request listeners
out of `tests/browser/` for good, and the smoke gains `--late-transitions MS`. Nothing under
`src/` changes.

## 2. Design

### 2.1 `tests/browser/waits.py`

- **`TRACKER`** (init script). `window.cairnStill = {transitions, started, inputs}`. It replaces
  `document.startViewTransition` on the instance before any page script runs (Playwright runs
  init scripts first), so `cairn.js`, which binds the function at load ("View transitions"), and
  htmx through it, call the counting wrapper: `transitions += 1` and `started += 1` at the call,
  `transitions -= 1` when `finished` settles either way (a skipped transition settles too). With
  no `startViewTransition` the counts stay 0. A capture listener on `window` for trusted
  `pointerdown`, `touchstart` and `click` keeps the last four as `{type, x, y, on, transitions}`
  (`on` names the hit target, `html` during a transition).
- **`still(page, timeout=10_000)`**. Polls one `page.evaluate` (no `wait_for_function`: its
  default rAF polling stalls while a transition is pending) every 20 ms. The script answers a
  list of what is busy, empty when still: the htmx classes' elements, `transitions`, and every
  animation whose `playState` is `running` and whose `endTime` is finite (the loading cairn
  loops forever), named by animation or property and target. No tracker in the page is busy too
  ("the context wasn't watched"), so a context that missed `watch` fails loudly instead of
  passing. Past the bound it raises `AssertionError` naming what was last busy.
- **`holding(page, change)`** (amended at P1). Step 26 presses a node while the test holds a
  tick's request back on purpose (`redraw.Held`), to drag through its redraw; its old wait looked
  only at animations. `Held` counts the requests it holds on the page, and while it holds any,
  `still` doesn't wait for requests out, only for swaps, settles, transitions and animations.
  Every other caller is unchanged: nothing settled while a request was held before (the old
  `settle` would have timed out).
- **`settle(page)`**: `wait_for_load_state("networkidle")` (kept for navigations), `still`,
  50 ms (autofocus and the like land as a swap settles), `still` again (a swap a settle starts).
- **`until(page, read, holds, what, timeout=5_000)`**: `read()` every 50 ms until `holds` its
  answer, which it returns; past the bound, `AssertionError` with `what` and the last answer.
- **`answered(page, act)`** (context manager) around an act and the wait for its answer: on a
  Playwright `Error` or `AssertionError` inside, it re-raises an `AssertionError` that adds the
  page's last inputs (where, on what, during how many transitions), how many transitions started
  since the block began, and what lies under the last input's point now.
- **`sent(method, path)`**: a predicate for `expect_request`/`expect_response` matching the
  method and a regular expression over the URL's whole path (`re.fullmatch` on `urlsplit`).
- **`LATE` and `late(ms)`**: an init script that runs every transition's update, then waits `ms`
  before letting it start, as a loaded renderer is late to (the probe's `--late`); `late(ms)`
  sets it for every context watched from then on.

### 2.2 Wiring and removals

- `step10.watch` adds `TRACKER` (and `LATE` when set) beside `VIEW_KEPT`. Every step's `main`
  and the smoke already call it on the browser they launch.
- `settle` is imported from `waits` by every step module (smoke.py and sorting.py's copies are
  deleted; `sorting.settle` importers change their import). `redraw.quiet` is deleted and its 13
  calls become `still`. `SETTLED` (smoke.py, four uses), `_TRANSITIONS` (columns.py, widths.py)
  and the inline waits (board `opened`, graph `press`, palette `opened`, columns, sorting ×3,
  step10 ×5, widths `menu_of`) become `still(page)`: a superset of each, since a menu's or a
  dialog's animations are among the page's.
- Step 24's `{once: true}` `htmx:beforeRequest` listener becomes a plain listener that records
  the board's scroll only for the tick's own request (`requestConfig.verb` `post`, path ending
  `/complete`) and only the first time.
- `smoke.py` gains `--late-transitions MS` (default 0), calling `waits.late` before launch; its
  docstring's usage lines and option paragraph say what it is for.

### 2.3 Checks that wait for their state (R2, R3)

- The five positive one-shot reads become `until` (or `expect`): step 18's header parts in view
  and on top (`columns.py`, after the pane opens), the palette's target comment scrolled into
  view (`palette.lands`, its 300 ms sleep gone), the drag-started reads (`board.drag`,
  `grouping.hold`), and `widths.clear_of_pin`'s read after Shift+Tab.
- `answered` wraps: `widths.menu_of`'s tap and `menu.wait_for`, `board.opened`'s act and its
  response, `board.drag` and `grouping.hold` up to the drag-started wait, and step 26's three
  graph drags awaited by request (`graph.py`, the drag after Escape, the title drag, the tray
  drag).
- The sweep's 15 loose predicates (`dependencies.py` ×3, `milestones.py` ×1, `redraw.py` ×7,
  `step10.py` ×2, `subtasks.py` ×2, as `GOAL.md`'s sweep counted them at cc06a95) use
  `sent(method, path)`, the method and path read from the route each one waits on; so do the
  three that steps 24 and 26 lean on, which name a method but match any `/t/` URL
  (`board.opened`, graph's two date drags).

### Design fit

- **Seam:** `step10.watch`, which already adds every context's init script, and the step
  modules' shared helpers (`settle`).
- **Adds:** "still" is one function; a check waits for the state it asserts, through `until`,
  `expect` or `still`, never a read after a sleep (the 12 absence checks excepted).
- **Cost:** 0 production lines (nothing under `src/`). Tests: about +170 (`waits.py`, the guard
  test, the option) and about −60 (two `settle`s, `quiet`, `SETTLED`, two `_TRANSITIONS`, the
  inline waits).
- **Case analyses:** none grown. Per-site waits (pane, menu, dialog, transitions) collapse into
  one.
- **Deleted:** smoke.py's and sorting.py's `settle`, `redraw.quiet`, `SETTLED` and its 1.5 s cap,
  `_TRANSITIONS` ×2, the sixteen inline animation waits, palette's 300 ms sleep.

### Requirement → design map

| R-ID | Design element(s) that satisfy it |
|------|-----------------------------------|
| R1 | `TRACKER`, `still`, `settle`; the removals in 2.2 |
| R2 | `until` at the five reads; `answered` at the taps, presses and drags in 2.3; `still`'s report |
| R3 | step 24's filtered listener (P1); `sent` at the 15 predicates (P2) |
| R4 | `verify/probe.py` and `verify/repro.py` (P2); the smoke's `--late-transitions` in P1's and P2's gates |
| R5 | `verify/mutants.py` (P2): three one-line mutants under `src/`, restored |
| R6 | `tests/test_smoke_waits.py` (P1) |
| R7 | the gate's Chromium smoke, its step times summed; recorded in TECH P2 |

## 3. Invariant gate (AGENTS.md constitution check)

Walked before and after the design. The change is under `tests/` and `spec/` only; no
high-blast-radius path is touched (R5's mutants edit `src/` only inside their harness, which
restores and compares the file).

- **§ 9 Tests.** The smoke still makes its data under a temporary directory and binds 127.0.0.1;
  the probe and mutants do the same on ports 8911–8920 by default, never the smoke's. The new
  test is a whole file, so the shards need no edit. No people are named.
- **§ Conventions.** No spec ids under `src/` or `tests/` (`verify/no-spec-ids.sh`); the smoke's
  new option is documented in its own docstring, where its options live, in the same commit.
- **§ 8 The interface** is read, not changed: the "View transitions" replay in `cairn.js` is why
  a tap survives a transition and a press doesn't (the deferred seed).

### Deviation justifications

| Deviation | Why needed | Simpler alternative rejected because |
|-----------|-----------|--------------------------------------|
| — | — | — |

## 4. Rabbit holes (resolved)

- **Where to count transitions.** `getAnimations()` can't see a pending transition; the
  tracker must wrap `startViewTransition` before `cairn.js` binds it. Init scripts run before
  page scripts, and `cairn.js` binds the instance property, so wrapping the instance works;
  the `--late-transitions` gate proves it (base fails step 26 under it, the branch must not).
- **rAF stalls while a transition is pending.** `wait_for_function`'s default polling is rAF;
  `still` polls with `evaluate` and a timer.
- **Adversarial pass (self, appetite small).** Ways the gates pass while broken, and what closes
  each:
  - A tracker that never counts (installed late, or the wrapper bypassed): `--late-transitions`
    would then fail as on base; `probe.py` prints each run's `started` and the gate rejects a
    run with none.
  - An injection that never fires on the branch (`--starts` keyed to `getAnimations`, which the
    branch no longer evaluates outside `waits.py`): the probe hooks `waits.still` on the branch
    and `evaluate` on base, counts its injections, and `repro.py` fails a run with none.
  - A wait that hides a regression by waiting: every wait is bounded, and R5's mutants must
    fail the three steps.
  - A wait that never ends on a finite animation the page restarts forever: `still` fails naming
    it, and the smoke gate would show it.
  - A guard that reads only one spelling: the test parses each file's string constants
    (implicit concatenation joined), and its own self-check feeds it each banned form.

## 5. Risks & open questions

- **Wall time.** `settle` now waits out each running transition (≈300 ms) where it didn't;
  measured at P1 against 416.6 s. If the sum grows past what keeps CI's Chromium job inside
  15 min (≈9.8 min now), the lever is `settle`'s callers that act on nothing transitional, not
  the bound.
- **WebKit.** If Playwright's WebKit has no `startViewTransition`, the tracker counts nothing
  there and `--late-transitions` is inert in it; the WebKit run then only shows the rest of
  `still` holds. Checked at P1 and said in the hand-back.
- **Step 22** stays undetermined until a failure carries `answered`'s report.

## 6. Verification strategy

- P1: the guard test red on base (16 waits and 1 listener, `.local/…/red/guard-base.txt`), green
  after; the profile's verify; the whole smoke in both engines under `--late-transitions 400`.
- P2: `verify/repro.py` runs the probe matrix (steps 18, 24 and 26 × `--starts`, `--late 400`,
  `--held`, 5 runs each; step 24 × `--cpu 6 --hogs 3`, 10 runs two at once) and fails unless every
  run passes and every injected run injected something; `verify/mutants.py` plants the three
  mutants and needs each step to fail; R7's sum is read from the gate's Chromium smoke.
- No gate sees: CI's own timing (the PR's jobs, read by the foreman), and whether step 22's next
  CI failure is the app's (its report says).
