"""A custom field that holds a team: the eighth field type.

A team field's value names one of the real teams by its id, so a rename or a recolour shows
everywhere at once, and a list reads every team value, with its name and colour, in the set
read it already makes. It is content like any other value, changed under the editing rule's
`Action.TASK`, and never the task's owning team: My Tasks and editing rights ignore it.

These tests pin the schema change that lets a field be a team (version 7, which widens a CHECK
in place and adds a column, rewriting no stored row), the store's reads and refusals, the
rights split from the owning team, and the history's lines and restores, on the web, through
`/api/v1` and through the MCP's field tools and `update_task`. They also pin that every type
that takes an id refuses digits no id can be as it refuses an id nothing has.
"""

# The made-up people and world of tests/test_editing.py are its fixtures, used here by name.
# ruff: noqa: F811

from __future__ import annotations

import json
import re
import sqlite3
from urllib.parse import quote

import pytest
from litestar.testing import TestClient

import cairn.db
from cairn import backup
from cairn.auth import passwords
from cairn.db import (
    Database,
    activity,
    comments,
    editing,
    fields,
    migrate,
    now,
    projects,
    sections,
    tasks,
    teams,
    users,
)
from cairn.db.activity import Actor
from cairn.db.editing import Action
from cairn.web import history, mcp
from tests.conftest import Browser, make_settings
from tests.test_editing import (  # noqa: F401
    api_for,
    db,
    edit_controls,
    people,
    snapshot,
    world,
)
from tests.test_field_tools import DOCS, library_counts, surface  # noqa: F401
from tests.test_fields import add_field, set_value
from tests.test_mcp import history as logged_history
from tests.test_mcp import session_for, unchanged
from tests.test_projects import HTMX, PASSWORD, on_list, sign_in
from tests.test_teams import make_team, mine_titles

RULE = "Only the assignee, the owning team and the project's editors can change this task's fields."


def team_field(db, project_id: int, name: str = "Reviewed by") -> int:
    """A team field made by the project's owner and shown as the project's last column."""
    with db.write() as conn:
        owner = projects.get(conn, project_id)["owner_id"]
        field_id = fields.create(conn, name=name, type="team", created_by=owner)
        fields.add_column(conn, project_id, field_id)
    return field_id


def team_of(db, task_id: int, field_id: int) -> int | None:
    """The id of the team a task's team field holds, or None."""
    value = fields.value(db.read, task_id, field_id)
    return value.team["id"] if value and value.team else None


# Version 7: the schema --------------------------------------------------------------------


def test_upgrading_to_7_keeps_every_row(tmp_path, monkeypatch):
    settings = make_settings(tmp_path / "data")
    up_to_6, up_to_7 = migrate.available()[:6], migrate.available()[:7]
    monkeypatch.setattr(migrate, "available", lambda: up_to_6)
    with Database(settings.database) as database:
        assert [m.name for m in migrate.migrate(database, settings.backups)][-1].startswith("006_")
        monkeypatch.setattr(migrate, "available", lambda: up_to_7)  # version 7, and no further
        made = _fill_at_version_6(database)
        conn = database.read
        before_schema = _schema(conn)
        before_columns = _columns(conn)
        before_rows = _rows(conn, before_columns)
        before_lines = history_lines(conn, made.ada, made.task)
        assert any("restored" in line[2] for line in before_lines)
        # Every kind of value the schema keeps is there to be kept.
        for column in ("value_text", "value_number", "option_id", "user_id"):
            assert conn.execute(
                f"SELECT count(*) FROM task_value WHERE {column} IS NOT NULL"
            ).fetchone()[0], column
        for table in ("task_value_option", "field_activity", "project_editor", "comment"):
            assert before_rows[table], table
        assert {r[0] for r in conn.execute("SELECT type FROM field")} == set(fields.TYPES) - {
            "team"
        }

        # A connection opened before the migration that has already loaded the schema: one
        # that never loaded it would read the new schema anyway, and prove nothing about
        # reloading it.
        early = cairn.db.connect(settings.database)
        assert early.execute("SELECT count(*) FROM field").fetchone()[0] == len(made.fields)
        with database.write() as writer:  # the one writer, which the migration runs on
            migrating = writer
            assert writer.execute("PRAGMA writable_schema").fetchone()[0] == 0

        applied = migrate.migrate(database, settings.backups)

        assert [m.name for m in applied] == ["007_team_field.sql"]
        # The writer that ran the edit turns writable_schema off again, and goes on serving
        # every write with it off: a fresh connection would read off whatever it was left.
        with database.write() as writer:
            assert writer is migrating
            assert writer.execute("PRAGMA writable_schema").fetchone()[0] == 0
        assert [b.name for b in backup.listing(settings.backups) if "pre-v7" in b.name]
        assert database.version == 7

        # The schema: `field`'s text gains exactly one name, `task_value` one column, and the
        # column its index; nothing else changes.
        after_schema = _schema(conn)
        assert set(after_schema) - set(before_schema) == {"task_value_team"}
        assert set(before_schema) - set(after_schema) == set()
        changed = {k for k in before_schema if after_schema[k] != before_schema[k]}
        assert changed == {"field", "task_value"}
        assert before_schema["field"].count("'person'))") == 1
        assert after_schema["field"] == before_schema["field"].replace(
            "'person'))", "'person',\n" + " " * 49 + "'team'))"
        )
        assert _columns(conn)["task_value"] == [*before_columns["task_value"], "team_id"]
        assert {k: v for k, v in _columns(conn).items() if k != "task_value"} == {
            k: v for k, v in before_columns.items() if k != "task_value"
        }
        refs = {
            r["from"]: r["table"]
            for r in conn.execute("SELECT * FROM pragma_foreign_key_list('task_value')")
        }
        assert refs["team_id"] == "team"
        firsts = {
            conn.execute(f"PRAGMA index_info('{i['name']}')").fetchone()["name"]
            for i in conn.execute("PRAGMA index_list('task_value')")
        }
        assert set(refs) <= firsts | {"task_id"}  # task_id leads the primary key

        # The rows: every table's columns from before, row for row; the new column empty.
        assert _rows(conn, before_columns) == before_rows
        assert (
            conn.execute("SELECT count(*) FROM task_value WHERE team_id IS NOT NULL").fetchone()[0]
            == 0
        )
        assert conn.execute("PRAGMA foreign_key_check").fetchall() == []
        assert conn.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert history_lines(conn, made.ada, made.task) == before_lines

        # Every connection takes a team field, and still refuses a type that isn't one: the
        # writer, the reader opened before, and the early connection (each reloads the schema
        # because the migration bumped its cookie).
        assert conn.execute("SELECT count(team_id) FROM task_value").fetchone()[0] == 0
        with database.write() as writer:
            reviewed = fields.create(writer, name="Reviewed by", type="team", created_by=made.ada)
            with pytest.raises(sqlite3.IntegrityError, match="CHECK constraint failed"):
                writer.execute(
                    "INSERT INTO field (name, type, created_by) VALUES ('Odd', 'bogus', ?)",
                    (made.ada,),
                )
        early.execute(
            "INSERT INTO field (name, type, created_by) VALUES ('Owned by', 'team', ?)",
            (made.ada,),
        )
        with pytest.raises(sqlite3.IntegrityError, match="CHECK constraint failed"):
            early.execute(
                "INSERT INTO field (name, type, created_by) VALUES ('Odd', 'bogus', ?)",
                (made.ada,),
            )
        early.close()
        # A value names a team that exists, or the foreign key refuses it.
        refused = pytest.raises(sqlite3.IntegrityError, match="FOREIGN KEY constraint failed")
        with refused, database.write() as writer:
            writer.execute(
                "INSERT INTO task_value (task_id, field_id, team_id) VALUES (?, ?, 777)",
                (made.task, reviewed),
            )
        with database.write() as writer:
            fields.set_value(writer, made.task, fields.get(writer, reviewed), str(made.program))
        assert team_of(database, made.task, reviewed) == made.program


