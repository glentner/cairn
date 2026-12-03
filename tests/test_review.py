"""Regression tests for the blind review's findings, and the theme (one test or more each).

Item 2 (the client's address and the account limit) is in `test_auth.py`; item 3 (who may
change a shared field) in `test_editing.py`, beside the rule's other tests.
"""

from __future__ import annotations

import asyncio
import inspect
import json
import re
import time
from datetime import UTC, datetime, timedelta

import pytest

from cairn import backup, files
from cairn.auth import doors, passwords
from cairn.db import (
    activity,
    api_keys,
    attachments,
    comments,
    editing,
    fields,
    projects,
    tasks,
    users,
)
from cairn.files import Store
from cairn.web import http
from tests.test_api import bearer, mint
from tests.test_projects import HTMX, ORIGIN, PASSWORD, make_project, make_task, on_list, sign_in


@pytest.fixture
def db(client):
    return client.app.state.db


@pytest.fixture
def people(db):
    """Ada (an admin), Bo and Cy, each with an Inbox."""
    hashed = passwords.hash_password(PASSWORD)
    with db.write() as conn:
        made = [
            users.create(
                conn,
                username=name,
                display_name=f"{name.capitalize()} Example",
                email=f"{name}@example.org",
                password_hash=hashed,
                is_admin=name == "ada",
            )
            for name in ("ada", "bo", "cy")
        ]
    return tuple(users.get(db.read, u) for u in made)


# 1. The field library keeps a private project's fields private -----------------------------


def test_a_field_made_in_a_private_project_stays_out_of_everyone_elses_library(db, people, browser):
    ada, bo, _ = people
    notes = make_project(db, ada, "Ada's notes", visibility="private")
    fair = make_project(db, bo, "Book fair")  # public, Bo's
    sign_in(browser, "ada")
    made = browser.post(
        f"/p/{notes}/fields",
        {"name": "Secret score", "type": "text"},
        htmx=True,
        headers=on_list(f"/p/{notes}"),
    )
    assert made.status_code == 200
    (secret,) = [f.id for f in fields.library(db.read, ada.id) if f.name == "Secret score"]
    # A task in both projects holds a value for it.
    task = make_task(db, ada, notes, "Judge the entries")
    with db.write() as conn:
        tasks.add_home(conn, task, fair)
        fields.set_value(conn, task, fields.get(conn, secret), "9 of 10")

    sign_in(browser, "bo")
    assert not fields.usable(db.read, bo.id, secret)
    dialog = browser.get(f"/p/{fair}/fields/new", headers=HTMX)
    assert dialog.status_code == 200 and "Secret score" not in dialog.text
    refused = browser.post(
        f"/p/{fair}/fields", {"field": str(secret)}, htmx=True, headers=on_list(f"/p/{fair}")
    )
    assert "Pick a field to add." in refused.text
    assert secret not in [f.id for f in fields.columns(db.read, fair)]
    assert "9 of 10" not in browser.get(f"/t/{task}", headers=HTMX).text

    # Once a project Bo can see shows it, he may use it too.
    sign_in(browser, "ada")
    public = make_project(db, ada, "Ada's fair")
    browser.post(
        f"/p/{public}/fields", {"field": str(secret)}, htmx=True, headers=on_list(f"/p/{public}")
    )
    assert fields.usable(db.read, bo.id, secret)


# 4 and 5. Backups: retention despite a missing blob, and a schedule that survives restarts ---


def test_a_missing_blob_fails_the_run_but_retention_still_prunes(db, settings):
    with db.write() as conn:
        conn.execute(
            "INSERT INTO blob (sha256, bytes, mime) VALUES (?, 1, 'text/plain')", ("ab" * 32,)
        )
    for _ in range(4):
        with pytest.raises(backup.BackupError, match="missing"):
            backup.run(db, settings.backups, keep=2, files=settings.files)
    kept = backup.listing(settings.backups)
    assert len(kept) == 2  # pruned as usual, the newest copy kept
    runs = backup.last_runs(db.read, 4)
    assert all(r["ok"] == 0 and "missing" in r["error"] for r in runs)
    assert kept[0].name == runs[0]["file"]


