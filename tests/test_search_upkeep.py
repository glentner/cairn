"""Search keeps up: every change it matches on shows in the next search, through the door that
made it (a page, `/api/v1` or the MCP), and a database upgraded or restored answers at once.

Each change gets its own small world. The answer is read through `GET /api/v1/search`; that
the MCP answers alike is `tests/test_search.py`'s to show.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Callable
from contextlib import closing
from types import SimpleNamespace
from urllib.parse import quote

import pytest
from litestar.testing import TestClient

from cairn import backup
from cairn.auth import passwords
from cairn.cli import fixtures
from cairn.db import Database, api_keys, comments, migrate, tasks, teams, users
from tests.conftest import assert_index_in_step, index_in_step, make_settings
from tests.test_editing import db, people  # noqa: F401
from tests.test_mcp import Session
from tests.test_projects import make_project, make_task, sign_in

# ruff: noqa: F811


def token(client, db, who) -> dict[str, str]:
    with db.write() as conn:
        key = api_keys.mint(conn, who.id, "Upkeep")
    answer = client.post("/api/v1/auth/token", json={"key_id": key.key_id, "secret": key.secret})
    return {"Authorization": f"Bearer {answer.json()['access_token']}"}


@pytest.fixture
def town(client, db, people, browser) -> SimpleNamespace:
    """Ada (an admin) owns the public Harbor project, with Lighthouse plan (notes about the
    tide, a subtask, Bo's comment on it), and the private Vault; a team, Program committee.
    `t.find("bo", "tide")` is Bo's answer; `t.api("ada", …)`, `t.mcp("ada", …)` and
    `t.web(…)` (Ada, in the browser) change things."""
    ada, bo, _cy, _di = people
    t = SimpleNamespace(ada=ada, bo=bo, db=db)
    t.harbor = make_project(db, ada, "Harbor")
    t.vault = make_project(db, ada, "Vault", visibility="private")
    t.plan = make_task(db, ada, t.harbor, "Lighthouse plan")
    with db.write() as conn:
        tasks.update(conn, t.plan, {"notes": "Check the tide tables."})
        t.lamp = tasks.create(conn, title="Lamp polish", created_by=ada.id, parent_id=t.plan)
        t.beacon = comments.add(conn, t.plan, bo.id, "Beacon check at dusk")
        t.sub_note = comments.add(conn, t.lamp, bo.id, "Lens cloth needed")
        t.team = teams.create(conn, name="Program committee", colour="sky", description="Talks")
    auth = {"ada": token(client, db, ada), "bo": token(client, db, bo)}
    keys = {}

    def answer(who: str, q: str) -> dict:
        response = client.get(f"/api/v1/search?q={quote(q)}", headers=auth[who])
        assert response.status_code == 200, response.text
        return response.json()

    def find(who: str, q: str, group: str = "tasks") -> list[int]:
        return [hit["id"] for hit in answer(who, q)[group]["results"]]

    def api(who: str, method: str, url: str, body=None):
        response = client.request(method, f"/api/v1{url}", headers=auth[who], json=body)
        assert response.is_success, response.text
        return response.json()

    def mcp(who: str, tool: str, **arguments):
        if who not in keys:
            with db.write() as conn:
                key = api_keys.mint(conn, getattr(t, who).id, "Upkeep MCP")
            keys[who] = Session(client, f"{key.key_id}.{key.secret}")
        return keys[who].call(tool, **arguments)

    def web(url: str, form: dict | None = None):
        if "cairn_session" not in client.cookies:
            sign_in(browser, "ada")
        response = browser.post(url, form or {}, htmx=True)
        assert response.status_code in (200, 204, 303), response.text
        return response

    t.answer, t.find, t.api, t.mcp, t.web = answer, find, api, mcp, web
    return t


def edit_title_web(t):
    t.web(f"/t/{t.plan}", {"title": "Seawall plan"})


def edit_title_api(t):
    t.api("ada", "PATCH", f"/tasks/{t.plan}", {"title": "Seawall plan"})


def edit_title_mcp(t):
    t.mcp("ada", "update_task", task_id=t.plan, title="Seawall plan")


def edit_notes_web(t):
    t.web(f"/t/{t.plan}/notes", {"notes": "A storm drill."})


def edit_notes_api(t):
    t.api("ada", "PATCH", f"/tasks/{t.plan}", {"notes": "A storm drill."})


def edit_notes_mcp(t):
    t.mcp("ada", "update_task", task_id=t.plan, notes="A storm drill.")


def title_case(edit: Callable) -> Callable:
    def case(t):
        assert t.find("bo", "lighthouse") == [t.plan]
        edit(t)
        assert t.find("bo", "seawall") == [t.plan]
        assert t.find("bo", "lighthouse") == []

    return case


def notes_case(edit: Callable) -> Callable:
    def case(t):
        assert t.find("bo", "tide") == [t.plan]
        edit(t)
        assert t.find("bo", "storm drill") == [t.plan]
        assert t.find("bo", "tide") == []

    return case


def create_case(make: Callable, *, notes: bool = True) -> Callable:
    def case(t):
        assert t.find("bo", "buoy") == []
        made = make(t)
        assert t.find("bo", "buoy") == [made]
        if notes:
            assert t.find("bo", "anchor chains") == [made]

    return case


def made_api(t) -> int:
    body = {"title": "Buoy order", "notes": "Anchor chains too"}
    return t.api("ada", "POST", f"/projects/{t.harbor}/tasks", body)["id"]


def made_mcp(t) -> int:
    made = t.mcp(
        "ada", "create_task", project_id=t.harbor, title="Buoy order", notes="Anchor chains"
    )
    return made["id"]


def made_subtask_web(t) -> int:
    t.web(f"/t/{t.plan}/subtasks", {"title": "Buoy paint"})
    made = t.db.read.execute("SELECT id FROM task WHERE title = 'Buoy paint'").fetchone()[0]
    (hit,) = t.answer("bo", "buoy paint")["tasks"]["results"]
    assert hit["parent"] == {"id": t.plan, "title": "Lighthouse plan"}
    return made


def title_put_back(t):
    t.web(f"/t/{t.plan}", {"title": "Seawall plan"})
    assert t.find("bo", "seawall") == [t.plan]
    change = t.db.read.execute(
        "SELECT id FROM activity WHERE target_kind = 'task' AND target_id = ? AND field = 'title'"
        " ORDER BY id DESC",
        (t.plan,),
    ).fetchone()[0]
    t.web(f"/t/{t.plan}/history/{change}/restore")
    assert t.find("bo", "lighthouse") == [t.plan]
    assert t.find("bo", "seawall") == []


def rename_project(how: str) -> Callable:
    def case(t):
        assert t.find("bo", "harbor", "projects") == [t.harbor]
        if how == "web":
            form = {"name": "Pier", "icon": "", "colour": "mint", "visibility": "public"}
            t.web(f"/p/{t.harbor}", form)
        else:
            t.api("ada", "PATCH", f"/projects/{t.harbor}", {"name": "Pier"})
        assert t.find("bo", "pier", "projects") == [t.harbor]
        assert t.find("bo", "harbor", "projects") == []

    return case


def made_private(t):
    for word, group, found in (
        ("harbor", "projects", t.harbor),
        ("lighthouse", "tasks", t.plan),
        ("beacon", "comments", t.beacon),
    ):
        assert t.find("bo", word, group) == [found]
    t.api("ada", "PATCH", f"/projects/{t.harbor}", {"visibility": "private"})
    for word, group, found in (
        ("harbor", "projects", t.harbor),
        ("lighthouse", "tasks", t.plan),
        ("beacon", "comments", t.beacon),
    ):
        assert t.find("bo", word, group) == []
        assert t.find("ada", word, group) == [found]
    assert t.answer("bo", "harbor") == t.answer("bo", "qqqzzz")


def made_public(t):
    secret = make_task(t.db, t.ada, t.vault, "Vault ledger")
    with t.db.write() as conn:
        said = comments.add(conn, secret, t.ada.id, "Ledger balanced")
    assert t.answer("bo", "vault ledger") == t.answer("bo", "qqqzzz")
    t.api("ada", "PATCH", f"/projects/{t.vault}", {"visibility": "public"})
    assert t.find("bo", "vault", "projects") == [t.vault]
    assert t.find("bo", "ledger") == [secret]
    assert t.find("bo", "ledger", "comments") == [said]


def archived(t):
    t.api("ada", "PATCH", f"/projects/{t.harbor}", {"archived": True})
    (hit,) = t.answer("bo", "harbor")["projects"]["results"]
    assert hit["archived"] is True
    assert t.find("bo", "lighthouse") == [t.plan]


def disabled_and_back(t):
    assert t.find("ada", "bo example", "people") == [t.bo.id]
    t.web(f"/admin/users/{t.bo.id}", {"disabled": "1"})
    assert t.find("ada", "bo example", "people") == []
    t.web(f"/admin/users/{t.bo.id}", {"disabled": "0"})
    assert t.find("ada", "bo example", "people") == [t.bo.id]


def team_changed(t):
    assert t.find("bo", "program", "teams") == [t.team]
    form = {"name": "Speakers desk", "description": "Talks", "colour": "sky"}
    t.web(f"/admin/teams/{t.team}", form)
    assert t.find("bo", "speakers", "teams") == [t.team]
    assert t.find("bo", "program", "teams") == []
    t.web(f"/admin/teams/{t.team}", {**form, "description": "Badges and the welcome table"})
    assert t.find("bo", "badges welcome", "teams") == [t.team]
    assert t.find("bo", "talks", "teams") == []


def comment_added(how: str) -> Callable:
    def case(t):
        assert t.find("bo", "foghorn", "comments") == []
        if how == "api":
            made = t.api("ada", "POST", f"/tasks/{t.plan}/comments", {"body": "Foghorn test"})
            made = made["id"]
        elif how == "mcp":
            made = t.mcp("ada", "add_comment", task_id=t.plan, body="Foghorn test")["id"]
        else:
            t.web(f"/t/{t.plan}/comments", {"body": "Foghorn test"})
            made = t.db.read.execute("SELECT max(id) FROM comment").fetchone()[0]
        assert t.find("bo", "foghorn", "comments") == [made]

    return case


def comment_edited(how: str) -> Callable:
    def case(t):
        with t.db.write() as conn:
            mine = comments.add(conn, t.plan, t.ada.id, "Gulls on the roof")
        if how == "api":
            t.api("ada", "PATCH", f"/comments/{mine}", {"body": "Seals on the rocks"})
        else:
            t.web(f"/c/{mine}", {"body": "Seals on the rocks"})
        assert t.find("bo", "seals", "comments") == [mine]
        assert t.find("bo", "gulls", "comments") == []

    return case


def comment_deleted(how: str) -> Callable:
    def case(t):
        with t.db.write() as conn:
            mine = comments.add(conn, t.plan, t.ada.id, "Gulls on the roof")
        assert t.find("bo", "gulls", "comments") == [mine]
        if how == "api":
            t.api("ada", "DELETE", f"/comments/{mine}")
        else:
            t.web(f"/c/{mine}/delete")
        assert t.find("bo", "gulls", "comments") == []

    return case


def trashed_and_restored(t):
    seen = {"tasks": [t.plan], "comments": [t.beacon]}
    assert t.find("bo", "lighthouse") == seen["tasks"]
    assert t.find("bo", "lamp") == [t.lamp]
    assert t.find("bo", "lens", "comments") == [t.sub_note]
    t.web(f"/t/{t.plan}/trash")
    for who in ("ada", "bo"):
        for word in ("lighthouse", "lamp", "beacon", "lens"):
            assert t.answer(who, word) == t.answer(who, "qqqzzz"), (who, word)
    t.web(f"/t/{t.plan}/restore")
    assert t.find("bo", "lighthouse") == [t.plan]
    assert t.find("bo", "lamp") == [t.lamp]
    assert t.find("bo", "beacon", "comments") == [t.beacon]
    assert t.find("bo", "lens", "comments") == [t.sub_note]


def homes_changed(t):
    def homes(who: str) -> list[int]:
        (hit,) = t.answer(who, "lighthouse")["tasks"]["results"]
        return sorted(h["project_id"] for h in hit["homes"])

    t.api("ada", "POST", f"/tasks/{t.plan}/homes", {"project_id": t.vault})
    assert homes("ada") == sorted([t.harbor, t.vault])
    assert homes("bo") == [t.harbor]
    t.api("ada", "DELETE", f"/tasks/{t.plan}/homes/{t.harbor}")
    assert homes("ada") == [t.vault]
    assert t.answer("bo", "lighthouse") == t.answer("bo", "qqqzzz")
    t.api("ada", "POST", f"/tasks/{t.plan}/homes", {"project_id": t.harbor})
    t.api("ada", "DELETE", f"/tasks/{t.plan}/homes/{t.vault}")
    assert homes("ada") == homes("bo") == [t.harbor]


def completed(t):
    t.mcp("ada", "complete_task", task_id=t.plan)
    (hit,) = t.answer("bo", "lighthouse")["tasks"]["results"]
    assert (hit["id"], hit["completed"]) == (t.plan, True)


CASES = {
    "title-web": title_case(edit_title_web),
    "title-api": title_case(edit_title_api),
    "title-mcp": title_case(edit_title_mcp),
    "notes-web": notes_case(edit_notes_web),
    "notes-api": notes_case(edit_notes_api),
    "notes-mcp": notes_case(edit_notes_mcp),
    "task-made-api": create_case(made_api),
    "task-made-mcp": create_case(made_mcp),
    "subtask-made-web": create_case(made_subtask_web, notes=False),
    "title-put-back-web": title_put_back,
    "project-renamed-web": rename_project("web"),
    "project-renamed-api": rename_project("api"),
    "project-made-private-api": made_private,
    "project-made-public-api": made_public,
    "project-archived-api": archived,
    "person-disabled-and-back-web": disabled_and_back,
    "team-renamed-and-described-web": team_changed,
    "comment-added-api": comment_added("api"),
    "comment-added-mcp": comment_added("mcp"),
    "comment-added-web": comment_added("web"),
    "comment-edited-api": comment_edited("api"),
    "comment-edited-web": comment_edited("web"),
    "comment-deleted-api": comment_deleted("api"),
    "comment-deleted-web": comment_deleted("web"),
    "task-trashed-and-restored-web": trashed_and_restored,
    "homes-added-and-removed-api": homes_changed,
    "task-completed-mcp": completed,
}


@pytest.mark.parametrize("case", CASES)
def test_search_follows_every_change(town, case):
    CASES[case](town)


def test_a_renamed_person_is_found_by_the_new_name(town):
    """No door renames a person yet; the trigger is what this proves."""
    t = town
    assert t.find("bo", "bo example", "people") == [t.bo.id]
    with t.db.write() as conn:
        conn.execute(
            "UPDATE user SET display_name = 'Bo Marlin', username = 'bomar' WHERE id = ?",
            (t.bo.id,),
        )
    assert t.find("ada", "marlin", "people") == [t.bo.id]
    assert t.find("ada", "bomar", "people") == [t.bo.id]
    assert t.find("bo", "bo example", "people") == []  # an admin finds him by email still
    with t.db.write() as conn:
        new = users.create(
            conn,
            username="eve",
            display_name="Eve Newcomer",
            email="eve@example.org",
            password_hash="not a real hash",
        )
    assert t.find("bo", "newcomer", "people") == [new]


@pytest.mark.parametrize("column", ["id", "rowid"])
def test_the_index_follows_a_row_to_its_new_id(settings, db, people, column):
    """No door changes a row's id, but a test may move one (to put it past every task's id),
    and the index must follow it, whichever name for the rowid the UPDATE spells. The move
    runs with foreign keys off, as SQLite opens a connection, so every kind can be moved."""
    ada = people[0]
    project = make_project(db, ada, "Quarry")
    task = make_task(db, ada, project, "Granite")
    with db.write() as conn:
        made = {
            "project": (project, "quarry"),
            "task": (task, "granite"),
            "comment": (comments.add(conn, task, ada.id, "Marble"), "marble"),
            "team": (teams.create(conn, name="Slate", colour="sky"), "slate"),
            "user": (
                users.create(
                    conn,
                    username="flint",
                    display_name="Flint Example",
                    email="flint@example.org",
                    password_hash="not a real hash",
                ),
                "flint",
            ),
        }
    with closing(sqlite3.connect(settings.database)) as raw:
        raw.execute("PRAGMA foreign_keys = OFF")
        for table, (old, _) in made.items():
            raw.execute(f"UPDATE {table} SET {column} = ? WHERE id = ?", (old + 100_000, old))
        raw.commit()
    with db.write() as conn:
        assert_index_in_step(conn)
        for table, (old, word) in made.items():
            found = conn.execute(
                f"SELECT rowid FROM {table}_fts WHERE {table}_fts MATCH ?", (word,)
            )
            assert [r[0] for r in found] == [old + 100_000], table


# Upgrades and restores ---------------------------------------------------------------------

SEARCHES = [
    "harbor",
    "symposium",
    "program",
    "wren",
    "example",
    "venue",
    "a",
    "chair",
    "zzzz",
    "deadline",
    "lecture hall",
    "trashed ferry",
    "marmot",
    "quiet",
]


def answers(conn, who: list[users.User]) -> list[bytes]:
    """Each person's answer to each of `SEARCHES`, as the route would send it."""
    import msgspec

    from cairn.web.api.search import search_for

    return [msgspec.json.encode(search_for(conn, me, q)) for me in who for q in SEARCHES]


