"""Changes to the shared field library are logged (B19), in `field_activity`.

A field is defined once and shown by every project that adds it as a column, so its changes
can't belong to any one project: each entry belongs to its field (and option). These tests pin
that, the upgrade that adds the table to a database already holding data, and that a task's
history reads exactly as it did. Every library route's entries name the person who made the
change, when (in UTC) and how, and commit with the change or not at all (AGENTS.md
§ Invariants § 2).
"""

# The made-up people and world of tests/test_editing.py are its fixtures, used here by name.
# ruff: noqa: F811

from __future__ import annotations

import json
import re
import time
from types import SimpleNamespace

import pytest
from litestar.testing import TestClient
from markupsafe import escape

from cairn import backup
from cairn.auth import passwords
from cairn.db import Database, activity, fields, migrate, now, projects, sections, tasks, users
from cairn.db.activity import Actor
from cairn.web import history
from cairn.web.filters import COLOURS
from tests.conftest import Browser, make_settings
from tests.test_editing import db, people, snapshot, world  # noqa: F401
from tests.test_fields import add_field, option_ids
from tests.test_projects import HTMX, PASSWORD, make_editor, make_project, sign_in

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
    up_to_5, up_to_6 = migrate.available()[:5], migrate.available()[:6]
    monkeypatch.setattr(migrate, "available", lambda: up_to_5)
    with Database(settings.database) as database:
        assert [m.name for m in migrate.migrate(database, settings.backups)][-1].startswith("005_")
        monkeypatch.setattr(migrate, "available", lambda: up_to_6)  # this upgrade, not later ones
        ada, bo, task, other = _fill_at_version_5(database)
        conn = database.read
        before_schema = _schema(conn)
        before_rows = list(conn.iterdump())
        before_lines = _lines(conn, ada, task)
        assert len(before_lines) >= 5  # created, a title, a value, a restore, a column's value
        assert any("restored" in line[2] for line in before_lines)

        # The upgrade to version 6 alone; a later migration has its own upgrade test.
        monkeypatch.setattr(migrate, "available", lambda: up_to_6)
        applied = migrate.migrate(database, settings.backups)
        monkeypatch.undo()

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
    monkeypatch.undo()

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
    written through `cairn.db` as the routes write them, a restore among them. The values go in
    as version 5 wrote them: the store's own writer and reads name columns later versions add."""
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
        for column, fid, stored in (
            ("value_text", venue, "Main hall"),
            ("option_id", stage, draft),
        ):
            conn.execute(
                f"INSERT INTO task_value (task_id, field_id, {column}) VALUES (?, ?, ?)",
                (task, fid, stored),
            )
            activity.task(conn, bo_, task, f"field:{fid}", None, stored)
        retitled = next(r for r in activity.of_task(conn, ada, task) if r["field"] == "title")
        history.put_back(conn, ada_, task, retitled)
        conn.execute(
            "INSERT INTO task_value (task_id, field_id, value_text) VALUES (?, ?, 'Annex')",
            (other, venue),
        )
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


# Every library route logs its change -------------------------------------------------------


def entries(db, field_id: int) -> list[tuple]:
    """A field's entries, oldest first: (option, what, before, after)."""
    rows = db.read.execute(
        "SELECT option_id, what, before, after FROM field_activity WHERE field_id = ? ORDER BY id",
        (field_id,),
    )
    return [
        (r["option_id"], r["what"], json.loads(r["before"]), json.loads(r["after"])) for r in rows
    ]


def counts(db) -> tuple[int, int, int]:
    """How many library entries, fields and project or task rows the database holds."""
    return tuple(
        db.read.execute(f"SELECT count(*) FROM {table}").fetchone()[0]
        for table in ("field_activity", "field", "activity")
    )


def test_an_entry_records_who_when_what_and_how(db, people, world, browser):
    ada = people[0]
    sign_in(browser, "ada")
    assert browser.post(f"/f/{world.stage}", {"name": "Phase"}, htmx=True).status_code == 204
    (row,) = db.read.execute("SELECT * FROM field_activity").fetchall()
    assert (row["actor_id"], row["field_id"], row["option_id"], row["what"]) == (
        ada.id,
        world.stage,
        None,
        "name",
    )
    assert re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", row["at"]), row["at"]
    assert (row["before"], row["after"], row["via_api"]) == ('"Stage"', '"Phase"', 0)


