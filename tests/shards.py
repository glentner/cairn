"""The suite's split into shards for CI.

CI runs the suite as parallel jobs, one per shard: `uv run pytest --shard I/N` runs shard I of N
of the whole suite (`tests/conftest.py` adds the option). A shard is a set of whole test files, so
a module's fixtures are set up in one job only. The split is a rule over what pytest collects, not
a list: the files go, heaviest first, each to the lightest shard so far. A file weighs what
`tests/shard-times.json` records for it, in seconds; a file the record doesn't name, a new one,
weighs the record's mean. So every collected file lands in exactly one shard, and a stale record
costs balance, never a test. Without `--shard`, `uv run pytest` runs everything.

    uv run python -m tests.shards record    # run the suite and rewrite the record from it

`record` runs pytest with this module as a plugin (`-p tests.shards`): it writes the node ids a
run collects, or each file's seconds, to the file its environment names. A subtest's report is
not counted, since its time is already inside its test's.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from collections import defaultdict
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
RECORD = ROOT / "tests" / "shard-times.json"
COLLECTED = "CAIRN_SHARDS_COLLECTED"
TIMES = "CAIRN_SHARDS_TIMES"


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
    else:
        raise SystemExit(__doc__)
