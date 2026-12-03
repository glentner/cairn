"""Slice 3: projects, sections and tasks in the list view, the detail pane, and visibility."""

from __future__ import annotations

import json
import re
from itertools import pairwise

import pytest

from cairn.auth import passwords
from cairn.db import positions, projects, sections, tasks, users, visibility
from tests.conftest import Browser

PASSWORD = "a long enough passphrase"
HTMX = {"hx-request": "true"}


ORIGIN = "http://127.0.0.1:8000"


def on_list(url: str, pane: str | None = None) -> dict[str, str]:
    """The headers of a request from a page showing the list at `url`, and a pane at `pane`:
    the list's own URL (`data-list-url`, which cairn.js adds) and the page's (htmx's)."""
    return {"cairn-list": url, **({"hx-current-url": ORIGIN + pane} if pane else {})}


@pytest.fixture
def db(client):
    return client.app.state.db


@pytest.fixture
def people(db):
    """Two people: Ada and Bo, each with an Inbox."""
    hashed = passwords.hash_password(PASSWORD)
    with db.write() as conn:
        ada = users.create(
            conn,
            username="ada",
            display_name="Ada Example",
            email="ada@example.org",
            password_hash=hashed,
            is_admin=True,
        )
        bo = users.create(
            conn,
            username="bo",
            display_name="Bo Example",
            email="bo@example.org",
            password_hash=hashed,
        )
    return users.get(db.read, ada), users.get(db.read, bo)


def sign_in(browser: Browser, username: str) -> None:
    browser.client.cookies.clear()
    assert browser.sign_in(username, PASSWORD).status_code in (302, 303)


def make_project(db, owner, name, visibility="public", colour="mint") -> int:
    with db.write() as conn:
        return projects.create(
            conn, name=name, owner_id=owner.id, visibility=visibility, colour=colour
        )


def make_editor(db, project_id: int, user=None, *, team: int | None = None) -> None:
    """List a person, or a team, as a project's editor (B19), as its settings would."""
    with db.write() as conn:
        projects.add_editor(
            conn,
            project_id,
            added_by=projects.get(conn, project_id)["owner_id"],
            user_id=user.id if user else None,
            team_id=team,
        )


def make_task(db, owner, project_id, title, section_id=None) -> int:
    with db.write() as conn:
        return tasks.create(
            conn, title=title, created_by=owner.id, project_id=project_id, section_id=section_id
        )


def oob(text: str, element_id: str, swap: str = "true") -> bool:
    """Whether a response carries `element_id` as an out-of-band swap."""
    return re.search(rf'id="{element_id}"[^>]*hx-swap-oob="{swap}"', text) is not None


def titles(db, project_id, *, completed=False) -> list[str]:
    return [r["title"] for r in tasks.for_project(db.read, project_id, completed=completed)]


# Visibility --------------------------------------------------------------------------------


def test_a_private_project_and_its_tasks_are_404_to_others(db, people, browser):
    ada, _ = people
    secret = make_project(db, ada, "Surprise party", visibility="private")
    with db.write() as conn:
        section = sections.create(conn, secret, "Venue")
    task = make_task(db, ada, secret, "Book the hall", section)

    sign_in(browser, "ada")
    assert browser.get(f"/p/{secret}").status_code == 200
    assert browser.get(f"/t/{task}").status_code == 200

    sign_in(browser, "bo")
    assert "Surprise party" not in browser.get("/").text  # not in Bo's sidebar
    for url in (f"/p/{secret}", f"/t/{task}", f"/p/{secret}/edit", f"/t/{task}/notes"):
        response = browser.get(url)
        assert response.status_code == 404, url
        assert "Surprise party" not in response.text and "Book the hall" not in response.text
    writes = {
        f"/p/{secret}/tasks": {"title": "Sneak in"},
        f"/t/{task}": {"title": "Renamed"},
        f"/t/{task}/complete": {"done": "1"},
        f"/t/{task}/trash": {},
        f"/t/{task}/move": {"project": str(secret), "section": ""},
        f"/t/{task}/subtasks": {"title": "Peek"},
        f"/s/{section}": {"name": "Peeked"},
        f"/s/{section}/delete": {},
        f"/p/{secret}/archive": {},
    }
    for url, data in writes.items():
        assert browser.post(url, data, htmx=True).status_code == 404, url
    assert tasks.get(db.read, task)["title"] == "Book the hall"
    assert tasks.get(db.read, task)["completed_at"] is None
    assert browser.get("/p/99999").status_code == 404  # missing looks the same as hidden


