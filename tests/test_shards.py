"""CI's shards of the suite (`tests/shards.py`): every test file lands in exactly one shard, a file
the record doesn't name included, and `--shard` refuses anything but I/N.

These pin the rule on made-up files.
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
