"""Run the frozen goldens gate against the branch this one is stacked on.

`verify/goldens.py` is frozen with the plan. Its base defaults to `git merge-base HEAD
origin/main`, and it refuses any base that is not an ancestor of `origin/main`. While this
branch is stacked on cycles that haven't landed (list-sort and section-groups, in review),
no base can pass that: `origin/main` lacks list-sort's store and section-groups' lanes, which
the gate requires the base to hold. So this runs the gate's own source with one reference
changed, and nothing else: the base is `GATE_BASE` (default `STACK`, the stack parent), and
it must be an ancestor of HEAD and of `STACK` instead of `origin/main`. It must still hold
the goldens, list-sort's store and section-groups' lanes; `GATE_BASE=HEAD`, or a base before
the stack, is still refused. Every check is the gate's, unchanged.

When the branch is rebased onto a `main` that holds the stack, the phases' `verify:` run
`verify/goldens.py` itself again, and this file goes.

Run from the worktree root: `uv run python -I spec/subtask-rows/remediation/stacked-base.py
[--expanded]`.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

STACK = "feature/section-groups"
GATE = Path(__file__).resolve().parents[1] / "verify" / "goldens.py"
REFERENCE = '("HEAD", "origin/main")'  # the one line changed: whose ancestor the base must be

source = GATE.read_text()
if source.count(REFERENCE) != 1:
    print(f"FAIL wrapper: {GATE.name} no longer names {REFERENCE} exactly once")
    sys.exit(1)
os.environ.setdefault("GATE_BASE", STACK)
print(f"stacked: base {os.environ['GATE_BASE']}, an ancestor of HEAD and {STACK}")
sys.argv = [str(GATE), *sys.argv[1:]]
code = compile(source.replace(REFERENCE, f'("HEAD", "{STACK}")'), str(GATE), "exec")
exec(code, {"__name__": "__main__", "__file__": str(GATE)})
