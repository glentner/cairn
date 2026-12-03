"""The suite's split into shards for CI, and the check that the split leaves no test out.

CI runs the suite as parallel jobs, one per shard: `uv run pytest --shard I/N` runs shard I of N
of the whole suite (`tests/conftest.py` adds the option). A shard is a set of whole test files, so
a module's fixtures are set up in one job only. The split is a rule over what pytest collects, not
a list: the files go, heaviest first, each to the lightest shard so far. A file weighs what
`tests/shard-times.json` records for it, in seconds; a file the record doesn't name, a new one,
weighs the record's mean. So every collected file lands in exactly one shard, and a stale record
costs balance, never a test. Without `--shard`, `uv run pytest` runs everything.

    uv run python -m tests.shards           # check the split CI runs
    uv run python -m tests.shards record    # run the suite and rewrite the record from it

The check reads the shards from the workflow's `tests` job, which must be `JOB` below with only
the number of shards free, collects the whole suite and each shard, and fails unless every test
is in exactly one shard. CI's lint job runs it. A change to the `tests` job changes `JOB` with it.

Both commands run pytest with this module as a plugin (`-p tests.shards`): it writes the node ids
a run collects, or each file's seconds, to the file its environment names. A subtest's report is
not counted, since its time is already inside its test's.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
from collections import Counter, defaultdict
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
RECORD = ROOT / "tests" / "shard-times.json"
WORKFLOW = ROOT / ".github" / "workflows" / "ci.yml"
COLLECTED = "CAIRN_SHARDS_COLLECTED"
TIMES = "CAIRN_SHARDS_TIMES"
JOB = """\
  tests:
    name: Tests (${{ matrix.shard }})
    runs-on: ubuntu-latest
    timeout-minutes: 10
    strategy:
      fail-fast: false
      matrix:
        # Whole test files, split by tests/shards.py; the lint job checks the split.
        shard: [SHARDS]
    steps:
      - uses: actions/checkout@v4
      - uses: astral-sh/setup-uv@v6
      - run: uv python install
      - run: uv sync --locked
      - run: uv run pytest --shard ${{ matrix.shard }}
"""


def option(value: str) -> tuple[int, int]:
    """`--shard I/N` as (I, N), with whole numbers 1 <= I <= N."""
    match = re.fullmatch(r"([1-9][0-9]*)/([1-9][0-9]*)", value)
    if match is None or int(match[1]) > int(match[2]):
        raise argparse.ArgumentTypeError(f"takes I/N with 1 <= I <= N, not {value!r}")
    return int(match[1]), int(match[2])


def weights(files: set[str], record: dict[str, float]) -> dict[str, float]:
    """Each file's weight: its recorded seconds, or the record's mean for a file it doesn't name."""
    unnamed = sum(record.values()) / len(record) if record else 1.0
    return {name: record.get(name, unnamed) for name in files}


def split(weight: dict[str, float], n: int) -> dict[str, int]:
    """Each file's shard, 1 to `n`: heaviest first (by name on a tie), each to the shard with the
    least weight so far (the lowest-numbered on a tie)."""
    loads = [0.0] * n
    shard = {}
    for name in sorted(weight, key=lambda name: (-weight[name], name)):
        lightest = loads.index(min(loads))
        loads[lightest] += weight[name]
        shard[name] = lightest + 1
    return shard


def select(nodeids: list[str], i: int, n: int) -> set[str]:
    """The node ids shard `i` of `n` runs, out of a whole collection."""
    files = {nodeid.split("::")[0] for nodeid in nodeids}
    shard = split(weights(files, json.loads(RECORD.read_text())), n)
    return {nodeid for nodeid in nodeids if shard[nodeid.split("::")[0]] == i}


