"""Migrations: numbered `.sql` files in `migrations/`, applied in order, tracked by
`PRAGMA user_version`, each in one transaction.

Before migrating a database that already holds data, Cairn writes a backup next to the
scheduled ones, so no migration ever runs without a way back. Retention keeps it
(`cairn.backup.prune`) until an operator removes it.

Every process starts on the database through `open_and_migrate`: the app, and each command
that migrates. They take turns under an exclusive lock on `cairn.db.lock` beside the database,
held from before the file is opened until the last migration commits. So whoever starts first
migrates, and any other waits, then finds nothing pending and takes no backup.
"""

from __future__ import annotations

import fcntl
import logging
import os
import re
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from importlib import resources
from pathlib import Path

from cairn import backup
from cairn.db import Database

log = logging.getLogger(__name__)

_NAME = re.compile(r"^(\d{3})_[a-z0-9_]+\.sql$")


@dataclass(frozen=True)
class Migration:
    version: int
    name: str
    sql: str


def available() -> list[Migration]:
    """Every migration shipped with this release, in order."""
    found = []
    for entry in resources.files("cairn.db.migrations").iterdir():
        if match := _NAME.match(entry.name):
            found.append(Migration(int(match[1]), entry.name, entry.read_text()))
    found.sort(key=lambda m: m.version)
    for expected, migration in enumerate(found, start=1):
        if migration.version != expected:
            raise RuntimeError(f"migrations skip or repeat a number at {migration.name}")
    return found


def pending(db: Database) -> list[Migration]:
    current = db.version
    return [m for m in available() if m.version > current]


def open_and_migrate(db: Database, backups: Path) -> list[Migration]:
    """Open `db` and bring it to the newest schema, in this process's turn; returns what ran.

    `db` must not be open yet: opening it is part of the turn (the switch to WAL on a new file
    can't wait for another process), so a caller that opened it first is refused at once.
    """
    if db.is_open:
        raise RuntimeError(
            "open_and_migrate opens the database itself, inside its turn: pass it unopened"
        )
    with _turn(db.path):
        db.open()
        return migrate(db, backups)


@contextmanager
def _turn(database: Path) -> Iterator[None]:
    """Hold the database's lock, waiting for another process's turn if one has it.

    The kernel drops a `flock` with its holder, so a process that dies never leaves the lock
    held; the file itself stays, empty. A `flock` needs only to read the file, so it is opened
    read-only: one left behind by another user (`sudo cairn invite`) still works. Inside a turn
    the backup before migrating takes `backups/.copy.lock` as every backup does, so this lock is
    always the first of the two.
    """
    database.parent.mkdir(parents=True, exist_ok=True)
    lock = os.open(database.with_name(database.name + ".lock"), os.O_RDONLY | os.O_CREAT, 0o644)
    try:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            log.info("waiting for another process to finish migrating %s", database)
            fcntl.flock(lock, fcntl.LOCK_EX)
        yield
    finally:
        os.close(lock)


def migrate(db: Database, backups: Path) -> list[Migration]:
    """Apply every pending migration to an open `db`; returns what ran.

    A process calls `open_and_migrate`, which holds its turn around this; calling it alone is
    for tests that build a database one step at a time.
    """
    todo = pending(db)
    if not todo:
        return []
    if db.version > 0:
        dest = backup.run(db, backups, reason=f"pre-v{todo[-1].version}", check_blobs=False)
        log.info("backed up to %s before migrating", dest)
    for migration in todo:
        with db.write() as conn:
            for statement in _statements(migration.sql):
                conn.execute(statement)
            conn.execute(f"PRAGMA user_version = {migration.version}")
        log.info("applied migration %s", migration.name)
    return todo


def _statements(sql: str) -> list[str]:
    """Split a migration into statements on the boundaries sqlite3 itself recognises."""
    statements, buffer = [], ""
    for line in sql.splitlines(keepends=True):
        buffer += line
        if sqlite3.complete_statement(buffer):
            if buffer.strip():
                statements.append(buffer.strip())
            buffer = ""
    if buffer.strip() and not buffer.strip().startswith("--"):
        statements.append(buffer.strip())
    return statements
