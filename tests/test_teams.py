"""Slice 5: homes (B7), visibility in practice (B8), teams and My Tasks (B9), people (B10)."""

from __future__ import annotations

import re
from datetime import timedelta

import pytest

from cairn.auth import doors, passwords
from cairn.db import projects, sections, tasks, teams, users, visibility
from cairn.web.filters import today
from tests.conftest import Browser, join
from tests.test_auth import make_invite
from tests.test_projects import (
    HTMX,
    PASSWORD,
    make_editor,
    make_project,
    make_task,
    on_list,
    oob,
    sign_in,
)

ADMIN_PW = "correct horse battery"
SECOND_PW = "staple paper clip tree"


@pytest.fixture
def db(client):
    return client.app.state.db


@pytest.fixture
def people(db):
    """Three people: Ada (an admin), Bo and Cy, each with an Inbox."""
    hashed = passwords.hash_password(PASSWORD)
    made = []
    with db.write() as conn:
        for username, admin in (("ada", True), ("bo", False), ("cy", False)):
            made.append(
                users.create(
                    conn,
                    username=username,
                    display_name=f"{username.capitalize()} Example",
                    email=f"{username}@example.org",
                    password_hash=hashed,
                    is_admin=admin,
                )
            )
    return tuple(users.get(db.read, u) for u in made)


def make_team(db, name, *members, colour="lilac") -> int:
    with db.write() as conn:
        team_id = teams.create(conn, name=name, colour=colour)
        for person in members:
            teams.add_member(conn, team_id, person.id)
    return team_id


def task_rows(db) -> list[tuple]:
    return [tuple(r) for r in db.read.execute("SELECT * FROM task ORDER BY id")]


def home_ids(db, task_id) -> set[int]:
    rows = db.read.execute("SELECT project_id FROM task_home WHERE task_id = ?", (task_id,))
    return {r[0] for r in rows}


def mine_titles(db, user, *, completed=False) -> list[str]:
    return [r["title"] for r in tasks.mine(db.read, user.id, completed=completed)]


# §5 steps 2, 3, 5 and 6, end to end through the app -------------------------------------------


def test_spike_steps_2_3_5_and_6(client, settings, browser: Browser):
    db = client.app.state.db
    first = doors.make(db, settings, purpose="join", email="ada@example.org", is_admin=True)
    join(browser, first, username="ada", name="Ada Example", password=ADMIN_PW)
    door = make_invite(browser, "bo@example.org")
    browser.post("/logout")
    client.cookies.clear()
    join(browser, door, username="bo", name="Bo Example", password=SECOND_PW)
    ada = users.by_email(db.read, "ada@example.org")
    bo = users.by_email(db.read, "bo@example.org")

    def as_user(login, password):
        client.cookies.clear()
        assert browser.sign_in(login, password).status_code in (302, 303)

    # 2. The admin makes a public and a private project, sections in each, and a team.
    as_user("ada", ADMIN_PW)

    def new_project(name, visibility):
        made = browser.post(
            "/projects", {"name": name, "colour": "mint", "visibility": visibility}, htmx=True
        )
        return int(made.headers["hx-redirect"].rsplit("/", 1)[1])

    public = new_project("Conference", "public")
    private = new_project("Chairs only", "private")
    browser.post(f"/p/{public}/sections", {"name": "Program"}, htmx=True)
    browser.post(f"/p/{private}/sections", {"name": "Budget"}, htmx=True)
    (program,) = sections.of_project(db.read, public)
    (budget,) = sections.of_project(db.read, private)

    made = browser.post(
        "/admin/teams", {"name": "Program committee", "colour": "lilac", "description": ""}
    )
    assert made.status_code == 200 and "Program committee" in made.text
    (team,) = teams.everything(db.read)
    assert team["slug"] == "program-committee"
    browser.post(f"/admin/teams/{team['id']}/members", {"user": str(bo.id)}, htmx=True)
    assert teams.member_ids(db.read, team["id"]) == [bo.id]

    # 3. A task homed in both, owned by the team, one person involved and one interested.
    data = {"title": "Draft the call", "section": str(program["id"])}
    added = browser.post(f"/p/{public}/tasks", data, htmx=True, headers=on_list(f"/p/{public}"))
    task = int(re.search(r'id="task-(\d+)"', added.text)[1])
    beside = on_list(f"/p/{public}", f"/t/{task}")
    place = {"place": f"{private}:{budget['id']}"}
    pane = browser.post(f"/t/{task}/homes", place, htmx=True, headers=beside)
    assert pane.status_code == 200 and "Chairs only" in pane.text and "Budget" in pane.text
    browser.post(f"/t/{task}", {"team_id": str(team["id"])}, htmx=True)
    browser.post(f"/t/{task}/people", {"user": str(ada.id), "role": "involved"}, htmx=True)
    browser.post(f"/t/{task}/people", {"user": str(bo.id), "role": "interested"}, htmx=True)
    assert home_ids(db, task) == {public, private}
    assert tasks.get(db.read, task)["team_id"] == team["id"]
    assert {(p["id"], p["role"]) for p in tasks.people(db.read, task)} == {
        (ada.id, "involved"),
        (bo.id, "interested"),
    }
    listing = browser.get(f"/p/{public}").text
    assert "Program committee" in listing  # the team's pill on the row

    # 5. Bo sees the public project and the task, with only the public chip.
    as_user("bo", SECOND_PW)
    assert "Draft the call" in browser.get(f"/p/{public}").text
    for headers in ({}, HTMX):
        shown = browser.get(f"/t/{task}", headers=headers)
        assert shown.status_code == 200
        assert "Conference" in shown.text
        assert "Chairs only" not in shown.text and "Budget" not in shown.text
    home = browser.get("/")
    assert "Chairs only" not in home.text
    assert browser.get(f"/p/{private}").status_code == 404
    # The task is in Bo's My Tasks through the team, with the public chip only.
    assert "Draft the call" in home.text
    row = home.text.split(f'id="task-{task}"')[1].split('class="task-row__open"')[0]
    assert "Conference" in row and "Chairs only" not in row and "Program committee" in row

    # 6. The admin takes Bo off the team: the task leaves his My Tasks, no task row changes.
    as_user("ada", ADMIN_PW)
    before = task_rows(db)
    removed = browser.post(f"/admin/teams/{team['id']}/members/{bo.id}/remove", htmx=True)
    assert removed.status_code == 200 and "Bo Example" not in removed.text.split("<select")[0]
    assert task_rows(db) == before
    as_user("bo", SECOND_PW)
    assert "Draft the call" not in browser.get("/").text
    assert mine_titles(db, bo) == []


