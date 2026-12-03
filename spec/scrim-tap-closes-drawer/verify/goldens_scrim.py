"""The row goldens change only by the scrim's element.

    uv run python -I spec/scrim-tap-closes-drawer/verify/goldens_scrim.py

Run from the worktree root. For every file under tests/golden/rows/, it takes the base's copy
(`${GATE_BASE:-$(git merge-base HEAD origin/main)}`) and applies the one intended change: the
scrim's `<div …>`/`</div>` becomes the `<button …>`/`</button>` below. The result must equal the
working tree's copy byte for byte. Red when any file differs, when the set of files differs,
when the change has nothing to bite on (no golden holds the scrim), or when git fails.

Reads the working tree's goldens, so it grades them before they are committed too.
Footprint: one Python process and a few git processes, a few MB.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

GOLDEN = "tests/golden/rows"
OLD = '<div class="scrim" data-close-drawer aria-hidden="true">\n</div>\n'
NEW = (
    '<button class="scrim" type="button" tabindex="-1" aria-hidden="true" data-close-drawer>\n'
    "</button>\n"
)


def git(*args: str) -> str:
    return subprocess.run(["git", *args], check=True, capture_output=True, text=True).stdout


def main() -> int:
    top = Path(git("rev-parse", "--show-toplevel").strip())
    os.chdir(top)
    base = os.environ.get("GATE_BASE") or git("merge-base", "HEAD", "origin/main").strip()
    then = set(git("ls-tree", "--name-only", f"{base}:{GOLDEN}").split())
    now = {p.name for p in (top / GOLDEN).iterdir() if p.is_file()}
    if then != now:
        print(f"red goldens_scrim: files differ: +{sorted(now - then)} -{sorted(then - now)}")
        return 1
    bitten, wrong = 0, []
    for name in sorted(then):
        before = git("show", f"{base}:{GOLDEN}/{name}")
        expected = before.replace(OLD, NEW)
        bitten += expected != before
        if (top / GOLDEN / name).read_text() != expected:
            wrong.append(name)
    if not bitten:
        print("red goldens_scrim: no golden on the base holds the scrim")
        return 1
    if wrong:
        print(f"red goldens_scrim: changed other than by the scrim: {wrong}")
        return 1
    print(f"ok  goldens_scrim: {len(then)} goldens, {bitten} changed only by the scrim")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except subprocess.CalledProcessError as error:
        print(f"red goldens_scrim: git failed: {error.cmd} {error.stderr.strip()}")
        sys.exit(2)
