# PLAN — A browser smoke step fails only on its own checks

> **Status:** Draft for review · **Last updated:** 2026-12-03
> **Authoritative technical design.** The *how*. Vision/contract is [`GOAL.md`](GOAL.md);
> the phased executable roadmap is [`TECH.md`](TECH.md). Lean path (`skip research`): no
> `research/`; the probes and the adversarial pass are recorded in § 4.

## 1. Summary

Two test-only changes. `serve` in `tests/browser/step10.py` catches its own stop timeout, kills
the server, and says so on stderr with the end of the server's log, so its `finally` can no longer
raise over the step's result. A new pytest module drives `serve` against a stand-in `cairn` that
ignores SIGTERM, with a half-second grace. The eight one-shot focus reads become Playwright `expect`
checks, which wait up to the `expect` timeout. Nothing under `src/` changes.

## 2. Design

**The stop** (`tests/browser/step10.py` → `serve`). `serve` gains a keyword `grace: float = 10`,
the stop timeout it already had, now named so a test can shorten it. The `finally` becomes:
terminate; wait up to `grace`; on `TimeoutExpired`, kill, wait for the exit, then flush stdout and
print to stderr one line, `cairn serve on port {port} didn't stop within {grace:g} s; killed it.
The end of {log}:`, followed by the last 20 lines of `serve.log`, indented. Nothing in the
`finally` raises on a slow stop, so whatever the block raised is what leaves it, and a block that
passed stays passed. stderr, because the full smoke wraps each step's output in
`redirect_stdout`: `serve`'s exit runs after that redirect closes today, but stderr can't be
swallowed by one, and CI's log shows both streams. Every caller (the full smoke's eleven blocks and
its main server, the step modules, `tests/bench/redraw.py`) keeps the 10 s default.

**The stop's test** (`tests/test_smoke_serve.py`, new). A fixture writes a stand-in package
`cairn/__main__.py` under `tmp_path` and puts it first on `PYTHONPATH`, so `serve`'s own
`python -m cairn serve --port N` runs the stand-in, unchanged. The stand-in answers `/healthz`
with 200 on 127.0.0.1, writes its pid to the data directory and a marker line to its log, and,
when the test sets `STAND_IN_STUBBORN`, ignores SIGTERM; otherwise it logs `stopping` on SIGTERM
and exits. The port is one the OS hands out (bind to port 0, read it, close), never the smoke's
range. Four tests, `grace=0.5`:

- a server that stops in time: the block passes, nothing on stderr, the log says `stopping`;
- a stubborn server: the block passes; stderr has the kill line with the port and `0.5 s`, and the
  stand-in's marker from its log; the pid is gone; the block's exit took at least the grace and
  under 5 s;
- a stubborn server and a block that raises `ValueError`: that `ValueError` leaves `serve`, and the
  kill line is printed;
- a server that stops in time and a block that raises: that `ValueError` leaves `serve`.

**The focus reads.** Each one-shot read becomes an `expect` that waits, keeping the element it
named and its failure message (a message is added where there was none):

| Site (9946ec8) | Becomes |
|---|---|
| `palette.py:130` `opened()` | `expect(page.locator("#palette-box"), "the box isn't focused").to_be_focused()` |
| `palette.py:315` | `expect(page.locator(f"{field}:focus"), "focus didn't return to the quick-add field").to_have_count(1)` |
| `palette.py:322` | `expect(tick, "focus didn't return to the row's checkbox").to_be_focused()` |
| `palette.py:1014` | `expect(page.locator("#palette-box"), "the box isn't focused after All results").to_be_focused()` |
| `step10.py:344` | `expect(page.locator("#sidebar:focus-within"), "focus left the open drawer").to_have_count(1)` |
| `step10.py:474` | `expect(page.locator(".add-task input[name=title]:focus"), "quick-add didn't focus an add-task field").to_have_count(1)` |
| `step10.py:557` | `expect(menu, "focus not back on the menu button").to_be_focused()`, `menu` being the step's `page.locator(".topbar__menu")`, the page's one menu button (build amendment, P2) |
| `redraw.py:766` | `expect(page.locator(f".task-row#task-{task}:focus-within"), f"{name}: focus didn't follow the renamed row").to_have_count(1)` |