def test_a_task_shows_no_chip_for_a_home_the_viewer_cannot_see(db, people, browser):
    ada, bo = people
    club = make_project(db, ada, "Garden club", visibility="public", colour="sage")
    plans = make_project(db, ada, "Secret plans", visibility="private", colour="rose")
    task = make_task(db, ada, club, "Plant the bulbs")
    with db.write() as conn:
        tasks.add_home(conn, task, plans)

    assert visibility.can_see_task(db.read, bo.id, task)
    assert [h["name"] for h in visibility.visible_homes(db.read, bo.id, task)] == ["Garden club"]

    sign_in(browser, "bo")
    for headers in ({}, HTMX):
        pane = browser.get(f"/t/{task}", headers=headers)
        assert pane.status_code == 200
        assert "Garden club" in pane.text and "Secret plans" not in pane.text

    sign_in(browser, "ada")
    pane = browser.get(f"/t/{task}", headers=HTMX)
    assert "Garden club" in pane.text and "Secret plans" in pane.text


def test_a_task_only_in_a_private_project_is_hidden(db, people):
    ada, bo = people
    plans = make_project(db, ada, "Secret plans", visibility="private")
    task = make_task(db, ada, plans, "Quiet thing")
    assert visibility.can_see_task(db.read, ada.id, task)
    assert not visibility.can_see_task(db.read, bo.id, task)
    assert not visibility.can_see_project(db.read, bo.id, plans)


def test_only_the_owner_changes_visibility(db, people, browser):
    ada, bo = people
    club = make_project(db, ada, "Garden club", visibility="public")
    make_editor(db, club, bo)
    sign_in(browser, "bo")
    # An editor renames and restyles, but making it private is the owner's alone (B19).
    form = {"name": "Garden club!", "colour": "teal", "visibility": "private"}
    refused = browser.post(f"/p/{club}", form, htmx=True)
    assert refused.status_code == 403
    assert refused.text == "Only the project's owner can make it public or private."
    assert projects.get(db.read, club)["name"] == "Garden club"
    form["visibility"] = "public"
    response = browser.post(f"/p/{club}", form, htmx=True)
    assert response.headers["hx-redirect"] == f"/p/{club}"
    project = projects.get(db.read, club)
    assert project["name"] == "Garden club!" and project["colour"] == "teal"
    assert project["visibility"] == "public"
    dialog = browser.get(f"/p/{club}/edit", headers=HTMX).text
    assert 'name="visibility"' not in dialog  # the owner's choice isn't offered to him


# Rendering: whole page on a direct load, fragments for htmx ---------------------------------


def test_project_view_whole_and_fragment(db, people, browser):
    sign_in(browser, "ada")
    created = browser.post(
        "/projects",
        {"name": "Book fair", "icon": "📚", "colour": "lilac", "visibility": "public"},
        htmx=True,
    )
    project_id = int(created.headers["hx-redirect"].rsplit("/", 1)[1])
    make_task(db, people[0], project_id, "Find tables")

    whole = browser.get(f"/p/{project_id}")
    assert whole.status_code == 200
    assert 'class="sidebar"' in whole.text and "Book fair" in whole.text
    assert "Find tables" in whole.text and "Public projects" in whole.text
    assert f'id="nav-project-{project_id}" ' in whole.text

    part = browser.get(f"/p/{project_id}", headers=HTMX)
    assert part.status_code == 200
    assert 'class="sidebar"' not in part.text and "<html" not in part.text
    assert "<title>Book fair · Cairn</title>" in part.text
    assert 'id="pane" aria-label="Task detail" hx-swap-oob="true"></aside>' in part.text  # closed
    assert "Find tables" in part.text