def test_creating_a_field_logs_it_and_its_options(db, people, world, browser):
    ada = people[0]
    sign_in(browser, "ada")
    hours = add_field(browser, world.conference, "Hours", "number", precision="2", unit="h")
    typed = "Seed\nSprout\n\nBloom\nSprout"
    sown = add_field(browser, world.conference, "Sown", "single_select", options=typed)
    settings = {"precision": 2, "unit": "h"}
    assert entries(db, hours) == [
        (None, "created", None, {"name": "Hours", "type": "number", "settings": settings})
    ]
    ids = option_ids(db, sown)
    assert list(ids) == ["Seed", "Sprout", "Bloom"]
    assert entries(db, sown) == [
        (None, "created", None, {"name": "Sown", "type": "single_select", "settings": {}}),
        *(
            (ids[label], "created", None, {"label": label, "colour": COLOURS[i]})
            for i, label in enumerate(ids)
        ),
    ]
    assert {r[0] for r in db.read.execute("SELECT actor_id FROM field_activity")} == {ada.id}
    # The project's own row for each new column is still written.
    columns = db.read.execute(
        "SELECT before, after FROM activity WHERE target_kind = 'project' AND target_id = ?"
        " AND field = 'column' ORDER BY id",
        (world.conference,),
    )
    assert [(json.loads(b), json.loads(a)) for b, a in columns] == [
        (None, {"field": hours}),
        (None, {"field": sown}),
    ]


def test_renaming_and_number_settings_log_each_change(db, people, world, browser):
    with db.write() as conn:
        hours = fields.create(
            conn, name="Hours", type="number", created_by=people[0].id, settings={"precision": 0}
        )
        fields.add_column(conn, world.conference, hours)
    sign_in(browser, "ada")
    # The dialog posts every input on each save, so most of a save is unchanged.
    renamed = {"name": "Duration", "precision": "0", "unit": ""}
    assert browser.post(f"/f/{hours}", renamed, htmx=True).status_code == 204
    assert entries(db, hours) == [(None, "name", "Hours", "Duration")]
    settings = {"name": "Duration", "precision": "2", "unit": "h"}
    assert browser.post(f"/f/{hours}", settings, htmx=True).status_code == 204
    assert entries(db, hours)[1:] == [(None, "precision", 0, 2), (None, "unit", None, "h")]


def test_option_changes_are_logged(db, people, world, browser):
    w = world
    sign_in(browser, "ada")
    assert browser.post(f"/f/{w.stage}/options", {"label": "Final"}, htmx=True).status_code == 200
    final = option_ids(db, w.stage)["Final"]
    for url, form in (
        (f"/o/{w.draft}", {"label": "Sketch"}),
        (f"/o/{w.draft}", {"colour": "coral"}),
        (f"/o/{w.draft}/archive", {}),
        (f"/o/{w.draft}/archive", {"restore": "1"}),
    ):
        assert browser.post(url, form, htmx=True).status_code == 200, url
    assert entries(db, w.stage) == [
        (final, "created", None, {"label": "Final", "colour": COLOURS[1]}),
        (w.draft, "label", "Draft", "Sketch"),
        (w.draft, "colour", "sky", "coral"),
        (w.draft, "archived", False, True),
        (w.draft, "archived", True, False),
    ]


def test_moving_an_option_logs_the_order(db, people, world, browser):
    w = world
    with db.write() as conn:
        held = fields.add_option(conn, w.stage, "Held", "rose")
        urgent = fields.add_option(conn, w.stage, "Urgent", "coral")
        fields.archive_option(conn, held)
    sign_in(browser, "ada")
    assert browser.post(f"/o/{urgent}/move", {"to": "up"}, htmx=True).status_code == 200
    assert list(option_ids(db, w.stage).values()) == [w.draft, urgent, held]
    # Past an archived neighbour: the dialog shows it in its place, so the order includes it.
    assert entries(db, w.stage) == [
        (urgent, "order", [w.draft, held, urgent], [w.draft, urgent, held])
    ]


@pytest.fixture
def library(db, people, world):
    """Beside the world's fields: a number with places and a unit, the select's archived option
    between two live ones, and a field taken out of the library."""
    ada = people[0]
    with db.write() as conn:
        hours = fields.create(
            conn,
            name="Hours",
            type="number",
            created_by=ada.id,
            settings={"precision": 2, "unit": "h"},
        )
        fields.add_column(conn, world.conference, hours)
        old = fields.add_option(conn, world.stage, "Old", "slate")
        fields.archive_option(conn, old)
        final = fields.add_option(conn, world.stage, "Final", "mint")
        gone = fields.create(conn, name="Gone", type="text", created_by=ada.id)
        conn.execute("UPDATE field SET archived_at = ? WHERE id = ?", (now(), gone))
    return SimpleNamespace(hours=hours, old=old, final=final, gone=gone)