Two forms, one rule: `to_be_focused()` where the check names one element; a `:focus` or
`:focus-within` locator with `to_have_count(1)` where it names a selector that can match several
(`.add-task input[...]`) or a container. `focused()` in palette.py stays, now used only by the two
negative reads Q1 keeps. Wording is free; the gate keys on the messages above.

### Design fit

- **Seam:** `serve`, the one helper every browser step starts its server through; Playwright's
  `expect`, which the browser steps already use for every other waiting check.
- **Adds:** a server that won't stop is killed and said, never raised; a focus check is an `expect`.
- **Cost:** about +10 lines in `serve`, and the eight focus sites rewritten in place (net about 0).
  The new test module is about 90 lines. No production lines.
- **Case analyses:** none grown.
- **Deleted:** the five `document.activeElement` one-shot evaluations (palette.py:130, :322;
  step10.py:344, :474, :557; redraw.py:766), and `focused()`'s two positive uses.

### Requirement → design map

| R-ID | Design element(s) that satisfy it |
|------|-----------------------------------|
| R1 | `serve`'s `finally`: wait up to `grace`, then kill and wait; no raise |
| R2 | the same: nothing in the `finally` raises, so the block's exception propagates |
| R3 | the kill line on stderr (port, grace) plus the last 20 lines of `serve.log` |
| R4 | `tests/test_smoke_serve.py`: the stand-in `cairn`, four tests, no browser |
| R5 | the eight `expect` checks in the table |
| R6 | the kept reads only: `focused()` (two `assert not` uses), the `blur()` action, `redraw.py`'s `before`/`after`; gate `verify/focus_reads.py` |
| R7 | the profile's `verify`, smoke included, on the last phase; same element and message per check |

## 3. Invariant gate (AGENTS.md constitution check)

Walked before design and again after it. The change touches § 9 Tests and § Conventions only; no
high-blast-radius path, no coupled core, nothing under `src/`.

- § 9, tests never touch a real data directory — the stand-in runs on `tmp_path`; the steps keep
  their temporary directories.
- § 9, every server a test starts binds 127.0.0.1 only — the stand-in binds 127.0.0.1.
- § 9, made-up people only — the new test has no people.
- § Conventions — `from __future__ import annotations`, ruff at 100 columns, a module docstring
  that says why, no spec ids in `tests/`. No user-visible change, so no README or docs change;
  `docs/architecture.md`'s map lists no test modules.

### Deviation justifications

| Deviation | Why needed | Simpler alternative rejected because |
|-----------|-----------|--------------------------------------|
| The new test takes an OS-assigned port, not one from the brief's 8971–8979 | A committed suite test holding a fixed port would hold it for every later cycle on this host, and for CI, forever; an ephemeral port can't meet the smoke's 8791–8802 or a sibling's range | A fixed port from the brief's range: right for this cycle's probes (they use 8975–8977), wrong for a test that lands on `main` |

## 4. Rabbit holes (resolved)

