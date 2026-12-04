"""Run one of the smoke's steps alone, N times, with a view transition put where a check meets
it, or under load, and count how each run ends.

    PYTHONPATH=. uv run python -P spec/smoke-waits-for-state/verify/probe.py STEP \
        [--runs N] [--starts] [--held] [--late MS] [--cpu RATE] [--hogs N] [--port 8911]

Run from the repository's root, on the base or on the branch: it finds the step's waits either
way. STEP is `columns` (step 18), `board` (24), `graph` (26) or `widths` (22). Chromium only
(`--cpu` is CDP's).

The injections each put a view transition pending at the moment a step's wait for a still page
looks, which is what a loaded runner does by being late:

- `--starts`: a view transition starts there (a no-op one, as a late swap's). On the branch the
  shared wait (`tests/browser/waits.py`) looks for it, so the probe starts one just before each
  wait's first look. On the base the waits look only at animations, which a pending transition
  hasn't got, so the probe starts one just after each wait on animations returns and lets it
  reach its animations, as the one the wait missed would.
- `--held`: every view transition the page starts is held pending (3 s at most) until the step's
  next wait has looked once, then let go: the shared wait's first look on the branch, a wait on
  animations returning on the base.
- `--late MS`: every view transition is held MS after its swap before it starts (the smoke's
  `--late-transitions`).

`--cpu` throttles every page's main thread by RATE (`Emulation.setCPUThrottlingRate`); `--hogs`
runs N busy processes beside the step for its whole run, so the server, the browser and
Playwright's driver slow down together, as on a loaded runner. Each run seeds a fresh world and
server on `--port` (never the smoke's own ports, 8791-8806) and prints PASS or FAIL, with the
step's last `ok` line and the first line of its error, and how many transitions the probe
injected (`--starts`) or let go (`--held`). Exit 0 when every run passed.

Footprint: one server, one Chromium, and `--hogs` busy processes.
"""

from __future__ import annotations

import argparse
import io
import multiprocessing
import sys
import tempfile
import time
import traceback
from contextlib import redirect_stdout
from pathlib import Path

from playwright.sync_api import Locator, Page, sync_playwright

from tests.browser import board, columns, engine, graph, step10, widths

try:
    from tests.browser import waits
except ImportError:  # the base: no shared wait
    waits = None

STEPS = {
    "columns": (columns, columns.columns),
    "board": (board, board.board),
    "graph": (graph, graph.graph),
    "widths": (widths, widths.widths),
}

LATE = """(() => {
  const start = document.startViewTransition?.bind(document);
  if (!start) return;
  document.startViewTransition = (update) => start(async () => {
    await update?.();
    await new Promise((done) => setTimeout(done, %d));
  });
})();"""

HELD = """(() => {
  const start = document.startViewTransition?.bind(document);
  if (!start) return;
  const held = [];
  window.cairnRelease = () => Promise.all(held.splice(0).map(([go, vt]) => (go(),
    vt.ready.catch(() => null)))).then((all) => all.length);
  document.startViewTransition = (update) => {
    let go;
    const gate = new Promise((done) => { go = done; setTimeout(done, 3000); });
    const vt = start(async () => { await update?.(); await gate; });
    held.push([go, vt]);
    return vt;
  };
})();"""

START = "() => { document.startViewTransition?.(() => {}); }"
START_ANIMATING = "() => document.startViewTransition?.(() => {}).ready.catch(() => null)"
RELEASE = "() => window.cairnRelease?.() ?? 0"

INJECTED = [0]


def page_of(target: Page | Locator) -> Page:
    return target if isinstance(target, Page) else target.page


