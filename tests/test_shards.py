"""CI's shards of the suite (`tests/shards.py`): every test file lands in exactly one shard, a file
the record doesn't name included, and `--shard` refuses anything but I/N.

The check CI runs over the real suite and workflow is `uv run python -m tests.shards`; these pin
the rule it relies on, on made-up files.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys

import pytest

from tests import shards

RECORD = {"tests/test_a.py": 30.0, "tests/test_b.py": 20.0, "tests/test_c.py": 10.0}
FILES = [*RECORD, "tests/test_new.py", "tests/test_newer.py"]
NODEIDS = [f"{name}::test_{k}" for name in FILES for k in range(3)]


@pytest.mark.parametrize("n", [1, 2, 3, 4, 5, 7])
def test_every_file_lands_in_exactly_one_shard(n):
    shard = shards.split(shards.weights(set(FILES), RECORD), n)
    assert sorted(shard) == sorted(FILES)
    assert set(shard.values()) <= set(range(1, n + 1))


@pytest.mark.parametrize("n", [1, 2, 3, 4])
def test_the_shards_partition_the_tests(n, tmp_path, monkeypatch):
    record = tmp_path / "shard-times.json"
    record.write_text(json.dumps(RECORD))
    monkeypatch.setattr(shards, "RECORD", record)
    ran = [shards.select(NODEIDS, i, n) for i in range(1, n + 1)]
    assert sum(len(part) for part in ran) == len(NODEIDS)
    assert set().union(*ran) == set(NODEIDS)
    assert all(ran), "a shard with no tests"


def test_a_file_the_record_does_not_name_weighs_its_mean():
    weight = shards.weights({"tests/test_a.py", "tests/test_new.py"}, RECORD)
    assert weight == {"tests/test_a.py": 30.0, "tests/test_new.py": 20.0}


def test_the_heaviest_files_spread_first():
    shard = shards.split({"a": 30.0, "b": 20.0, "c": 10.0, "d": 10.0}, 2)
    assert shard == {"a": 1, "b": 2, "c": 2, "d": 1}


@pytest.mark.parametrize("value", ["0/4", "5/4", "4", "1/0", "a/b", "1/4/2", " 1/4", "01/4"])
def test_shard_takes_only_i_of_n(value):
    with pytest.raises(argparse.ArgumentTypeError):
        shards.option(value)


def test_pytest_refuses_a_bad_shard_as_a_usage_error():
    run = subprocess.run(
        [sys.executable, "-m", "pytest", "--shard", "5/4", "--collect-only"],
        cwd=shards.ROOT,
        capture_output=True,
        text=True,
    )
    assert run.returncode == pytest.ExitCode.USAGE_ERROR
    assert "argument --shard" in run.stderr


def workflow(shards_line: str = "1/4, 2/4, 3/4, 4/4", job: str | None = None) -> str:
    """A workflow around a `tests` job, `shards.JOB` unless given."""
    job = job if job is not None else shards.JOB.replace("SHARDS", shards_line)
    return f"jobs:\n  lint:\n    name: Lint\n\n{job}\n  smoke:\n    name: Smoke\n"


@pytest.mark.parametrize("line", ["1/4, 2/4, 3/4, 4/4", "1/1", "1/2, 2/2"])
def test_the_check_reads_every_shard_from_the_tests_job(line):
    assert shards.matrix(workflow(line)) == [value.strip() for value in line.split(",")]


@pytest.mark.parametrize(
    "line", ["1/4, 2/4, 3/4", "1/4, 2/4, 4/4, 3/4", "1/3, 2/3, 3/3, 4/3", "1/4, 2/4, 3/4, 4/5"]
)
def test_the_check_refuses_a_matrix_that_skips_or_misnames_a_shard(line):
    with pytest.raises(SystemExit, match="the matrix runs"):
        shards.matrix(workflow(line))


JOB = shards.JOB.replace("SHARDS", "1/4, 2/4, 3/4, 4/4")
RUN = "      - run: uv run pytest --shard ${{ matrix.shard }}\n"


@pytest.mark.parametrize(
    "job",
    [
        JOB.replace(RUN, RUN.replace("}}\n", '}} -k "not api"\n')),
        JOB.replace(RUN, RUN.replace("}}\n", "}} || true\n")),
        JOB.replace(
            RUN, "      - run: uv run pytest\n      # uv run pytest --shard ${{ matrix.shard }}\n"
        ),
        JOB.replace(RUN, RUN + "        continue-on-error: true\n"),
        JOB.replace(RUN, RUN + "        if: matrix.shard != '4/4'\n"),
        JOB.replace(
            "      fail-fast: false\n", "      fail-fast: false\n      max-parallel: 1\n"
        ).replace("4/4]\n", "4/4]\n        exclude:\n          - shard: 4/4\n"),
        JOB.replace("    timeout-minutes: 10\n", "    timeout-minutes: 10\n    if: false\n"),
    ],
)
def test_the_check_refuses_a_tests_job_that_narrows_or_skips_a_shard(job):
    with pytest.raises(SystemExit):
        shards.matrix(workflow(job=job))


def test_the_check_refuses_pytest_addopts_anywhere():
    text = workflow().replace("jobs:\n", "env:\n  PYTEST_ADDOPTS: -k not api\njobs:\n")
    with pytest.raises(SystemExit, match="PYTEST_ADDOPTS"):
        shards.matrix(text)


def test_the_check_wants_exactly_one_tests_job():
    with pytest.raises(SystemExit, match="one `tests` job"):
        shards.matrix(workflow() + "\n" + JOB)
