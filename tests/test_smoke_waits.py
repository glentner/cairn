"""The browser smoke waits for a still page one way, and no listener stands for "the next request".

Every swap runs in a view transition, and while one is pending or running a point on the page
hit-tests to `<html>`. A wait that looks at the animations the page has (`getAnimations()`) sees
none of a transition that hasn't started animating, and returns into it; `tests/browser/waits.py`
counts transitions from the moment one is asked for, and is the one place the smoke may look at
animations. A listener armed `{once: true}` on an htmx request event records whichever request
goes next, which needn't be the one the check meant: a check that wants a request matches its
method and path.
"""

from __future__ import annotations

import ast
import time
import uuid
from pathlib import Path
from types import SimpleNamespace

import pytest
from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import TimeoutError as PlaywrightTimeout

from tests.browser import smoke, waits

BROWSER = Path(__file__).parent / "browser"
SHARED = BROWSER / "waits.py"
REQUEST_EVENTS = ("request", "response", "requestfinished", "requestfailed")


def offences(path: Path, text: str | None = None) -> list[str]:
    """Each place in `path` (its `text`, read from it unless given) that waits on animations
    outside the shared wait, or arms a one-shot request listener (in the page's script or in
    Playwright's)."""
    found = []
    source = path.read_text() if text is None else text
    for node in ast.walk(ast.parse(source, filename=str(path))):
        where = f"{path.name}:{getattr(node, 'lineno', '?')}"
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            text = node.value
            if "getAnimations" in text and path != SHARED:
                found.append(f"{where} waits on getAnimations() outside waits.py")
            if "htmx:" in text and "{once:true}" in text.replace(" ", ""):
                found.append(f"{where} arms a {{once: true}} htmx listener")
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr == "once"
            and node.args
            and isinstance(node.args[0], ast.Constant)
            and node.args[0].value in REQUEST_EVENTS
        ):
            found.append(f"{where} arms a one-shot {node.args[0].value!r} listener")
    return found


def test_one_wait_and_no_next_request() -> None:
    found = [each for path in sorted(BROWSER.glob("*.py")) for each in offences(path)]
    assert not found, "\n".join(found)


def test_the_guard_sees_both(tmp_path: Path) -> None:
    """The guard isn't blind: each pattern, written as the smoke once wrote it, is caught."""
    sample = tmp_path / "sample.py"
    sample.write_text(
        'WAIT = "Promise.all(document.getAnimations().map((a) => a.finished))"\n'
        "ARM = (\"document.addEventListener('htmx:beforeRequest',\"\n"
        '       " () => { window.at = 1; }, {once: true})")\n'
        'page.once("request", print)\n'
    )
    assert [line.split(" ", 1)[1] for line in offences(sample)] == [
        "waits on getAnimations() outside waits.py",
        "arms a {once: true} htmx listener",
        "arms a one-shot 'request' listener",
    ]


WAIT = 'WAIT = "Promise.all(document.getAnimations().map((a) => a.finished))"\n'


def test_only_waits_py_may_look_at_animations() -> None:
    """The exemption is `waits.py` itself: a file beside it in `tests/browser/` that looks at
    animations is caught, and the same text in `waits.py` is not."""
    beside = BROWSER / f"guard_sample_{uuid.uuid4().hex}.py"
    beside.write_text(WAIT)
    try:
        assert [f.split(" ", 1)[1] for f in offences(beside)] == [
            "waits on getAnimations() outside waits.py"
        ]
    finally:
        beside.unlink()
    assert offences(SHARED, WAIT) == []
    assert offences(SHARED, SHARED.read_text()) == []


# `sent` and `until`, without a browser ------------------------------------------------------


def request(method: str, url: str) -> SimpleNamespace:
    return SimpleNamespace(method=method, url=url)


def test_sent_matches_the_method_and_the_whole_path() -> None:
    tick = waits.sent("POST", r"/t/\d+/complete")
    assert tick(request("POST", "http://127.0.0.1:8791/t/12/complete"))
    assert tick(request("POST", "http://127.0.0.1:8791/t/12/complete?from=board"))
    assert tick(SimpleNamespace(request=request("POST", "http://127.0.0.1:8791/t/7/complete")))
    assert not tick(request("GET", "http://127.0.0.1:8791/t/12/complete"))
    assert not tick(request("POST", "http://127.0.0.1:8791/t/12/complete/undo"))
    assert not tick(request("POST", "http://127.0.0.1:8791/p/3/t/12/complete"))
    task = waits.sent("GET", "/t/12")
    assert task(request("GET", "http://127.0.0.1:8791/t/12"))
    assert not task(request("GET", "http://127.0.0.1:8791/t/123"))
    assert not task(request("GET", "http://127.0.0.1:8791/t/12/notes"))


