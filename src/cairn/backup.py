"""Backups by `VACUUM INTO`, and the scheduler that takes them.

A backup is a whole, compacted copy of the database at one instant, named by when it was
taken (`20261130T170000Z.db`). It is written under a `.partial` name, checked with
`PRAGMA quick_check`, then renamed into place, so a file without `.partial` is good.

Moving servers is the point: copy one backup to the new host as `cairn.db` and start.
"""

from __future__ import annotations

import logging
import shutil
import sqlite3
import threading
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from cairn import db as sql
from cairn.db import Database

log = logging.getLogger(__name__)


class BackupError(Exception):
    """A backup or restore that didn't produce a good copy."""


@dataclass(frozen=True)
class BackupFile:
    path: Path
    bytes: int

    @property
    def name(self) -> str:
        return self.path.name


def run(db: Database, directory: Path, *, keep: int | None = None, reason: str = "") -> Path:
    """Take one backup now; prune to the newest `keep` if given. Returns the new file."""
    directory.mkdir(parents=True, exist_ok=True)
    dest = _new_name(directory, reason)
    partial = dest.with_name(dest.name + ".partial")
    run_id = _record_start(db, dest)
    try:
        conn = sql.connect(db.path)
        try:
            conn.execute("VACUUM INTO ?", (str(partial),))
        finally:
            conn.close()
        check(partial)
        partial.rename(dest)
    except Exception as error:
        partial.unlink(missing_ok=True)
        _record_finish(db, run_id, ok=False, error=str(error))
        log.error("backup failed: %s", error)
        raise BackupError(str(error)) from error
    size = dest.stat().st_size
    _record_finish(db, run_id, ok=True, size=size)
    log.info("backup written: %s (%d bytes)", dest.name, size)
    with db.write() as conn:
        conn.execute("PRAGMA optimize")
    if keep is not None:
        prune(directory, keep)
    return dest


def _new_name(directory: Path, reason: str) -> Path:
    """`20261130T170000Z.db`; a second backup in the same second gets `-2`, and so on."""
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    stem = f"{stamp}-{reason}" if reason else stamp
    dest, n = directory / f"{stem}.db", 1
    while dest.exists() or dest.with_name(dest.name + ".partial").exists():
        n += 1
        dest = directory / f"{stem}-{n}.db"
    return dest


def check(path: Path) -> None:
    """Raise unless `path` is a SQLite database that passes `quick_check`."""
    try:
        conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
        try:
            result = conn.execute("PRAGMA quick_check").fetchone()[0]
        finally:
            conn.close()
    except sqlite3.DatabaseError as error:
        raise BackupError(f"{path.name} is not a readable database: {error}") from error
    if result != "ok":
        raise BackupError(f"{path.name} failed quick_check: {result}")


def listing(directory: Path) -> list[BackupFile]:
    """Good backups, newest first."""
    if not directory.is_dir():
        return []
    files = [p for p in directory.glob("*.db") if p.is_file()]
    # By the UTC stamp the name starts with, then by write time within one second.
    files.sort(key=lambda p: (p.name[:16], p.stat().st_mtime_ns), reverse=True)
    return [BackupFile(p, p.stat().st_size) for p in files]


def prune(directory: Path, keep: int) -> list[Path]:
    """Delete all but the newest `keep` backups; returns what went."""
    doomed = [f.path for f in listing(directory)[keep:]]
    for path in doomed:
        path.unlink(missing_ok=True)
        log.info("backup pruned: %s", path.name)
    return doomed


def restore(source: Path, target: Path) -> Path | None:
    """Copy a checked backup into place as the live database (the app must be stopped).

    Any database already at `target` is set aside, not deleted; its path is returned.
    """
    check(source)
    set_aside = None
    if target.exists():
        stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
        set_aside = target.with_name(f"{target.name}.before-restore-{stamp}")
        target.rename(set_aside)
    for suffix in ("-wal", "-shm"):
        target.with_name(target.name + suffix).unlink(missing_ok=True)
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, target)
    return set_aside


def _record_start(db: Database, dest: Path) -> int:
    with db.write() as conn:
        return conn.execute(
            "INSERT INTO backup_run (file) VALUES (?) RETURNING id", (dest.name,)
        ).fetchone()[0]


def _record_finish(
    db: Database, run_id: int, *, ok: bool, size: int | None = None, error: str = ""
) -> None:
    with db.write() as conn:
        conn.execute(
            "UPDATE backup_run SET finished_at = ?, ok = ?, bytes = ?, error = ? WHERE id = ?",
            (sql.now(), int(ok), size, error, run_id),
        )


def last_runs(conn: sqlite3.Connection, limit: int = 10) -> list[sqlite3.Row]:
    return conn.execute("SELECT * FROM backup_run ORDER BY id DESC LIMIT ?", (limit,)).fetchall()


class Scheduler:
    """A daemon thread that takes a backup every `interval` seconds and does upkeep.

    It lives in the app's lifespan: `start()` on startup, `stop()` on shutdown.
    """

    def __init__(self, db: Database, directory: Path, *, interval: int, keep: int) -> None:
        self.db = db
        self.directory = directory
        self.interval = interval
        self.keep = keep
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._loop, name="cairn-scheduler", daemon=True)

    def start(self) -> None:
        if self.interval > 0:
            self._thread.start()
            log.info("scheduler: a backup every %ds, keeping %d", self.interval, self.keep)

    def stop(self) -> None:
        self._stop.set()
        if self._thread.is_alive():
            self._thread.join(timeout=30)

    def _loop(self) -> None:
        while not self._stop.wait(self.interval):
            self.tick()

    def tick(self) -> None:
        """One round of upkeep; failures are logged and recorded, never raised."""
        try:
            run(self.db, self.directory, keep=self.keep)
        except BackupError:
            pass  # recorded in backup_run and logged by run()
        except Exception:
            log.exception("scheduler: backup crashed")
        try:
            from cairn.db import doors

            with self.db.write() as conn:
                doors.prune_expired(conn)
        except Exception:
            log.exception("scheduler: door pruning failed")