# Homes (B7) -----------------------------------------------------------------------------------


def test_add_and_remove_homes_from_the_pane(db, people, browser):
    ada, _, _ = people
    club = make_project(db, ada, "Garden club")
    fair = make_project(db, ada, "Spring fair", colour="rose")
    with db.write() as conn:
        stalls = sections.create(conn, fair, "Stalls")
    task = make_task(db, ada, club, "Borrow tables")
    sign_in(browser, "ada")

    beside = on_list(f"/p/{club}", f"/t/{task}")
    pane = browser.post(
        f"/t/{task}/homes", {"place": f"{fair}:{stalls}"}, htmx=True, headers=beside
    )
    assert pane.status_code == 200
    assert "Spring fair" in pane.text and "Stalls" in pane.text
    assert tasks.home(db.read, task, fair)["section_id"] == stalls
    assert "Borrow tables" in [r["title"] for r in tasks.for_project(db.read, fair)]

    # Adding it where it already is changes nothing; "<project>:" means no section.
    browser.post(f"/t/{task}/homes", {"place": f"{fair}:"}, htmx=True, headers=beside)
    assert tasks.home(db.read, task, fair)["section_id"] == stalls
    assert home_ids(db, task) == {club, fair}

    # Removing the home the list shows takes the row off the list.
    removed = browser.post(f"/t/{task}/homes/{club}/remove", htmx=True, headers=beside)
    assert removed.status_code == 200
    assert f'id="task-{task}"' not in removed.text and "Borrow tables" in removed.text
    assert home_ids(db, task) == {fair}
    assert f'hx-push-url="/p/{fair}"' in removed.text  # the pane now returns to the fair


