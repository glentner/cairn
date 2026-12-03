"""Processes starting on one database together: each opens and migrates it in a turn of its
own, under an exclusive lock on `cairn.db.lock` beside it, so every migration is applied once,
whoever starts first, and none of them fails.

Nothing here is a race. The test process holds the lock itself while real `cairn` processes
start (the app, `init`, `invite`, `reset`), sees each say it is waiting with the database
untouched, and only then lets go. A process that didn't take turns would not wait, and would
have touched the database while the lock was held."""

from __future__ import annotations

import ast
import contextlib
import fcntl
import json
import logging
import os
import re
import signal
import socket
import sqlite3
import subprocess
import sys
import time
import urllib.request
from collections.abc import Iterator
from pathlib import Path

import pytest

import cairn
from cairn import backup
from cairn.db import Database, users
from cairn.db import migrate as migrations
from tests.conftest import make_settings
from tests.test_backup_retention import _older

CAIRN = Path(sys.executable).parent / "cairn"
WAITING = "waiting for another process to finish migrating"
APPLIED = re.compile(r"applied migration (\d{3}_[a-z0-9_]+\.sql)")


@contextlib.contextmanager
def lock_file(database: Path) -> Iterator[int]:
    """The database's lock file, open read-only (a `flock` needs no more)."""
    database.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(database.with_name("cairn.db.lock"), os.O_RDONLY | os.O_CREAT, 0o644)
    try:
        yield fd
    finally:
        os.close(fd)


@contextlib.contextmanager
def held(database: Path) -> Iterator[None]:
    """This process holds the lock every Cairn process takes before opening `database`."""
    with lock_file(database) as fd:
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield


def busy(database: Path) -> bool:
    """Whether someone holds `database`'s lock exclusively (another open file here counts)."""
    with lock_file(database) as fd:
        try:
            fcntl.flock(fd, fcntl.LOCK_SH | fcntl.LOCK_NB)
        except BlockingIOError:
            return True
        fcntl.flock(fd, fcntl.LOCK_UN)
        return False


def free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


class Started:
    """One `cairn` process, its output in a file."""

    def __init__(self, name: str, argv: list[str], data: Path, port: int | None = None) -> None:
        self.name, self.port = name, port
        self.log = data.parent / f"{name}.log"
        env = {k: v for k, v in os.environ.items() if not k.startswith("CAIRN_")}
        env |= {
            "CAIRN_DATA": str(data),
            "CAIRN_MODE": "development",
            "CAIRN_CONFIG": str(data.parent / "missing.toml"),
            "CAIRN_BACKUP_INTERVAL": "0",
            "PYTHONUNBUFFERED": "1",
        }
        with self.log.open("w") as out:
            self.proc = subprocess.Popen(
                [str(CAIRN), *argv],
                env=env,
                cwd=data.parent,
                stdout=out,
                stderr=subprocess.STDOUT,
                start_new_session=True,
            )

    @property
    def output(self) -> str:
        return self.log.read_text()

    def finish(self) -> dict | None:
        """Wait for a command to exit 0, or the app to answer `/healthz` (then stop it)."""
        try:
            if self.port is None:
                code = self.proc.wait(timeout=30)
                assert code == 0, f"{self.name} exited {code}:\n{self.output[-2000:]}"
                return None
            deadline = time.monotonic() + 30
            while time.monotonic() < deadline and self.proc.poll() is None:
                try:
                    url = f"http://127.0.0.1:{self.port}/healthz"
                    with urllib.request.urlopen(url, timeout=1) as reply:
                        return json.load(reply)
                except OSError:
                    time.sleep(0.05)
            raise AssertionError(f"{self.name} never served:\n{self.output[-2000:]}")
        finally:
            self.stop()

    def stop(self) -> None:
        if self.proc.poll() is None:
            with contextlib.suppress(ProcessLookupError, PermissionError):
                os.killpg(self.proc.pid, signal.SIGTERM)
            try:
                self.proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                os.killpg(self.proc.pid, signal.SIGKILL)
                self.proc.wait()