def test_the_migration_fails_whole_when_the_check_doesnt_match(tmp_path, monkeypatch):
    """A database whose `field` was made some other way, so the edit can't land: the guard
    fails the migration, and the whole of it rolls back."""
    settings = make_settings(tmp_path / "data")
    up_to_6 = migrate.available()[:6]
    monkeypatch.setattr(migrate, "available", lambda: up_to_6)
    with Database(settings.database) as database:
        migrate.migrate(database, settings.backups)
        monkeypatch.undo()
        _fill_at_version_6(database)
        with database.write() as conn:
            conn.execute("PRAGMA writable_schema = ON")
            conn.execute(
                "UPDATE sqlite_schema SET sql = replace(sql, '''person''))', '''person'' ))')"
                " WHERE type = 'table' AND name = 'field'"
            )
            conn.execute("PRAGMA writable_schema = OFF")
    with Database(settings.database) as database:  # a fresh writer reads the altered text
        conn = database.read
        assert "'person' ))" in _schema(conn)["field"]  # still parses, and the replace misses
        before_schema = _schema(conn)
        before_columns = _columns(conn)
        before_rows = _rows(conn, before_columns)

        with pytest.raises(sqlite3.IntegrityError, match="CHECK constraint failed: matched = 1"):
            migrate.migrate(database, settings.backups)

        assert database.version == 6
        assert _schema(conn) == before_schema
        assert _columns(conn) == before_columns
        assert _rows(conn, before_columns) == before_rows


class _Made:
    """What `_fill_at_version_6` made, by name."""

    def __init__(self, **kwargs) -> None:
        self.__dict__.update(kwargs)


def _fill_at_version_6(database: Database) -> _Made:
    """Real rows of every kind, written through `cairn.db` as the routes write them: people,
    two teams with members, a team as a project editor, tasks with owning teams, a field of
    each of the seven types (one archived), options (one archived), columns, values in every
    `task_value` column, multi-select rows, the library's log, and task history with a
    restore."""
    hashed = passwords.hash_password(PASSWORD)
    with database.write() as conn:
        ada, bo, cy = (
            users.create(
                conn,
                username=name,
                display_name=f"{name.capitalize()} Example",
                email=f"{name}@example.org",
                password_hash=hashed,
                is_admin=name == "ada",
            )
            for name in ("ada", "bo", "cy")
        )
        ada_, bo_ = Actor(ada), Actor(bo)
        program = teams.create(conn, name="Program committee", colour="lilac")
        volunteers = teams.create(conn, name="Volunteers", colour="mint")
        teams.add_member(conn, program, bo)
        teams.add_member(conn, volunteers, cy)
        conference = projects.create(
            conn, name="Conference", owner_id=ada, visibility="public", colour="mint"
        )
        projects.add_editor(conn, conference, added_by=ada, team_id=volunteers)
        talks = sections.create(conn, conference, "Talks")
        task = tasks.create(
            conn, title="Draft the call", created_by=ada, project_id=conference, section_id=talks
        )
        other = tasks.create(
            conn, title="Book the hall", created_by=bo, project_id=conference, section_id=talks
        )
        for tid, team in ((task, program), (other, volunteers)):
            activity.task(conn, ada_, tid, "created", None, True, project_id=conference)
            before = tasks.get(conn, tid)
            activity.task_edits(conn, ada_, before, tasks.update(conn, tid, {"team_id": team}))
        tasks.set_person(conn, task, cy, "involved")
        comments.add(conn, task, bo, "A first draft is in the shared folder.")

        made = {}
        for name, type_ in (
            ("Venue", "text"),
            ("Hours", "number"),
            ("Due", "date"),
            ("Meet at", "datetime"),
            ("Stage", "single_select"),
            ("Tags", "multi_select"),
            ("Lead", "person"),
            ("Old notes", "text"),
        ):
            settings = {"precision": 1} if type_ == "number" else {}
            made[name] = fields.create(
                conn, name=name, type=type_, created_by=ada, settings=settings
            )
        draft = fields.add_option(conn, made["Stage"], "Draft", "sky")
        final = fields.add_option(conn, made["Stage"], "Final", "mint")
        old = fields.add_option(conn, made["Stage"], "Old", "sand")
        fields.archive_option(conn, old)
        shade = fields.add_option(conn, made["Tags"], "Shade", "coral")
        sun = fields.add_option(conn, made["Tags"], "Sun", "butter")
        activity.field(conn, ada_, made["Stage"], "name", "Phase", "Stage")
        activity.field(conn, ada_, made["Stage"], "archived", False, True, option_id=old)
        activity.field(conn, bo_, made["Tags"], "label", "Shady", "Shade", option_id=shade)
        for fid in made.values():
            fields.add_column(conn, conference, fid)
        conn.execute("UPDATE field SET archived_at = ? WHERE id = ?", (now(), made["Old notes"]))

        # Values go in as version 6 wrote them: the store's writer and reads now name
        # `team_id`, which a version-6 database doesn't have yet. Each is logged as the routes
        # log it, by `activity.raw`'s form.
        values = (
            ("Venue", "value_text", "Main hall"),
            ("Hours", "value_number", 2.5),
            ("Due", "value_text", "2030-03-01"),
            ("Meet at", "value_text", "2030-03-02T09:30"),
            ("Stage", "option_id", draft),
            ("Lead", "user_id", bo),
        )
        for name, column, stored in values:
            conn.execute(
                f"INSERT INTO task_value (task_id, field_id, {column}) VALUES (?, ?, ?)",
                (task, made[name], stored),
            )
            activity.task(conn, bo_, task, f"field:{made[name]}", None, stored)
        tags = fields.get(conn, made["Tags"])
        fields.set_value(conn, task, tags, f"{shade},{sun}")  # task_value_option only
        activity.task(conn, bo_, task, f"field:{tags.id}", None, sorted((shade, sun)))
        conn.execute(
            "INSERT INTO task_value (task_id, field_id, option_id) VALUES (?, ?, ?)",
            (other, made["Stage"], final),
        )
        activity.task(conn, bo_, other, f"field:{made['Stage']}", None, final)
        retitled = tasks.get(conn, task)
        activity.task_edits(conn, bo_, retitled, tasks.update(conn, task, {"title": "The call"}))
        row = next(r for r in activity.of_task(conn, ada, task) if r["field"] == "title")
        history.put_back(conn, ada_, task, row)
        # A value's restore, as `history.put_back` writes one: the value back, and its row.
        venue = next(
            r for r in activity.of_task(conn, ada, task) if r["field"] == f"field:{made['Venue']}"
        )
        conn.execute(
            "DELETE FROM task_value WHERE task_id = ? AND field_id = ?", (task, made["Venue"])
        )
        activity.task(
            conn, ada_, task, f"field:{made['Venue']}", "Main hall", None, restores=venue["id"]
        )
    return _Made(
        ada=ada, bo=bo, cy=cy, program=program, volunteers=volunteers, conference=conference,
        task=task, other=other, fields=made,
    )  # fmt: skip