def inject(starts: bool, held: bool) -> None:
    """Put the injections at the step's waits, on whichever tree this is."""
    if not (starts or held):
        return
    if waits is not None:
        plain = Page.evaluate
        busy = waits._BUSY
        armed = [True]  # one start per wait: at its first look, again once a wait has ended

        def evaluate(self, expression, *args, **kwargs):
            if expression == busy and starts and armed[0]:
                plain(self, START)
                INJECTED[0] += 1
                armed[0] = False
            result = plain(self, expression, *args, **kwargs)
            if expression == busy:
                armed[0] = armed[0] or not result
                if held:
                    INJECTED[0] += plain(self, RELEASE)
            return result

        Page.evaluate = evaluate
        return
    for cls in (Page, Locator):
        plain = cls.evaluate

        def evaluate(self, expression, *args, _plain=plain, **kwargs):
            result = _plain(self, expression, *args, **kwargs)
            if "getAnimations" in expression:
                page = page_of(self)
                if starts:
                    page.evaluate(START_ANIMATING)
                    INJECTED[0] += 1
                if held:
                    INJECTED[0] += page.evaluate(RELEASE)
            return result

        cls.evaluate = evaluate


def load(browser, cpu: float, late: int, held: bool) -> None:
    """Every page of every context the browser makes from now on runs under the load."""
    make = browser.new_context

    def new_context(*args, **kwargs):
        context = make(*args, **kwargs)
        if cpu > 1:
            context.on(
                "page",
                lambda page: context.new_cdp_session(page).send(
                    "Emulation.setCPUThrottlingRate", {"rate": cpu}
                ),
            )
        if late:
            context.add_init_script(LATE % late)
        if held:
            context.add_init_script(HELD)
        return context

    browser.new_context = new_context


def once(name: str, port: int, cpu: float, late: int, held: bool) -> tuple[bool, str, float]:
    module, step = STEPS[name]
    said = io.StringIO()
    started = time.monotonic()
    with tempfile.TemporaryDirectory(prefix=f"probe-{name}-") as scratch:
        data = Path(scratch) / "data"
        world = module.seed(data)
        with step10.serve(data, port) as base, sync_playwright() as playwright:
            browser = engine.launch(playwright)
            step10.watch(browser)
            load(browser, cpu, late, held)
            try:
                with redirect_stdout(said), engine.no_workers():
                    step(browser, base, world, None)
                ok, why = True, ""
            except Exception as error:  # the probe reports every way a run ends
                done = [line.strip() for line in said.getvalue().splitlines() if line.strip()]
                last = done[-1][:60] if done else "none"
                frames = traceback.extract_tb(error.__traceback__)
                at = next(
                    (
                        f"{Path(f.filename).name}:{f.lineno}"
                        for f in reversed(frames)
                        if "tests/browser" in f.filename
                    ),
                    "?",
                )
                first = (str(error).splitlines() or [""])[0][:300]
                ok, why = False, f"after [{last}] at {at}: {type(error).__name__}: {first}"
            finally:
                browser.close()
    return ok, why, time.monotonic() - started


def hog() -> None:
    while True:
        pass


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("step", choices=sorted(STEPS))
    parser.add_argument("--runs", type=int, default=1)
    parser.add_argument("--starts", action="store_true")
    parser.add_argument("--held", action="store_true")
    parser.add_argument("--late", type=int, default=0, metavar="MS")
    parser.add_argument("--cpu", type=float, default=1)
    parser.add_argument("--hogs", type=int, default=0)
    parser.add_argument("--port", type=int, default=8911)
    args = parser.parse_args()
    if 8791 <= args.port <= 8806:
        parser.error("the smoke's own ports are 8791-8806")
    inject(args.starts, args.held)
    hogs = [multiprocessing.Process(target=hog, daemon=True) for _ in range(args.hogs)]
    for each in hogs:
        each.start()
    tree = "branch" if waits else "base"
    how = f"starts={args.starts} held={args.held} late={args.late}"
    how += f" cpu={args.cpu:g} hogs={args.hogs}"
    fails = 0
    try:
        for run in range(1, args.runs + 1):
            INJECTED[0] = 0
            ok, why, took = once(args.step, args.port, args.cpu, args.late, args.held)
            fails += not ok
            verdict = "PASS" if ok else "FAIL"
            print(
                f"{args.step} {tree} {how} run {run}: {verdict} ({took:.1f}s) "
                f"injected={INJECTED[0]} {why}",
                flush=True,
            )
    finally:
        for each in hogs:
            each.terminate()
    print(f"{args.step} {tree} {how}: {args.runs - fails}/{args.runs} passed", flush=True)
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
