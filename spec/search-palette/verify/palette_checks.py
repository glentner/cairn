"""Frozen gate: the palette's browser checks ran, every one a phase owes, at the right widths.

    uv run python -I spec/search-palette/verify/palette_checks.py PHASE      # P3, P4, P5 or P6
    uv run python -I spec/search-palette/verify/palette_checks.py --self-test

It runs the palette's own browser module, `python -m tests.browser.palette`, from the
repository's root with this interpreter, keeps its whole output in
`.local/search-palette/palette-<PHASE>.log` (never deleted), and then requires:

- the module exited 0;
- `tests/browser/smoke.py` imports `palette` from `tests.browser` and calls
  `palette.palette(...)`, read with `ast`, so the smoke runs the same checks;
- every check label the phase owes (its own and every earlier phase's) printed as an `ok`
  line, in the format the delegated steps already use: two spaces, `ok`, two spaces, the
  label, a colon. A label names a check and its width (`@wide` is 1280 by 800, `@phone` is
  393 by 852 with touch).

What it can't see: whether a check asserts what its label says. The labels make every
criterion's check exist and run; the review reads what each one asserts (PLAN § 6).

Footprint: this process, the module's Python, one `cairn serve` and one headless Chromium
(about six processes, under 1 GB), one at a time. The module is started in a session of its
own and its whole process group is killed on a timeout or an interrupt. Port: the module's
own (8797 unless it is given `--port`).
"""

from __future__ import annotations

import ast
import contextlib
import os
import re
import signal
import subprocess
import sys
from pathlib import Path

TIMEOUT = 600  # seconds; the module is budgeted at about 120

OWED = {
    "P3": [
        "chord opens @wide",
        "chord opens @phone",
        "chord in a field @wide",
        "chord prevents default @wide",
        "esc closes @wide",
        "chord closes @wide",
        "focus returns @wide",
        "no data or url change @wide",
        "list keys stand down @wide",
        "other dialog blocks chord @wide",
        "confirm blocks chord @wide",
        "control @wide",
        "control after sidebar scroll @wide",
        "control @phone",
        "control over task sheet @phone",
        "full screen @phone",
        "hint @wide",
        "hint @phone",
        "opens empty @wide",
    ],
    "P4": [
        "results match search @wide",
        "results match search @phone",
        "result details @wide",
        "marks @wide",
        "literal text @wide",
        "nothing found @wide",
        "late answer dropped @wide",
        "stale results inert @wide",
        "enter waits for current text @wide",
        "long text @wide",
        "highlight moves and stops @wide",
        "aria combobox @wide",
        "results are links @wide",
        "open by click @wide",
        "open task @wide",
        "open project @wide",
        "open person @wide",
        "open team @wide",
        "open comment @wide",
        "back returns @wide",
        "open by tap @phone",
        "back returns @phone",
        "person page @phone",
        "results scroll inside @phone",
        "first result high @phone",
        "targets 44px @phone",
        "no sideways @phone",
        "unavailable offline @wide",
        "unavailable signed out @wide",
        "unavailable server error @wide",
        "retry on change @wide",
    ],
    "P5": [
        "comment in view @wide",
        "comment in view @phone",
        "comment in view on load @wide",
        "comment in view on load @phone",
        "one comment marked @wide",
        "mark kept on redraw @wide",
        "mark ends with task @wide",
        "deleted comment @wide",
    ],
    "P6": [
        "more item @wide",
        "one kind in order @wide",
        "pages by highlight @wide",
        "pages by scroll @phone",
        "paging ends @wide",
        "paging failure shown @wide",
        "nothing found in one kind @wide",
        "all kinds again @wide",
        "retype in one kind @wide",
        "no page-token error @wide",
    ],
}
ORDER = list(OWED)

OK_LINE = re.compile(r"^  ok  (?P<label>[^:\n]+?): ", re.MULTILINE)


def owed(phase: str) -> list[str]:
    """The labels a phase owes: its own and every earlier phase's."""
    return [label for p in ORDER[: ORDER.index(phase) + 1] for label in OWED[p]]


def missing(phase: str, output: str) -> list[str]:
    printed = {m["label"] for m in OK_LINE.finditer(output)}
    return [label for label in owed(phase) if label not in printed]


def runs_palette(source: str) -> bool:
    """Whether the smoke imports `palette` from `tests.browser` and calls `palette.palette(…)`,
    read as code, so a comment or a string can't pass and a wrapped import can't fail."""
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return False
    imported = any(
        isinstance(node, ast.ImportFrom)
        and node.module == "tests.browser"
        and any(alias.name == "palette" and alias.asname is None for alias in node.names)
        for node in ast.walk(tree)
    )
    called = any(
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr == "palette"
        and isinstance(node.func.value, ast.Name)
        and node.func.value.id == "palette"
        for node in ast.walk(tree)
    )
    return imported and called