def test_the_scheduler_backs_up_at_once_when_one_is_due(db, settings):
    scheduler = backup.Scheduler(db, settings.backups, interval=3600, keep=5, files=settings.files)
    assert scheduler.due_in() == 0  # no backup yet
    scheduler.start()
    try:
        deadline = time.monotonic() + 10
        while not backup.last_runs(db.read, 1) and time.monotonic() < deadline:
            time.sleep(0.05)
        while backup.last_runs(db.read, 1)[0]["finished_at"] is None:
            time.sleep(0.05)
    finally:
        scheduler.stop()
    assert backup.last_runs(db.read, 1)[0]["ok"] == 1
    # The next is due an interval after that success, however often the app restarts.
    again = backup.Scheduler(db, settings.backups, interval=3600, keep=5)
    assert 3500 < again.due_in() <= 3600
    old = (datetime.now(UTC) - timedelta(hours=2)).strftime("%Y-%m-%dT%H:%M:%SZ")
    with db.write() as conn:
        conn.execute("UPDATE backup_run SET finished_at = ?", (old,))
    assert again.due_in() == 0
    # A run that fails in this process waits an interval before trying again.
    assert 3500 < again.due_in(tried=datetime.now(UTC)) <= 3600


# 6. Subtasks go to the trash with their task, and come back with it ------------------------


def test_trashing_a_task_trashes_its_subtasks_and_restoring_brings_back_those(
    client, db, people, browser
):
    ada, bo, _ = people
    club = make_project(db, ada, "Garden club")
    parent = make_task(db, ada, club, "Spring fair")
    with db.write() as conn:
        sub = tasks.create(conn, title="Bake scones", created_by=ada.id, parent_id=parent)
        deeper = tasks.create(conn, title="Buy flour", created_by=ada.id, parent_id=sub)
        alone = tasks.create(conn, title="Old idea", created_by=ada.id, parent_id=parent)
        for each in (sub, deeper):
            tasks.update(conn, each, {"assignee_id": bo.id})
    mine = {r["id"] for r in tasks.mine(db.read, bo.id)}
    assert {sub, deeper} <= mine

    sign_in(browser, "ada")
    browser.post(f"/t/{alone}/trash", {}, htmx=True)  # trashed on its own, first
    trashed = browser.post(f"/t/{parent}/trash", htmx=True, headers=on_list(f"/p/{club}"))
    assert trashed.status_code == 200 and "Spring fair" not in trashed.text
    for each in (parent, sub, deeper, alone):
        assert tasks.get(db.read, each)["deleted_at"] is not None
    assert not {sub, deeper} & {r["id"] for r in tasks.mine(db.read, bo.id)}
    sign_in(browser, "bo")
    api = bearer(client, *mint(browser))
    listed = client.get("/api/v1/my-tasks", headers=api).json()
    assert not {sub, deeper} & {t["id"] for t in listed}
    logged = activity.of_task(db.read, ada.id, sub)
    newest = logged[0]
    assert (newest["field"], json.loads(newest["after"])) == ("trashed", True)

    sign_in(browser, "ada")
    browser.post(f"/t/{parent}/restore", {}, htmx=True)
    for each in (parent, sub, deeper):
        assert tasks.get(db.read, each)["deleted_at"] is None
        assert tasks.get(db.read, each)["trashed_with"] is None
    assert tasks.get(db.read, alone)["deleted_at"] is not None  # not trashed with it
    assert {sub, deeper} <= {r["id"] for r in tasks.mine(db.read, bo.id)}


# 7. htmx keeps no copies of pages for the back button ---------------------------------------


