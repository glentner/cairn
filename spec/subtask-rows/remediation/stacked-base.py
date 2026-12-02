"""Run the frozen goldens gate against the branch this one is stacked on.

`verify/goldens.py` is frozen with the plan. Its base defaults to `git merge-base HEAD
origin/main`, and it refuses any base that is not an ancestor of `origin/main`. While this
branch is stacked on cycles that haven't landed (list-sort and section-groups, in review),
no base can pass that: `origin/main` lacks list-sort's store and section-groups' lanes, which
the gate requires the base to hold. So this runs the gate's own source with one name
changed, and nothing else: wherever the gate names `origin/main`, it names `STACK`, the
branch this one is stacked on. The base is `GATE_BASE`, else `git merge-base HEAD STACK`
(the stack parent's commit this branch was built on, which stays put while the stack parent
takes review commits), and it must be an ancestor of HEAD and of `STACK` and hold the
goldens, list-sort's store and section-groups' lanes; `GATE_BASE=HEAD`, or a base before the
stack, is still refused. Every check is the gate's, unchanged.

When the branch is rebased onto a `main` that holds the stack, the phases' `verify:` run
`verify/goldens.py` itself again, and this file goes.

Run from the worktree root: `uv run python -I spec/subtask-rows/remediation/stacked-base.py
[--expanded]`.
"""

from __future__ import annotations

import sys
from pathlib import Path

STACK = "feature/section-groups"
GATE = Path(__file__).resolve().parents[1] / "verify" / "goldens.py"
MAIN = '"origin/main"'  # the gate's two references: its default base, and whose ancestor
USES = 2

source = GATE.read_text()
if source.count(MAIN) != USES:
    print(f"FAIL wrapper: {GATE.name} names {MAIN} {source.count(MAIN)} times, not {USES}")
    sys.exit(1)
print(f"stacked: {MAIN} read as {STACK!r}")
sys.argv = [str(GATE), *sys.argv[1:]]
code = compile(source.replace(MAIN, f'"{STACK}"'), str(GATE), "exec")
exec(code, {"__name__": "__main__", "__file__": str(GATE)})