def _before_search() -> list[migrate.Migration]:
    every = migrate.available()
    at = next(i for i, m in enumerate(every) if m.name.endswith("_search.sql"))
    return every[: at + 1]


def _filled(database: Database) -> SimpleNamespace:
    """The made-up committee, plus a trashed task, a deleted comment and a disabled person."""
    with database.write() as conn:
        made = fixtures.fill(conn, passwords.hash_password("a long passphrase"))
        symposium = made.projects["symposium"]
        wren = made.people["wren"]
        trashed = tasks.create(conn, title="Trashed ferry", created_by=wren, project_id=symposium)
        tasks.trash(conn, trashed)
        task = conn.execute("SELECT id FROM task WHERE deleted_at IS NULL LIMIT 1").fetchone()[0]
        gone = comments.add(conn, task, wren, "A marmot was here")
        comments.delete(conn, gone)
        quiet = users.create(
            conn,
            username="quietly",
            display_name="Quiet Person",
            email="quiet@example.org",
            password_hash="x",
        )
        users.set_disabled(conn, quiet, True)
    return SimpleNamespace(
        made=made, people=[users.get(database.read, p) for p in made.people.values()]
    )


def _schema(conn) -> dict[str, str]:
    return {
        r["name"]: r["sql"]
        for r in conn.execute("SELECT name, sql FROM sqlite_schema")
        if not r["name"].startswith("sqlite_")
    }