- **Do `:focus` and `:focus-within` match in headless Chromium?** Probed (`.local/` in the
  worktree, not committed): two contexts at once, both match `document.activeElement`
  (Playwright's focus emulation); a focus set 300 ms late fails a one-shot read and passes the
  `expect`, which polled for 0.79 s; a focus that never comes fails the `expect` with its message.
- **Can the late focus be reproduced on purpose?** `verify/late_focus.py` runs a step module with
  the page's own `HTMLElement.prototype.focus` deferred 250 ms (Playwright's own focus and clicks
  run in its isolated world and aren't deferred). On the base it fails step 17 at
  `palette.py:315` with CI's exact message, "focus didn't return to the quick-add field", and step
  10 at `step10.py:344`, "focus left". Step 19 (`redraw.py`) passes on the base under the delay:
  focus there is the user's own, never moved by the page, so `redraw.py:766` has no late-focus
  red and rests on the static gate.
- **Does the stand-in replace `cairn` without a seam in `serve`?** `python -m cairn` searches the
  working directory, then `PYTHONPATH`, before site-packages; the repo root has no `cairn/` (the
  source is under `src/`). The tests assert the stand-in's marker in the log, so a real `cairn`
  starting by mistake fails them rather than passing them.
- **Adversarial pass** (trigger 3, done by the planner in a fresh read of GOAL and this design).
  For each R-ID: can its check pass while the flake still happens?
  - R1: a `serve` that kills at once, skipping the grace, passes "the block passes" — caught by
    the stubborn test's lower bound (exit took at least the grace) and by the in-time test's
    `stopping` line (the server was asked, not killed). One that still waits the old 10 s passes
    every assertion but the upper bound, so the stubborn test asserts under 5 s (the grace is
    0.5 s; 4.5 s of slack for a loaded runner). One that stops waiting but leaves the server
    running: the pid check.
  - R2: a `serve` that swallows the block's exception (a `try`/`except` around `yield`) passes the
    "block passes" tests — caught by the two `pytest.raises(ValueError)` tests, one per stop path.
  - R3: a kill line printed to stdout inside a step's redirect would be lost in the smoke — the
    tests read stderr, and assert the port, the grace and the log's marker, not just "killed".
  - R4: a stand-in that never ran (the real `cairn serve` started instead) — the marker check.
    A hang (a `serve` that waits without a bound): no timeout plugin in the suite, so build's
    mutation runs are bounded by the shell, and a hang reads as red.
  - R5/R6: the gate reads every string in `tests/browser/*.py` with `ast`, so a read can't hide
    behind formatting. Holes it closes: an `activeElement` read in any form (`evaluate`, an element
    handle, `document['activeElement']`); a `:focus` selector read once
    (`locator(...).count()`, `evaluate("document.querySelector(':focus')")`, a locator held in a
    variable — the last is a false red, which is safe); `to_be_focused(timeout=0)` and
    `to_have_count(1, timeout=0)`; `to_have_count(0)`; `assert focused(...)` used positively; a
    check deleted (keyed by message). Found by the pass and added: `expect.set_options(...)`
    anywhere in `tests/browser/` is a problem, since a global `expect` timeout of 0 would turn
    every wait back into one read. Not closed by the gate, and left to review's read of the
    diff: a check rewritten to name a different element (R7); `palette.py:322` now resolves
    `tick` (the first row's checkbox) when it checks, rather than comparing the handle it focused,
    which differs only if the list were redrawn between the two, and the palette doesn't redraw
    it. `.task-row#task-N:focus-within` equals `closest('.task-row').id == 'task-N'` because task
    rows don't nest (`components/task_row.html`).
  - R5, dynamically: the late-focus drives are red on the base at two of the eight sites, the
    seed's among them, and must be green on the branch. Their precondition (the deferral bites)
    is that base red, from the same harness.
  - R7: the full smoke, under the shared lock, on the last phase's tree.

## 5. Risks & open questions

- `cairn serve` runs one worker with no reloader (`src/cairn/cli/serve.py`), so killing the one
  process frees its port. Were that to change, a killed parent could leave a child on the port.
  Not in scope; the kill line would show it.
- A focus that arrives after the `expect` timeout (5 s) still fails. That is a real failure, not
  this flake.
- The plan-stage dry runs cover the red direction on the base. The green direction is first run in
  build, on each phase's tree; the builder is this cycle's planner.

## 6. Verification strategy

- P1: ruff, then `pytest -rs -v tests/test_smoke_serve.py`; red on the base shown by running the
  stubborn and raising tests against the base's `serve` with the `grace` argument dropped (the base
  has none; it waits its fixed 10 s), where `TimeoutExpired` replaces the pass and the `ValueError`.
- P2: ruff; `verify/focus_reads.py` (red on the base: the eight sites, nothing else); the
  late-focus drives of steps 17, 10 and 19 on ports 8975–8977; then the profile's `verify`, the
  full suite and the full smoke, the smoke under the host's shared lock.
- What no gate sees: whether a kill line reads well in a real CI log. A human reads the P1 test's
  captured stderr in the phase report.

---

*Probe logs: the worktree's ignored `.local/smoke-serve-teardown/`.*
