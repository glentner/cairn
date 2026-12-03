"""`cairn fixtures`: a made-up committee for a development database, and nowhere else."""

from __future__ import annotations

from datetime import date

import pytest

from cairn.auth import passwords
from cairn.cli import fixtures
from cairn.config import ConfigError
from cairn.db import Database, dependencies, fields, users, visibility
from cairn.db.migrate import migrate
from tests.conftest import make_settings


def run(monkeypatch, settings, *args: str) -> int:
    monkeypatch.setattr(fixtures, "settings", lambda: settings)
    return fixtures.Fixtures.main(list(args))


def test_fill_makes_a_whole_committee(db):
    with db.write() as conn:
        made = fixtures.fill(conn, passwords.hash_password("a long passphrase"), date(2026, 12, 1))
        fixtures.waits(conn, made)
    conn = db.read
    people = users.everyone(conn)
    assert {u.email for u in people} == {f"{n}@example.org" for n, _, _ in fixtures.PEOPLE}
    assert [u.username for u in people if u.is_admin] == ["wren"]
    assert len(made.teams) == 2
    kinds = {
        r["visibility"]
        for r in conn.execute("SELECT visibility FROM project WHERE is_inbox = 0").fetchall()
    }
    assert kinds == {"public", "private"}
    # Every field type, all shown by the symposium, with values on its tasks.
    types = {fields.get(conn, f).type for f in made.fields.values()}
    assert types == set(fields.TYPES)
    shown = {f.id for f in fields.columns(conn, made.projects["symposium"])}
    assert shown == set(made.fields.values())
    assert conn.execute("SELECT count(*) FROM task_value").fetchone()[0] >= 8
    assert conn.execute("SELECT count(*) FROM task_value_option").fetchone()[0] >= 3
    # Sections, dates, people on tasks, a task in two projects, comments, activity.
    assert conn.execute("SELECT count(*) FROM section").fetchone()[0] >= 5
    assert conn.execute("SELECT count(*) FROM task WHERE due_date IS NOT NULL").fetchone()[0] >= 5
    assert conn.execute("SELECT count(*) FROM task_person").fetchone()[0] >= 2
    assert conn.execute("SELECT 1 FROM task_home GROUP BY task_id HAVING count(*) > 1").fetchone()
    assert conn.execute("SELECT count(*) FROM comment").fetchone()[0] >= 2
    # Tasks that wait on others, one of them on two, so a list shows the blocked mark; that one
    # is a milestone, so the list shows its count too.
    t = made.tasks
    assert conn.execute("SELECT count(*) FROM dependency").fetchone()[0] >= 3
    assert (
        dependencies.blockers(conn, made.people["wren"], [t["schedule"]])[t["schedule"]].open == 2
    )
    milestones = conn.execute("SELECT id FROM task WHERE milestone = 1").fetchall()
    assert [r["id"] for r in milestones] == [t["schedule"]]
    assert conn.execute("SELECT count(*) FROM activity").fetchone()[0] >= len(made.tasks) - 1
    # The private project stays private: a member can't see its tasks.
    tomas = made.people["tomas"]
    assert not visibility.can_see_task(conn, tomas, made.tasks["budget"])
    assert visibility.can_see_task(conn, tomas, made.tasks["call"])


def test_the_command_fills_and_prints_who_can_sign_in(monkeypatch, tmp_path, capsys):
    settings = make_settings(tmp_path / "data")
    assert run(monkeypatch, settings, "--password", "a long passphrase") == 0
    out = capsys.readouterr().out
    assert "wren@example.org" in out and "password for each: a long passphrase" in out
    with Database(settings.database) as db:
        wren = users.by_login(db.read, "wren")
        assert passwords.verify(users.password_hash(db.read, wren.id), "a long passphrase")
        assert db.read.execute("SELECT count(*) FROM dependency").fetchone()[0] >= 3


def test_the_command_refuses_outside_development(monkeypatch, tmp_path):
    settings = make_settings(tmp_path / "data", mode="production", secret="x" * 40)
    with pytest.raises(ConfigError, match="development"):
        run(monkeypatch, settings)
    assert not settings.database.exists()


def test_the_command_refuses_a_database_with_people_unless_forced(monkeypatch, tmp_path, capsys):
    settings = make_settings(tmp_path / "data")
    with Database(settings.database) as db:
        migrate(db, settings.backups)
        with db.write() as conn:
            users.create(
                conn,
                username="first",
                display_name="First Admin",
                email="first@example.org",
                password_hash=passwords.hash_password("a long passphrase"),
                is_admin=True,
            )
    with pytest.raises(fixtures.FixtureError, match="--force"):
        run(monkeypatch, settings)
    assert run(monkeypatch, settings, "--force", "--password", "a long passphrase") == 0
    with Database(settings.database) as db:
        assert users.count(db.read) == 1 + len(fixtures.PEOPLE)
    # A second load finds its people already there, and says so instead of half-loading.
    with pytest.raises(fixtures.FixtureError, match="already here"):
        run(monkeypatch, settings, "--force", "--password", "a long passphrase")
    with Database(settings.database) as db:
        assert users.count(db.read) == 1 + len(fixtures.PEOPLE)