def _ours(line: str) -> bool:
    """A dump line the search migration may add: its tables, their shadow tables, the schema
    lines Python writes for a virtual table, and what migrating writes (statistics, the record
    of the backup taken before it)."""
    return (
        "_fts" in line
        or "writable_schema" in line
        or "sqlite_stat" in line
        or "ANALYZE" in line
        or line.startswith('INSERT INTO "backup_run"')
    )


def test_upgrading_indexes_what_is_there(tmp_path, monkeypatch):
    from cairn.web.api.search import search_for

    up_to_search = _before_search()
    search = up_to_search[-1]
    settings = make_settings(tmp_path / "data")
    monkeypatch.setattr(migrate, "available", lambda: up_to_search[:-1])
    with Database(settings.database) as database:
        migrate.migrate(database, settings.backups)
        assert database.version == search.version - 1
        w = _filled(database)
        conn = database.read
        before_schema = _schema(conn)
        before_rows = list(conn.iterdump())
        monkeypatch.setattr(migrate, "available", lambda: up_to_search)  # this one, not later

        applied = migrate.migrate(database, settings.backups)

        assert [m.name for m in applied] == [search.name]
        assert [b for b in backup.listing(settings.backups) if f"pre-v{search.version}" in b.name]
        after_schema = _schema(conn)
        assert {k: v for k, v in after_schema.items() if k in before_schema} == before_schema
        assert {k for k in after_schema if k not in before_schema} and all(
            "_fts" in k for k in after_schema if k not in before_schema
        )
        assert [r for r in conn.iterdump() if not _ours(r)] == [
            r for r in before_rows if not _ours(r)
        ]
        index_in_step(database)

        wren = users.get(conn, w.made.people["wren"])
        tomas = users.get(conn, w.made.people["tomas"])
        found = search_for(conn, wren, "harbor")
        assert [h.id for h in found.projects.results] == [w.made.projects["symposium"]]
        assert search_for(conn, wren, "wren").people.results[0].id == wren.id
        assert search_for(conn, wren, "program").teams.results[0].id == w.made.teams["program"]
        assert search_for(conn, wren, "chair").projects.results  # private, and Wren's
        assert not search_for(conn, tomas, "chair").projects.results  # not Tomas's
        assert search_for(conn, tomas, "deadline").comments.results
        assert search_for(conn, tomas, "venue").teams.results  # by its description
        assert search_for(conn, tomas, "lecture hall").tasks.results
        for hidden in ("trashed ferry", "marmot", "quiet"):
            found = search_for(conn, wren, hidden)
            assert not (found.tasks.results or found.comments.results or found.people.results)


