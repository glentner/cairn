"""Backups by `VACUUM INTO`, and the scheduler that takes them.

A backup is a whole, compacted copy of the database at one instant, named by when it was
taken (`20261130T170000Z.db`). It is written under a `.partial` name, checked with
`PRAGMA quick_check`, then renamed into place, so a file without `.partial` is good. Runs on a
host take turns under one lock (`backups/.copy.lock`), so two never pick the same name.

Moving servers is the point: copy one backup to the new host as `cairn.db` and start.

Attachments' files (B22) live beside the database in `files/`, named by their hashes and never
changed; a backup is the database copy plus that directory. So a run also checks, against its
fresh copy, that every blob the copy names is in `files/` with the right hash: a missing or
corrupted one fails the run (the copy itself is kept, since the database in it is good, and
retention prunes as usual). The
scheduler's upkeep removes blobs no attachment names only after 30 days
(`cairn.db.attachments.sweep`), so a restore of a recent backup still finds its files.

With a bucket set (`cairn.bucket`), a good run's last step copies its backup off the server:
first every file the backup names that the bucket lacks, then the backup. So a backup in the
bucket never names a missing file, and nothing there is written twice. A failed copy leaves the
backup good; the next good run's copy supersedes it, sending every file the newer backup needs.
Restoring from the bucket fetches what the disk lacks (`fetch`), then restores as from the disk.

Retention keeps the newest `keep` of the ordinary backups (the scheduler's, Back up now's and
`cairn backup`'s). The one `cairn.db.migrate` takes before migrating, named
`<stamp>-pre-v<N>.db`, is never counted or deleted: it leaves only by hand.
"""

from __future__ import annotations

import fcntl
import logging
import re
import shutil
import sqlite3
import threading
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from cairn import db as sql
from cairn.bucket import Bucket, BucketError, file_sha256
from cairn.db import Database, attachments, doors
from cairn.files import Store, TooLarge

log = logging.getLogger(__name__)

# What `_new_name` writes for `reason="pre-v<N>"`, with or without its same-second `-<n>`.
_BEFORE = re.compile(r"^\d{8}T\d{6}Z-pre-v(\d+)(?:-\d+)?\.db$")


class BackupError(Exception):
    """A backup or restore that didn't produce a good copy."""


@dataclass(frozen=True)
class BackupFile:
    path: Path
    bytes: int

    @property
    def name(self) -> str:
        return self.path.name

    @property
    def before(self) -> int | None:
        return before(self.name)


def before(name: str) -> int | None:
    """The schema version a backup taken before a migration was taken before (the version
    migrated to), read from its name; None for any other backup."""
    match = _BEFORE.match(name)
    return int(match[1]) if match else None


