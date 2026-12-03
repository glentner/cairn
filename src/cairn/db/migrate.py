"""Migrations: numbered `.sql` files in `migrations/`, applied in order, tracked by
`PRAGMA user_version`, each in one transaction.

Before migrating a database that already holds data, Cairn writes a backup next to the
scheduled ones, so no migration ever runs without a way back. Retention keeps it
(`cairn.backup.prune`) until an operator removes it.
"""

from __future__ import annotations

import logging
import re
import sqlite3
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


def migrate(db: Database, backups: Path) -> list[Migration]:
    """Apply every pending migration; returns what ran."""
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