def matrix(workflow: str) -> list[str]:
    """The `--shard` values the workflow's `tests` job runs: 1/N to N/N, in a job that is `JOB`
    with nothing added, so nothing narrows or skips what a shard runs."""
    if "PYTEST_ADDOPTS" in workflow:
        raise SystemExit("ci.yml: PYTEST_ADDOPTS would change what every shard runs")
    found = re.findall(r"^  tests:\n(?:(?: {4}.*)?\n)*", workflow, re.MULTILINE)
    if len(found) != 1:
        raise SystemExit(f"ci.yml: expected one `tests` job, found {len(found)}")
    job = found[0].rstrip("\n") + "\n"
    values = re.findall(r"^ +shard: \[(.*)\]$", job, re.MULTILINE)
    values = [value.strip() for value in values[0].split(",")] if len(values) == 1 else []
    n = len(values)
    if not values or values != [f"{i}/{n}" for i in range(1, n + 1)]:
        raise SystemExit(f"ci.yml: the matrix runs {values}, not 1/{n} to {n}/{n}")
    if job != JOB.replace("SHARDS", ", ".join(values)):
        raise SystemExit("ci.yml: the tests job is not tests/shards.py's JOB; change both together")
    return values


def pytest_collection_finish(session: pytest.Session) -> None:
    if os.environ.get(COLLECTED):
        Path(os.environ[COLLECTED]).write_text("".join(f"{i.nodeid}\n" for i in session.items))


_seconds: dict[str, float] = defaultdict(float)


def pytest_runtest_logreport(report: pytest.TestReport) -> None:
    if os.environ.get(TIMES) and not isinstance(report, pytest.SubtestReport):
        _seconds[report.nodeid.split("::")[0]] += report.duration


def pytest_sessionfinish(session: pytest.Session, exitstatus: int) -> None:
    if os.environ.get(TIMES) and exitstatus == 0:
        times = {name: round(_seconds[name], 1) for name in sorted(_seconds)}
        Path(os.environ[TIMES]).write_text(json.dumps(times, indent=1) + "\n")


def run_pytest(*args: str, **env: str) -> subprocess.CompletedProcess:
    """pytest with this module as a plugin, in the repository, as CI runs it."""
    command = [sys.executable, "-m", "pytest", "-p", "tests.shards", *args]
    return subprocess.run(command, cwd=ROOT, env={**os.environ, **env}, capture_output=True)


def collect(*args: str) -> list[str]:
    """The node ids pytest collects; none, when it collects none (exit 5)."""
    with tempfile.TemporaryDirectory() as scratch:
        out = Path(scratch, "collected")
        run = run_pytest("--collect-only", *args, **{COLLECTED: str(out)})
        if run.returncode not in (0, 5) or not out.exists():
            raise SystemExit(f"pytest --collect-only {' '.join(args)}: exit {run.returncode}")
        return out.read_text().splitlines()


def check() -> None:
    everything = collect()
    if not everything:
        raise SystemExit("the suite collects no tests")
    files = {nodeid.split("::")[0] for nodeid in everything}
    weight = weights(files, json.loads(RECORD.read_text()))
    seen: Counter[str] = Counter()
    for value in matrix(WORKFLOW.read_text()):
        ran = collect("--shard", value)
        if not ran:
            raise SystemExit(f"shard {value} collects no tests")
        seen.update(ran)
        files = {nodeid.split("::")[0] for nodeid in ran}
        seconds = sum(weight.get(name, 0) for name in files)
        print(f"shard {value}: {len(ran)} tests in {len(files)} files, {seconds:.1f} s recorded")
    for label, nodeids in (
        ("in two shards", [nodeid for nodeid, count in seen.items() if count > 1]),
        ("in no shard", [nodeid for nodeid in everything if nodeid not in seen]),
        ("in a shard but not the suite", [nodeid for nodeid in seen if nodeid not in everything]),
    ):
        if nodeids:
            raise SystemExit(f"{len(nodeids)} tests {label}: {', '.join(sorted(nodeids)[:5])}")
    print(f"ok: the shards partition the {len(everything)} tests the suite collects")


def record() -> None:
    """Run the whole suite and rewrite the record from it; a red suite leaves it as it was."""
    run = run_pytest(**{TIMES: str(RECORD)})
    sys.stdout.buffer.write(run.stdout[-2000:])
    if run.returncode != 0:
        raise SystemExit(f"the suite failed (exit {run.returncode}); the record is unchanged")
    times = json.loads(RECORD.read_text())
    print(f"{RECORD.relative_to(ROOT)}: {len(times)} files, {sum(times.values()):.1f} s")


if __name__ == "__main__":
    if sys.argv[1:] == ["record"]:
        record()
    elif sys.argv[1:] == []:
        check()
    else:
        raise SystemExit(__doc__)
