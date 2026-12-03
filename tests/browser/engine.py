"""Which browser engine the browser smoke drives, chosen in one place.

Chromium is the default; WebKit, Safari's engine, is the other. The smoke's `--engine` option
and the `CAIRN_SMOKE_ENGINE` variable are one setting (`use` sets it for the run), and every step
module launches its browser through `launch`, so no step picks an engine of its own.

A check that differs by engine asks here, by name, and says so on its step's PASS line
(`notes`): `only` runs it in the engine that has what it needs and skips it in the other;
`instead` says how WebKit makes it another way; `known` marks a check WebKit fails for a reason
a seed records, and fails the step once it passes, so the mark can't outlive the fix. `DIFFER`
lists every such check by name, and the smoke fails when a run's differences aren't exactly
those, so no check drops out of one engine unseen.
"""

from __future__ import annotations

import os
from collections.abc import Iterator
from contextlib import contextmanager

from playwright.sync_api import Browser, BrowserContext, Playwright

ENGINES = ("chromium", "webkit")

# Every check that WebKit makes differently, skips, or fails for a recorded reason. Chromium
# makes every check as written.
DIFFER = {
    "chromium": set(),
    "webkit": {
        "chevron focus",
        "service worker",
        "results scroll inside @phone",
        "pages by scroll @phone",
        "touch drag",
        "drag-scrolled",
        "swipe scrolls the list",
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
    """A check that fails in WebKit for the reason `seed` records. Elsewhere, `held` must be
    true. In WebKit, a failure of the recorded shape (`as_known`) is noted; any other failure
    fails, and so does a pass: the seed's fix is in, so its mark goes."""
    if not webkit():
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


def unexpected() -> str:
    """What this run did differently that `DIFFER` doesn't list, or listed and didn't happen;
    empty when the two agree."""
    want = DIFFER[name()]
    extra, missing = sorted(_differed - want), sorted(want - _differed)
    return "; ".join(
        part
        for part in (
            f"not listed in engine.DIFFER: {', '.join(extra)}" if extra else "",
            f"listed for {name()} but not met: {', '.join(missing)}" if missing else "",
        )
        if part
    )