def test_the_last_home_you_can_see_stays(db, people, browser):
    ada, _, _ = people
    club = make_project(db, ada, "Garden club")
    plans = make_project(db, ada, "Secret plans", visibility="private")
    lonely = make_task(db, ada, club, "Only here")
    shared = make_task(db, ada, club, "Here and hidden")
    with db.write() as conn:
        tasks.add_home(conn, shared, plans)
    sign_in(browser, "ada")

    beside = on_list(f"/p/{club}", f"/t/{lonely}")
    refused = browser.post(f"/t/{lonely}/homes/{club}/remove", htmx=True, headers=beside)
    assert refused.status_code == 200 and "needs at least one project" in refused.text
    assert home_ids(db, lonely) == {club}
    with db.write() as conn:
        assert not tasks.remove_home(conn, lonely, club)  # the rule holds below the route too

    # Bo, an editor of the club, sees one home of a task that has two. Removing it is refused
    # the same way, so the answer never hints at the private home, and the task never slips
    # out of his sight.
    make_editor(db, club, people[1])
    sign_in(browser, "bo")
    beside = on_list(f"/p/{club}", f"/t/{shared}")
    refused = browser.post(f"/t/{shared}/homes/{club}/remove", htmx=True, headers=beside)
    assert refused.status_code == 200 and "needs at least one project" in refused.text
    assert "Secret plans" not in refused.text
    assert home_ids(db, shared) == {club, plans}
    # A home he can't see can't be named either.
    assert browser.post(f"/t/{shared}/homes/{plans}/remove", htmx=True).status_code == 404


def test_new_homes_must_be_visible_projects_and_their_own_sections(db, people, browser):
    ada, bo, _ = people
    club = make_project(db, ada, "Garden club")
    plans = make_project(db, ada, "Secret plans", visibility="private")
    mine = make_project(db, bo, "Bo's notebook", visibility="private")
    with db.write() as conn:
        plans_section = sections.create(conn, plans, "Ideas")
    task = make_task(db, ada, club, "Plant bulbs")

    sign_in(browser, "bo")
    pane = browser.get(f"/t/{task}", headers=HTMX).text
    assert 'name="place"' not in pane  # not the club's editor: where it lives isn't his (B19)
    make_editor(db, club, bo)
    pane = browser.get(f"/t/{task}", headers=HTMX).text
    assert "Bo&#39;s notebook" in pane and "Secret plans" not in pane  # the picker
    assert browser.post(f"/t/{task}/homes", {"place": f"{plans}:"}, htmx=True).status_code == 404
    wrong_section = browser.post(f"/t/{task}/homes", {"place": f"{mine}:{plans_section}"})
    assert wrong_section.status_code == 404
    assert browser.post(f"/t/{task}/homes", {"place": ""}, htmx=True).status_code == 400
    assert home_ids(db, task) == {club}

    sign_in(browser, "ada")
    pane = browser.get(f"/t/{task}", headers=HTMX).text
    assert "Secret plans" in pane and "Bo&#39;s notebook" not in pane


def test_subtasks_keep_in_step_with_their_parent(db, people, browser):
    ada, bo, _ = people
    club = make_project(db, ada, "Garden club")
    plans = make_project(db, ada, "Secret plans", visibility="private")
    parent = make_task(db, ada, plans, "Spring fair")
    with db.write() as conn:
        sub = tasks.create(conn, title="Bake scones", created_by=ada.id, parent_id=parent)
        subsub = tasks.create(conn, title="Buy flour", created_by=ada.id, parent_id=sub)
    assert not visibility.can_see_task(db.read, bo.id, subsub)
    sign_in(browser, "ada")

    browser.post(f"/t/{parent}/homes", {"place": f"{club}:"}, htmx=True)
    assert home_ids(db, sub) == home_ids(db, subsub) == {club, plans}
    assert visibility.can_see_task(db.read, bo.id, subsub)  # the public home reaches them too

    browser.post(f"/t/{parent}/homes/{club}/remove", htmx=True)
    assert home_ids(db, sub) == home_ids(db, subsub) == {plans}
    assert not visibility.can_see_task(db.read, bo.id, sub)

    # A subtask's homes are its parent's: the pane shows them without the picker.
    assert browser.post(f"/t/{sub}/homes", {"place": f"{club}:"}).status_code == 400
    assert browser.post(f"/t/{sub}/homes/{plans}/remove").status_code == 400
    pane = browser.get(f"/t/{sub}", headers=HTMX).text
    assert "lives where its parent does" in pane and 'name="place"' not in pane


# People (B10) ---------------------------------------------------------------------------------


