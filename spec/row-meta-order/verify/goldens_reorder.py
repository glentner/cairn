"""The row goldens change only by the order of a row's fields and of the column names.

    uv run python -I spec/row-meta-order/verify/goldens_reorder.py

Run from the worktree root. For every file under tests/golden/rows/, it takes the base's copy
(`${GATE_BASE:-$(git merge-base HEAD origin/main)}`) and applies the one intended change: in each
row, the due date's cell moves before the assignee's, losing the whitespace round its text (an
undated row's then holds nothing); in a project list's head, the Due date column's cell moves
before Assignee's; in My Tasks' head, "Due date" before "Assignee". The result must equal the
working tree's copy byte for byte. Red when any file differs, when the set of files differs,
when a rewrite has nothing to bite on (no row moved at all), or when git fails.

Reads the working tree's goldens, so it grades them before they are committed too.
Footprint: one Python process and a few git processes, a few MB.
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path

GOLDEN = "tests/golden/rows"

ASSIGNEE = (
    r'<span class="task-row__assignee">'
    r'(?:<span class="avatar[^"]*"[^>]*>[^<]*</span>)?'
    r'(?:<span class="pill task-row__team[^"]*"[^>]*>[^<]*</span>)?'
    r"</span>"
)
DUE = (
    r'(<span class="task-row__due[^"]*">)'
    r'([^<]*(?:<span class="faint">[^<]*</span>)?[^<]*)'
    r"(</span>)"
)
ROW = re.compile(f"({ASSIGNEE}){DUE}")


def column(key: str) -> str:
    """A project list head's cell for a built-in column, by the handle it ends in."""
    return (
        r'<span class="list__col">(?:(?!<span class="list__col).)*?'
        rf'data-col="{key}"[^>]*></span></span>'
    )


HEAD = re.compile(f"({column('assignee')})({column('due')})")
MINE = "<span>Assignee</span><span>Due date</span>"


def git(*args: str) -> str:
    return subprocess.run(["git", *args], check=True, capture_output=True, text=True).stdout


def joined(text: str) -> str:
    """A golden as compared: the files keep one tag per line, which isn't part of it."""
    return text.replace(">\n<", "><")


def intended(text: str) -> tuple[str, int, int]:
    """The base's golden with the reorder applied; how many rows and heads it moved."""
    rows = heads = 0

    def row(m: re.Match[str]) -> str:
        nonlocal rows
        rows += 1
        return m[2] + m[3].strip() + m[4] + m[1]

    def head(m: re.Match[str]) -> str:
        nonlocal heads
        heads += 1
        return m[2] + m[1]

    out = ROW.sub(row, joined(text))
    out = HEAD.sub(head, out)
    heads += out.count(MINE)
    out = out.replace(MINE, "<span>Due date</span><span>Assignee</span>")
    return out, rows, heads


def main() -> int:
    top = git("rev-parse", "--show-toplevel").strip()
    os.chdir(top)
    base = os.environ.get("GATE_BASE") or git("merge-base", "HEAD", "origin/main").strip()
    then = {Path(p).name for p in git("ls-tree", "--name-only", f"{base}:{GOLDEN}").split()}
    now = {p.name for p in Path(GOLDEN).iterdir()}
    if then != now:
        print(f"red goldens: files differ from the base: {sorted(then ^ now)}")
        return 1
    bad, rows, heads = [], 0, 0
    for name in sorted(n for n in now if n.endswith(".html")):
        want, moved, named = intended(git("show", f"{base}:{GOLDEN}/{name}"))
        rows, heads = rows + moved, heads + named
        if want != joined((Path(GOLDEN) / name).read_text()):
            bad.append(name)
    if (Path(GOLDEN) / "rights.json").read_text() != git("show", f"{base}:{GOLDEN}/rights.json"):
        bad.append("rights.json")
    if not rows or not heads:
        print(f"red goldens: nothing to bite on ({rows} rows, {heads} heads moved)")
        return 1
    if bad:
        print(f"red goldens: more than the reorder changed in {bad}")
        return 1
    print(f"ok  goldens: {len(now)} files; {rows} rows and {heads} heads moved, nothing else")
    return 0


if __name__ == "__main__":
    sys.exit(main())