def history_lines(conn, user_id: int, task_id: int) -> list[tuple]:
    """A task's history as its pane shows it to this person: (id, who, text, before, after,
    restorable) per line."""
    first = conn.execute(
        "SELECT project_id FROM task_home WHERE task_id = ?", (task_id,)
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


def _columns(conn) -> dict[str, list[str]]:
    """Each of Cairn's tables' columns, in order."""
    tables = [
        r[0]
        for r in conn.execute(
            "SELECT name FROM sqlite_schema WHERE type = 'table' AND name NOT LIKE 'sqlite_%'"
            " ORDER BY name"
        )
    ]
    return {t: [c["name"] for c in conn.execute(f"PRAGMA table_info('{t}')")] for t in tables}


def _rows(conn, columns: dict[str, list[str]]) -> dict[str, list[tuple]]:
    """Every row of these tables, only these columns, ordered by each table's key. Not
    `iterdump`: a dump of `task_value` changes shape when the table gains a column. The
    backups' own log is left out, since the migration records the backup it takes."""
    out = {}
    for table, cols in columns.items():
        if table == "backup_run":
            continue
        info = conn.execute(f"PRAGMA table_info('{table}')").fetchall()
        key = [c["name"] for c in sorted(info, key=lambda c: c["pk"]) if c["pk"]] or cols
        listed = ", ".join(f'"{c}"' for c in cols)
        order = ", ".join(f'"{c}"' for c in key)
        out[table] = [
            tuple(r) for r in conn.execute(f'SELECT {listed} FROM "{table}" ORDER BY {order}')
        ]
    return out


# The store: one set read, whatever the list's length ----------------------------------------


def test_team_values_cost_the_same_reads_for_2_and_40_tasks(tmp_path, monkeypatch):
    """Handlers and templates run on worker threads, each with its own reader, so statements
    are counted on every connection: a trace added as `cairn.db.connect` opens each one."""
    statements: list[str] = []
    connect = cairn.db.connect

    def traced(*args, **kwargs):
        conn = connect(*args, **kwargs)
        conn.set_trace_callback(statements.append)
        return conn

    monkeypatch.setattr(cairn.db, "connect", traced)
    settings = make_settings(tmp_path / "data")
    from cairn.web import create_app

    with TestClient(app=create_app(settings), base_url="http://127.0.0.1:8000") as client:
        db = client.app.state.db
        browser = Browser(client)
        hashed = passwords.hash_password(PASSWORD)
        with db.write() as conn:
            ada, cy = (
                users.create(
                    conn,
                    username=name,
                    display_name=f"{name.capitalize()} Example",
                    email=f"{name}@example.org",
                    password_hash=hashed,
                    is_admin=name == "ada",
                )
                for name in ("ada", "cy")
            )
            crews = [
                teams.create(conn, name=name, colour=colour)
                for name, colour in (("Program committee", "lilac"), ("Volunteers", "mint"))
            ]

        def cost(project_id: int, field_id: int, viewer: str) -> int:
            """The project page's statements with the team column, minus without it."""
            sign_in(browser, viewer)
            counts = []
            for shown in (False, True):
                with db.write() as conn:
                    if shown:
                        fields.add_column(conn, project_id, field_id)
                    else:
                        fields.remove_column(conn, project_id, field_id)
                assert browser.get(f"/p/{project_id}").status_code == 200  # warm up
                statements.clear()
                page = browser.get(f"/p/{project_id}")
                counts.append(len(statements))
                assert page.status_code == 200
                assert ("Reviewed by" in page.text) == shown
            return counts[1] - counts[0]

        costs = {}
        for n in (2, 40):
            with db.write() as conn:
                club = projects.create(
                    conn, name=f"Club of {n}", owner_id=ada, visibility="public", colour="mint"
                )
                made = [
                    tasks.create(conn, title=f"Task {i}", created_by=ada, project_id=club)
                    for i in range(n)
                ]
                reviewed = fields.create(conn, name="Reviewed by", type="team", created_by=ada)
                fld = fields.get(conn, reviewed)
                for i, task in enumerate(made):
                    fields.set_value(conn, task, fld, str(crews[i % 2]))
            values = fields.values_of(db.read, made, [reviewed])
            assert len(values) == n
            assert values[made[0]][reviewed].team == {
                "id": crews[0], "name": "Program committee", "colour": "lilac"
            }  # fmt: skip
            assert values[made[1]][reviewed].team["colour"] == "mint"
            for viewer in ("ada", "cy"):  # an editor, and someone who may only look
                costs[n, viewer] = cost(club, reviewed, viewer)
        with db.write() as conn:
            assert not editing.can_edit(conn, users.get(conn, cy), made[0], Action.TASK)
        for viewer in ("ada", "cy"):
            assert costs[2, viewer] >= 2, costs
            assert costs[2, viewer] == costs[40, viewer], costs


# The web: refusals, rights and the history -------------------------------------------------


def test_the_web_refuses_a_team_that_isnt_there(db, people, world, browser):
    w = world
    reviewed = team_field(db, w.conference)
    sign_in(browser, "ada")
    assert (
        set_value(browser, w.owned, reviewed, str(w.committee), p=w.conference).status_code == 200
    )
    before = snapshot(db)
    missing = db.read.execute("SELECT max(id) + 100 FROM team").fetchone()[0]
    for raw in (str(missing), "0", "²", "9223372036854775808", "-1", "Volunteers"):
        answer = set_value(browser, w.owned, reviewed, raw, p=w.conference)
        assert answer.status_code == 400, (raw, answer.text)
        assert answer.text == "That team isn't here.", raw
        assert answer.headers["content-type"].startswith("text/plain")
    assert team_of(db, w.owned, reviewed) == w.committee
    assert snapshot(db) == before  # nothing changed, not even a log row


def test_a_team_value_is_not_the_owning_team(db, people, world, browser):
    _ada, bo, _cy, di = people
    w = world
    reviewed = team_field(db, w.conference)

    # Bo (on the Program committee, which owns `owned`) may set a team value exactly where he
    # may set the Stage select, and is refused where he may not, with the rule's sentence.
    sign_in(browser, "bo")
    for task, status in ((w.owned, 200), (w.stray, 403)):
        stage = set_value(browser, task, w.stage, str(w.draft), p=w.conference)
        team = set_value(browser, task, reviewed, str(w.volunteers), p=w.conference)
        assert stage.status_code == team.status_code == status, (task, team.text)
        if status == 403:
            assert stage.text == team.text == RULE
    assert team_of(db, w.owned, reviewed) == w.volunteers
    assert team_of(db, w.stray, reviewed) is None

    # A team value naming Volunteers gives Di (on it) nothing: not My Tasks, not editing.
    assert tasks.get(db.read, w.owned)["team_id"] == w.committee
    assert "Draft the call" not in mine_titles(db, di)
    assert not editing.can_edit(db.read, di, w.owned, Action.TASK)
    sign_in(browser, "di")
    assert set_value(browser, w.owned, w.stage, "", p=w.conference).status_code == 403
    assert set_value(browser, w.owned, reviewed, "", p=w.conference).status_code == 403

    # Nor does one naming the viewer's own team: Bo still can't change `stray`.
    sign_in(browser, "ada")
    assert (
        set_value(browser, w.stray, reviewed, str(w.committee), p=w.conference).status_code == 200
    )
    assert team_of(db, w.stray, reviewed) == w.committee
    assert tasks.get(db.read, w.stray)["team_id"] is None
    assert not editing.can_edit(db.read, bo, w.stray, Action.TASK)
    assert "Book the hall" not in mine_titles(db, bo)
    sign_in(browser, "bo")
    assert browser.post(f"/t/{w.stray}", {"title": "Mine now"}, htmx=True).status_code == 403

    # Changing the owning team leaves the team value as it was.
    stored = db.read.execute(
        "SELECT * FROM task_value WHERE task_id = ? AND field_id = ?", (w.owned, reviewed)
    ).fetchone()
    sign_in(browser, "ada")
    moved = browser.post(f"/t/{w.owned}", {"team_id": str(w.volunteers)}, htmx=True)
    assert moved.is_success
    assert tasks.get(db.read, w.owned)["team_id"] == w.volunteers
    assert tuple(
        db.read.execute(
            "SELECT * FROM task_value WHERE task_id = ? AND field_id = ?", (w.owned, reviewed)
        ).fetchone()
    ) == tuple(stored)
    assert "Draft the call" in mine_titles(db, di)  # the owning team, not the value


def test_a_team_value_is_logged_and_restored(db, people, world, browser):
    ada, _bo, _, _ = people
    w = world
    reviewed = team_field(db, w.conference)
    sign_in(browser, "bo")  # the owning team edits the task's content
    for raw in (str(w.committee), str(w.volunteers), ""):
        assert set_value(browser, w.owned, reviewed, raw, p=w.conference).status_code == 200

    rows = [
        r for r in activity.of_task(db.read, ada.id, w.owned) if r["field"] == f"field:{reviewed}"
    ]
    logged = [(json.loads(r["before"]), json.loads(r["after"])) for r in reversed(rows)]
    assert logged == [(None, w.committee), (w.committee, w.volunteers), (w.volunteers, None)]
    for before, after in logged:
        for value in (before, after):
            assert value is None or (isinstance(value, int) and not isinstance(value, bool))

    def lines():
        return [
            (text, before, after)
            for _, _, text, before, after, _ in history_lines(db.read, ada.id, w.owned)
            if text.endswith("Reviewed by")
        ]

    assert lines() == [
        ("changed Reviewed by", "Volunteers", "empty"),
        ("changed Reviewed by", "Program committee", "Volunteers"),
        ("changed Reviewed by", "empty", "Program committee"),
    ]
    with db.write() as conn:  # the history names teams as they are called now
        teams.update(conn, w.volunteers, name="Helpers", colour="coral", description="")
    assert lines()[:2] == [
        ("changed Reviewed by", "Helpers", "empty"),
        ("changed Reviewed by", "Program committee", "Helpers"),
    ]
    pane = browser.get(f"/t/{w.owned}", headers=HTMX).text
    assert "changed Reviewed by" in pane and "Helpers" in pane

    # A project editor restores the clear: the team is back, and the restore is logged.
    cleared = rows[0]
    sign_in(browser, "ada")
    url = f"/t/{w.owned}/history/{cleared['id']}/restore"
    headers = on_list(f"/p/{w.conference}", f"/t/{w.owned}")
    answer = browser.post(url, htmx=True, headers=headers)
    assert answer.status_code == 200, answer.text
    assert "restored Reviewed by" in answer.text
    assert team_of(db, w.owned, reviewed) == w.volunteers
    restore = db.read.execute(
        "SELECT before, after, restores, actor_id FROM activity WHERE restores IS NOT NULL"
    ).fetchone()
    assert (json.loads(restore["before"]), json.loads(restore["after"])) == (None, w.volunteers)
    assert (restore["restores"], restore["actor_id"]) == (cleared["id"], ada.id)
    assert lines()[0] == ("restored Reviewed by", "empty", "Helpers")


# The web: the dialog, the pill and the picker ----------------------------------------------


def value_span(html: str, slot: str) -> str:
    """One field value's element (`fv-<slot>`, e.g. `row-3-7`), its nested spans included."""
    start = html.rindex("<span", 0, html.index(f'id="fv-{slot}"'))
    depth, at = 0, start
    for tag in re.finditer(r"<span\b|</span>", html[start:]):
        depth += 1 if tag.group() == "<span" else -1
        if depth == 0:
            at = start + tag.end()
            break
    return html[start:at]


def owning_pill(browser, task_id: int) -> str:
    """The class of the owning team's view-only pill in a task's pane, for someone who can't
    change its assignments."""
    pane = browser.get(f"/t/{task_id}", headers=HTMX).text
    return re.search(rf'<span id="team-{task_id}" class="([^"]+)"', pane)[1]


def test_the_dialog_offers_team_beside_person(db, people, world, browser):
    w = world
    sign_in(browser, "ada")
    dialog = browser.get(f"/p/{w.conference}/fields/new", headers=HTMX)
    assert dialog.status_code == 200
    kinds = re.findall(
        r'<input type="radio" name="type" value="(\w+)"[^>]*>\s*'
        r'<span class="kind__glyph" aria-hidden="true">([^<]*)</span>'
        r'<span class="kind__label">([^<]+)</span>',
        dialog.text,
    )
    order = [key for key, _, _ in kinds]
    assert order == list(fields.TYPES)
    assert order.index("team") == order.index("person") + 1
    glyphs = {key: glyph for key, glyph, _ in kinds}
    assert glyphs["team"].strip(), "the Team kind has no glyph"
    assert list(glyphs.values()).count(glyphs["team"]) == 1
    assert ("team", glyphs["team"], "Team") in kinds

    reviewed = add_field(browser, w.conference, "Reviewed by", "team")
    shown = fields.columns(db.read, w.conference)
    assert shown[-1].id == reviewed and shown[-1].type == "team"
    assert not fields.options(db.read, reviewed, archived=True)
    page = browser.get(f"/p/{w.conference}").text
    assert '<span class="list__col-name">Reviewed by</span>' in page
    assert f'id="fv-row-{w.owned}-{reviewed}"' in page


def test_a_team_value_draws_the_teams_pill(db, people, world, browser):
    w = world
    reviewed = team_field(db, w.conference)
    sign_in(browser, "ada")
    assert (
        set_value(browser, w.owned, reviewed, str(w.committee), p=w.conference).status_code == 200
    )
    sign_in(browser, "bo")  # on the owning team, so he sees its pill but can't change it
    pill = owning_pill(browser, w.owned)
    assert pill == "pill c-lilac"

    def shown(where: str, task_id: int) -> str:
        if where == "row":
            html = browser.get(f"/p/{w.conference}").text
        else:
            html = browser.get(f"/t/{task_id}", headers=HTMX).text
        return value_span(html, f"{where}-{task_id}-{reviewed}")

    for where in ("row", "pane"):
        cell = shown(where, w.owned)
        assert re.search(rf'<span class="{pill}"[^>]*>Program committee</span>', cell), cell
        empty = shown(where, w.stray)
        assert "is-empty" in empty
        mark = "—" if where == "row" else "Empty"
        assert f'<span class="fval__empty">{mark}</span>' in empty, empty

    query = "SELECT * FROM task_value WHERE task_id = ? AND field_id = ?"
    stored = tuple(db.read.execute(query, (w.owned, reviewed)).fetchone())
    with db.write() as conn:
        teams.update(conn, w.committee, name="Paper committee", colour="coral", description="")
    assert owning_pill(browser, w.owned) == "pill c-coral"
    for where in ("row", "pane"):
        cell = shown(where, w.owned)
        assert re.search(r'<span class="pill c-coral"[^>]*>Paper committee</span>', cell), cell
        assert "Program committee" not in cell
    assert tuple(db.read.execute(query, (w.owned, reviewed)).fetchone()) == stored


def picker_items(html: str) -> list[tuple[str, str, str, bool]]:
    """A team picker's choices: (value posted, pill class, name, ticked) each."""
    items = []
    for button in re.findall(r'<button class="picker__item[^"]*".*?</button>', html, re.S):
        value = re.search(r'value="([^"]*)"', button)[1]
        pill = re.search(r'<span class="(pill [^"]+)"[^>]*>([^<]+)</span>', button)
        on = 'aria-checked="true"' in button and "is-on" in button
        name = pill[2] if pill else re.sub(r"<[^>]+>", "", button).strip()
        items.append((value, pill[1] if pill else "", name, on))
    return items


def test_the_team_picker_lists_every_team(db, people, world, browser):
    w = world
    reviewed = team_field(db, w.conference)
    arrangers = make_team(db, "Arrangers", colour="sand")  # Bo isn't on it, nor on Volunteers
    url = f"/t/{w.owned}/fields/{reviewed}"
    sign_in(browser, "bo")

    picker = browser.get(f"{url}/pick?where=row", headers=HTMX)
    assert picker.status_code == 200
    every = [
        (str(arrangers), "pill c-sand", "Arrangers", False),
        (str(w.committee), "pill c-lilac", "Program committee", False),
        (str(w.volunteers), "pill c-mint", "Volunteers", False),
    ]
    assert picker_items(picker.text) == every
    assert picker.text.count(f'hx-post="{url}"') == 3
    assert 'role="menuitemradio"' in picker.text
    assert "No team" not in picker.text and "Edit options" not in picker.text

    assert (
        set_value(browser, w.owned, reviewed, str(w.volunteers), p=w.conference).status_code == 200
    )
    assert team_of(db, w.owned, reviewed) == w.volunteers
    picker = browser.get(f"{url}/pick?where=pane", headers=HTMX).text
    ticked = [(v, c, n, n == "Volunteers") for v, c, n, _ in every]
    assert picker_items(picker) == [*ticked, ("", "", "No team", False)]

    assert set_value(browser, w.owned, reviewed, "", p=w.conference).status_code == 200  # "No team"
    assert team_of(db, w.owned, reviewed) is None

    sign_in(browser, "ada")  # who may edit the field itself: still no "Edit options…"
    picker = browser.get(f"{url}/pick?where=row", headers=HTMX).text
    assert picker_items(picker) == every
    assert "Edit options" not in picker


def test_a_viewer_who_cant_edit_sees_a_plain_team_pill(db, people, world, browser):
    w = world
    reviewed = team_field(db, w.conference)
    sign_in(browser, "ada")
    assert (
        set_value(browser, w.owned, reviewed, str(w.committee), p=w.conference).status_code == 200
    )

    sign_in(browser, "cy")  # neither an editor, the assignee nor on the owning team
    assert not editing.can_edit(db.read, people[2], w.owned, Action.TASK)
    page = browser.get(f"/p/{w.conference}").text
    pane = browser.get(f"/t/{w.owned}", headers=HTMX).text
    for html, where in ((page, "row"), (pane, "pane")):
        cell = value_span(html, f"{where}-{w.owned}-{reviewed}")
        assert "fval--still" in cell
        assert re.search(r'<span class="pill c-lilac"[^>]*>Program committee</span>', cell), cell
        assert "popovertarget" not in cell and "fval__clear" not in cell
        assert edit_controls(cell) == []
        assert f'id="pop-{where}-{w.owned}-{reviewed}"' not in html
    picker = browser.get(f"/t/{w.owned}/fields/{reviewed}/pick?where=row", headers=HTMX)
    assert picker.status_code == 403


# /api/v1 and the MCP's reads ----------------------------------------------------------------

# A refusal names the key it was sent with, as every custom-field value's does.
WRONG_KIND = "this field takes a team's id or name, or null to clear it."
NOT_HERE = "That team isn't here."


def test_a_team_value_reads_and_writes_through_the_api(client, db, people, world, browser):
    w = world
    reviewed = team_field(db, w.conference)
    strasse = make_team(db, "Straße", colour="sky")  # casefold() matches STRASSE; lower() can't
    with db.write() as conn:
        fields.set_value(conn, w.owned, fields.get(conn, reviewed), str(w.volunteers))
    volunteers = {"id": w.volunteers, "name": "Volunteers"}
    mcp_ada = session_for(client, browser, "ada")
    api = api_for(client, browser, "ada")

    # Reads: a task, a project's list, and the MCP's get_task and list_tasks.
    owned = api("GET", f"/tasks/{w.owned}").json()
    assert owned["fields"]["Reviewed by"] == volunteers
    assert owned["field_ids"]["Reviewed by"] == reviewed
    assert api("GET", f"/tasks/{w.stray}").json()["fields"]["Reviewed by"] is None
    listed = {t["id"]: t for t in api("GET", f"/projects/{w.conference}/tasks").json()}
    assert listed[w.owned]["fields"]["Reviewed by"] == volunteers
    assert listed[w.stray]["fields"]["Reviewed by"] is None
    assert mcp_ada.call("get_task", task_id=w.owned)["fields"]["Reviewed by"] == volunteers
    rows = {t["id"]: t for t in mcp_ada.call("list_tasks", project_id=w.conference)}
    assert rows[w.owned]["fields"]["Reviewed by"] == volunteers
    assert rows[w.stray]["fields"]["Reviewed by"] is None

    # Writes: an id, as a number or as digits that are a team's id (as an option's digits
    # are), the {id, name} object a task reads back (its name ignored), a name in another case
    # and spacing, and null to clear.
    def written(value) -> int | None:
        answer = api("PATCH", f"/tasks/{w.stray}", {"fields": {str(reviewed): value}})
        assert answer.status_code == 200, (value, answer.text)
        return team_of(db, w.stray, reviewed)

    assert written(w.committee) == w.committee
    assert written(f" {w.volunteers} ") == w.volunteers
    assert written({"id": w.volunteers, "name": "Anything"}) == w.volunteers
    assert written("  program   COMMITTEE ") == w.committee
    assert written("STRASSE") == strasse
    assert written(None) is None
    assert written("Volunteers") == w.volunteers

    with db.write() as conn:  # a rename shows in the next read; the value is untouched
        teams.update(conn, w.volunteers, name="Helpers", colour="mint", description="")
    helpers = {"id": w.volunteers, "name": "Helpers"}
    assert api("GET", f"/tasks/{w.stray}").json()["fields"]["Reviewed by"] == helpers
    assert mcp_ada.call("get_task", task_id=w.owned)["fields"]["Reviewed by"] == helpers


BAD_VALUES = [
    ("Nobody", 'No team is called "Nobody".'),
    ("2027", 'No team is called "2027".'),  # digits that are no team's id are a name
    ("9223372036854775808", 'No team is called "9223372036854775808".'),  # past SQLite's ids
    ("Ops", '2 teams are called "Ops"; give the one you mean by its id.'),
    (99999, NOT_HERE),
    (0, NOT_HERE),
    (-3, NOT_HERE),
    (2**63, NOT_HERE),
    (False, WRONG_KIND),
    (True, WRONG_KIND),
    (1.5, WRONG_KIND),
    ("", WRONG_KIND),
    ("   ", WRONG_KIND),
    ([], WRONG_KIND),
    ("[team]", WRONG_KIND),
    ({}, WRONG_KIND),
    ({"name": "Volunteers"}, WRONG_KIND),
    ({"id": True}, WRONG_KIND),
    ({"id": "2"}, WRONG_KIND),
    ("{option}", WRONG_KIND),
]


@pytest.mark.parametrize(("value", "message"), BAD_VALUES, ids=[repr(v) for v, _ in BAD_VALUES])
def test_a_bad_team_value_is_refused_through_the_api(
    client, db, people, world, browser, value, message
):
    w = world
    reviewed = team_field(db, w.conference)
    make_team(db, "Ops", colour="sand")
    make_team(db, "ops", colour="coral")  # two teams share a name, in different case
    if value == "[team]":
        value = [w.volunteers]
    elif value == "{option}":  # a select option's shape, pasted into the wrong field
        value = {"id": w.volunteers, "label": "Volunteers"}
    api = api_for(client, browser, "ada")
    assert api("PATCH", f"/tasks/{w.owned}", {"fields": {str(reviewed): w.committee}}).is_success
    before = unchanged(db)

    answer = api("PATCH", f"/tasks/{w.owned}", {"title": "Renamed", "fields": {reviewed: value}})

    assert answer.status_code == 400, answer.text
    assert answer.json()["error"] == f"fields: {reviewed}: {message}"
    assert unchanged(db) == before  # not the title, not the value, not a log row
    assert tasks.get(db.read, w.owned)["title"] == "Draft the call"
    assert team_of(db, w.owned, reviewed) == w.committee


def test_a_team_value_through_the_api_is_not_the_owning_team(client, db, people, world, browser):
    _ada, bo, _cy, di = people
    w = world
    reviewed = team_field(db, w.conference)
    bo_api = api_for(client, browser, "bo")
    di_api = api_for(client, browser, "di")
    ada_api = api_for(client, browser, "ada")

    # Bo, on the owning team, sets `owned`'s value; on `stray` he is refused, as for Stage.
    volunteers = {"fields": {str(reviewed): w.volunteers}}
    assert bo_api("PATCH", f"/tasks/{w.owned}", volunteers).status_code == 200
    before = unchanged(db)
    for body in (volunteers, {"fields": {str(w.stage): w.draft}}):
        refused = bo_api("PATCH", f"/tasks/{w.stray}", body)
        assert refused.status_code == 403 and refused.json()["error"] == RULE
    assert unchanged(db) == before

    # The value names Volunteers, which gives Di nothing; the owning team is untouched.
    owned = bo_api("GET", f"/tasks/{w.owned}").json()
    assert owned["team"] == {"id": w.committee, "name": "Program committee"}
    assert owned["fields"]["Reviewed by"] == {"id": w.volunteers, "name": "Volunteers"}
    assert "Draft the call" not in [t["title"] for t in di_api("GET", "/my-tasks").json()]
    assert di_api("PATCH", f"/tasks/{w.owned}", {"fields": {str(reviewed): None}}).status_code == (
        403
    )
    assert "Draft the call" in [t["title"] for t in bo_api("GET", "/my-tasks").json()]

    # Nor does a value naming Bo's own team let him change `stray`.
    assert ada_api(
        "PATCH", f"/tasks/{w.stray}", {"fields": {str(reviewed): w.committee}}
    ).is_success
    assert not editing.can_edit(db.read, bo, w.stray, Action.TASK)
    assert bo_api("PATCH", f"/tasks/{w.stray}", {"title": "Mine now"}).status_code == 403

    # Changing the owning team through the API leaves the value as it was.
    assert ada_api("PATCH", f"/tasks/{w.owned}", {"team_id": w.volunteers}).is_success
    assert tasks.get(db.read, w.owned)["team_id"] == w.volunteers
    assert team_of(db, w.owned, reviewed) == w.volunteers
    assert "Draft the call" in [t["title"] for t in di_api("GET", "/my-tasks").json()]
    assert di.id  # on Volunteers, now the owning team


def test_team_value_changes_through_the_api_are_marked(client, db, people, world, browser):
    ada, _bo, _, _ = people
    w = world
    reviewed = team_field(db, w.conference)
    bo_api = api_for(client, browser, "bo")
    for value in (w.committee, "Volunteers", None):
        answer = bo_api("PATCH", f"/tasks/{w.owned}", {"fields": {str(reviewed): value}})
        assert answer.status_code == 200, answer.text

    logged = [h for h in logged_history(db, w.owned) if h[0] == f"field:{reviewed}"]
    assert logged == [
        (f"field:{reviewed}", True, w.committee),
        (f"field:{reviewed}", True, w.volunteers),
        (f"field:{reviewed}", True, None),
    ]
    rows = db.read.execute(
        "SELECT before FROM activity WHERE field = ? ORDER BY id", (f"field:{reviewed}",)
    ).fetchall()
    assert [json.loads(r["before"]) for r in rows] == [None, w.committee, w.volunteers]
    for value in (w.committee, w.volunteers):
        assert isinstance(value, int) and not isinstance(value, bool)

    first = db.read.execute(
        "SELECT project_id FROM task_home WHERE task_id = ?", (w.owned,)
    ).fetchone()[0]
    shown = fields.of_task(db.read, ada.id, w.owned, first=first)
    lines = [
        (line.text, line.before, line.after, line.via_api)
        for line in history.lines(db.read, ada.id, w.owned, shown)
        if line.text.endswith("Reviewed by")
    ]
    assert lines == [
        ("changed Reviewed by", "Volunteers", "empty", True),
        ("changed Reviewed by", "Program committee", "Volunteers", True),
        ("changed Reviewed by", "empty", "Program committee", True),
    ]


# The MCP's field tools and update_task ------------------------------------------------------

LISTED = {"type": "team", "precision": None, "unit": None, "options": []}


def flat(text: str) -> str:
    return " ".join(text.split())


def test_create_field_makes_a_team_field(db, people, world, surface):
    """create_field and POST /fields make a team field: it joins the library and shows as the
    project's last column, answered as list_fields gives it, with no places, unit or options.
    Options, places or a unit on one are refused with the sentence for a type without them,
    and nothing is made. The tool list and both docs name the type."""
    w = world
    ada = surface("ada")

    made = ada.create_field(project_id=w.conference, name="Reviewed by", type="team")
    assert made.ok, made.error
    if surface.name == "api":
        assert made.status == 201
    assert made.data == {"id": made.data["id"], "name": "Reviewed by", **LISTED}
    assert fields.get(db.read, made.data["id"]).type == "team"
    assert fields.columns(db.read, w.conference)[-1].id == made.data["id"]

    before, counted = unchanged(db), library_counts(db)
    for extra, sentence in (
        ({"options": ["Program committee"]}, "Only a select has options."),
        ({"precision": 1}, "Only a number has decimal places."),
        ({"unit": "h"}, "Only a number has a unit."),
    ):
        refused = ada.create_field(project_id=w.conference, name="Owners", type="team", **extra)
        assert not refused.ok and refused.error == sentence, (extra, refused.error)
        if surface.name == "api":
            assert refused.status == 400
    assert unchanged(db) == before and library_counts(db) == counted

    if surface.name == "mcp":
        tools = {t.name: t for t in ada.session.run(lambda s: s.list_tools())}
        kind = tools["create_field"].input_schema["properties"]["type"]
        assert "team" in kind["enum"] and "person or team" in kind["description"]
    assert "`multi_select`, `person` or `team`" in flat((DOCS / "mcp.md").read_text())


def test_list_fields_reports_a_team_field(db, people, world, surface):
    """list_fields and its routes give a team field as {id, name, type: "team"}, with no
    places, unit or options, in the library and in the project's column order; the tool's
    description and the API's docs name the type."""
    w = world
    reviewed = team_field(db, w.conference)
    expected = {"id": reviewed, "name": "Reviewed by", **LISTED}
    ada = surface("ada")

    library = {f["id"]: f for f in ada.list_fields().data}
    assert library[reviewed] == expected
    shown = ada.list_fields(w.conference).data
    assert shown[-1] == expected
    assert [f["id"] for f in shown] == [f.id for f in fields.columns(db.read, w.conference)]

    if surface.name == "mcp":
        tools = {t.name: t for t in ada.session.run(lambda s: s.list_tools())}
        assert "person or team" in flat(tools["list_fields"].description)
    assert "`multi_select`, `person` or `team`), `precision`" in flat((DOCS / "api.md").read_text())


def test_update_task_sets_a_team_value(client, db, people, world, browser):
    """update_task(fields=…) sets a team value by id, as digits that are a team's id, by the
    {id, name} object, or by a name in any case and spacing, keyed by the field's name or id;
    null clears it. The answer reads it back as {id, name}; each change is one history row
    marked as through the API, with integer ids, and the history names the teams. The tool's
    description, the server's instructions and the MCP's docs say what a team value is."""
    ada, *_ = people
    w = world
    reviewed = team_field(db, w.conference)
    strasse = make_team(db, "Straße", colour="sky")  # casefold() matches STRASSE; lower() can't
    bo = session_for(client, browser, "bo")  # on the owning team, so `owned` is his to change

    def written(value, key: str = "Reviewed by") -> int | None:
        answer = bo.call("update_task", task_id=w.owned, fields={key: value})
        held = team_of(db, w.owned, reviewed)
        name = None if held is None else teams.get(db.read, held)["name"]
        assert answer["fields"]["Reviewed by"] == (held and {"id": held, "name": name})
        return held

    assert written(w.committee) == w.committee
    assert written(f"{w.volunteers}", str(reviewed)) == w.volunteers
    assert written({"id": w.committee, "name": "Anything"}) == w.committee
    assert written("  volunteers ") == w.volunteers
    assert written("STRASSE", str(reviewed)) == strasse
    assert written(None) is None

    logged = [h for h in logged_history(db, w.owned) if h[0] == f"field:{reviewed}"]
    assert [(via_api, after) for _, via_api, after in logged] == [
        (True, w.committee),
        (True, w.volunteers),
        (True, w.committee),
        (True, w.volunteers),
        (True, strasse),
        (True, None),
    ]
    first = db.read.execute(
        "SELECT project_id FROM task_home WHERE task_id = ?", (w.owned,)
    ).fetchone()[0]
    shown = fields.of_task(db.read, ada.id, w.owned, first=first)
    lines = [
        (line.text, line.before, line.after, line.via_api)
        for line in history.lines(db.read, ada.id, w.owned, shown)
        if line.text.endswith("Reviewed by")
    ]
    assert lines[:2] == [
        ("changed Reviewed by", "Straße", "empty", True),
        ("changed Reviewed by", "Volunteers", "Straße", True),
    ]

    tools = {t.name: t for t in bo.run(lambda s: s.list_tools())}
    described = flat(tools["update_task"].input_schema["properties"]["fields"]["description"])
    assert "a team's id" in described and "only null clears a team" in described
    assert "a team by id or name" in flat(mcp.INSTRUCTIONS)
    assert "a team's id" in flat((DOCS / "mcp.md").read_text())


@pytest.mark.parametrize(("value", "message"), BAD_VALUES, ids=[repr(v) for v, _ in BAD_VALUES])
def test_update_task_refuses_a_bad_team_value(client, db, people, world, browser, value, message):
    """Each value PATCH refuses, update_task refuses in the same words after the key it was
    sent with, with a title change in the same call: nothing changes and nothing is logged."""
    w = world
    team_field(db, w.conference)
    reviewed = "Reviewed by"
    make_team(db, "Ops", colour="sand")
    make_team(db, "ops", colour="coral")  # two teams share a name, in different case
    if value == "[team]":
        value = [w.volunteers]
    elif value == "{option}":  # a select option's shape, pasted into the wrong field
        value = {"id": w.volunteers, "label": "Volunteers"}
    ada = session_for(client, browser, "ada")
    ada.call("update_task", task_id=w.owned, fields={reviewed: w.committee})
    before = unchanged(db)

    refusal = ada.refusal("update_task", task_id=w.owned, title="Renamed", fields={reviewed: value})

    assert refusal == f"fields: {reviewed}: {message}"
    assert unchanged(db) == before  # not the title, not the value, not a log row
    assert tasks.get(db.read, w.owned)["title"] == "Draft the call"


def test_a_team_value_through_the_mcp_is_not_the_owning_team(client, db, people, world, browser):
    """Through update_task, a team value may be set exactly where the task's other values may,
    and refused as they are; it changes neither the owning team, nor My Tasks, nor who may
    edit the task, and changing the owning team leaves it as it was."""
    w = world
    reviewed = team_field(db, w.conference)
    ada = session_for(client, browser, "ada")
    bo = session_for(client, browser, "bo")
    di = session_for(client, browser, "di")

    # Bo, on the owning team, sets `owned`'s value; on `stray` he is refused, as for Stage.
    bo.call("update_task", task_id=w.owned, fields={"Reviewed by": w.volunteers})
    before = unchanged(db)
    for values in ({"Reviewed by": w.volunteers}, {"Stage": w.draft}):
        assert bo.refusal("update_task", task_id=w.stray, fields=values) == RULE
    assert unchanged(db) == before

    # The value names Volunteers, which gives Di nothing; the owning team is untouched.
    owned = bo.call("get_task", task_id=w.owned)
    assert owned["team"] == {"id": w.committee, "name": "Program committee"}
    assert owned["fields"]["Reviewed by"] == {"id": w.volunteers, "name": "Volunteers"}
    assert "Draft the call" not in [t["title"] for t in di.call("my_tasks")]
    assert di.refusal("update_task", task_id=w.owned, fields={"Reviewed by": None}) == RULE
    assert "Draft the call" in [t["title"] for t in bo.call("my_tasks")]

    # Nor does a value naming Bo's own team let him change `stray`.
    ada.call("update_task", task_id=w.stray, fields={str(reviewed): w.committee})
    before = unchanged(db)
    assert bo.refusal("update_task", task_id=w.stray, title="Mine now")
    assert unchanged(db) == before

    # Changing the owning team through update_task leaves the value as it was.
    ada.call("update_task", task_id=w.owned, team_id=w.volunteers)
    assert tasks.get(db.read, w.owned)["team_id"] == w.volunteers
    assert team_of(db, w.owned, reviewed) == w.volunteers
    assert "Draft the call" in [t["title"] for t in di.call("my_tasks")]


# Digits no id can be ------------------------------------------------------------------------

# More digits than `int()` reads (4300), a digit only `isdigit` takes, and one past SQLite's
# largest integer. Every type that takes an id refuses each as it refuses an id nothing has,
# in its own words and never with a server error, and nothing changes.
HUGE = "9" * 5000
NO_ID = [HUGE, "²", "9223372036854775808"]
NO_ID_IDS = ["5000 digits", "superscript two", "2 to the 63"]
WEB_REFUSALS = {
    "single_select": "That isn't one of this field's options.",
    "person": "That person isn't here.",
    "multi_select": "That isn't one of this field's options.",
    "team": NOT_HERE,
}


def id_fields(db, w) -> dict[str, int]:
    """A field of each type that takes an id, all shown by Conference: world's Stage, a
    person field, a multi select with one option, and a team field."""
    with db.write() as conn:
        owner = projects.get(conn, w.conference)["owner_id"]
        made = {}
        for name, kind in (("Lead", "person"), ("Tags", "multi_select")):
            made[kind] = fields.create(conn, name=name, type=kind, created_by=owner)
            fields.add_column(conn, w.conference, made[kind])
        fields.add_option(conn, made["multi_select"], "Catering", "peach")
    return {"single_select": w.stage, **made, "team": team_field(db, w.conference)}


@pytest.mark.parametrize("raw", NO_ID, ids=NO_ID_IDS)
def test_the_web_refuses_digits_no_id_can_be(db, people, world, browser, raw):
    w = world
    made = id_fields(db, w)
    sign_in(browser, "ada")
    before = snapshot(db)

    for kind, field_id in made.items():
        answer = set_value(browser, w.owned, field_id, raw, p=w.conference)
        assert answer.status_code == 400, (kind, answer.text[:200])
        assert answer.text == WEB_REFUSALS[kind], kind
    toggled = browser.post(
        f"/t/{w.owned}/fields/{made['multi_select']}/toggle",
        {"option": raw},
        htmx=True,
    )
    assert toggled.status_code == 400, toggled.text[:200]
    assert toggled.text == WEB_REFUSALS["multi_select"]
    assert snapshot(db) == before  # not a value, not a log row

    # The list a value was set on is a hint beside it: digits no id can be name no list.
    answer = set_value(browser, w.owned, made["team"], str(w.committee), where="pane", p=quote(raw))
    assert answer.status_code == 200, answer.text[:200]
    assert team_of(db, w.owned, made["team"]) == w.committee


def _refused_as(kind: str, raw: str, *, listed: bool = False) -> str:
    """What `/api/v1` and the MCP say after the key: a select's and a team's text is a label
    or a name, and a multi select's list items are labels; the rest are ids."""
    if kind == "single_select" or (kind == "multi_select" and listed):
        return f'no option is labelled "{raw}".'
    if kind == "team":
        return f'No team is called "{raw}".'
    return WEB_REFUSALS[kind]


@pytest.mark.parametrize("raw", NO_ID, ids=NO_ID_IDS)
def test_digits_no_id_can_be_are_refused_through_the_api_and_the_mcp(
    db, people, world, surface, raw
):
    """Each refusal names the key it was sent with, reads the same on both surfaces, and
    leaves the title changed in the same request as it was."""
    w = world
    made = id_fields(db, w)
    ada = surface("ada")
    before = unchanged(db)

    sent = [(kind, field_id, raw, False) for kind, field_id in made.items()]
    sent.append(("multi_select", made["multi_select"], [raw], True))
    for kind, field_id, value, listed in sent:
        key = fields.get(db.read, field_id).name
        answer = ada.update_task(w.owned, title="Renamed", fields={key: value})
        assert not answer.ok, (kind, value)
        assert answer.error == f"fields: {key}: {_refused_as(kind, raw, listed=listed)}", kind
        assert answer.status in (400, None)
    for key in (raw, f"Stage #{raw}"):  # a key of those digits, and a `Name #<id>` key
        answer = ada.update_task(w.owned, title="Renamed", fields={key: "Volunteers"})
        assert answer.error == f"fields: {key} isn't one of this task's fields."
        assert answer.status in (400, None)

    assert unchanged(db) == before  # not the title, not a value, not a log row
    assert tasks.get(db.read, w.owned)["title"] == "Draft the call"


def test_digits_that_are_a_teams_id_are_that_team_before_a_name(db, people, world, surface):
    """Digits that are a team's id name that team, even when another team is called those
    digits, as an option's digits are its id first."""
    w = world
    reviewed = team_field(db, w.conference)
    named_like_an_id = make_team(db, str(w.committee), colour="sand")

    answer = surface("ada").update_task(w.owned, fields={"Reviewed by": str(w.committee)})

    assert answer.ok, answer.error
    assert team_of(db, w.owned, reviewed) == w.committee != named_like_an_id


def test_an_options_digits_are_its_id_before_a_label(db, people, world, surface):
    """Digits that are one of a select's options' ids name that option, even when another
    option is labelled with those digits, as a team's digits are its id first."""
    w = world
    with db.write() as conn:
        labelled_like_an_id = fields.add_option(conn, w.stage, str(w.draft), "sand")

    answer = surface("ada").update_task(w.owned, fields={"Stage": str(w.draft)})

    assert answer.ok, answer.error
    held = fields.value(db.read, w.owned, w.stage)
    assert held.option["id"] == w.draft != labelled_like_an_id


def test_a_zero_padded_id_is_that_id(client, db, people, world, browser):
    """Leading zeros don't count toward an id's length: an id padded to 24 characters, past
    the 19 digits of SQLite's largest integer, is still that id, on the web and through
    `/api/v1`."""
    w = world
    made = id_fields(db, w)
    bo = people[1]

    def padded(number: int) -> str:
        return str(number).zfill(24)

    sign_in(browser, "ada")
    assert (
        set_value(browser, w.owned, made["person"], padded(bo.id), p=w.conference).status_code
        == 200
    )
    assert (
        set_value(browser, w.owned, made["team"], padded(w.volunteers), p=w.conference).status_code
        == 200
    )
    assert fields.value(db.read, w.owned, made["person"]).person["id"] == bo.id
    assert team_of(db, w.owned, made["team"]) == w.volunteers

    api = api_for(client, browser, "ada")
    changed = api(
        "PATCH",
        f"/tasks/{w.stray}",
        {"fields": {"Lead": padded(bo.id), "Reviewed by": padded(w.committee)}},
    )
    assert changed.status_code == 200, changed.text
    assert fields.value(db.read, w.stray, made["person"]).person["id"] == bo.id
    assert team_of(db, w.stray, made["team"]) == w.committee
