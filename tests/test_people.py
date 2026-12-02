"""A person's page: who they are, their teams, and their open tasks the viewer can see."""

from __future__ import annotations

import re

import pytest

from cairn.db import editing, tasks, users
from cairn.db.editing import Action
from tests import test_teams
from tests.test_projects import HTMX, make_project, make_task, sign_in
from tests.test_row_html import matrix
from tests.test_teams import make_team, plan


@pytest.fixture
def db(client):
    return client.app.state.db


@pytest.fixture
def people(db):
    """Ada (an admin), Bo and Cy, as in test_teams."""
    return test_teams.people.__wrapped__(db)


def assign(db, task: int, person, **changes) -> int:
    with db.write() as conn:
        tasks.update(conn, task, {"assignee_id": person.id, **changes})
    return task


def row_titles(html: str) -> list[str]:
    """The rows' titles, in the order the page draws them (a field for an editor, else text)."""
    found = re.findall(
        r'class="task-row__title[^"]*"(?: name="title" value="([^"]*)"|>([^<]*)<)', html
    )
    return [field or text for field, text in found]


def test_a_person_page_shows_who_they_are_and_their_teams(db, people, browser):
    ada, bo, _ = people
    crew = make_team(db, "Garden crew", bo, colour="sage")
    club = make_team(db, "Book club", bo)
    make_team(db, "Chess club", ada)
    sign_in(browser, "ada")
    page = browser.get(f"/people/{bo.id}").text
    assert "<h1>Bo Example</h1>" in page and '<p class="mine__lede muted">bo · ' in page
    main = page.split('id="view"', 1)[1]
    assert f'href="/teams/{crew}"' in main and f'href="/teams/{club}"' in main
    assert main.index("Book club") < main.index("Garden crew")  # by name
    assert "Chess club" not in main
    assert "Not on a team." in browser.get(f"/people/{people[2].id}", headers=HTMX).text


def test_it_lists_their_open_visible_tasks_soonest_first(db, people, browser):
    ada, bo, cy = people
    garden = make_project(db, ada, "Garden club")
    hidden = make_project(db, ada, "Ada's notes", visibility="private")
    crew = make_team(db, "Garden crew", bo)
    later = assign(db, make_task(db, ada, garden, "Water the roses"), bo, due_date="2026-07-02")
    undated = assign(db, make_task(db, ada, garden, "Sweep the paths"), bo)
    soon = assign(db, make_task(db, ada, garden, "Prune the hedge"), bo, due_date="2026-06-01")
    with db.write() as conn:
        parent = tasks.create(conn, title="Autumn jobs", created_by=ada.id, project_id=garden)
        sub = tasks.create(conn, title="Rake the leaves", created_by=ada.id, parent_id=parent)
    assign(db, sub, bo, due_date="2026-06-15")
    done = assign(db, make_task(db, ada, garden, "Plant bulbs"), bo)
    trashed = assign(db, make_task(db, ada, garden, "Old errand"), bo)
    assign(db, make_task(db, ada, hidden, "Ada's private errand"), bo)
    assign(db, make_task(db, ada, garden, "Cy's errand"), cy)
    teamed = make_task(db, ada, garden, "Crew's errand")
    with db.write() as conn:
        tasks.update(conn, teamed, {"team_id": crew})
        tasks.set_done(conn, done, True)
        tasks.trash(conn, trashed)

    sign_in(browser, "cy")
    page = browser.get(f"/people/{bo.id}", headers=HTMX).text
    assert row_titles(page) == [
        "Prune the hedge",
        "Rake the leaves",
        "Water the roses",
        "Sweep the paths",
    ]
    for absent in ("Plant bulbs", "Old errand", "private errand", "Cy&#39;s errand", "Crew&#39;s"):
        assert absent not in page
    assert "Ada&#39;s notes" not in page  # not even as a chip
    assert f'data-list-url="/people/{bo.id}"' in page and f"/t/{soon}?mine=1" in page
    assert {later, undated} <= {int(i) for i in re.findall(r'id="task-([0-9]+)"', page)}

    sign_in(browser, "ada")  # who can see the private project sees its task too
    assert "Ada&#39;s private errand" in browser.get(f"/people/{bo.id}", headers=HTMX).text


def test_rows_offer_only_the_viewers_edits(client, browser, db):
    w = matrix(db)
    asa = w.people["asa"].id
    offered = set()
    for who in ("ada", "tom", "oz"):
        sign_in(browser, who)
        page = browser.get(f"/people/{asa}", headers=HTMX).text
        shown = [int(i) for i in re.findall(r'id="task-([0-9]+)"', page)]
        assert shown, who
        for task in shown:
            row = page.split(f'id="task-{task}"', 1)[1].split('id="task-', 1)[0]
            may = editing.can_edit(db.read, w.people[who], task, Action.TASK)
            assert ('role="checkbox"' in row) is may, (who, task)
            assert ("tick--still" in row) is not may, (who, task)
            offered.add(may)
    assert offered == {True, False}


def test_the_email_shows_to_an_admin_only(db, people, browser):
    _, bo, _ = people
    sign_in(browser, "ada")
    assert "bo@example.org" in browser.get(f"/people/{bo.id}", headers=HTMX).text
    sign_in(browser, "cy")
    assert "@example.org" not in browser.get(f"/people/{bo.id}").text.split('id="view"', 1)[1]


def test_a_missing_or_disabled_person_is_404_to_anyone(db, people, browser):
    _, bo, cy = people
    with db.write() as conn:
        users.set_disabled(conn, cy.id, True)
    for who in ("ada", "bo"):
        sign_in(browser, who)
        assert browser.get(f"/people/{cy.id}").status_code == 404, who
        assert browser.get("/people/9999").status_code == 404, who
        assert browser.get(f"/people/{bo.id}").status_code == 200, who


def test_it_loads_by_itself_and_as_a_swap(db, people, browser):
    ada, bo, _ = people
    garden = make_project(db, ada, "Garden club")
    assign(db, make_task(db, ada, garden, "Water the roses"), bo)
    sign_in(browser, "ada")
    whole = browser.get(f"/people/{bo.id}")
    assert whole.status_code == 200
    assert 'class="sidebar"' in whole.text and "<title>Bo Example · Cairn</title>" in whole.text
    assert "Water the roses" in whole.text
    swap = browser.get(f"/people/{bo.id}", headers=HTMX)
    assert 'class="sidebar"' not in swap.text and "Water the roses" in swap.text
    browser.client.cookies.clear()
    gone = browser.get(f"/people/{bo.id}", follow_redirects=False)
    assert gone.status_code in (302, 303) and "/login" in gone.headers["location"]


def test_the_read_uses_the_open_assignee_index(db, people):
    ada, bo, cy = people
    clubs = [make_project(db, ada, f"Club {i}") for i in range(4)]
    with db.write() as conn:
        for i in range(200):
            task = tasks.create(conn, title=f"Task {i}", created_by=ada.id, project_id=clubs[i % 4])
            tasks.update(conn, task, {"assignee_id": (ada, bo, cy)[i % 3].id})
        conn.execute("ANALYZE")
    steps = plan(db.read, tasks.ASSIGNED_TASKS, {"person": bo.id, "me": cy.id})
    assert not [s for s in steps if re.match(r"SCAN (t|pt|task)\b", s)], steps
    assert any(re.search(r"SEARCH t USING .*INDEX task_assignee", s) for s in steps), steps
    assert len(tasks.for_assignee(db.read, cy.id, bo.id)) == 67