def start(data: Path, *commands: list[str]) -> list[Started]:
    started = []
    for argv in commands:
        port = free_port() if argv[0] == "serve" else None
        full = [*argv, "--host", "127.0.0.1", "--port", str(port)] if port else argv
        started.append(Started(argv[0], full, data, port))
    return started


def all_waiting(started: list[Started]) -> None:
    """Every process has said it is waiting for the lock; fails if one finishes first."""
    assert started
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        for one in started:
            if one.proc.poll() is not None:
                raise AssertionError(f"{one.name} didn't wait its turn:\n{one.output[-2000:]}")
        if all(WAITING in one.output for one in started):
            return
        time.sleep(0.05)
    late = [one.name for one in started if WAITING not in one.output]
    raise AssertionError(f"never said it was waiting: {late}")


def version(database: Path) -> int:
    with contextlib.closing(sqlite3.connect(f"file:{database}?mode=ro", uri=True)) as conn:
        return conn.execute("PRAGMA user_version").fetchone()[0]


def test_on_a_fresh_directory_each_migration_is_applied_once(tmp_path: Path):
    site = make_settings(tmp_path / "data")
    shipped = [m.name for m in migrations.available()]
    with held(site.database):
        started = start(site.data, ["serve"], ["init"], ["invite", "--email", "a@example.org"])
        try:
            all_waiting(started)
            assert not site.database.exists()  # nobody opened it while the lock was held
        except BaseException:
            for one in started:
                one.stop()
            raise
    health = [one.finish() for one in started]
    assert {"status": "ok", "schema": len(shipped)} in health
    assert [one.output.count(WAITING) for one in started] == [1, 1, 1]  # once each
    applied = sorted(name for one in started for name in APPLIED.findall(one.output))
    assert applied == shipped  # each one once, between them
    assert version(site.database) == len(shipped)
    assert backup.listing(site.backups) == []  # nothing held data, so nothing to back up


def test_on_an_older_schema_the_ones_that_waited_find_nothing_to_do(tmp_path: Path):
    site = make_settings(tmp_path / "data")
    newest = _older(site.database)
    with held(site.database):
        started = start(
            site.data,
            ["serve"],
            ["init"],
            ["invite", "--email", "a@example.org"],
            ["reset", "--email", "b@example.org"],
        )
        try:
            all_waiting(started)
            assert version(site.database) == newest - 1
            assert backup.listing(site.backups) == []
            # This process's turn: it migrates, taking the one backup, and adds the person
            # `reset` is for; the others go on once it lets go.
            with Database(site.database) as database:
                assert len(migrations.migrate(database, site.backups)) == 1
                with database.write() as conn:
                    users.create(
                        conn,
                        username="b",
                        display_name="B",
                        email="b@example.org",
                        password_hash="-",
                    )
        except BaseException:
            for one in started:
                one.stop()
            raise
    health = [one.finish() for one in started]
    assert {"status": "ok", "schema": newest} in health
    assert [one.output.count(WAITING) for one in started] == [1, 1, 1, 1]  # once each
    for one in started:
        assert APPLIED.findall(one.output) == [], one.name
    init = next(one for one in started if one.name == "init")
    assert "(up to date)" in init.output
    for one in started:
        if one.name in ("invite", "reset"):
            assert "link:" in one.output, one.output
    kept = backup.listing(site.backups)
    assert [b.before for b in kept] == [newest]  # one backup, before the migration
    assert version(kept[0].path) == newest - 1
    assert backup.prune(site.backups, keep=0) == []  # retention keeps it

    # The lock file is the database's, beside it: not a backup, and a restore leaves it alone.
    lock = site.database.with_name("cairn.db.lock")
    assert lock.exists() and lock.parent != site.backups
    backup.restore(kept[0].path, site.database)
    assert lock.exists() and [b.path for b in backup.listing(site.backups)] == [kept[0].path]


