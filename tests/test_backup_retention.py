"""Retention and the backup taken before a migration: it is the way back from a migration that
turns out wrong, often noticed days later, so retention never counts or deletes it, and an
operator removes it by hand."""

from __future__ import annotations

from pathlib import Path

import pytest

from cairn import backup
from cairn.db import Database
from cairn.db import migrate as migrations
from tests.conftest import make_settings
from tests.test_bucket import cairn, environment


def _older(path: Path) -> int:
    """A database at the schema before the newest, holding one team; returns the newest version."""
    shipped = migrations.available()
    with Database(path) as database:
        for older in shipped[:-1]:
            with database.write() as conn:
                for statement in migrations._statements(older.sql):
                    conn.execute(statement)
                conn.execute(f"PRAGMA user_version = {older.version}")
        with database.write() as conn:
            conn.execute("INSERT INTO team (name, slug) VALUES ('Before', 'before')")
    return shipped[-1].version


def _teams(path: Path) -> list[str]:
    with Database(path) as database:
        return [r[0] for r in database.read.execute("SELECT slug FROM team ORDER BY slug")]


def test_an_upgrades_backup_outlasts_retention_and_restores(tmp_path: Path, monkeypatch, capsys):
    site = make_settings(tmp_path / "data")
    newest = _older(site.database)
    environment(monkeypatch, site.data)
    assert cairn(monkeypatch, "init") in (0, None)
    taken = [b.name for b in backup.listing(site.backups)]
    assert len(taken) == 1 and taken[0].endswith(f"-pre-v{newest}.db")
    kept = taken[0]

    with Database(site.database) as database:
        with database.write() as conn:
            conn.execute("INSERT INTO team (name, slug) VALUES ('After', 'after')")
        ordinary = [backup.run(database, site.backups, keep=2).name for _ in range(3)]

    left = [b.name for b in backup.listing(site.backups)]
    assert kept in left
    assert sorted(n for n in left if n != kept) == sorted(ordinary[-2:])

    capsys.readouterr()
    assert cairn(monkeypatch, "backups") in (0, None)
    assert kept in [line.split()[0] for line in capsys.readouterr().out.splitlines()]

    assert cairn(monkeypatch, "restore", kept) in (0, None)
    assert f"restored {kept}" in capsys.readouterr().out
    assert _teams(site.database) == ["before"]


def test_retention_counts_only_ordinary_backups(db: Database, settings):
    settings.backups.mkdir(parents=True, exist_ok=True)
    before = [
        "20261101T000000Z-pre-v6.db",
        "20261102T000000Z-pre-v7-2.db",
        "20261103T000000Z-pre-v9.db",
    ]
    older = ["20261101T000000Z.db", "20261101T000000Z-2.db", "20261102T000000Z.db"]
    for name in before + older:
        (settings.backups / name).write_bytes(b"an earlier release's backup")

    made = backup.run(db, settings.backups, keep=2)

    left = {b.name for b in backup.listing(settings.backups)}
    assert left == {*before, made.name, "20261102T000000Z.db"}

    again = [backup.run(db, settings.backups, keep=2).name for _ in range(2)]
    assert {b.name for b in backup.listing(settings.backups)} == {*before, *again}


@pytest.mark.parametrize(
    ("name", "version"),
    [
        ("20261203T072733Z.db", None),
        ("20261203T072733Z-2.db", None),
        ("20261203T072733Z-pre-v9.db", 9),
        ("20261203T072733Z-pre-v12-3.db", 12),
        ("cairn.db", None),
        ("notes-pre-v9.db", None),
        ("20261203T072733Z-pre-vX.db", None),
        ("20261203T072733Z-pre-v9.db.partial", None),
    ],
)
def test_a_name_says_whether_a_migration_took_it(name: str, version: int | None):
    assert backup.before(name) == version
    assert backup.BackupFile(Path(name), 0).before == version
