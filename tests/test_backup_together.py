"""Two backup runs at once on one host: the scheduler, Back up now, `cairn backup` and the backup
taken before a migration all take turns under one lock, bucket or not, so each run ends with a
good backup of its own and a second run in one second names its file after the first's.

The runs here are forced to overlap: the clock stands still, so both name their files in one
second, and each run waits for the other (up to a second) between picking its name and writing
anything. Runs that take turns get no further than one waiting; runs that don't have both picked
the same name before either writes."""

from __future__ import annotations

import contextlib
import fcntl
import sqlite3
import threading
from collections.abc import Callable, Iterator
from datetime import UTC, datetime
from pathlib import Path

import pytest

from cairn import backup
from cairn.db import Database
from cairn.db.migrate import migrate
from tests.conftest import make_settings
from tests.test_backup_retention import _older
from tests.test_bucket import fake  # noqa: F401  (a fixture, used by name)

INSTANT = datetime(2026, 12, 3, 12, 0, 0, tzinfo=UTC)


class _Stopped(datetime):
    @classmethod
    def now(cls, tz=None):
        return INSTANT


@pytest.fixture
def one_second(monkeypatch):
    """Two runs started together name their files in one second, and both have picked a name
    before either writes, unless one waits for the other."""
    monkeypatch.setattr(backup, "datetime", _Stopped)
    real = backup._record_start
    named = threading.Barrier(2)

    def after_naming(*args):
        with contextlib.suppress(threading.BrokenBarrierError):
            named.wait(timeout=1)
        return real(*args)

    monkeypatch.setattr(backup, "_record_start", after_naming)


def together(**runs: Callable[[], Path]) -> dict[str, Path | Exception]:
    """Each run on a thread of its own name, started together; what each returned or raised."""
    done: dict[str, Path | Exception] = {}

    def one(name: str, run: Callable[[], Path]) -> None:
        try:
            done[name] = run()
        except Exception as error:
            done[name] = error

    threads = [threading.Thread(target=one, args=(n, r), name=n) for n, r in runs.items()]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=30)
    assert not any(thread.is_alive() for thread in threads)
    return done


def made(done: dict[str, Path | Exception]) -> list[Path]:
    """Every run's backup, each on disk and good; fails if any run failed."""
    assert all(isinstance(result, Path) for result in done.values()), done
    paths = [result for result in done.values() if isinstance(result, Path)]
    assert len(set(paths)) == len(paths) == len(done)
    for path in paths:
        backup.check(path)
    return paths


@contextlib.contextmanager
def held(directory: Path) -> Iterator[None]:
    """The backups' lock, taken through a file handle of the test's own, as another process
    holding it would."""
    directory.mkdir(parents=True, exist_ok=True)
    with (directory / ".copy.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        yield


def reaching(monkeypatch) -> threading.Event:
    """Set once any run has picked its name and is about to write."""
    reached = threading.Event()
    real = backup._record_start

    def record(*args):
        reached.set()
        return real(*args)

    monkeypatch.setattr(backup, "_record_start", record)
    return reached


def test_two_runs_at_once_without_a_bucket_each_make_their_own(db: Database, settings, one_second):
    def run() -> Path:
        return backup.run(db, settings.backups, keep=5, files=settings.files)

    paths = made(together(first=run, second=run))
    rows = db.read.execute("SELECT file, ok FROM backup_run").fetchall()
    assert sorted(tuple(row) for row in rows) == sorted((path.name, 1) for path in paths)
    assert list(settings.backups.glob("*.partial")) == []


def test_two_runs_at_once_with_a_bucket_each_make_and_copy_their_own(
    db: Database,
    settings,
    fake,  # noqa: F811
    one_second,
):
    bucket = fake.bucket()

    def run() -> Path:
        return backup.run(db, settings.backups, keep=5, files=settings.files, bucket=bucket)

    paths = made(together(first=run, second=run))
    assert {f"backups/{path.name}" for path in paths} <= set(fake.objects)
    assert [row[0] for row in db.read.execute("SELECT copy_ok FROM backup_run")] == [1, 1]


def test_two_backups_before_one_migration_at_once_are_both_kept(db: Database, settings, one_second):
    def run() -> Path:
        return backup.run(db, settings.backups, reason="pre-v12", check_blobs=False)

    paths = made(together(first=run, second=run))
    assert [b.before for b in backup.listing(settings.backups)] == [12, 12]
    backup.prune(settings.backups, 0)
    assert all(path.exists() for path in paths)


def test_a_run_that_fails_at_once_with_another_leaves_the_other_good(
    db: Database, settings, one_second, monkeypatch
):
    real = backup.check

    def check(path: Path) -> None:
        if threading.current_thread().name == "failing":
            raise sqlite3.DatabaseError("made to fail")
        real(path)

    monkeypatch.setattr(backup, "check", check)

    def run() -> Path:
        return backup.run(db, settings.backups, keep=5, files=settings.files)

    done = together(failing=run, good=run)
    assert isinstance(done["failing"], backup.BackupError), done
    assert "made to fail" in str(done["failing"])
    good = done["good"]
    assert isinstance(good, Path), done
    assert good.exists()
    real(good)
    assert [b.path for b in backup.listing(settings.backups)] == [good]
    assert list(settings.backups.glob("*.partial")) == []


def test_a_run_waits_while_another_holds_the_lock(db: Database, settings, monkeypatch):
    reached = reaching(monkeypatch)
    done: list[Path] = []
    with held(settings.backups):
        thread = threading.Thread(
            target=lambda: done.append(backup.run(db, settings.backups)), daemon=True
        )
        thread.start()
        assert not reached.wait(timeout=0.5)  # still waiting its turn, nothing written
        assert backup.listing(settings.backups) == []
        assert db.read.execute("SELECT count(*) FROM backup_run").fetchone()[0] == 0
    thread.join(timeout=30)
    assert not thread.is_alive() and len(done) == 1
    backup.check(done[0])


def test_the_backup_before_a_migration_waits_its_turn(tmp_path: Path, monkeypatch):
    site = make_settings(tmp_path / "data")
    newest = _older(site.database)
    reached = reaching(monkeypatch)
    with Database(site.database) as database:
        with held(site.backups):
            thread = threading.Thread(target=migrate, args=(database, site.backups), daemon=True)
            thread.start()
            assert not reached.wait(timeout=0.5)  # start-up waits its turn to back up
            assert database.version == newest - 1  # and migrates nothing before it has
        thread.join(timeout=30)
        assert not thread.is_alive()
        assert database.version == newest
    assert [b.before for b in backup.listing(site.backups)] == [newest]
