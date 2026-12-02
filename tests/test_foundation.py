"""Slice 1: settings, the database layer, migrations, backups, and the shell."""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from cairn import backup
from cairn.config import ConfigError, parse_interval
from cairn.db import Database
from cairn.db.migrate import available, migrate
from tests.conftest import make_settings


def test_interval_parsing():
    assert parse_interval("6h") == 21600
    assert parse_interval("30m") == 1800
    assert parse_interval("90") == 90
    assert parse_interval("0") == 0
    with pytest.raises(ConfigError):
        parse_interval("six hours")


def test_production_needs_a_secret(tmp_path: Path):
    with pytest.raises(ConfigError):
        make_settings(tmp_path).__class__.build(_config(tmp_path, mode="production"))
    settings = make_settings(tmp_path).__class__.build(
        _config(tmp_path, mode="production", secret="s3cret")
    )
    assert settings.secure_cookies


def _config(tmp_path, **layer):
    from cmdkit.config import Configuration, Namespace

    from cairn.config import DEFAULTS

    return Configuration(
        default=Namespace(DEFAULTS), test=Namespace({"data": str(tmp_path), **layer})
    )


def test_pragmas_and_schema(db: Database):
    read = db.read
    assert read.execute("PRAGMA journal_mode").fetchone()[0] == "wal"
    assert read.execute("PRAGMA foreign_keys").fetchone()[0] == 1
    assert read.execute("PRAGMA synchronous").fetchone()[0] == 1  # NORMAL
    assert read.execute("PRAGMA busy_timeout").fetchone()[0] == 5000
    assert db.version == len(available())
    tables = {r[0] for r in read.execute("SELECT name FROM sqlite_schema WHERE type = 'table'")}
    assert {"user", "door", "project", "task", "task_home", "field", "comment"} <= tables
    # Every real table; a virtual table (the search index) and its shadow tables can't be.
    for table in tables:
        info = read.execute(
            "SELECT type, strict FROM pragma_table_list WHERE name = ?", (table,)
        ).fetchone()
        if info["type"] == "table":
            assert info["strict"] == 1, f"{table} is not STRICT"


def test_reads_are_read_only(db: Database):
    with pytest.raises(sqlite3.OperationalError):
        db.read.execute("INSERT INTO team (name, slug) VALUES ('x', 'x')")


def test_write_rolls_back_on_error(db: Database):
    with pytest.raises(RuntimeError), db.write() as conn:
        conn.execute("INSERT INTO team (name, slug) VALUES ('Program', 'program')")
        raise RuntimeError("boom")
    assert db.read.execute("SELECT count(*) FROM team").fetchone()[0] == 0


def test_every_foreign_key_is_indexed(db: Database):
    conn = db.read
    tables = [r[0] for r in conn.execute("SELECT name FROM sqlite_schema WHERE type = 'table'")]
    for table in tables:
        indexed = set()
        for index in conn.execute("SELECT name FROM pragma_index_list(?)", (table,)):
            columns = [
                r["name"]
                for r in conn.execute("SELECT name FROM pragma_index_info(?)", (index[0],))
            ]
            if columns:
                indexed.add(columns[0])
        for fk in conn.execute("SELECT * FROM pragma_foreign_key_list(?)", (table,)):
            assert fk["from"] in indexed, f"{table}.{fk['from']} has no index"


def test_migrating_again_is_a_no_op(db: Database, settings):
    assert migrate(db, settings.backups) == []


def test_backup_checks_prunes_and_restores(db: Database, settings, tmp_path: Path):
    with db.write() as conn:
        conn.execute("INSERT INTO team (name, slug) VALUES ('Program', 'program')")
    made = [backup.run(db, settings.backups, keep=2) for _ in range(3)]
    kept = backup.listing(settings.backups)
    assert len(kept) <= 2
    assert made[-1].name == kept[0].name
    assert not list(settings.backups.glob("*.partial"))
    runs = backup.last_runs(db.read)
    assert all(r["ok"] == 1 for r in runs)

    target = tmp_path / "elsewhere" / "cairn.db"
    backup.restore(kept[0].path, target)
    with Database(target) as restored:
        assert restored.read.execute("SELECT name FROM team").fetchone()[0] == "Program"


def test_restore_refuses_a_bad_file(tmp_path: Path):
    bad = tmp_path / "bad.db"
    bad.write_bytes(b"not a database at all" * 100)
    with pytest.raises(backup.BackupError):
        backup.restore(bad, tmp_path / "cairn.db")
    assert not (tmp_path / "cairn.db").exists()


def test_healthz(client):
    response = client.get("/healthz")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_static_assets(client):
    assert client.get("/static/js/htmx.min.js").status_code == 200
    assert "--sky" in client.get("/static/css/cairn.css").text


def test_views_render_whole_or_as_a_fragment(client):
    whole = client.get("/login")
    assert whole.status_code == 200
    assert "<!doctype html>" in whole.text and "Welcome back" in whole.text
    part = client.get("/login", headers={"hx-request": "true"})
    assert "<!doctype html>" not in part.text and "Welcome back" in part.text