def test_htmx_keeps_no_history_cache(client):
    page = client.get("/login").text
    config = json.loads(re.search(r"<meta name=\"htmx-config\" content='([^']+)'>", page)[1])
    assert config["historyCacheSize"] == 0
    assert config["refreshOnHistoryMiss"] is True


# 8. A restore sets the old database's -wal and -shm aside with it ---------------------------


def test_restore_sets_aside_the_wal_and_shm_with_the_database(db, settings, tmp_path):
    made = backup.run(db, settings.backups)
    target = tmp_path / "live" / "cairn.db"
    target.parent.mkdir()
    target.write_bytes(b"old database")
    target.with_name("cairn.db-wal").write_bytes(b"its last commits")
    target.with_name("cairn.db-shm").write_bytes(b"its index")
    aside = backup.restore(made, target)
    assert aside is not None and aside.read_bytes() == b"old database"
    assert aside.with_name(aside.name + "-wal").read_bytes() == b"its last commits"
    assert aside.with_name(aside.name + "-shm").read_bytes() == b"its index"
    assert not target.with_name("cairn.db-wal").exists()
    assert target.read_bytes() == made.read_bytes()


# 9. API keys: a reset door revokes them; a change in Settings keeps them, with a nudge -------


def test_a_reset_door_revokes_every_api_key(client, db, people, browser, settings):
    sign_in(browser, "bo")
    key_id, secret = mint(browser)
    mint(browser, "Phone")
    client.cookies.clear()
    door = doors.make(db, settings, purpose="reset", email="bo@example.org")
    token = door.link.rsplit("/", 1)[1]
    browser.post(f"/door/{token}", {"email": "bo@example.org", "code": door.code})
    screen = browser.get("/door/password")
    assert "revokes your API keys" in screen.text
    new_pw = "a brand new passphrase"
    done = browser.post("/door/password", {"password": new_pw, "again": new_pw})
    assert done.status_code in (200, 302, 303)
    assert api_keys.of_user(db.read, people[1].id) == []
    assert (
        client.post("/api/v1/auth/token", json={"key_id": key_id, "secret": secret}).status_code
        == 401
    )


def test_a_password_change_in_settings_keeps_keys_and_offers_to_revoke_them(
    client, db, people, browser
):
    sign_in(browser, "bo")
    key_id, secret = mint(browser)
    new_pw = "another long passphrase"
    saved = browser.post(
        "/settings/password", {"current": PASSWORD, "password": new_pw, "again": new_pw}, htmx=True
    )
    assert "Your API keys still work" in saved.text and key_id in saved.text
    (key,) = api_keys.of_user(db.read, people[1].id)
    assert f'hx-post="/settings/keys/{key["id"]}/revoke"' in saved.text
    assert (
        client.post("/api/v1/auth/token", json={"key_id": key_id, "secret": secret}).status_code
        == 200
    )
    revoked = browser.post(f"/settings/keys/{key['id']}/revoke", htmx=True)
    assert f'id="nudge-key-{key["id"]}" hx-swap-oob="delete"' in revoked.text


# 10. Comments: edited by their authors (and admins), and every change logged ----------------


