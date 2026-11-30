"""Slice 8a: the identity (B17), team pages, the soft confirm, and small fixes."""

from __future__ import annotations

import re
import struct

import pytest

from cairn.auth import limits
from cairn.db import sections, tasks
from tests import test_teams
from tests.test_projects import HTMX, make_project, make_task, sign_in
from tests.test_teams import make_team, plan


@pytest.fixture
def db(client):
    return client.app.state.db


@pytest.fixture
def people(db):
    """Ada (an admin), Bo and Cy, as in test_teams."""
    return test_teams.people.__wrapped__(db)


# The team page (B9) and the sidebar's Teams --------------------------------------------------


def test_a_team_page_lists_members_and_the_open_tasks_you_can_see(db, people, browser):
    ada, bo, cy = people
    club = make_project(db, ada, "Garden club")
    hidden = make_project(db, ada, "Ada's notes", visibility="private")
    crew = make_team(db, "Garden crew", bo, cy, colour="sage")
    make_team(db, "Book club", ada)

    def owned(project, title):
        task = make_task(db, ada, project, title)
        with db.write() as conn:
            tasks.update(conn, task, {"team_id": str(crew)})
        return task

    owned(club, "Water the roses")
    done = owned(club, "Plant bulbs")
    trashed = owned(club, "Old errand")
    owned(hidden, "Ada's private errand")
    make_task(db, ada, club, "Nobody's task")
    with db.write() as conn:
        tasks.set_done(conn, done, True)
        tasks.trash(conn, trashed)

    sign_in(browser, "bo")
    whole = browser.get(f"/teams/{crew}")
    assert whole.status_code == 200
    page = whole.text
    assert "<h1>Garden crew</h1>" in page
    assert "Bo Example" in page and "Cy Example" in page
    assert "Water the roses" in page
    for absent in ("Plant bulbs", "Old errand", "Ada&#39;s private errand", "Nobody&#39;s task"):
        assert absent not in page
    assert "Ada&#39;s notes" not in page  # not even as a chip
    assert 'data-list-url="/teams/' in page and "?mine=1" in page  # rows as in My Tasks

    # The sidebar lists the teams you're on, and only those; the page is highlighted there.
    sidebar = page.split('id="sidebar"', 1)[1].split("</nav>", 1)[0]
    assert f'href="/teams/{crew}"' in sidebar and "Book club" not in sidebar
    assert re.search(rf'data-nav="/teams/{crew}"\s+aria-current="page"', sidebar)

    fragment = browser.get(f"/teams/{crew}", headers=HTMX)
    assert 'class="sidebar"' not in fragment.text and "Water the roses" in fragment.text


def test_a_team_page_is_open_to_anyone_signed_in_and_404_when_missing(db, people, browser):
    _, bo, _ = people
    crew = make_team(db, "Garden crew", bo)
    sign_in(browser, "ada")  # not on the team, still may look
    page = browser.get(f"/teams/{crew}").text
    assert "<h1>Garden crew</h1>" in page and "All clear" in page  # the empty state
    assert browser.get("/teams/9999").status_code == 404
    browser.client.cookies.clear()
    assert browser.get(f"/teams/{crew}", follow_redirects=False).status_code in (302, 303)


def test_a_team_page_query_uses_indexes(db, people):
    ada, bo, _ = people
    clubs = [make_project(db, ada, f"Club {i}") for i in range(4)]
    crews = [make_team(db, f"Crew {i}", bo) for i in range(3)]
    with db.write() as conn:
        for i in range(200):
            task = tasks.create(conn, title=f"Task {i}", created_by=ada.id, project_id=clubs[i % 4])
            tasks.update(conn, task, {"team_id": str(crews[i % 3])})
        conn.execute("ANALYZE")
    steps = plan(db.read, tasks.TEAM_TASKS, {"team": crews[0], "me": bo.id})
    assert not [s for s in steps if re.match(r"SCAN (t|pt|task)\b", s)], steps
    assert any(re.search(r"SEARCH t USING .*INDEX task_team", s) for s in steps), steps
    assert len(tasks.for_team(db.read, bo.id, crews[0])) == 67


# Closing the pane keeps "show completed"; the soft confirm ----------------------------------


def test_lists_name_their_own_url_for_the_pane_to_close_to(db, people, browser):
    ada, _, _ = people
    club = make_project(db, ada, "Garden club")
    sign_in(browser, "ada")
    assert f'data-list-url="/p/{club}"' in browser.get(f"/p/{club}").text
    assert f'data-list-url="/p/{club}?completed=1"' in browser.get(f"/p/{club}?completed=1").text
    assert 'data-list-url="/?completed=1"' in browser.get("/?completed=1").text


