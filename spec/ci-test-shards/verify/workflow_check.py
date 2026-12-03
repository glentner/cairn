"""The CI workflow after ci-test-shards: lint in its own job, the suite as four shards, everything
else as on the base.

Run from the tree under test (the cycle worktree, or a prototype of it):

    uv run --no-project --with pyyaml python -I spec/ci-test-shards/verify/workflow_check.py

The base is `$GATE_BASE`, else `git merge-base HEAD origin/main`. Checks, each printed `ok <label>`
or `FAIL <label>: why`; exits 1 on any FAIL:

- jobs: the base's jobs, `check` replaced by `lint` and `tests`, no other job added or lost;
- lint: the whole job, parsed, is exactly *Lint*: set-up, ruff check, ruff format --check and the
  named step `uv run python -m tests.shards`; no `if`, `env` or `continue-on-error` anywhere;
- tests: the whole job, parsed, is exactly *Tests (${{ matrix.shard }})*: a 10-minute timeout,
  `fail-fast: false`, matrix `shard` 1/4..4/4 and nothing else, set-up, then
  `uv run pytest --shard ${{ matrix.shard }}`;
- unchanged: every other job, and the workflow's triggers, permissions and concurrency, equal the
  base's, parsed;
- pr40-merge: when `origin/test/safari-and-touch` exists, `git merge-file` of this ci.yml with its
  ci.yml over their merge base leaves no conflict (skipped, and said so, when it doesn't).

Footprint: one Python process and a few git calls; well under a second.
"""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from pathlib import Path

import yaml

ROOT = Path(subprocess.check_output(["git", "rev-parse", "--show-toplevel"], text=True).strip())
WORKFLOW = ".github/workflows/ci.yml"
SETUP = ["uv python install", "uv sync --locked"]
failures = 0


def git(*args: str) -> str:
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True).stdout


def result(label: str, ok: bool, why: str = "") -> None:
    global failures
    print(f"ok {label}" if ok else f"FAIL {label}: {why}")
    failures += not ok


def runs(job: dict) -> list[str]:
    return [step["run"].strip() for step in job.get("steps", []) if "run" in step]


def main() -> int:
    base_rev = os.environ.get("GATE_BASE") or git("merge-base", "HEAD", "origin/main").strip()
    base = yaml.safe_load(git("show", f"{base_rev}:{WORKFLOW}"))
    head = yaml.safe_load((ROOT / WORKFLOW).read_text())
    print(f"base {base_rev[:12]}")

    want = (set(base["jobs"]) - {"check"}) | {"lint", "tests"}
    result("jobs", set(head["jobs"]) == want, f"{sorted(head['jobs'])} != {sorted(want)}")

    setup = [{"uses": "actions/checkout@v4"}, {"uses": "astral-sh/setup-uv@v6"}] + [
        {"run": command} for command in SETUP
    ]
    lint = {
        "name": "Lint",
        "runs-on": "ubuntu-latest",
        "timeout-minutes": 10,
        "steps": [
            *setup,
            {"run": "uv run ruff check ."},
            {"run": "uv run ruff format --check ."},
            {"name": "Every test is in exactly one shard", "run": "uv run python -m tests.shards"},
        ],
    }
    tests = {
        "name": "Tests (${{ matrix.shard }})",
        "runs-on": "ubuntu-latest",
        "timeout-minutes": 10,
        "strategy": {"fail-fast": False, "matrix": {"shard": ["1/4", "2/4", "3/4", "4/4"]}},
        "steps": [*setup, {"run": "uv run pytest --shard ${{ matrix.shard }}"}],
    }
    for name, want_job in (("lint", lint), ("tests", tests)):
        got = head["jobs"].get(name)
        result(name, got == want_job, f"{got} != {want_job}")

    others = set(base["jobs"]) - {"check"}
    same = all(head["jobs"].get(job) == base["jobs"][job] for job in others)
    top = all(head.get(key) == base.get(key) for key in set(base) | set(head) if key != "jobs")
    result("unchanged", same and top, f"jobs {sorted(others)} or top-level keys differ from base")

    theirs = "origin/test/safari-and-touch"
    if not git("rev-parse", "--verify", "--quiet", theirs).strip():
        print(f"skip pr40-merge: no {theirs}")
    else:
        merge_base = git("merge-base", "HEAD", theirs).strip()
        with tempfile.TemporaryDirectory() as scratch:
            sides = {}
            for name, text in (
                ("ours", (ROOT / WORKFLOW).read_text()),
                ("base", git("show", f"{merge_base}:{WORKFLOW}")),
                ("theirs", git("show", f"{theirs}:{WORKFLOW}")),
            ):
                sides[name] = Path(scratch, name)
                sides[name].write_text(text)
            merged = subprocess.run(
                ["git", "merge-file", "-p", *map(str, sides.values())], capture_output=True
            )
        result("pr40-merge", merged.returncode == 0, f"{merged.returncode} conflicts with {theirs}")

    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