# (who, where, what is posted, the answer as it is today)
REFUSED_OR_EMPTY = [
    # No right to edit the field (Cy edits no project that shows it).
    ("cy", "/f/{stage}", {"name": "Phase"}, 403),
    ("cy", "/f/{stage}/options", {"label": "New"}, 403),
    ("cy", "/o/{draft}", {"label": "New"}, 403),
    ("cy", "/o/{draft}/archive", {}, 403),
    ("cy", "/o/{draft}/move", {"to": "down"}, 403),
    ("cy", "/p/{conference}/fields", {"name": "New", "type": "text"}, 403),
    # A field or option out of reach.
    ("ada", "/f/99999", {"name": "Phase"}, 404),
    ("ada", "/f/{gone}", {"name": "Back"}, 404),
    ("ada", "/o/99999", {"label": "New"}, 404),
    ("ada", "/f/{venue}/options", {"label": "New"}, 404),
    # An invalid value.
    ("ada", "/f/{stage}", {"name": "  "}, 400),
    ("ada", "/f/{hours}", {"precision": "9"}, 400),
    ("ada", "/o/{draft}", {"colour": "plaid"}, 400),
    ("ada", "/o/{draft}", {"label": "  "}, 400),
    # A new field the "+" dialog refuses, answered with the dialog and its error.
    ("ada", "/p/{conference}/fields", {"name": "  ", "type": "text"}, 200),
    ("ada", "/p/{conference}/fields", {"name": "Late", "type": "number", "precision": "9"}, 200),
    # A save that changes nothing.
    ("ada", "/f/{stage}", {"name": "Stage"}, 204),
    ("ada", "/f/{stage}", {"name": " Stage "}, 204),
    ("ada", "/f/{hours}", {"name": "Hours", "precision": "2", "unit": "h"}, 204),
    ("ada", "/o/{draft}/move", {"to": "up"}, 200),
    ("ada", "/o/{final}/move", {"to": "down"}, 200),
    ("ada", "/o/{draft}/move", {"to": ""}, 200),
    ("ada", "/o/{old}/archive", {}, 200),
    ("ada", "/o/{draft}/archive", {"restore": "1"}, 200),
    ("ada", "/o/{draft}", {"label": "Draft"}, 200),
    ("ada", "/o/{draft}", {"colour": "sky"}, 200),
]


def test_a_refused_or_empty_change_logs_nothing(db, people, world, library, browser, subtests):
    # One world for every case, each its own subtest: a case refuses or changes nothing, so
    # none disturbs the next, and the suite pays for the setup once.
    ids = {**vars(world), **vars(library)}
    signed = None
    for who, url, form, answer in REFUSED_OR_EMPTY:
        where = url.format(**ids)
        with subtests.test(who=who, url=where, form=form):
            if who != signed:
                sign_in(browser, who)
                signed = who
            before = counts(db)
            response = browser.post(where, form, htmx=True)
            assert response.status_code == answer, response.text
            if answer == 200 and where.endswith("/fields"):
                assert "hx-retarget" not in response.headers  # the dialog, with its error
            assert counts(db) == before


# Every library route, in an order that changes something each time: (where, what is posted,
# the entries it writes, in order).
LIBRARY_CHANGES = [
    ("/p/{conference}/fields", {"name": "Sown", "type": "single_select", "options": "Seed\nBloom"},
     ["created", "created", "created"]),
    ("/f/{stage}", {"name": "Phase"}, ["name"]),
    ("/f/{hours}", {"name": "Hours", "precision": "1", "unit": "min"}, ["precision", "unit"]),
    ("/f/{stage}/options", {"label": "Held"}, ["created"]),
    ("/o/{draft}", {"label": "Sketch"}, ["label"]),
    ("/o/{draft}", {"colour": "coral"}, ["colour"]),
    ("/o/{draft}/archive", {}, ["archived"]),
    ("/o/{draft}/archive", {"restore": "1"}, ["archived"]),
    ("/o/{draft}/move", {"to": "down"}, ["order"]),
]  # fmt: skip