def test_task_view_whole_and_fragment(db, people, browser):
    ada, _ = people
    club = make_project(db, ada, "Garden club")
    task = make_task(db, ada, club, "Water the roses")
    sign_in(browser, "ada")

    pane = browser.get(f"/t/{task}", headers=HTMX)
    assert pane.status_code == 200
    assert 'class="detail' in pane.text and 'class="sidebar"' not in pane.text
    assert "data-close-pane" in pane.text and f'hx-push-url="/p/{club}"' in pane.text
    assert 'class="list"' not in pane.text

    whole = browser.get(f"/t/{task}")
    assert whole.status_code == 200
    assert 'class="sidebar"' in whole.text and 'class="list"' in whole.text
    assert re.search(rf'class="task-row[^"]*is-open[^"]*"\s+id="task-{task}"', whole.text)
    assert 'class="detail' in whole.text
    assert 'aria-current="page">' in whole.text.split(f'id="nav-project-{club}"')[1][:200]


def test_home_is_my_tasks(db, people, browser):
    sign_in(browser, "ada")
    home = browser.get("/")
    assert home.status_code == 200 and "<h1>My Tasks</h1>" in home.text
    assert 'data-nav-here="/"' in home.text
    assert "Inbox" in home.text  # in the sidebar, first of the private projects


# Tasks: create, edit, complete, reorder, trash -------------------------------------------


def test_add_edit_and_complete_through_the_routes(db, people, browser):
    ada, bo = people
    club = make_project(db, ada, "Garden club")
    sign_in(browser, "ada")

    added = browser.post(
        f"/p/{club}/tasks", {"title": "  Rake   leaves ", "section": ""}, htmx=True
    )
    assert added.status_code == 200
    task = int(re.search(r'id="task-(\d+)"', added.text)[1])
    assert tasks.get(db.read, task)["title"] == "Rake leaves"
    assert browser.post(f"/p/{club}/tasks", {"title": "   "}, htmx=True).status_code == 400

    edited = browser.post(
        f"/t/{task}",
        {
            "from": "pane",
            "p": str(club),  # the list beside the pane, as the pane sends it
            "assignee_id": str(bo.id),
            "due_date": "2030-05-01",
            "due_time": "09:30",
        },
        htmx=True,
        headers=on_list(f"/p/{club}", f"/t/{task}"),
    )
    assert edited.status_code == 200
    assert f'id="task-{task}"' in edited.text  # the list, redrawn beside the pane
    stored = tasks.get(db.read, task)
    assert (stored["assignee_id"], stored["due_date"], stored["due_time"]) == (
        bo.id,
        "2030-05-01",
        "09:30",
    )
    browser.post(f"/t/{task}", {"from": "pane", "due_date": ""}, htmx=True)
    assert tasks.get(db.read, task)["due_time"] is None  # no time without a date
    assert browser.post(f"/t/{task}", {"due_date": "someday"}, htmx=True).status_code == 400

    done = browser.post(
        f"/t/{task}/complete", {"done": "1"}, htmx=True, headers=on_list(f"/p/{club}", f"/t/{task}")
    )
    assert "is-checked just-done" in done.text  # the pane's button
    assert tasks.get(db.read, task)["completed_at"] is not None
    assert titles(db, club) == []
    assert titles(db, club, completed=True) == ["Rake leaves"]
    assert "Rake leaves" in browser.get(f"/p/{club}?completed=1").text

    browser.post(f"/t/{task}/complete", {"done": "0", "from": "pane"}, htmx=True)
    assert titles(db, club) == ["Rake leaves"]


def test_reorder_within_and_between_sections(db, people, browser):
    ada, _ = people
    club = make_project(db, ada, "Garden club")
    with db.write() as conn:
        spring = sections.create(conn, club, "Spring")
        autumn = sections.create(conn, club, "Autumn")
    a, b, c = (make_task(db, ada, club, t, spring) for t in ("Sow", "Weed", "Prune"))
    sign_in(browser, "ada")

    def move(task, section, above="", below=""):
        data = {"project": str(club), "section": str(section), "above": above, "below": below}
        response = browser.post(f"/t/{task}/move", {k: str(v) for k, v in data.items()})
        assert response.status_code == 204

    move(c, spring, above=a, below=b)
    assert titles(db, club) == ["Sow", "Prune", "Weed"]
    move(a, autumn)
    rows = tasks.for_project(db.read, club)
    assert [(r["title"], r["section_id"]) for r in rows] == [
        ("Prune", spring),
        ("Weed", spring),
        ("Sow", autumn),
    ]
    move(b, "", below="")  # to "no section", which comes first
    assert titles(db, club)[0] == "Weed"

    # Sections reorder too, and the list follows the new order.
    browser.post(f"/s/{autumn}/move", {"above": "", "below": str(spring)})
    assert [s["name"] for s in sections.of_project(db.read, club)] == ["Autumn", "Spring"]