def test_the_lock_is_held_from_the_open_to_the_last_migration(tmp_path: Path, monkeypatch, caplog):
    site = make_settings(tmp_path / "data")
    caplog.set_level(logging.INFO, logger="cairn.db.migrate")
    seen = []
    real_open, real_migrate = Database.open, migrations.migrate

    def opening(self):
        seen.append(("open", busy(self.path)))
        return real_open(self)

    def migrating(db, backups):
        seen.append(("migrate", busy(db.path)))
        return real_migrate(db, backups)

    monkeypatch.setattr(Database, "open", opening)
    monkeypatch.setattr(migrations, "migrate", migrating)
    with contextlib.closing(Database(site.database)) as db:
        applied = migrations.open_and_migrate(db, site.backups)
    assert seen == [("open", True), ("migrate", True)]
    assert applied and not busy(site.database)
    assert "applied migration" in caplog.text  # the log is captured,
    assert WAITING not in caplog.text  # and a process that found the lock free didn't wait


def test_a_database_already_open_is_refused(tmp_path: Path):
    """Opening first would put the open outside the turn, so it fails at once, every time."""
    site = make_settings(tmp_path / "data")
    with Database(site.database) as db:
        with pytest.raises(RuntimeError, match="open_and_migrate opens the database itself"):
            migrations.open_and_migrate(db, site.backups)
        assert db.version == 0  # and nothing was migrated


def test_a_lock_file_nobody_can_write_still_works(tmp_path: Path):
    """As if a command run as another user had left it: a `flock` needs only to read it."""
    site = make_settings(tmp_path / "data")
    with lock_file(site.database):
        pass
    lock = site.database.with_name("cairn.db.lock")
    lock.chmod(0o444)
    with held(site.database):
        (init,) = start(site.data, ["init"])
        try:
            all_waiting([init])
            assert not site.database.exists()  # it still waits its turn
        except BaseException:
            init.stop()
            raise
    init.finish()
    assert "migration(s) applied" in init.output and init.output.count(WAITING) == 1
    assert version(site.database) == len(migrations.available())


def test_every_process_migrates_through_the_lock():
    """Outside `db/migrate.py`, nothing in `src/` imports `migrate`, the function or its module,
    under any name: the only way in is `from cairn.db.migrate import open_and_migrate` (or the
    module's other names). The app and the commands that migrate call `open_and_migrate`."""
    root = Path(cairn.__file__).parent
    imports, calls = [], set()
    for path in root.rglob("*.py"):
        where = path.relative_to(root).as_posix()
        package = "cairn." + ".".join(path.relative_to(root).parent.parts)
        for node in ast.walk(ast.parse(path.read_text())):
            if isinstance(node, ast.Import):
                imports += [(where, a.name) for a in node.names if a.name == "cairn.db.migrate"]
            elif isinstance(node, ast.ImportFrom):
                module = node.module or ""
                if node.level:  # relative: resolve against this file's package
                    base = package.rstrip(".").split(".")
                    base = base[: len(base) - node.level + 1]
                    module = ".".join([*base, module] if module else base)
                for alias in node.names:
                    if (module, alias.name) in (
                        ("cairn.db.migrate", "migrate"),
                        ("cairn.db", "migrate"),
                    ):
                        imports.append((where, f"{module}.{alias.name}"))
            elif isinstance(node, ast.Call):
                func = node.func
                name = func.id if isinstance(func, ast.Name) else getattr(func, "attr", None)
                if name == "open_and_migrate":
                    calls.add(where)
    assert [i for i in imports if i[0] != "db/migrate.py"] == []
    assert calls == {
        "web/__init__.py",
        "cli/data.py",
        "cli/doors.py",
        "cli/fixtures.py",
    }