def test_a_restored_backup_answers_alike(tmp_path, monkeypatch):
    from cairn.cli.data import Restore
    from cairn.config import settings as cached

    up_to_search = _before_search()
    settings = make_settings(tmp_path / "old")
    with Database(settings.database) as database:
        migrate.migrate(database, settings.backups)
        w = _filled(database)
        expected = answers(database.read, w.people)
        made = backup.run(database, settings.backups)

    # A backup restored with `cairn restore`, into a data directory of its own.
    fresh = tmp_path / "fresh"
    monkeypatch.setenv("CAIRN_MODE", "development")
    monkeypatch.setenv("CAIRN_DATA", str(fresh))
    cached.cache_clear()
    try:
        Restore.main([str(made)])
    finally:
        cached.cache_clear()
    with Database(make_settings(fresh).database) as restored:
        index_in_step(restored)
        assert answers(restored.read, w.people) == expected

    # A backup from before the search migration, restored and started: the app's migration
    # indexes it, and it answers as the database it was taken from does once upgraded.
    older = make_settings(tmp_path / "older")
    monkeypatch.setattr(migrate, "available", lambda: up_to_search[:-1])
    with Database(older.database) as database:
        migrate.migrate(database, older.backups)
        w = _filled(database)
        made = backup.run(database, older.backups)
    monkeypatch.undo()
    with Database(older.database) as database:
        migrate.migrate(database, older.backups)
        expected = answers(database.read, w.people)
    restored = make_settings(tmp_path / "restored")
    backup.restore(made, restored.database)

    from cairn.web import create_app

    with TestClient(app=create_app(restored), base_url="http://127.0.0.1:8000") as client:
        db = client.app.state.db
        assert answers(db.read, w.people) == expected
        with db.write() as conn:
            assert_index_in_step(conn)