def test_people_involved_and_interested(db, people, browser):
    ada, bo, cy = people
    club = make_project(db, ada, "Garden club")
    plans = make_project(db, ada, "Secret plans", visibility="private")
    task = make_task(db, ada, club, "Mulch the beds")
    hidden = make_task(db, ada, plans, "Quiet thing")
    sign_in(browser, "ada")

    block = browser.post(f"/t/{task}/people", {"user": str(bo.id), "role": "involved"}, htmx=True)
    assert block.status_code == 200 and f'id="people-{task}"' in block.text
    assert "Bo Example" in block.text
    browser.post(f"/t/{task}/people", {"user": str(cy.id), "role": "interested"}, htmx=True)
    browser.post(f"/t/{task}/people", {"user": str(bo.id), "role": "interested"}, htmx=True)
    assert [(p["display_name"], p["role"]) for p in tasks.people(db.read, task)] == [
        ("Bo Example", "interested"),
        ("Cy Example", "interested"),
    ]
    browser.post(f"/t/{task}/people/{cy.id}/remove", htmx=True)
    assert [p["id"] for p in tasks.people(db.read, task)] == [bo.id]

    bad_role = browser.post(f"/t/{task}/people", {"user": str(cy.id), "role": "boss"}, htmx=True)
    assert bad_role.status_code == 400
    with db.write() as conn:
        users.set_disabled(conn, cy.id, True)
    gone = browser.post(f"/t/{task}/people", {"user": str(cy.id), "role": "involved"}, htmx=True)
    assert gone.status_code == 400

    pane = browser.get(f"/t/{task}", headers=HTMX).text
    assert "Interested" in pane and 'class="avatar avatar--sm' in pane

    sign_in(browser, "bo")
    for url in (f"/t/{hidden}/people", f"/t/{hidden}/people/{ada.id}/remove"):
        assert browser.post(url, {"user": str(bo.id)}, htmx=True).status_code == 404


# The gentle note (B8) ---------------------------------------------------------------------------


def test_assigning_out_of_sight_gets_a_gentle_note(db, people, browser):
    ada, bo, cy = people
    plans = make_project(db, ada, "Secret plans", visibility="private")
    club = make_project(db, ada, "Garden club")
    task = make_task(db, ada, plans, "Surprise party")
    both = make_team(db, "Party crew", ada, bo, cy)
    sign_in(browser, "ada")

    assigned = browser.post(
        f"/t/{task}",
        {"assignee_id": str(bo.id)},
        htmx=True,
        headers=on_list(f"/p/{plans}", f"/t/{task}"),
    )
    assert assigned.status_code == 200  # stored, not refused
    assert f'id="assignee-note-{task}"' in assigned.text
    assert "Only you can see this one" in assigned.text and "Bo can&#39;t yet" in assigned.text
    assert tasks.get(db.read, task)["assignee_id"] == bo.id

    # With a team, the note names everyone who can't see it.
    owned = browser.post(
        f"/t/{task}",
        {"team_id": str(both)},
        htmx=True,
        headers=on_list(f"/p/{plans}", f"/t/{task}"),
    )
    assert "so Bo and Cy can&#39;t yet" in owned.text
    assert f'id="team-{task}"' in owned.text  # the team's pill follows the choice

    # A private home of Bo's own lets him see it: only Cy is left out.
    bos = make_project(db, bo, "Bo's private", visibility="private")
    with db.write() as conn:
        tasks.add_home(conn, task, bos)
    pane = browser.get(f"/t/{task}", headers=HTMX).text
    assert "Cy can&#39;t see this one yet" in pane and "Only you" not in pane

    # A public home lets everyone see it, and the note goes away.
    pane = browser.post(f"/t/{task}/homes", {"place": f"{club}:"}, htmx=True).text
    assert "can&#39;t see" not in pane and "Only you" not in pane


# My Tasks (B9) ---------------------------------------------------------------------------------