def test_positions_renumber_when_crowded(db, people):
    ada, _ = people
    club = make_project(db, ada, "Garden club")
    a, b, x, y = (make_task(db, ada, club, t) for t in "ABXY")
    # Drop X and Y in turn just below A, each time above the last one dropped: every drop
    # halves the gap, so the section must renumber itself along the way.
    with db.write() as conn:
        below = b
        for i in range(60):
            mover = (x, y)[i % 2]
            tasks.move(conn, mover, project_id=club, section_id=None, above=a, below=below)
            below = mover
    assert titles(db, club) == ["A", "Y", "X", "B"]
    places = [r["position"] for r in tasks.for_project(db.read, club)]
    assert all(hi > lo for lo, hi in pairwise(places))  # 60 halvings would have collided
    assert positions.between(None, None) == 1.0
    assert positions.between(1.0, 2.0) == 1.5
    assert positions.crowded(1.0, 1.0 + 1e-12)


def test_trash_and_restore(db, people, browser):
    ada, _ = people
    club = make_project(db, ada, "Garden club")
    task = make_task(db, ada, club, "Old idea")
    sign_in(browser, "ada")

    trashed = browser.post(f"/t/{task}/trash", {"p": str(club)}, htmx=True)
    assert "in the trash" in trashed.text
    assert f'hx-swap-oob="delete:#branch-{task},#task-{task}"' in trashed.text  # its branch goes
    assert titles(db, club) == []
    assert browser.get(f"/t/{task}").status_code == 200  # still openable, to restore it

    browser.post(f"/t/{task}/restore", {}, htmx=True)
    assert titles(db, club) == ["Old idea"]


def test_subtasks_live_in_the_pane(db, people, browser):
    ada, bo = people
    club = make_project(db, ada, "Garden club")
    parent = make_task(db, ada, club, "Spring fair")
    sign_in(browser, "ada")

    beside = {"p": str(club)}  # the list beside the pane, as the pane sends it
    added = browser.post(f"/t/{parent}/subtasks", {**beside, "title": "Bake scones"}, htmx=True)
    sub = int(re.search(r'id="subtask-(\d+)"', added.text)[1])
    assert oob(added.text, f"branch-{parent}")  # its first: the parent's branch, with a chevron
    assert titles(db, club) == ["Spring fair"]  # subtasks stay out of the list's top level
    assert visibility.can_see_task(db.read, bo.id, sub)  # they share the parent's homes

    done = browser.post(
        f"/t/{sub}/complete",
        {"done": "1"},
        htmx=True,
        headers=on_list(f"/p/{club}", f"/t/{parent}"),
    )
    assert re.search(rf'id="subtask-{sub}"[^>]*>\s*<button class="tick is-checked', done.text)
    assert "1/1" in done.text  # the parent's row, redrawn with the page
    assert "Spring fair" in browser.get(f"/t/{sub}", headers=HTMX).text  # back to the parent


def test_deleting_a_section_keeps_its_tasks(db, people, browser):
    ada, _ = people
    club = make_project(db, ada, "Garden club")
    loose = make_task(db, ada, club, "Loose")
    with db.write() as conn:
        section = sections.create(conn, club, "Spring")
    inside = make_task(db, ada, club, "Inside", section)
    sign_in(browser, "ada")

    assert browser.post(f"/s/{section}", {"name": "Early spring"}).status_code == 204
    assert sections.get(db.read, section)["name"] == "Early spring"
    response = browser.post(f"/s/{section}/delete", {}, htmx=True)
    assert response.status_code == 200 and "Inside" in response.text
    assert sections.get(db.read, section) is None
    homes = {r["title"]: r["section_id"] for r in tasks.for_project(db.read, club)}
    assert homes == {"Loose": None, "Inside": None}
    assert titles(db, club) == ["Loose", "Inside"]
    assert loose and inside