def test_every_library_change_is_logged_as_its_maker(db, people, world, library, browser, subtests):
    # Bo edits the conference but owns it and made none of its fields, so an entry credited to
    # the project's owner or a field's maker shows. No library route is under `/api/v1`, so
    # every entry is marked as made in the pages.
    bo = people[1]
    make_editor(db, world.conference, bo)
    sign_in(browser, "bo")
    ids = {**vars(world), **vars(library)}
    for url, form, logged in LIBRARY_CHANGES:
        where = url.format(**ids)
        with subtests.test(url=where, form=form):
            last = db.read.execute("SELECT coalesce(max(id), 0) FROM field_activity").fetchone()[0]
            response = browser.post(where, form, htmx=True)
            assert response.is_success, response.text
            made = db.read.execute(
                "SELECT what, actor_id, via_api FROM field_activity WHERE id > ? ORDER BY id",
                (last,),
            )
            assert [tuple(r) for r in made] == [(what, bo.id, 0) for what in logged]


def test_every_library_entry_is_dated_at_its_change_in_utc(
    db, people, world, library, browser, subtests, monkeypatch
):
    # The clock is read in UTC just before and just after each change, to the second, as the
    # schema stores instants: each entry's `at` lies between, so a fixed instant fails. The
    # process runs twelve hours west of UTC meanwhile, so local time labelled UTC fails on
    # any host, a UTC one included.
    sign_in(browser, "ada")
    ids = {**vars(world), **vars(library)}
    try:
        monkeypatch.setenv("TZ", "XXX+12")
        time.tzset()
        assert time.localtime().tm_gmtoff == -12 * 3600
        hours = "SELECT strftime('%H', 'now'), strftime('%H', 'now', 'localtime')"
        assert len(set(db.read.execute(hours).fetchone())) == 2
        for url, form, logged in LIBRARY_CHANGES:
            where = url.format(**ids)
            with subtests.test(url=where, form=form):
                last = db.read.execute("SELECT coalesce(max(id), 0) FROM field_activity")
                last = last.fetchone()[0]
                before = now()
                assert browser.post(where, form, htmx=True).is_success
                after = now()
                made = db.read.execute("SELECT at FROM field_activity WHERE id > ?", (last,))
                times = [r["at"] for r in made]
                assert len(times) == len(logged)
                assert all(before <= at <= after for at in times), (before, times, after)
    finally:
        monkeypatch.undo()
        time.tzset()


class Fault(RuntimeError):
    """A write that fails after it has written, planted in a library change."""


# The writes a library change makes: to the library, the project's columns, and the log.
STEPS = [
    (fields, "create"),
    (fields, "add_option"),
    (fields, "add_column"),
    (fields, "update"),
    (fields, "update_option"),
    (fields, "archive_option"),
    (fields, "move_option"),
    (activity, "field"),
    (activity, "project"),
]


def test_a_library_change_and_its_entries_commit_together(
    db, people, world, library, browser, subtests, monkeypatch
):
    # Each write a change makes fails in turn, after it has written: the change, its entries
    # and the rest are then all absent, so none of them was committed on its own. The first
    # attempt past the last write is the change itself, whole.
    sign_in(browser, "ada")
    ids = {**vars(world), **vars(library)}
    fault = SimpleNamespace(at=0, count=0)

    def failing(real):
        def write(*args, **kwargs):
            done = real(*args, **kwargs)
            fault.count += 1
            if fault.count == fault.at:
                raise Fault(f"{real.__name__} failed after it wrote")
            return done

        return write

    for module, name in STEPS:
        monkeypatch.setattr(module, name, failing(getattr(module, name)))
    for url, form, logged in LIBRARY_CHANGES:
        where = url.format(**ids)
        with subtests.test(url=where, form=form):
            before = snapshot(db)
            fault.at = 0
            while True:
                fault.at, fault.count = fault.at + 1, 0
                response = browser.post(where, form, htmx=True)
                if fault.count < fault.at:
                    break  # no write failed
                assert response.status_code == 500
                assert snapshot(db) == before, f"write {fault.at} failed, part of it was kept"
            assert response.is_success, response.text
            assert fault.count == fault.at - 1 > len(logged)  # the change, then each entry
            assert snapshot(db) != before