def test_comments_are_edited_by_their_authors_and_logged(client, db, people, browser):
    ada, _, _ = people
    club = make_project(db, ada, "Garden club")
    task = make_task(db, ada, club, "Plant the bulbs")
    sign_in(browser, "bo")
    browser.post(f"/t/{task}/comments", {"body": "Tulips?"}, htmx=True)
    (said,) = comments.of_task(db.read, task)
    pane = browser.get(f"/t/{task}", headers=HTMX).text
    assert f'hx-get="/c/{said["id"]}/edit"' in pane
    editor = browser.get(f"/c/{said['id']}/edit", headers=HTMX)
    assert editor.status_code == 200 and "<textarea" in editor.text and "Tulips?" in editor.text
    edited = browser.post(f"/c/{said['id']}", {"body": "Tulips and crocuses?"}, htmx=True)
    assert edited.status_code == 200 and "edited" in edited.text
    (now,) = comments.of_task(db.read, task)
    assert now["body"] == "Tulips and crocuses?" and now["edited_at"] is not None

    sign_in(browser, "cy")
    refused = browser.post(f"/c/{said['id']}", {"body": "Daffodils"}, htmx=True)
    assert refused.status_code == 403
    assert browser.get(f"/c/{said['id']}/edit", headers=HTMX).status_code == 403
    sign_in(browser, "ada")  # admins pass too
    assert browser.post(f"/c/{said['id']}", {"body": "Tulips."}, htmx=True).status_code == 200

    # Through the API: Bo edits and deletes his own, Cy can't.
    sign_in(browser, "bo")
    bos = bearer(client, *mint(browser))
    sign_in(browser, "cy")
    cys = bearer(client, *mint(browser))
    client.cookies.clear()
    url = f"/api/v1/comments/{said['id']}"
    assert client.patch(url, headers=cys, json={"body": "x"}).status_code == 403
    changed = client.patch(url, headers=bos, json={"body": "Tulips, then."})
    assert changed.status_code == 200 and changed.json()["body"] == "Tulips, then."
    assert client.delete(url, headers=cys).status_code == 403
    assert client.delete(url, headers=bos).status_code == 200
    assert comments.of_task(db.read, task) == []
    assert client.patch(url, headers=bos, json={"body": "x"}).status_code == 404

    rows = [r for r in activity.of_task(db.read, ada.id, task) if r["field"] == "comment"]
    kinds = [
        ("add" if r["before"] == "null" else "delete" if r["after"] == "null" else "edit")
        for r in reversed(rows)
    ]
    assert kinds == ["add", "edit", "edit", "edit", "delete"]
    assert [bool(r["via_api"]) for r in reversed(rows)] == [False, False, False, True, True]
    sign_in(browser, "ada")
    history = browser.get(f"/t/{task}", headers=HTMX).text
    assert "commented" in history and "edited a comment" in history
    assert "deleted a comment" in history


# 11. Quick-add on My Tasks lands in your Inbox ----------------------------------------------


def test_quick_add_on_my_tasks_lands_in_your_inbox_assigned_to_you(db, people, browser):
    _, bo, _ = people
    sign_in(browser, "bo")
    home = browser.get("/").text
    assert 'hx-post="/inbox/tasks"' in home and "data-quick-add" in home
    added = browser.post(
        "/inbox/tasks", {"title": "Call the printer"}, htmx=True, headers=on_list("/")
    )
    assert added.status_code == 200 and "Call the printer" in added.text
    (row,) = tasks.mine(db.read, bo.id)
    task = tasks.get(db.read, row["id"])
    assert task["assignee_id"] == bo.id
    homes = db.read.execute("SELECT project_id FROM task_home WHERE task_id = ?", (task["id"],))
    assert [h[0] for h in homes] == [projects.inbox_of(db.read, bo.id)]
    logged = {r["field"] for r in activity.of_task(db.read, bo.id, task["id"])}
    assert {"created", "assignee_id"} <= logged
    assert browser.post("/inbox/tasks", {"title": "  "}, htmx=True).status_code == 400


# 12. Slow disk work stays outside the write lock --------------------------------------------