def test_my_tasks_gathers_assigned_and_team_tasks_by_date(db, people, browser):
    ada, bo, _ = people
    club = make_project(db, ada, "Garden club", colour="sage")
    bos_secret = make_project(db, bo, "Bo's secret", visibility="private")
    crew = make_team(db, "Garden crew", ada)
    other = make_team(db, "Book club", bo)
    on = today()

    def task(title, *, due=None, assignee=ada, team=None, project=club, done=False):
        task_id = make_task(db, ada, project, title)
        with db.write() as conn:
            tasks.update(
                conn,
                task_id,
                {
                    "assignee_id": str(assignee.id) if assignee else "",
                    "team_id": str(team) if team else "",
                    "due_date": due.isoformat() if due else "",
                },
            )
            if done:
                tasks.set_done(conn, task_id, True)
        return task_id

    task("Late", due=on - timedelta(days=2))
    task("Now", due=on)
    task("Soon", due=on + timedelta(days=3))
    task("Far", due=on + timedelta(days=40))
    task("Whenever")
    task("Crew job", assignee=None, team=crew, due=on + timedelta(days=1))
    task("Not mine", assignee=bo, team=other)
    task("Done already", done=True)
    trashed = task("Trashed")
    with db.write() as conn:
        tasks.trash(conn, trashed)
    # Assigned to Ada, but only in a project Ada can't see: not hers to see, so not listed.
    hidden = make_task(db, bo, bos_secret, "Bo's secret errand")
    with db.write() as conn:
        tasks.update(conn, hidden, {"assignee_id": str(ada.id)})

    assert mine_titles(db, ada) == ["Late", "Now", "Crew job", "Soon", "Far", "Whenever"]
    assert mine_titles(db, ada, completed=True)[-1] == "Done already"

    sign_in(browser, "ada")
    page = browser.get("/").text
    assert 'data-nav-here="/"' in page and "My Tasks" in page
    headings = re.findall(r'<h2 class="section__title">([^<]+)</h2>', page)
    assert headings == ["Overdue", "Today", "Next seven days", "Later", "No date"]
    assert "Done already" not in page and "Bo&#39;s secret errand" not in page
    assert "Garden club" in page and 'hx-get="/t/' in page and "?mine=1" in page

    shown = browser.get("/?completed=1").text
    assert "Done already" in shown and ">Completed</h2>" in shown
    fragment = browser.get("/", headers=HTMX)
    assert 'class="sidebar"' not in fragment.text and "Late" in fragment.text


def test_my_tasks_pane_has_its_own_url(db, people, browser):
    ada, _, _ = people
    club = make_project(db, ada, "Garden club")
    task = make_task(db, ada, club, "Water the roses")
    with db.write() as conn:
        tasks.update(conn, task, {"assignee_id": str(ada.id)})
    sign_in(browser, "ada")

    whole = browser.get(f"/t/{task}?mine=1").text
    assert 'data-nav-here="/"' in whole and 'class="detail' in whole
    assert re.search(rf'class="task-row[^"]*is-open[^"]*"\s+id="task-{task}"', whole)
    assert 'hx-push-url="/"' in whole  # closing the pane returns to My Tasks

    # Completing from My Tasks redraws it as a load draws it: the task leaves the list, and its
    # pane stays My Tasks' own.
    done = browser.post(
        f"/t/{task}/complete", {"done": "1"}, htmx=True, headers=on_list("/", f"/t/{task}")
    )
    assert "is-checked just-done" in done.text and 'hx-push-url="/"' in done.text
    assert f'id="task-{task}"' not in done.text


def test_team_membership_changes_my_tasks_and_no_task(db, people):
    ada, bo, cy = people
    club = make_project(db, ada, "Garden club")
    crew = make_team(db, "Garden crew", bo)
    a, b = make_task(db, ada, club, "Prune"), make_task(db, ada, club, "Rake")
    with db.write() as conn:
        for task in (a, b):
            tasks.update(conn, task, {"team_id": str(crew)})
        tasks.update(conn, a, {"assignee_id": str(bo.id)})  # both ways in: listed once
    before = task_rows(db)
    assert mine_titles(db, bo) == ["Prune", "Rake"] and mine_titles(db, cy) == []
    with db.write() as conn:
        teams.add_member(conn, crew, cy.id)
        teams.remove_member(conn, crew, bo.id)
    assert mine_titles(db, bo) == ["Prune"]  # still assigned to him
    assert mine_titles(db, cy) == ["Prune", "Rake"]
    assert task_rows(db) == before


def plan(conn, sql: str, params) -> list[str]:
    return [row["detail"] for row in conn.execute("EXPLAIN QUERY PLAN " + sql, params)]


def test_my_tasks_query_uses_indexes(db, people):
    ada, bo, cy = people
    clubs = [make_project(db, ada, f"Club {i}") for i in range(6)]
    crews = [make_team(db, f"Crew {i}", ada, bo) for i in range(4)]
    with db.write() as conn:
        for i in range(300):
            task = tasks.create(conn, title=f"Task {i}", created_by=ada.id, project_id=clubs[i % 6])
            changes = {
                "assignee_id": str((ada, bo, cy)[i % 3].id),
                "team_id": str(crews[i % 4]) if i % 5 == 0 else "",
                "due_date": f"2030-01-{1 + i % 28:02d}",
            }
            tasks.update(conn, task, changes)
            if i % 4 == 0:
                tasks.set_done(conn, task, True)
        conn.execute("ANALYZE")

    for query in (tasks.MY_TASKS_OPEN, tasks.MY_TASKS_ALL):
        steps = plan(db.read, query, {"me": ada.id})
        task_scans = [s for s in steps if re.match(r"SCAN (a|k|t|pt|task)\b", s)]
        assert not task_scans, f"full scan of task in My Tasks: {steps}"
        # Either the partial (open) index or the plain one: the planner weighs them close.
        assert any(re.search(r"SEARCH a USING .*INDEX task_assignee", s) for s in steps), steps
        assert any(re.search(r"SEARCH k USING .*INDEX task_team", s) for s in steps), steps
        assert any("team_member_user" in s for s in steps), steps
    assert len(tasks.mine(db.read, ada.id)) > 0


