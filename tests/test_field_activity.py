"""Changes to the shared field library are logged (B19), in `field_activity`.

A field is defined once and shown by every project that adds it as a column, so its changes
can't belong to any one project: each entry belongs to its field (and option). These tests pin
that, the upgrade that adds the table to a database already holding data, and that a task's
history reads exactly as it did.
"""

# The made-up people and world of tests/test_editing.py are its fixtures, used here by name.
# ruff: noqa: F811

from __future__ import annotations

import json
import re

from litestar.testing import TestClient
from markupsafe import escape

from cairn import backup
from cairn.auth import passwords
from cairn.db import Database, activity, fields, migrate, projects, sections, tasks, users
from cairn.db.activity import Actor
from cairn.web import history
from tests.conftest import Browser, make_settings
from tests.test_editing import db, people, world  # noqa: F401
from tests.test_projects import HTMX, PASSWORD, make_project, sign_in

# What version 6 adds to the schema, and nothing else.
NEW_SCHEMA = {
    "field_activity",
    "field_activity_field",
    "field_activity_option",
    "field_activity_actor",
}


# The table and its upgrade ------------------------------------------------------------------


def test_upgrading_keeps_every_row_and_the_task_history(tmp_path, monkeypatch):
    settings = make_settings(tmp_path / "data")
    up_to_5 = migrate.available()[:5]
    monkeypatch.setattr(migrate, "available", lambda: up_to_5)
    with Database(settings.database) as database:
        assert [m.name for m in migrate.migrate(database, settings.backups)][-1].startswith("005_")
        monkeypatch.undo()
        ada, bo, task, other = _fill_at_version_5(database)
        conn = database.read
        before_schema = _schema(conn)
        before_rows = list(conn.iterdump())
        before_lines = _lines(conn, ada, task)
        assert len(before_lines) >= 5  # created, a title, a value, a restore, a column's value
        assert any("restored" in line[2] for line in before_lines)

        applied = migrate.migrate(database, settings.backups)

        assert [m.name for m in applied] == ["006_field_activity.sql"]
        assert [b.name for b in backup.listing(settings.backups) if "pre-v6" in b.name]
        after_schema = _schema(conn)
        assert {k: v for k, v in after_schema.items() if k in before_schema} == before_schema
        assert set(after_schema) - set(before_schema) == NEW_SCHEMA
        rows_now = [r for r in conn.iterdump() if not _new(r)]
        assert rows_now == [r for r in before_rows if not _new(r)]
        assert conn.execute("SELECT count(*) FROM field_activity").fetchone()[0] == 0
        assert _lines(conn, ada, task) == before_lines
        assert _lines(conn, bo, other)

    # An app opened on the upgraded file shows each line in the task's pane, as before.
    from cairn.web import create_app

    with TestClient(app=create_app(settings), base_url="http://127.0.0.1:8000") as client:
        browser = Browser(client)
        sign_in(browser, "ada")
        pane = browser.get(f"/t/{task}", headers=HTMX)
        assert pane.status_code == 200
        shown = pane.text.split('class="history"')[1]
        assert shown.count('class="history__line"') == len(before_lines)
        for line in before_lines:
            assert str(escape(line[2])) in shown, line


def _fill_at_version_5(database: Database) -> tuple[int, int, int, int]:
    """People, a project, two tasks, a text and a select column, values, and their history,
    written through `cairn.db` as the routes write them, a restore among them."""
    hashed = passwords.hash_password(PASSWORD)
    with database.write() as conn:
        ada, bo = (
            users.create(
                conn,
                username=name,
                display_name=f"{name.capitalize()} Example",
                email=f"{name}@example.org",
                password_hash=hashed,
                is_admin=name == "ada",
            )
            for name in ("ada", "bo")
        )
        ada_, bo_ = Actor(ada), Actor(bo)
        conference = projects.create(
            conn, name="Conference", owner_id=ada, visibility="public", colour="mint"
        )
        activity.project(conn, ada_, conference, "name", "Conf", "Conference")
        program = sections.create(conn, conference, "Program")
        venue = fields.create(conn, name="Venue", type="text", created_by=ada)
        stage = fields.create(conn, name="Stage", type="single_select", created_by=ada)
        draft = fields.add_option(conn, stage, "Draft", "sky")
        fields.add_option(conn, stage, "Final", "mint")
        for fid in (venue, stage):
            fields.add_column(conn, conference, fid)
            activity.project(conn, ada_, conference, "column", None, {"field": fid})
        task = tasks.create(
            conn, title="Draft the call", created_by=ada, project_id=conference, section_id=program
        )
        other = tasks.create(
            conn, title="Book the hall", created_by=bo, project_id=conference, section_id=program
        )
        for tid, who in ((task, ada_), (other, bo_)):
            activity.task(conn, who, tid, "created", None, True, project_id=conference)
        before = tasks.get(conn, task)
        activity.task_edits(
            conn, bo_, before, tasks.update(conn, task, {"title": "Call for talks"})
        )
        for fld, raw in ((fields.get(conn, venue), "Main hall"), (fields.get(conn, stage), draft)):
            was = activity.raw(fld, fields.value(conn, task, fld.id))
            fields.set_value(conn, task, fld, str(raw))
            now = activity.raw(fld, fields.value(conn, task, fld.id))
            activity.task(conn, bo_, task, f"field:{fld.id}", was, now)
        retitled = next(r for r in activity.of_task(conn, ada, task) if r["field"] == "title")
        history.put_back(conn, ada_, task, retitled)
        fld = fields.get(conn, venue)
        fields.set_value(conn, other, fld, "Annex")
        activity.task(conn, bo_, other, f"field:{venue}", None, "Annex")
    return ada, bo, task, other


