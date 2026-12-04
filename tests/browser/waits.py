"""How the browser smoke waits: for a still page, for a state an action brings about, and what
it says when one never comes.

Every htmx swap runs in a view transition (`globalViewTransitions`), and while one is pending or
running every point of the page hit-tests to `<html>`: a click, a press, or a read of what lies
on top meets the transition, not the page. A transition is pending from the moment it is asked
for until its update has run and its animations start, and `getAnimations()` sees nothing of it
then. So `TRACKER`, which `step10.watch` adds to every context, counts each transition from its
call until it has finished, and keeps the page's last few pointer inputs: where, on what, and
during how many transitions.

`still` waits until nothing htmx sent is out, swapping or settling, no view transition is pending
or running, and no animation that ends is running; `settle` is that around a step's action. They
are the smoke's one way to wait for a still page: nothing else in `tests/browser/` looks at
animations (`tests/test_smoke_waits.py`).

`until` waits for a state an action brings about, and fails naming what it expected and what it
last saw. `answered` wraps an act and the wait for its answer (a tap that opens a menu, a press
that starts a drag); if the answer never comes, its failure says where the page's last inputs
landed, whether a transition ran, and what lies at that point now. `sent` matches the one
request an action sends, by method and whole path. `late` holds every view transition for a
while after its swap, as a loaded runner is late to start one (the smoke's
`--late-transitions`).
"""

from __future__ import annotations

import re
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from urllib.parse import urlsplit

from playwright.sync_api import Error, Page, Request, Response

# Counts every view transition from its call until it has finished, and keeps the last pointer
# inputs. It wraps `document.startViewTransition` before any page script runs, so `cairn.js`
# (which binds it at load) and htmx, through it, call the counting one.
TRACKER = """(() => {
  const state = (window.cairnStill = {transitions: 0, started: 0, inputs: []});
  const start = document.startViewTransition?.bind(document);
  if (start) {
    document.startViewTransition = (...args) => {
      const transition = start(...args);
      state.transitions += 1;
      state.started += 1;
      const done = () => { state.transitions -= 1; };
      transition.finished.then(done, done);
      return transition;
    };
  }
  const name = (e) => {
    if (!e || !e.localName) return "nothing";
    const classes = typeof e.className === "string" ? e.className.trim().split(/\\s+/) : [];
    const dots = classes.filter(Boolean).map((c) => "." + c).join("");
    return e.localName + (e.id ? "#" + e.id : "") + dots;
  };
  state.name = name;
  for (const type of ["pointerdown", "touchstart", "click"]) {
    addEventListener(type, (event) => {
      if (!event.isTrusted) return;
      const at = event.touches?.[0] ?? event;
      state.inputs.push({type, x: Math.round(at.clientX), y: Math.round(at.clientY),
        on: name(event.target), transitions: state.transitions});
      state.inputs.splice(0, state.inputs.length - 4);
    }, {capture: true, passive: true});
  }
})();"""

# What keeps the page from being still, or nothing.
_BUSY = """(holding) => {
  const state = window.cairnStill;
  if (!state) return ["no transition tracker in this page (its context wasn't watched)"];
  const busy = [];
  const classes = (holding ? [] : [".htmx-request"]).concat([".htmx-swapping", ".htmx-settling"]);
  const htmx = [...document.querySelectorAll(classes.join(", "))];
  if (htmx.length) busy.push("htmx busy on " + htmx.map(state.name).join(", "));
  if (state.transitions) busy.push(state.transitions + " view transition(s) pending or running");
  const moving = document.getAnimations().filter((a) => a.playState === "running"
    && a.effect && a.effect.getComputedTiming().endTime !== Infinity);
  if (moving.length) busy.push("animating " + moving.map((a) =>
    (a.animationName || a.transitionProperty || "an animation") + " on "
    + (a.effect.pseudoElement || state.name(a.effect.target))).join(", "));
  return busy;
}"""

# The page's last inputs, the transitions started since `since`, and what lies at the last
# input's point now.
_INPUTS = """(since) => {
  const state = window.cairnStill;
  if (!state) return "no transition tracker in this page";
  const said = state.inputs.map((i) => `${i.type} at (${i.x}, ${i.y}) on ${i.on}`
    + (i.transitions ? `, during ${i.transitions} view transition(s)` : ""));
  const last = state.inputs[state.inputs.length - 1];
  const now = last ? state.name(document.elementFromPoint(last.x, last.y)) : "";
  return (said.length ? "its last inputs: " + said.join("; ") : "no pointer input reached it")
    + `; ${state.started - since} view transition(s) started since`
    + (last ? `; at (${last.x}, ${last.y}) now: ${now}` : "");
}"""