def test_file_work_runs_outside_the_write_lock(client, db, people, browser, monkeypatch):
    ada, _, _ = people
    club = make_project(db, ada, "Garden club")
    task = make_task(db, ada, club, "Posters")
    held: list[str] = []

    def watch(name, real):
        def wrapper(*args, **kwargs):
            if db._write_lock.locked():
                held.append(name)
            return real(*args, **kwargs)

        return wrapper

    for name in ("keep", "stored", "clear_partials", "read_head"):
        monkeypatch.setattr(Store, name, watch(name, getattr(Store, name)))
    monkeypatch.setattr(files, "_fsync_dir", watch("fsync", files._fsync_dir))

    sign_in(browser, "ada")
    sent = browser.post(
        f"/t/{task}/attachments",
        files={"file": ("poster.png", b"\x89PNG\r\n\x1a\n" + b"x" * 64, "image/png")},
        htmx=True,
        headers={"hx-current-url": f"{ORIGIN}/t/{task}"},
    )
    assert sent.status_code == 200, sent.text
    store = Store(client.app.state.config.files)
    stray = asyncio.run(_receive(store, b"nobody names these bytes"))
    store.keep(stray)
    assert held == []  # the upload wrote, fsync'd and renamed before taking the lock
    attachments.upkeep(db, store, at=datetime.now(UTC) + timedelta(days=40))
    attachments.upkeep(db, store, at=datetime.now(UTC) + timedelta(days=80))
    assert not store.has(stray.sha256)  # swept, in two passes
    assert held == []


async def _receive(store: Store, data: bytes):
    async def chunks():
        yield data

    return await store.receive(chunks(), cap=2**20)


# 13. One argument order for can_edit --------------------------------------------------------


def test_can_edit_takes_its_arguments_in_one_order():
    rule = list(inspect.signature(editing.can_edit).parameters)
    template = list(inspect.signature(http.can_edit).parameters)
    assert rule == ["conn", "user", "target", "action"]
    assert template == ["context", "target", "action"]


# 14. A theme of one's own -------------------------------------------------------------------


def test_the_theme_saves_and_is_written_on_the_page(db, people, browser):
    _, bo, _ = people
    sign_in(browser, "bo")
    settings_page = browser.get("/settings").text
    assert 'hx-post="/settings/theme"' in settings_page
    assert re.search(r'value="system"\s+checked', settings_page)
    assert '<html lang="en">' in browser.get("/").text  # System: the device decides

    saved = browser.post("/settings/theme", {"theme": "dark"}, htmx=True)
    assert saved.status_code == 200 and re.search(r'value="dark"\s+checked', saved.text)
    assert json.loads(saved.headers["hx-trigger"]) == {"cairn:theme": "dark"}
    assert users.get(db.read, bo.id).theme == "dark"
    page = browser.get("/").text
    assert '<html lang="en" data-theme="dark">' in page
    assert '<meta name="color-scheme" content="dark"' in page
    assert re.findall(r'<meta name="theme-color" content="([^"]+)"', page) == ["#161618"]

    browser.post("/settings/theme", {"theme": "light"}, htmx=True)
    assert '<html lang="en" data-theme="light">' in browser.get("/settings").text
    assert browser.post("/settings/theme", {"theme": "neon"}, htmx=True).status_code == 400
    assert users.get(db.read, bo.id).theme == "light"
    browser.post("/settings/theme", {"theme": "system"}, htmx=True)
    assert "data-theme" not in browser.get("/").text.split("<head>")[0]
    # Signed out, the device decides.
    assert "data-theme" not in browser.get("/login").text.split("<head>")[0]


def test_the_dark_tokens_follow_the_device_or_the_choice(client):
    css = client.get("/static/css/cairn.css").text
    assert re.search(
        r'@media \(prefers-color-scheme: dark\) \{\s*:root:not\(\[data-theme="light"\]\)'
        r" \{ color-scheme: dark; \}",
        css,
    )
    assert ':root[data-theme="dark"] { color-scheme: dark; }' in css
    assert "--bg: light-dark(#f6f5f3, #161618);" in css
    # One source: no second block of dark values.
    assert css.count("#161618") == 1


def test_the_theme_column_is_constrained(db, people):
    import sqlite3

    with pytest.raises(sqlite3.IntegrityError), db.write() as conn:
        conn.execute("UPDATE user SET theme = 'neon' WHERE id = ?", (people[0].id,))