def _lines(conn, user_id: int, task_id: int) -> list[tuple]:
    """A task's history as its pane shows it to this person: (id, who, text, before, after,
    restorable) per line."""
    task = tasks.get(conn, task_id)
    first = conn.execute(
        "SELECT project_id FROM task_home WHERE task_id = ?", (task["id"],)
    ).fetchone()[0]
    shown = fields.of_task(conn, user_id, task_id, first=first)
    return [
        (line.id, line.who, line.text, line.before, line.after, line.restorable)
        for line in history.lines(conn, user_id, task_id, shown)
    ]


def _schema(conn) -> dict[str, str]:
    """Cairn's own tables and indexes (SQLite's internal ones, like its statistics, aside)."""
    return {
        r["name"]: r["sql"]
        for r in conn.execute("SELECT name, sql FROM sqlite_schema")
        if not r["name"].startswith("sqlite_")
    }


def _new(line: str) -> bool:
    """A dump line the migration may add: its own table, SQLite's statistics, and the record
    of the backup taken before it."""
    if "sqlite_stat" in line or "ANALYZE" in line or line.startswith('INSERT INTO "backup_run"'):
        return True
    return "field_activity" in line


# Entries belong to their field --------------------------------------------------------------


def test_an_entry_belongs_to_its_field_not_a_project(db, people, world):
    ada, bo, cy, _ = people
    w = world
    garden = make_project(db, bo, "Garden")
    orchard = make_project(db, cy, "Orchard")
    with db.write() as conn:
        fields.add_column(conn, garden, w.stage)
        made = [
            activity.field(conn, Actor(ada.id), w.stage, "name", "Stage", "Phase"),
            activity.field(
                conn, Actor(bo.id), w.stage, "label", "Draft", "Sketch", option_id=w.draft
            ),
        ]
        same = activity.field(conn, Actor(ada.id), w.stage, "name", "Phase", "Phase")
    assert None not in made and same is None

    # Shown by no project, the field keeps its entries.
    with db.write() as conn:
        fields.remove_column(conn, w.conference, w.stage)
        fields.remove_column(conn, garden, w.stage)
    shown_by = "SELECT count(*) FROM project_field WHERE field_id = ?"
    assert db.read.execute(shown_by, (w.stage,)).fetchone()[0] == 0
    assert [r["id"] for r in activity.of_field(db.read, w.stage)] == made[::-1]

    # Added to a project that never showed it, the field brings every entry along.
    with db.write() as conn:
        fields.add_column(conn, orchard, w.stage)
        made.append(
            activity.field(conn, Actor(cy.id), w.stage, "archived", False, True, option_id=w.draft)
        )
    rows = activity.of_field(db.read, w.stage)
    assert [r["id"] for r in rows] == made[::-1]
    assert [
        (r["actor_id"], r["field_id"], r["option_id"], r["what"], r["via_api"]) for r in rows
    ] == [
        (cy.id, w.stage, w.draft, "archived", 0),
        (bo.id, w.stage, w.draft, "label", 0),
        (ada.id, w.stage, None, "name", 0),
    ]
    assert [(json.loads(r["before"]), json.loads(r["after"])) for r in rows] == [
        (False, True),
        ("Draft", "Sketch"),
        ("Stage", "Phase"),
    ]
    assert activity.of_field(db.read, w.venue) == []
    columns = [c["name"] for c in db.read.execute("PRAGMA table_info(field_activity)")]
    assert "field_id" in columns and not [c for c in columns if "project" in c]


def test_field_entries_are_read_by_index(db, people, world):
    ada = people[0]
    with db.write() as conn:
        conn.execute(
            "INSERT INTO field_activity (actor_id, field_id, what) VALUES (?, ?, 'name')",
            (ada.id, world.stage),
        )
    conn, seen = db.read, []
    conn.set_trace_callback(seen.append)
    try:
        rows = activity.of_field(conn, world.stage)
    finally:
        conn.set_trace_callback(None)
    assert len(rows) == 1
    (query,) = [s for s in seen if "field_activity" in s]
    plan = " ".join(r["detail"] for r in conn.execute(f"EXPLAIN QUERY PLAN {query}"))
    assert "field_activity_field" in plan, plan
    assert not re.search(r"\bSCAN\b", plan) and "TEMP B-TREE" not in plan, plan