def root() -> Path:
    found = subprocess.run(
        ["git", "rev-parse", "--show-toplevel"],
        capture_output=True,
        text=True,
        check=True,
        cwd=Path(__file__).resolve().parent,
    )
    return Path(found.stdout.strip())


def run_module(top: Path, log: Path) -> int:
    """The module, in its own session, its output into the log; its exit status."""
    log.parent.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ)  # a copy: the module's environment is the caller's, unchanged
    with log.open("w") as out:
        child = subprocess.Popen(
            [sys.executable, "-m", "tests.browser.palette"],
            cwd=top,
            env=env,
            stdout=out,
            stderr=subprocess.STDOUT,
            start_new_session=True,
        )
        try:
            return child.wait(timeout=TIMEOUT)
        except BaseException:
            # gone already: ProcessLookupError, or EPERM for an unreaped leader on macOS
            with contextlib.suppress(ProcessLookupError, PermissionError):
                os.killpg(child.pid, signal.SIGKILL)
            child.wait()
            raise


def gate(phase: str) -> int:
    if phase not in OWED:
        print(f"palette_checks: unknown phase {phase!r}; one of {', '.join(ORDER)}")
        return 2
    top = root()
    smoke = (top / "tests/browser/smoke.py").read_text()
    if not runs_palette(smoke):
        print("FAIL palette_checks: tests/browser/smoke.py doesn't import and call palette.palette")
        return 1
    log = top / ".local/search-palette" / f"palette-{phase}.log"
    try:
        status = run_module(top, log)
    except subprocess.TimeoutExpired:
        print(f"FAIL palette_checks: the module ran past {TIMEOUT} s; see {log}")
        return 1
    output = log.read_text()
    printed = len(OK_LINE.findall(output))
    print(f"palette_checks {phase}: module exit {status}, {printed} ok lines, log {log}")
    if status != 0:
        print(f"FAIL palette_checks: tests.browser.palette exited {status}; see {log}")
        return 1
    gaps = missing(phase, output)
    if gaps:
        print(f"FAIL palette_checks: {len(gaps)} owed checks never printed ok:")
        for label in gaps:
            print(f"  missing  {label}")
        return 1
    print(f"ok palette_checks {phase}: {len(owed(phase))} owed checks printed ok")
    return 0


def self_test() -> int:
    """The parser against the format the delegated steps print (`sorting.py`), and its edges."""
    every = "\n".join(f"  ok  {label}: checked" for p in ORDER for label in OWED[p])
    cases = [
        ("all printed", "P6", every, []),
        ("earlier phase owed", "P4", "\n".join(f"  ok  {x}: y" for x in OWED["P4"]), OWED["P3"]),
        ("a FAIL line isn't ok", "P3", "  FAIL  chord opens @wide: no", OWED["P3"]),
        ("one space isn't the format", "P3", " ok  chord opens @wide: y", OWED["P3"]),
        ("label must match whole", "P3", "  ok  chord opens @wider: y", OWED["P3"]),
        ("label needs its colon", "P3", "  ok  chord opens @wide", OWED["P3"]),
    ]
    bad = 0
    for name, phase, text, expected in cases:
        got = missing(phase, text)
        if sorted(got) != sorted(expected):
            print(f"self-test FAIL {name}: missing {got}, expected {expected}")
            bad += 1
        else:
            print(f"self-test ok {name}")
    labels = [label for p in ORDER for label in OWED[p]]
    if len(labels) != len(set(labels)):
        print("self-test FAIL a label is owed twice")
        bad += 1
    if any(":" in label for label in labels):
        print("self-test FAIL a label holds a colon")
        bad += 1
    call = "\ndef step(world):\n    return palette.palette(browser, base, world)\n"
    smokes = [
        ("one-line import and a call", "from tests.browser import palette, sorting\n" + call, True),
        ("wrapped import and a call", "from tests.browser import (\n palette,\n)\n" + call, True),
        ("import, no call", "from tests.browser import palette, sorting\n", False),
        ("commented import", "# from tests.browser import palette\n" + call, False),
        ("import in a string", 'TEXT = "from tests.browser import palette"\n' + call, False),
        ("another module's palette", "from tests import palette\n" + call, False),
        ("renamed import", "from tests.browser import palette as p\n" + call, False),
    ]
    for name, source, expected in smokes:
        if runs_palette(source) is not expected:
            print(f"self-test FAIL smoke: {name}")
            bad += 1
        else:
            print(f"self-test ok smoke: {name}")
    return 1 if bad else 0


def main(argv: list[str]) -> int:
    if argv == ["--self-test"]:
        return self_test()
    if len(argv) != 1:
        print(__doc__)
        return 2
    return gate(argv[0])


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
