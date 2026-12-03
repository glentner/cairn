"""Which browser engine the browser smoke drives, chosen in one place.

Chromium is the default; WebKit, Safari's engine, is the other. The smoke's `--engine` option
and the `CAIRN_SMOKE_ENGINE` variable are one setting (`use` sets it for the run), and every step
module launches its browser through `launch`, so no step picks an engine of its own.

A check that differs by engine asks here, by name, and says so on its step's PASS line
(`notes`): `only` runs it in the engine that has what it needs and skips it in the other;
`instead` says how WebKit makes it another way; `known` marks a check WebKit fails for a reason
a seed records, and fails the step once it passes, so the mark can't outlive the fix. `DIFFER`
lists every such check by name, with the platforms where it differs, and the smoke fails when
a run's differences aren't exactly those, so no check drops out of one engine unseen. A console
line an engine logs about Cairn's pages on its own, such as a warning for markup it doesn't
know, is a difference too: `DIFFER` holds its whole text, `logged` lets that line pass, and the
run fails if it stops appearing where it is listed.
"""

from __future__ import annotations

import os
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from typing import NamedTuple

from playwright.sync_api import Browser, BrowserContext, Playwright

ENGINES = ("chromium", "webkit")


class Differs(NamedTuple):
    """Where a check differs: in these smoke steps, on these platforms (`sys.platform`), or in
    every one of either (None). For a console line the engine logs on its own, `logs` is its
    whole text and `why` says why it is harmless."""

    steps: frozenset[int] | None
    where: frozenset[str] | None = None
    logs: str = ""
    why: str = ""


LINUX = frozenset({"linux"})

# Every check that WebKit makes differently, skips, or fails for a recorded reason, and every
# line it logs on its own. Chromium makes every check as written.
DIFFER: dict[str, dict[str, Differs]] = {
    "chromium": {},
    "webkit": {
        "chevron focus": Differs(frozenset({16})),
        "service worker": Differs(frozenset({17, 19, 22, 24})),
        "results scroll inside @phone": Differs(frozenset({17})),
        "pages by scroll @phone": Differs(frozenset({17})),
        "touch drag": Differs(frozenset({22})),
        "drag-scrolled": Differs(frozenset({18})),
        "swipe scrolls the list": Differs(frozenset({25})),
        "viewport warning": Differs(
            None,
            LINUX,
            logs='Viewport argument key "interactive-widget" not recognized and ignored.',
            why="Linux's WebKit warns of the viewport's interactive-widget, which Chromium and "
            "iOS use and Safari ignores",
        ),
    },
}

_name = os.environ.get("CAIRN_SMOKE_ENGINE") or "chromium"
_noted: list[str] = []
_differed: set[str] = set()
_no_workers = False


def _known_engine(engine: str) -> str:
    if engine not in ENGINES:
        raise ValueError(f"no engine {engine!r}: choose {' or '.join(ENGINES)}")
    return engine


def use(engine: str) -> None:
    """Drive `engine` for the rest of the run (and in anything it starts)."""
    global _name
    _name = _known_engine(engine)
    os.environ["CAIRN_SMOKE_ENGINE"] = engine


def name() -> str:
    return _known_engine(_name)


def webkit() -> bool:
    return name() == "webkit"


def expected(steps: set[int] | None = None) -> dict[str, Differs]:
    """The checks this engine makes differently on this platform (in these smoke steps, when
    named)."""
    return {
        check: differs
        for check, differs in DIFFER[name()].items()
        if (differs.where is None or sys.platform in differs.where)
        and (steps is None or differs.steps is None or differs.steps & steps)
    }


def logged(text: str) -> bool:
    """Whether a console line is one this engine logs on its own here (`DIFFER`, matched
    whole); the first is noted on its step's PASS line."""
    for check, differs in expected().items():
        if differs.logs and text == differs.logs:
            if check not in _differed:
                note("logs", check, differs.why)
            return True
    return False


def launch(playwright: Playwright, headed: bool = False) -> Browser:
    """The engine's browser. Its contexts keep the service worker, but inside `no_workers`."""
    browser = getattr(playwright, name()).launch(headless=not headed)
    make = browser.new_context

    def new_context(*args, **kwargs) -> BrowserContext:
        if _no_workers:
            kwargs.setdefault("service_workers", "block")
        return make(*args, **kwargs)

    browser.new_context = new_context
    return browser


@contextmanager
def no_workers() -> Iterator[None]:
    """Around a step that holds requests by routing them: in WebKit, its contexts have no
    service worker, since Playwright's WebKit doesn't route the requests of a page a worker
    controls, even those the worker leaves alone. Chromium keeps its worker."""
    global _no_workers
    if not webkit():
        yield
        return
    instead("service worker", "blocked in this step's pages, which route requests")
    _no_workers = True
    try:
        yield
    finally:
        _no_workers = False


def note(kind: str, check: str, what: str) -> None:
    line = f"{kind} {check} ({name()}): {what}"
    _differed.add(check)
    if line not in _noted:
        print(f"  {line}")
        _noted.append(line)


def only(engine: str, check: str, why: str) -> bool:
    """Whether to make `check` here: yes in `engine`; elsewhere it says it skipped it, and why."""
    if name() == _known_engine(engine):
        return True
    note("skip", check, why)
    return False


def instead(check: str, how: str) -> None:
    """WebKit makes `check` another way: say how."""
    note("instead", check, how)


def known(check: str, seed: str, held: bool, as_known: bool, detail: object = "") -> None:
    """A check that fails in WebKit for the reason `seed` records. Elsewhere (another engine, or
    a platform `DIFFER` doesn't list it on), `held` must be true. In WebKit, a failure of the
    recorded shape (`as_known`) is noted; any other failure fails, and so does a pass: the
    seed's fix is in, so its mark goes."""
    if check not in expected():
        assert held, detail
    elif held:
        raise AssertionError(f"{check} now passes in WebKit: remove its mark and close {seed}")
    elif not as_known:
        raise AssertionError(f"{check} fails in WebKit, but not as {seed} records: {detail}")
    else:
        note("known", check, seed)


def notes() -> list[str]:
    """What was skipped, made another way or marked since the last call."""
    taken = list(_noted)
    _noted.clear()
    return taken


def unexpected(steps: set[int] | None = None) -> str:
    """What this run (of these smoke steps, when named) did differently that `DIFFER` doesn't
    list, or listed and didn't happen; empty when the two agree."""
    want = set(expected(steps))
    extra, missing = sorted(_differed - want), sorted(want - _differed)
    return "; ".join(
        part
        for part in (
            f"not listed in engine.DIFFER: {', '.join(extra)}" if extra else "",
            f"listed for {name()} on {sys.platform} but not met: {', '.join(missing)}"
            if missing
            else "",
        )
        if part
    )