def test_library_changes_leave_task_history_as_it_was(db, people, world, browser):
    ada = people[0]
    w = world
    sign_in(browser, "ada")
    browser.post(f"/t/{w.owned}", {"title": "Draft the call for talks"}, htmx=True)
    browser.post(f"/t/{w.owned}/fields/{w.stage}", {"value": str(w.draft)}, htmx=True)
    before = _history(db, ada.id, w.owned, w.conference)
    shown_before = _pane_lines(browser, w.owned)
    assert len(before) == 2 and shown_before == 2

    for url, form in (
        (f"/f/{w.stage}", {"name": "Phase"}),
        (f"/f/{w.stage}/options", {"label": "Final"}),
        (f"/o/{w.draft}", {"label": "Sketch"}),
        (f"/o/{w.draft}", {"colour": "coral"}),
        (f"/o/{w.draft}/move", {"to": "down"}),
        (f"/o/{w.draft}/archive", {}),
    ):
        assert browser.post(url, form, htmx=True).is_success, url
    # The library did change.
    assert fields.get(db.read, w.stage).name == "Phase"
    assert fields.option(db.read, w.draft)["archived_at"] is not None

    after = _history(db, ada.id, w.owned, w.conference)
    assert [line.id for line in after] == [line.id for line in before]
    assert _pane_lines(browser, w.owned) == shown_before
    # The value's line names the field and option as they are now, as it always has.
    was, now_ = before[0], after[0]
    assert (was.text, was.after) == ("changed Stage", "Draft")
    assert (now_.text, now_.after) == ("changed Phase", "Sketch")
    assert after[1:] == before[1:]


def _history(db, user_id: int, task_id: int, project_id: int) -> list[history.Line]:
    shown = fields.of_task(db.read, user_id, task_id, first=project_id)
    return history.lines(db.read, user_id, task_id, shown)


def _pane_lines(browser, task_id: int) -> int:
    pane = browser.get(f"/t/{task_id}", headers=HTMX).text
    return pane.split('class="history"')[1].count('class="history__line"')


def test_library_changes_write_no_project_or_task_rows(db, people, world, browser):
    w = world
    sign_in(browser, "ada")
    rows = db.read.execute("SELECT count(*) FROM activity").fetchone()[0]
    for url, form in (
        (f"/f/{w.stage}", {"name": "Phase"}),
        (f"/f/{w.stage}/options", {"label": "Final"}),
        (f"/o/{w.draft}", {"label": "Sketch"}),
        (f"/o/{w.draft}", {"colour": "coral"}),
        (f"/o/{w.draft}/archive", {}),
        (f"/o/{w.draft}/archive", {"restore": "1"}),
        (f"/o/{w.draft}/move", {"to": "down"}),
    ):
        assert browser.post(url, form, htmx=True).is_success, url
    assert fields.get(db.read, w.stage).name == "Phase"
    assert db.read.execute("SELECT count(*) FROM activity").fetchone()[0] == rows
    # Making a field from the "+" dialog writes the one row it always has: the new column.
    last = db.read.execute("SELECT coalesce(max(id), 0) FROM activity").fetchone()[0]
    notes = add_field(browser, w.conference, "Notes", "text")
    made = db.read.execute(
        "SELECT target_kind, target_id, field, before, after FROM activity WHERE id > ?", (last,)
    ).fetchall()
    assert [tuple(r) for r in made] == [
        ("project", w.conference, "column", "null", json.dumps({"field": notes}))
    ]


def test_entries_are_found_from_the_field_whichever_project_showed_it(db, people, world, browser):
    ada, bo, _, _ = people
    w = world
    garden = make_project(db, bo, "Garden")
    with db.write() as conn:
        fields.add_column(conn, garden, w.stage)
    # From Ada's project's list, from Bo's, and from My Tasks, where no project is beside it.
    for who, opened, url, form in (
        ("ada", f"p={w.conference}", f"/f/{w.stage}", {"name": "Phase"}),
        ("bo", f"p={garden}", f"/f/{w.stage}/options", {"label": "Final"}),
        ("ada", "mine=1", f"/o/{w.draft}", {"label": "Sketch"}),
    ):
        sign_in(browser, who)
        assert browser.get(f"/f/{w.stage}/edit?{opened}", headers=HTMX).status_code == 200
        assert browser.post(url, form, htmx=True).is_success, url
    rows = activity.of_field(db.read, w.stage)
    assert [(r["actor_id"], r["what"]) for r in rows] == [
        (ada.id, "label"),
        (bo.id, "created"),
        (ada.id, "name"),
    ]
    for row in rows:
        assert not [k for k in dict(row) if "project" in k]
        assert "project" not in row["before"] + row["after"]