def test_notes_render_markdown_and_edit_in_place(db, people, browser):
    ada, _ = people
    club = make_project(db, ada, "Garden club")
    task = make_task(db, ada, club, "Notes")
    sign_in(browser, "ada")
    editor = browser.get(f"/t/{task}/notes?edit=1", headers=HTMX)
    assert "<textarea" in editor.text
    saved = browser.post(f"/t/{task}/notes", {"notes": "**Bring** <b>gloves</b>"}, htmx=True)
    assert "<strong>Bring</strong>" in saved.text and "<b>" not in saved.text


def test_archive_hides_from_the_sidebar(db, people, browser):
    ada, _ = people
    club = make_project(db, ada, "Garden club")
    sign_in(browser, "ada")
    assert browser.post(f"/p/{club}/archive", {}, htmx=True).headers["hx-redirect"] == "/"
    assert "Garden club" not in browser.get("/").text
    assert "archived" in browser.get(f"/p/{club}").text
    inbox = projects.inbox_of(db.read, ada.id)
    browser.post(f"/p/{inbox}/archive", {}, htmx=True)
    assert projects.get(db.read, inbox)["archived_at"] is None  # the Inbox stays


# The list view uses its indexes -------------------------------------------------------------


def plan(conn, sql: str, params) -> list[str]:
    return [row["detail"] for row in conn.execute("EXPLAIN QUERY PLAN " + sql, params)]


def test_list_view_query_uses_indexes(db, people):
    ada, _ = people
    club = make_project(db, ada, "Garden club")
    with db.write() as conn:
        section = sections.create(conn, club, "Spring")
        for i in range(50):
            tasks.create(conn, title=f"Task {i}", created_by=ada.id, project_id=club,
                         section_id=section if i % 2 else None)  # fmt: skip
        conn.execute("ANALYZE")

    steps = plan(db.read, tasks.LIST_QUERY, {"project": club, "completed": 0})
    scans = [s for s in steps if s.startswith("SCAN")]
    assert not scans, f"full scan in the list query: {steps}"
    assert any("task_home_project" in s for s in steps), steps
    assert not any("TEMP B-TREE" in s for s in steps), f"the list query sorts: {steps}"

    check = f"SELECT 1 FROM task t WHERE t.id = :task AND {visibility.TASK_VISIBLE}"
    steps = plan(db.read, check, {"task": 1, "me": ada.id})
    assert not [s for s in steps if s.startswith("SCAN")], steps


def test_the_subtask_walk_uses_indexes(db, people):
    """The walk under a list's open rows is index searches only, with the planner's statistics
    and without: no scan of a table under any alias (its own queue, `kid`, and `json_each`
    are not tables), the parent index used, and no sort. Written as a join to `kid`, the
    rows' lookup scanned `task` once statistics were there."""
    ada, bo = people
    club, other = make_project(db, ada, "Garden club"), make_project(db, ada, "Orchard")
    with db.write() as conn:
        parents = []
        for i in range(50):
            parent = tasks.create(conn, title=f"Task {i}", created_by=ada.id, project_id=club)
            middle = tasks.create(conn, title=f"Step {i}", created_by=ada.id, parent_id=parent)
            leaf = tasks.create(conn, title=f"Leaf {i}", created_by=ada.id, parent_id=middle)
            tasks.update(conn, leaf, {"assignee_id": (ada, bo)[i % 2].id})
            parents += [parent, middle]
            noise = tasks.create(conn, title=f"Noise {i}", created_by=ada.id, project_id=other)
            tasks.create(conn, title=f"Under {i}", created_by=ada.id, parent_id=noise)
        conn.execute("ANALYZE")
        params = {
            "project": club,
            "roots": json.dumps(parents[::2]),
            "expanded": json.dumps(parents),
            "completed": 0,
        }
        planned = {"with statistics": plan(conn, tasks.BENEATH, params)}
    planned["without"] = plan(db.read, tasks.BENEATH, params)  # opened before ANALYZE

    for how, steps in planned.items():
        allowed = re.compile(r"SCAN (kid|json_each)\b")
        scans = [s for s in steps if s.startswith("SCAN") and not allowed.match(s)]
        assert not scans, f"full scan in the subtask walk, {how}: {steps}"
        assert any("task_parent" in s for s in steps), steps
        assert any(s.startswith("SEARCH t USING INTEGER PRIMARY KEY") for s in steps), steps
        assert not any("TEMP B-TREE" in s for s in steps), f"the walk sorts, {how}: {steps}"
