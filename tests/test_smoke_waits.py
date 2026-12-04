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
from pathlib import Path

BROWSER = Path(__file__).parent / "browser"
SHARED = BROWSER / "waits.py"
REQUEST_EVENTS = ("request", "response", "requestfinished", "requestfailed")


def offences(path: Path) -> list[str]:
    """Each place in `path` that waits on animations outside the shared wait, or arms a
    one-shot request listener (in the page's script or in Playwright's)."""
    found = []
    for node in ast.walk(ast.parse(path.read_text(), filename=str(path))):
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