def run(
    db: Database,
    directory: Path,
    *,
    keep: int | None = None,
    reason: str = "",
    files: Path | None = None,
    check_blobs: bool = True,
    bucket: Bucket | None = None,
) -> Path:
    """Take one backup now; prune to the newest `keep` if given. Returns the new file.

    `files` is the attachments' directory: every blob the copy names is checked there, and a
    missing or corrupted one fails the run (recorded, raised) though the copy is kept.
    The backup taken before a migration skips that check, so a lost file never stops the app
    from starting. With a `bucket`, a good run ends by copying to it (`copy`); a failed copy is
    logged and recorded with the run, and the backup stays good.
    """
    directory.mkdir(parents=True, exist_ok=True)
    # Runs on this host (the scheduler, Back up now, `cairn backup`, the one before a migration)
    # take turns, each whole, bucket or not: a second run in one second names its file after the
    # first's is on disk. With a bucket, none prunes another's backup before it is copied, and a
    # file two runs both find missing is put once, since the second lists after the first.
    with (directory / ".copy.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        return _run(db, directory, keep, reason, files, check_blobs, bucket)


def _run(
    db: Database,
    directory: Path,
    keep: int | None,
    reason: str,
    files: Path | None,
    check_blobs: bool,
    bucket: Bucket | None,
) -> Path:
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
    store = Store(files if files is not None else db.path.parent / "files")
    problems = check_files(dest, store) if check_blobs else []
    error = ""
    if problems:
        error = f"{len(problems)} attachment file(s) not as the backup names them: " + ", ".join(
            problems[:5]
        )
        _record_finish(db, run_id, ok=False, size=size, error=error)
        log.error("backup %s: %s", dest.name, error)
    else:
        _record_finish(db, run_id, ok=True, size=size)
        log.info("backup written: %s (%d bytes)", dest.name, size)
    with db.write() as conn:
        conn.execute("PRAGMA optimize")
    # Retention goes on either way: a missing blob fails every run until it is fixed, and must
    # not fill the disk with copies meanwhile.
    if keep is not None:
        prune(directory, keep)
    if error:
        raise BackupError(error)
    if bucket is not None:
        _copy_and_record(db, run_id, bucket, dest, store)
    return dest


def copy(bucket: Bucket, backup: Path, store: Store) -> None:
    """Copy a good backup to the bucket: every file it names that the bucket lacks, then the
    backup, unless the bucket holds it already. Files are named by their hashes and backups by
    when they were taken, so what is there already is never written again."""
    held = bucket.keys("files/")
    for sha256, _ in named(backup):
        key = f"files/{sha256[:2]}/{sha256}"
        if key not in held:
            bucket.put(key, store.path(sha256), sha256)
    key = f"backups/{backup.name}"
    if key not in bucket.keys(key):
        bucket.put(key, backup, file_sha256(backup))


def _copy_and_record(db: Database, run_id: int, bucket: Bucket, dest: Path, store: Store) -> None:
    """`copy`, and its outcome on the run; it never raises."""
    error = ""
    try:
        copy(bucket, dest, store)
        log.info("backup %s copied to bucket %s", dest.name, bucket.name)
    except Exception as failure:  # whatever it is, the local backup stays good
        error = str(failure) or type(failure).__name__
        log.error("backup %s: copy to bucket %s failed: %s", dest.name, bucket.name, error)
    with db.write() as conn:
        conn.execute(
            "UPDATE backup_run SET copy_finished_at = ?, copy_ok = ?, copy_error = ? WHERE id = ?",
            (sql.now(), int(not error), error, run_id),
        )


def fetch(bucket: Bucket, name: str, directory: Path, store: Store) -> tuple[Path, list[str]]:
    """Fetch from the bucket what the disk lacks of backup `name`: the backup into `directory`,
    checked, then every file it names into `store`, each kept only under the hash it has.
    Returns the local backup, to restore as any other, and one line per file the bucket
    couldn't give (`missing <sha12>`, `corrupted <sha12>`)."""
    if Path(name).name != name or not name.endswith(".db"):
        raise BucketError(f"not a backup's name: {name!r}")
    dest = directory / name
    if not dest.exists():
        directory.mkdir(parents=True, exist_ok=True)
        partial = dest.with_name(name + ".partial")
        try:
            with partial.open("wb") as file:
                if not bucket.get(f"backups/{name}", file.write):
                    raise BucketError(f"{name} is not in bucket {bucket.name}")
            check(partial)
        except BaseException:
            partial.unlink(missing_ok=True)
            raise
        partial.rename(dest)
    problems = []
    for sha256, size in named(dest):
        if not store.has(sha256) and (problem := _fetch_file(bucket, sha256, size, store)):
            problems.append(f"{problem} {sha256[:12]}")
    return dest, problems


def _fetch_file(bucket: Bucket, sha256: str, size: int, store: Store) -> str:
    """One file into `store` through a partial, kept only if its bytes hash to its name:
    "" once it is there, else "missing" or "corrupted"."""
    incoming = store.incoming(size)
    try:
        found = bucket.get(f"files/{sha256[:2]}/{sha256}", incoming.write)
    except TooLarge:  # longer than the backup says; the partial is already gone
        return "corrupted"
    except BaseException:
        incoming.abort()
        raise
    if not found:
        incoming.abort()
        return "missing"
    received = incoming.finish()
    if received.sha256 != sha256:
        store.drop(received)
        return "corrupted"
    store.keep(received)
    return ""


def named(copy: Path) -> list[tuple[str, int]]:
    """Every blob the database at `copy` names: its hash and size."""
    conn = sqlite3.connect(f"file:{copy}?mode=ro", uri=True)
    try:
        has_blobs = conn.execute(
            "SELECT 1 FROM sqlite_schema WHERE type = 'table' AND name = 'blob'"
        ).fetchone()
        return conn.execute("SELECT sha256, bytes FROM blob").fetchall() if has_blobs else []
    finally:
        conn.close()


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


def check_files(copy: Path, store: Store) -> list[str]:
    """Every blob the database at `copy` names, checked in `store`; one line per problem."""
    conn = sqlite3.connect(f"file:{copy}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    try:
        has_blobs = conn.execute(
            "SELECT 1 FROM sqlite_schema WHERE type = 'table' AND name = 'blob'"
        ).fetchone()
        return attachments.verify(conn, store) if has_blobs else []
    finally:
        conn.close()


def listing(directory: Path) -> list[BackupFile]:
    """Good backups, newest first."""
    if not directory.is_dir():
        return []
    files = [p for p in directory.glob("*.db") if p.is_file()]
    # By the UTC stamp the name starts with, then by write time within one second.
    files.sort(key=lambda p: (p.name[:16], p.stat().st_mtime_ns), reverse=True)
    return [BackupFile(p, p.stat().st_size) for p in files]


def prune(directory: Path, keep: int) -> list[Path]:
    """Delete all but the newest `keep` ordinary backups; returns what went."""
    # A backup taken before a migration is the way back from one noticed late, so it is neither
    # counted nor deleted here; an operator removes it by hand.
    doomed = [f.path for f in listing(directory) if f.before is None][keep:]
    for path in doomed:
        path.unlink(missing_ok=True)
        log.info("backup pruned: %s", path.name)
    return doomed


def restore(source: Path, target: Path) -> Path | None:
    """Copy a checked backup into place as the live database (the app must be stopped).

    Any database already at `target` is set aside, not deleted, with its `-wal` and `-shm`
    renamed beside it; its path is returned.
    """
    check(source)
    set_aside = None
    if target.exists():
        stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
        set_aside = target.with_name(f"{target.name}.before-restore-{stamp}")
        target.rename(set_aside)
    # The -wal and -shm files go with the copy they belong to (the -wal may hold its last
    # commits), so the set-aside database opens whole; with nothing set aside they are stale.
    for suffix in ("-wal", "-shm"):
        side = target.with_name(target.name + suffix)
        if set_aside is not None and side.exists():
            side.rename(set_aside.with_name(set_aside.name + suffix))
        else:
            side.unlink(missing_ok=True)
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

    It lives in the app's lifespan: `start()` on startup, `stop()` on shutdown. The schedule
    counts from the last successful backup (`due_in`), not from the start, so an app restarted
    more often than the interval still backs up: on start it runs at once if one is due.
    """

    def __init__(
        self,
        db: Database,
        directory: Path,
        *,
        interval: int,
        keep: int,
        files: Path | None = None,
        bucket: Bucket | None = None,
    ) -> None:
        self.db = db
        self.bucket = bucket
        self.directory = directory
        self.files = files if files is not None else db.path.parent / "files"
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
        tried: datetime | None = None
        while not self._stop.wait(self.due_in(tried)):
            tried = datetime.now(UTC)
            self.tick()

    def due_in(self, tried: datetime | None = None) -> float:
        """Seconds until the next backup: an interval after the last successful one (at once
        when there is none, or it is older), and never sooner than an interval after this
        process last `tried`, so a run that keeps failing doesn't spin. A restart therefore
        never pushes a backup back by a whole interval."""
        row = self.db.read.execute(
            "SELECT max(finished_at) FROM backup_run WHERE ok = 1"
        ).fetchone()
        last = datetime.fromisoformat(row[0]) if row and row[0] else None
        since = max((t for t in (last, tried) if t is not None), default=None)
        if since is None:
            return 0.0
        return max(0.0, self.interval - (datetime.now(UTC) - since).total_seconds())

    def tick(self) -> None:
        """One round of upkeep; failures are logged and recorded, never raised."""
        try:
            run(self.db, self.directory, keep=self.keep, files=self.files, bucket=self.bucket)
        except BackupError:
            pass  # recorded in backup_run and logged by run()
        except Exception:
            log.exception("scheduler: backup crashed")
        try:
            with self.db.write() as conn:
                doors.prune_expired(conn)
        except Exception:
            log.exception("scheduler: door pruning failed")
        try:
            removed = attachments.upkeep(self.db, Store(self.files))
            for sha in removed:
                log.info("scheduler: removed a blob unreferenced for 30 days: %s", sha[:12])
        except Exception:
            log.exception("scheduler: attachment upkeep failed")