# Every view transition held this long after its swap has run, before it starts (0: none).
LATE = """((ms) => {
  const start = document.startViewTransition?.bind(document);
  if (!start || !ms) return;
  document.startViewTransition = (update) => start(async () => {
    await (typeof update === "function" ? update() : update?.update?.());
    await new Promise((done) => setTimeout(done, ms));
  });
})(%d);"""

_late = 0


def late(ms: int) -> None:
    """Hold every view transition `ms` after its swap in each context watched from now on."""
    global _late
    _late = ms


def scripts() -> list[str]:
    """The init scripts `step10.watch` adds to every context."""
    return [TRACKER, LATE % _late] if _late else [TRACKER]


def holding(page: Page, change: int) -> None:
    """Count the requests a test holds back on purpose (`redraw.Held`): while it holds any,
    those are out by design, and `still` waits only for the rest."""
    page.cairn_holding = getattr(page, "cairn_holding", 0) + change


def still(page: Page, timeout: float = 10_000) -> None:
    """Wait until nothing htmx sent is out (but what the test holds), swapping or settling, no
    view transition is pending or running, and no animation that ends is running (the loading
    cairn loops forever). Polled by `evaluate` on a timer: `wait_for_function`'s animation frames
    stall while a transition is pending."""
    deadline = time.monotonic() + timeout / 1000
    while busy := _busy(page):
        if time.monotonic() > deadline:
            raise AssertionError(
                f"the page never came still in {timeout / 1000:g} s: {'; '.join(busy)}"
            )
        page.wait_for_timeout(20)


def _busy(page: Page) -> list[str]:
    """What keeps the page from being still. A navigation that replaces the document while it is
    read (a Back that reloads the page) keeps it busy until the new document has loaded."""
    try:
        return page.evaluate(_BUSY, getattr(page, "cairn_holding", 0) > 0)
    except Error as error:
        if "Execution context was destroyed" not in str(error):
            raise
        page.wait_for_load_state("load")
        return ["a navigation replaced the page"]


def settle(page: Page) -> None:
    """Wait until the page is still (autofocus and the like happen as a swap settles, and
    would take the next keystrokes), and still again a moment later."""
    page.wait_for_load_state("networkidle")
    still(page)
    page.wait_for_timeout(50)
    still(page)


def until[T](
    page: Page,
    read: Callable[[], T],
    holds: Callable[[T], object],
    what: str,
    timeout: float = 5_000,
) -> T:
    """`read()` until `holds` its answer, which it returns; past `timeout` ms, fail naming `what`
    was expected and the last answer seen."""
    deadline = time.monotonic() + timeout / 1000
    while not holds(seen := read()):
        if time.monotonic() > deadline:
            raise AssertionError(f"{what}: not so in {timeout / 1000:g} s; last saw {seen!r}")
        page.wait_for_timeout(50)
    return seen


class Unanswered(AssertionError):
    """An act whose answer never came. `report` says where the page's last inputs landed and
    what lies there now: whoever prints the failure shows it whole (`report_of`), however long
    what wraps it."""

    def __init__(self, act: str, first: str, report: str) -> None:
        super().__init__(f"{act} got no answer ({first}); {report}")
        self.report = report


def report_of(error: BaseException | None) -> str:
    """The report of the `Unanswered` in `error` or in what it was raised from, or ""."""
    seen: set[int] = set()
    while error is not None and id(error) not in seen:
        if isinstance(error, Unanswered):
            return error.report
        seen.add(id(error))
        error = error.__cause__ or error.__context__
    return ""


@contextmanager
def answered(page: Page, act: str) -> Iterator[None]:
    """Around `act` and the wait for its answer: if it never comes, the failure also says where
    the page's last pointer inputs landed and during how many view transitions, how many started
    since, and what lies at the last input's point now."""
    since = page.evaluate("() => window.cairnStill?.started ?? 0")
    try:
        yield
    except (AssertionError, Error) as error:
        first = (str(error).strip().splitlines() or [type(error).__name__])[0]
        try:
            inputs = page.evaluate(_INPUTS, since)
        except Error as unread:
            inputs = f"its inputs unread ({str(unread).splitlines()[0]})"
        raise Unanswered(act, first, inputs) from error


def sent(method: str, path: str) -> Callable[[Request | Response], bool]:
    """The request (or its response) for `method` on `path`, a regular expression the URL's
    whole path matches."""
    pattern = re.compile(path)

    def matches(each: Request | Response) -> bool:
        request = getattr(each, "request", each)  # a response's request; a request itself
        return request.method == method and bool(pattern.fullmatch(urlsplit(request.url).path))

    return matches