class Clock:
    """A page's `wait_for_timeout`, slept for real, counted."""

    def __init__(self) -> None:
        self.waits = 0

    def wait_for_timeout(self, ms: float) -> None:
        self.waits += 1
        time.sleep(ms / 1000)


def test_until_polls_until_the_state_arrives() -> None:
    page, seen = Clock(), iter(["no", "no", "no", "yes", "late"])
    reads = []

    def read() -> str:
        reads.append(next(seen))
        return reads[-1]

    assert waits.until(page, read, lambda value: value == "yes", "a yes") == "yes"
    assert reads == ["no", "no", "no", "yes"] and page.waits == 3


def test_until_fails_with_what_it_last_saw() -> None:
    page, count = Clock(), [0]

    def read() -> str:
        count[0] += 1
        return f"no {count[0]}"

    with pytest.raises(AssertionError) as failed:
        waits.until(page, read, lambda value: value == "yes", "a yes", timeout=200)
    said = str(failed.value)
    assert said.startswith("a yes: not so in 0.2 s; last saw 'no ") and count[0] > 1
    assert said.endswith(f"last saw 'no {count[0]}'")


NAVIGATED = "Page.evaluate: Execution context was destroyed, most likely because of a navigation"


class Navigating(Clock):
    """A page whose document is replaced by a navigation for the first `reads` reads."""

    def __init__(self, reads: int, message: str = NAVIGATED) -> None:
        super().__init__()
        self.reads, self.message, self.loads = reads, message, 0

    def evaluate(self, script: str, *args: object) -> list[str]:
        if self.reads:
            self.reads -= 1
            raise PlaywrightError(self.message)
        return []

    def wait_for_load_state(self, state: str) -> None:
        self.loads += 1


def test_still_waits_through_a_navigation() -> None:
    """A Back that reloads the page mid-read is busy until the new document loads, not a fail."""
    page = Navigating(reads=2)
    waits.still(page)
    assert page.loads == 2 and page.reads == 0


def test_still_raises_what_is_not_a_navigation() -> None:
    with pytest.raises(PlaywrightError, match="Target page"):
        waits.still(Navigating(reads=1, message="Target page, context or browser has been closed"))


# The smoke's FAIL line ----------------------------------------------------------------------


def test_the_fail_line_carries_the_report_whole() -> None:
    """However long what precedes it (the step's last check, Playwright's timeout line), the
    FAIL line ends with the report of the act that got no answer."""
    report = (
        "its last inputs: pointerdown at (412, 318) on html, during 1 view transition(s); "
        "2 view transition(s) started since; at (412, 318) now: button#col-due.list__name"
    )
    playwright = "Page.expect_request: Timeout 30000ms exceeded while waiting for event " + (
        '"request"' + " =" * 200
    )
    try:
        try:
            raise TimeoutError(playwright)
        except TimeoutError as timeout:
            raise waits.Unanswered("a tap on Due date", playwright, report) from timeout
    except waits.Unanswered as lost:
        try:
            raise smoke.StepFailed(f"after 9 checks ({'x' * 500}): {lost}") from lost
        except smoke.StepFailed as error:
            line, wrapped = smoke.failed_line(22, error), error
    assert line.startswith("FAIL 22  StepFailed: after 9 checks (xxx")
    assert line.endswith(f" … the act: {report}"), line[-300:]
    assert waits.report_of(wrapped) == report
    assert waits.report_of(TimeoutError("plain")) == ""


class Answering:
    """Just enough of a page for `waits.answered`: the transitions started so far, then the
    report of the page's last inputs."""

    def __init__(self, report: str) -> None:
        self.report, self.asked = report, 0

    def evaluate(self, script: str, *args: object) -> object:
        self.asked += 1
        return 0 if self.asked == 1 else self.report


def test_a_lost_act_reaches_the_fail_line_whole() -> None:
    """Through the real `answered`: Playwright's own timeout inside it, the step's failure
    around it with a long prior reason, and the FAIL line ends with the report whole."""
    report = (
        "its last inputs: pointerdown at (412, 318) on html, during 1 view transition(s); "
        "1 view transition(s) started since; at (412, 318) now: circle"
    )
    timeout = 'Page.expect_request: Timeout 30000ms exceeded while waiting for event "request"'
    try:
        try:
            with waits.answered(Answering(report), "a drag three days on"):
                raise PlaywrightTimeout(timeout + "\n  waiting for a request" + " ." * 150)
        except Exception as error:
            raise smoke.StepFailed(f"after 2 checks ({'x' * 500}): {error}") from error
    except smoke.StepFailed as error:
        line = smoke.failed_line(26, error)
    assert line.startswith("FAIL 26  StepFailed: after 2 checks (xxx")
    assert line.endswith(f" … the act: {report}"), line[-300:]