def test_section_delete_asks_in_the_soft_dialog(db, people, browser):
    ada, _, _ = people
    club = make_project(db, ada, "Garden club")
    with db.write() as conn:
        bed = sections.create(conn, club, "Beds")
    make_task(db, ada, club, "Weed", section_id=bed)
    sign_in(browser, "ada")
    page = browser.get(f"/p/{club}").text
    assert '<dialog class="dialog dialog--confirm" id="confirm"' in page
    button = re.search(r'<button class="icon-btn section__delete".*?</button>', page, re.S)[0]
    assert "hx-confirm=" in button and 'data-confirm-label="Delete section"' in button
    # The route itself is unchanged: it deletes, and the tasks move to the top.
    browser.post(f"/s/{bed}/delete", htmx=True)
    assert sections.get(db.read, bed) is None
    assert tasks.for_project(db.read, club)[0]["section_id"] is None


# Small server fixes ---------------------------------------------------------------------------


def test_the_rate_limit_forgets_keys_whose_attempts_aged_out(monkeypatch):
    clock = [1000.0]
    monkeypatch.setattr(limits.time, "monotonic", lambda: clock[0])
    limit = limits.RateLimit(attempts=2, seconds=60)
    for n in range(50):
        assert limit.allow(f"203.0.113.{n}")
    assert len(limit) == 50
    assert limit.allow("198.51.100.7") and limit.allow("198.51.100.7")
    assert not limit.allow("198.51.100.7")  # still limited within the window
    clock[0] += 61
    assert limit.allow("192.0.2.1")  # the next attempt sweeps the stale keys away
    assert len(limit) == 1
    assert limit.allow("198.51.100.7")  # and a stale key starts afresh


def test_the_api_answers_a_wrong_method_in_its_own_shape(client):
    response = client.get("/api/v1/auth/token")
    assert response.status_code == 405
    assert response.json() == {"error": "method not allowed"}
    assert "POST" in response.headers["allow"]
    page = client.put("/login")
    assert page.status_code == 405 and page.headers["content-type"].startswith("text/plain")


# The identity (B17) ------------------------------------------------------------------------------


def png_size(data: bytes) -> tuple[int, int]:
    assert data[:8] == b"\x89PNG\r\n\x1a\n"
    return struct.unpack(">II", data[16:24])


def test_the_mark_the_wordmark_and_the_icons(db, people, browser, client):
    sign_in(browser, "ada")
    page = browser.get("/").text
    head = page.split("</head>", 1)[0]
    for link in (
        '<link rel="icon" href="/static/icons/favicon.ico" sizes="32x32">',
        '<link rel="icon" href="/static/icons/favicon.svg" type="image/svg+xml">',
        '<link rel="apple-touch-icon" href="/static/icons/apple-touch-icon.png">',
    ):
        assert link in head
    brand = re.search(r'<a class="sidebar__brand".*?</a>', page, re.S)[0]
    assert '<span class="wordmark">cairn</span>' in brand
    for stone in ("base", "mid", "cap"):
        assert f'<path class="{stone}"' in brand
    assert 'id="loading"' in page and "cairn--loading" in page

    for name, size in (
        ("apple-touch-icon.png", 180),
        ("icon-192.png", 192),
        ("icon-512.png", 512),
        ("icon-maskable-512.png", 512),
        ("favicon-32.png", 32),
    ):
        response = client.get(f"/static/icons/{name}")
        assert response.status_code == 200 and png_size(response.content) == (size, size)
    assert client.get("/static/icons/favicon.ico").content[:4] == b"\x00\x00\x01\x00"
    svg = client.get("/static/icons/favicon.svg").text
    assert "prefers-color-scheme:dark" in svg and 'class="cap"' in svg
    font = client.get("/static/fonts/nunito-800.woff2")
    assert font.status_code == 200 and font.content[:4] == b"wOF2"
    assert "SIL OPEN FONT LICENSE" in client.get("/static/fonts/OFL.txt").text
    css = client.get("/static/css/cairn.css").text
    assert "font-display: swap" in css and "--font-brand" in css
    assert "fill: var(--tint-dot, var(--capstone))" in css


def test_empty_states_draw_the_cairn(db, people, browser):
    ada, _, _ = people
    club = make_project(db, ada, "Garden club", colour="sky")
    sign_in(browser, "ada")
    mine = browser.get("/").text
    assert "Nothing on your plate" in mine and 'class="cairn empty__mark"' in mine
    project = browser.get(f"/p/{club}").text
    # The empty project's stack drops in, inside the project's colour (its capstone's tint).
    assert re.search(
        r'class="project c-sky".*class="cairn cairn--cascade empty__mark"', project, re.S
    )