# Admin → Teams ----------------------------------------------------------------------------------


def test_admin_makes_renames_and_staffs_teams(db, people, browser):
    _, bo, cy = people
    sign_in(browser, "bo")
    assert browser.get("/admin/teams").status_code == 403
    assert browser.post("/admin/teams", {"name": "Sneaky", "colour": "sky"}).status_code == 403
    assert teams.everything(db.read) == []

    sign_in(browser, "ada")
    page = browser.get("/admin/teams")
    assert page.status_code == 200 and "Make a team" in page.text and "No teams yet" in page.text

    made = browser.post(
        "/admin/teams",
        {"name": "  Program   Committee! ", "colour": "teal", "description": "Reviews"},
        htmx=True,
    )
    assert oob(made.text, "teams") and "Program Committee" in made.text
    again = browser.post("/admin/teams", {"name": "Program committee", "colour": "rose"}, htmx=True)
    assert again.status_code == 200
    slugs = sorted(t["slug"] for t in teams.everything(db.read))
    assert slugs == ["program-committee", "program-committee-2"]

    no_name = browser.post("/admin/teams", {"name": " ", "colour": "teal"}, htmx=True)
    assert "needs a name" in no_name.text
    odd = browser.post("/admin/teams", {"name": "Odd", "colour": "chartreuse"}, htmx=True)
    assert "Pick one of the colours" in odd.text
    assert len(teams.everything(db.read)) == 2

    team = next(t for t in teams.everything(db.read) if t["slug"] == "program-committee-2")
    editor = browser.get(f"/admin/teams/{team['id']}?edit=1", headers=HTMX)
    assert 'name="description"' in editor.text
    renamed = browser.post(
        f"/admin/teams/{team['id']}",
        {"name": "Local arrangements", "colour": "peach", "description": "Rooms"},
        htmx=True,
    )
    assert "Local arrangements" in renamed.text and "@local-arrangements" in renamed.text
    stored = teams.get(db.read, team["id"])
    assert (stored["slug"], stored["colour"], stored["description"]) == (
        "local-arrangements",
        "peach",
        "Rooms",
    )

    for person in (bo, cy):
        browser.post(f"/admin/teams/{team['id']}/members", {"user": str(person.id)}, htmx=True)
    assert sorted(teams.member_ids(db.read, team["id"])) == [bo.id, cy.id]
    card = browser.post(f"/admin/teams/{team['id']}/members/{cy.id}/remove", htmx=True)
    assert f'id="team-{team["id"]}"' in card.text
    assert teams.member_ids(db.read, team["id"]) == [bo.id]
    nobody = browser.post(f"/admin/teams/{team['id']}/members", {"user": "x"}, htmx=True)
    assert "Pick someone" in nobody.text
    assert browser.post("/admin/teams/9999/members", {"user": str(bo.id)}).status_code == 404


def test_the_team_shows_as_a_pill_in_the_row_and_pane(db, people, browser):
    ada, _, _ = people
    club = make_project(db, ada, "Garden club")
    crew = make_team(db, "Garden crew", ada, colour="butter")
    task = make_task(db, ada, club, "Turn the compost")
    sign_in(browser, "ada")

    beside = on_list(f"/p/{club}", f"/t/{task}")  # the list beside the pane
    edited = browser.post(f"/t/{task}", {"team_id": str(crew)}, htmx=True, headers=beside)
    assert "task-row__team c-butter" in edited.text
    pane = browser.get(f"/t/{task}", headers=HTMX).text
    assert re.search(r'class="pill-select has-value c-butter"', pane)
    assert browser.post(f"/t/{task}", {"team_id": "9999"}, htmx=True).status_code == 400
    browser.post(f"/t/{task}", {"team_id": ""}, htmx=True)
    assert tasks.get(db.read, task)["team_id"] is None
    assert projects.get(db.read, club) is not None
