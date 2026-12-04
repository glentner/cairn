"""Slice 7b: scoped editing (B19) and the activity log, through the pages and `/api/v1` alike."""

from __future__ import annotations

import json
import re
import sqlite3
import threading
from contextlib import contextmanager
from types import SimpleNamespace

import pytest

from cairn.auth import passwords
from cairn.db import (
    activity,
    attachments,
    comments,
    editing,
    fields,
    projects,
    sections,
    tasks,
    users,
    views,
)
from cairn.db.editing import Action
from tests.test_api import bearer, mint
from tests.test_projects import (
    HTMX,
    PASSWORD,
    make_editor,
    make_project,
    make_task,
    on_list,
    sign_in,
)
from tests.test_teams import home_ids, make_team


@pytest.fixture
def db(client):
    return client.app.state.db


@pytest.fixture
def people(db):
    """Four made-up people: Ada (an admin), Bo, Cy and Di, each with an Inbox."""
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
            for name in ("ada", "bo", "cy", "di")
        ]
    return tuple(users.get(db.read, u) for u in made)


@pytest.fixture
def world(db, people):
    """Ada's public project with a section and a text column; a task the Program committee
    (Bo) owns, and one owned by no one; a select field, a team of volunteers (Di)."""
    ada, bo, _cy, di = people
    committee = make_team(db, "Program committee", bo)
    volunteers = make_team(db, "Volunteers", di, colour="mint")
    conference = make_project(db, ada, "Conference")
    with db.write() as conn:
        program = sections.create(conn, conference, "Program")
        later = sections.create(conn, conference, "Later")
        venue = fields.create(conn, name="Venue", type="text", created_by=ada.id)
        stage = fields.create(conn, name="Stage", type="single_select", created_by=ada.id)
        draft = fields.add_option(conn, stage, "Draft", "sky")
        fields.add_column(conn, conference, venue)
        fields.add_column(conn, conference, stage)
    owned = make_task(db, ada, conference, "Draft the call", program)
    stray = make_task(db, ada, conference, "Book the hall", program)
    with db.write() as conn:
        tasks.update(conn, owned, {"team_id": committee})
    return SimpleNamespace(
        committee=committee,
        volunteers=volunteers,
        conference=conference,
        program=program,
        later=later,
        venue=venue,
        stage=stage,
        draft=draft,
        owned=owned,
        stray=stray,
        inbox={p.id: projects.inbox_of(db.read, p.id) for p in people},
    )


def snapshot(db) -> list[str]:
    """Every row of the database, to show that a refused change changed nothing."""
    return list(db.read.iterdump())


def api_for(client, browser, username: str):
    """A function that calls `/api/v1` as this person, with a key minted in their settings."""
    sign_in(browser, username)
    auth = bearer(client, *mint(browser))
    browser.client.cookies.clear()

    def call(method: str, url: str, body=None):
        return client.request(method, f"/api/v1{url}", headers=auth, json=body)

    return call


def edit_controls(html: str) -> list[str]:
    """The edit affordances a fragment offers, by kind; empty when it is read-only."""
    patterns = {
        # Commenting, and your own view of a list, are anyone's who can see it.
        "post": r'hx-post="(?!/t/\d+/comments"|/p/\d+/view(?:/reset|/expanded/\d+)?")',
        "input": r"<input\b",
        "select": r"<select\b",
        "textarea": r'<textarea\b(?![^>]*name="body")',
        "grip": r'class="grip',
        "sortable": r"data-sortable",
        "add-task": r'class="add-task',
        "add-section": r'class="add-section',
        "column +": r"list__add-field",
        # A column's menu sorts for anyone; its field actions are an editor's.
        "column menu": r'hx-post="/p/\d+/fields/\d+/remove"',
        "checkbox": r'role="checkbox"',
        "notes editor": r"notes\?edit=1",
        "restore": r"history__restore",
    }
    return [name for name, pattern in patterns.items() if re.search(pattern, html)]


def main_part(html: str) -> str:
    """An htmx list answer without the pane that rides along out of band."""
    return html.split('<aside class="pane" id="pane" aria-label="Task detail" hx-swap-oob')[0]


# §5 step 11, end to end, through the pages and through /api/v1 ------------------------------


def test_spike_step_11(client, db, people, world, browser):
    ada, bo, _, _ = people
    w = world
    api = api_for(client, browser, "bo")
    sign_in(browser, "bo")

    # Bo, who is not a project editor, sees the public project and its tasks.
    listing = browser.get(f"/p/{w.conference}")
    assert listing.status_code == 200 and "Draft the call" in listing.text
    before = snapshot(db)

    # He can't rename it, add a section or create a task in it; can't change the assignee,
    # the team or the homes of the task his team owns; can't edit a task owned by no one he
    # belongs to. Each refusal is a 403 with the same words through both paths.
    def page_tries():
        return {
            "rename": browser.post(f"/p/{w.conference}", {"name": "Taken over"}, htmx=True),
            "section": browser.post(f"/p/{w.conference}/sections", {"name": "Mine"}, htmx=True),
            "task": browser.post(f"/p/{w.conference}/tasks", {"title": "Sneak in"}, htmx=True),
            "assignee": browser.post(f"/t/{w.owned}", {"assignee_id": str(bo.id)}, htmx=True),
            "team": browser.post(f"/t/{w.owned}", {"team_id": str(w.volunteers)}, htmx=True),
            "home": browser.post(f"/t/{w.owned}/homes", {"place": f"{w.inbox[bo.id]}:"}, htmx=True),
            "unhome": browser.post(f"/t/{w.owned}/homes/{w.conference}/remove", htmx=True),
            "stray": browser.post(f"/t/{w.stray}", {"title": "Mine now"}, htmx=True),
        }

    def api_tries():
        return {
            "rename": api("PATCH", f"/projects/{w.conference}", {"name": "Taken over"}),
            "section": api("POST", f"/projects/{w.conference}/sections", {"name": "Mine"}),
            "task": api("POST", f"/projects/{w.conference}/tasks", {"title": "Sneak in"}),
            "assignee": api("PATCH", f"/tasks/{w.owned}", {"assignee_id": bo.id}),
            "team": api("PATCH", f"/tasks/{w.owned}", {"team_id": w.volunteers}),
            "home": api("POST", f"/tasks/{w.owned}/homes", {"project_id": w.inbox[bo.id]}),
            "unhome": api("DELETE", f"/tasks/{w.owned}/homes/{w.conference}"),
            "stray": api("PATCH", f"/tasks/{w.stray}", {"title": "Mine now"}),
        }

    pages, apis = page_tries(), api_tries()
    for what, page in pages.items():
        answer = apis[what]
        assert page.status_code == 403 and answer.status_code == 403, what
        assert page.headers["content-type"].startswith("text/plain")
        assert page.text == answer.json()["error"], what
    assert pages["rename"].text == "Only this project's editors can change its name and look."
    assert pages["assignee"].text == (
        "Only the project's editors can change who this task is assigned to."
    )
    assert pages["stray"].text == (
        "Only the assignee, the owning team and the project's editors can change this task."
    )
    assert snapshot(db) == before  # nothing changed, not even a log row

    # The interface says so, quietly (design §3 → Editing → The interface, marks 1 to 5).
    listing = main_part(listing.text)
    assert re.search(r'class="pill c-slate project__readonly"[^>]*>.*View only', listing)  # 4
    assert "add-task" not in listing and "add-section" not in listing
    stray_pane = browser.get(f"/t/{w.stray}", headers=HTMX).text
    assert "View only · Ada can change it" in stray_pane  # 1: whom to ask
    assert 'class="done-btn done-btn--still' in stray_pane  # 3: not a control
    row = listing.split(f'id="task-{w.stray}"')[1].split('<div class="task-row')[0]
    assert 'class="tick tick--still"' in row and 'role="checkbox"' not in row  # 3
    owned_pane = browser.get(f"/t/{w.owned}", headers=HTMX).text
    assert "View only" not in owned_pane  # he may edit its content
    locks = re.findall(
        r'<span class="locked" title="Only project editors change this">(\w+)', owned_pane
    )
    assert locks == ["Assignee", "Team", "Projects", "Involved", "Interested"]  # 2
    assert "locked" not in stray_pane  # a task he can't edit at all gets the line, not locks

    # He can change the title, a custom field and completion of the task his team owns, and
    # he can comment: through the pages ...
    assert browser.post(f"/t/{w.owned}", {"title": "Draft the call (v2)"}, htmx=True).is_success
    venue = {"value": "Hall A", "p": str(w.conference)}
    assert browser.post(f"/t/{w.owned}/fields/{w.venue}", venue, htmx=True).is_success
    assert browser.post(f"/t/{w.owned}/complete", {"done": "1"}, htmx=True).is_success
    assert browser.post(f"/t/{w.owned}/comments", {"body": "On it."}, htmx=True).is_success
    # ... and through the API.
    changed = api(
        "PATCH",
        f"/tasks/{w.owned}",
        {"title": "Draft the call (v3)", "fields": {str(w.venue): "Hall B"}, "completed": False},
    )
    assert changed.status_code == 200, changed.text
    body = changed.json()
    assert body["title"] == "Draft the call (v3)" and body["fields"]["Venue"] == "Hall B"
    assert body["completed"] is False
    said = api("POST", f"/tasks/{w.owned}/comments", {"body": "Sent the draft."})
    assert said.status_code == 201 and said.json()["author"]["id"] == bo.id
    assert [c["body"] for c in comments.of_task(db.read, w.owned)] == ["On it.", "Sent the draft."]

    # The task's history shows who changed what, and which came through the API.
    sign_in(browser, "ada")
    pane = browser.get(f"/t/{w.owned}", headers=HTMX).text
    history = pane.split('class="history"')[1]
    assert "<strong>Bo</strong> renamed it" in history
    assert "<strong>Bo</strong> changed Venue" in history and "Hall B" in history
    assert "<strong>Bo</strong> completed it" in history
    assert "<strong>Bo</strong> reopened it" in history
    assert "<strong>Bo</strong> commented" in history
    assert history.count("via API") == 4  # the API's title, Venue, reopening and comment
    rows = activity.of_task(db.read, ada.id, w.owned)
    assert {(r["field"], r["via_api"]) for r in rows} >= {
        ("title", 0),
        ("title", 1),
        (f"field:{w.venue}", 0),
        (f"field:{w.venue}", 1),
        ("completed", 0),
        ("completed", 1),
    }

    # The admin makes the team a project editor, and the refused edits then succeed.
    made = browser.post(f"/p/{w.conference}/editors", {"editor": f"team:{w.committee}"}, htmx=True)
    assert made.status_code == 200 and "Program committee" in made.text
    sign_in(browser, "bo")
    for what, answer in page_tries().items():
        assert answer.status_code in (200, 204), (what, answer.text)
    assert projects.get(db.read, w.conference)["name"] == "Taken over"
    assert tasks.get(db.read, w.stray)["title"] == "Mine now"
    assert home_ids(db, w.owned) == {w.inbox[bo.id]}  # added to his Inbox, out of the project
    for what, answer in api_tries().items():
        if what == "home":  # it's in his Inbox already; put it back in the conference instead
            answer = api("POST", f"/tasks/{w.owned}/homes", {"project_id": w.conference})
        if what == "unhome":
            answer = api("DELETE", f"/tasks/{w.owned}/homes/{w.inbox[bo.id]}")
        assert answer.status_code in (200, 201), (what, answer.text)
    assert home_ids(db, w.owned) == {w.conference}
    assert tasks.get(db.read, w.owned)["team_id"] == w.volunteers


# What a non-editor can't do -----------------------------------------------------------------


def test_a_non_editor_changes_nothing_about_a_public_project(db, people, world, browser):
    _, _, cy, _ = people
    w = world
    sign_in(browser, "cy")
    tries = [
        (f"/p/{w.conference}", {"name": "Mine", "colour": "rose"}),  # rename, restyle
        (f"/p/{w.conference}", {"name": "Conference", "colour": "rose"}),
        (f"/p/{w.conference}/archive", {}),
        (f"/p/{w.conference}/unarchive", {}),
        (f"/p/{w.conference}/sections", {"name": "Mine"}),
        (f"/s/{w.program}", {"name": "Renamed"}),
        (f"/s/{w.program}/delete", {}),
        (f"/s/{w.later}/move", {"below": str(w.program)}),
        (f"/p/{w.conference}/tasks", {"title": "Sneak in"}),
        (f"/t/{w.stray}/move", {"project": str(w.conference), "section": str(w.later)}),
        (f"/t/{w.stray}/move", {"project": str(w.conference), "above": str(w.owned)}),
        (f"/t/{w.stray}/trash", {}),
        (f"/t/{w.stray}/homes/{w.conference}/remove", {}),
        (f"/t/{w.stray}/homes", {"place": f"{w.inbox[cy.id]}:"}),
        (f"/p/{w.conference}/fields", {"name": "Mine", "type": "text"}),
        (f"/p/{w.conference}/fields", {"field": str(w.stage)}),
        (f"/p/{w.conference}/fields/{w.venue}/remove", {}),
        (f"/p/{w.conference}/fields/{w.venue}/move", {"to": "right"}),
        (f"/f/{w.stage}", {"name": "Phase"}),
        (f"/f/{w.stage}/options", {"label": "Mine"}),
        (f"/o/{w.draft}", {"label": "Mine"}),
        (f"/o/{w.draft}/archive", {}),
        (f"/o/{w.draft}/move", {"to": "down"}),
        (f"/t/{w.stray}", {"assignee_id": str(cy.id)}),  # reassign
        (f"/t/{w.stray}", {"team_id": str(w.committee)}),
        (f"/t/{w.stray}/people", {"user": str(cy.id), "role": "involved"}),
        (f"/p/{w.conference}/editors", {"editor": f"user:{cy.id}"}),
        (f"/t/{w.stray}", {"title": "Mine"}),  # content: owned by no one Cy belongs to
        (f"/t/{w.stray}/complete", {"done": "1"}),
        (f"/t/{w.stray}/notes", {"notes": "Mine"}),
        (f"/t/{w.stray}/subtasks", {"title": "Mine"}),
        (f"/t/{w.stray}/fields/{w.venue}", {"value": "Mine"}),
    ]
    before = snapshot(db)
    for url, data in tries:
        answer = browser.post(url, data, htmx=True)
        assert answer.status_code == 403, (url, data, answer.status_code)
        assert answer.text.startswith("Only "), answer.text
    assert snapshot(db) == before
    # The dialogs behind those controls don't open either.
    for url in (f"/p/{w.conference}/edit", f"/p/{w.conference}/fields/new", f"/f/{w.stage}/edit"):
        assert browser.get(url, headers=HTMX).status_code == 403, url


def test_the_assignee_and_the_team_edit_content_but_not_assignments(db, people, world, browser):
    ada, _bo, cy, di = people
    w = world
    with db.write() as conn:
        tasks.update(conn, w.stray, {"assignee_id": cy.id})
        sub = tasks.create(conn, title="Ask the venue", created_by=ada.id, parent_id=w.owned)

    for name, task in (("cy", w.stray), ("bo", w.owned)):  # the assignee, then a team member
        sign_in(browser, name)
        content = [
            (f"/t/{task}", {"title": f"{name}'s now", "due_date": "2026-12-24"}),
            (f"/t/{task}/notes", {"notes": "Called them."}),
            (f"/t/{task}/complete", {"done": "1"}),
            (f"/t/{task}/fields/{w.venue}", {"value": "Hall C", "p": str(w.conference)}),
            (f"/t/{task}/subtasks", {"title": "A step"}),
        ]
        for url, data in content:
            assert browser.post(url, data, htmx=True).is_success, (name, url)
        assignments = [
            (f"/t/{task}", {"assignee_id": str(di.id)}),
            (f"/t/{task}", {"team_id": ""}),
            (f"/t/{task}/people", {"user": str(di.id), "role": "interested"}),
        ]
        for url, data in assignments:
            answer = browser.post(url, data, htmx=True)
            assert answer.status_code == 403 and "Only the project's editors" in answer.text
    assert tasks.get(db.read, w.stray)["title"] == "cy's now"
    assert tasks.get(db.read, w.stray)["assignee_id"] == cy.id  # can't hand it off
    assert tasks.get(db.read, w.owned)["team_id"] == w.committee
    assert tasks.people(db.read, w.owned) == []
    # A subtask inherits its parent's rule: the team edits it; Cy, holding only the other
    # task, does not.
    assert browser.post(f"/t/{sub}", {"title": "Ask twice"}, htmx=True).is_success
    sign_in(browser, "cy")
    assert browser.post(f"/t/{sub}", {"title": "Mine"}, htmx=True).status_code == 403
    # Being assigned isn't being a project editor: the structure stays out of reach.
    assert browser.post(f"/t/{w.stray}/trash", htmx=True).status_code == 403
    move = {"project": str(w.conference), "section": str(w.later)}
    assert browser.post(f"/t/{w.stray}/move", move, htmx=True).status_code == 403


@pytest.mark.parametrize("how", ["user", "team", "admin", "owner"])
def test_project_editors_change_the_structure(db, people, world, browser, how):
    _ada, bo, cy, di = people
    w = world
    project = w.conference
    if how == "user":
        make_editor(db, project, cy)
        who = "cy"
    elif how == "team":
        make_editor(db, project, team=w.volunteers)
        who = "di"
    elif how == "owner":
        project = make_project(db, bo, "Bo's fair")  # public, Bo's own
        who = "bo"
    else:
        project = make_project(db, bo, "Bo's fair")  # an admin edits what they can see
        who = "ada"
    task = w.stray if project == w.conference else make_task(db, bo, project, "Hire a band")
    sign_in(browser, who)
    assert editing.can_edit(db.read, users.by_login(db.read, who), project, Action.PROJECT)
    steps = [
        (f"/p/{project}", {"name": "Renamed", "colour": "teal"}),
        (f"/p/{project}/sections", {"name": "Fresh"}),
        (f"/p/{project}/tasks", {"title": "Added"}),
        (f"/t/{task}", {"assignee_id": str(cy.id), "team_id": str(w.committee)}),
        (f"/t/{task}/people", {"user": str(di.id), "role": "involved"}),
        (f"/t/{task}/move", {"project": str(project)}),
        (f"/p/{project}/fields", {"name": f"Notes {how}", "type": "text"}),
        (f"/p/{project}/editors", {"editor": f"user:{bo.id}" if how != "owner" else "user:4"}),
    ]
    for url, data in steps:
        answer = browser.post(url, data, htmx=True)
        assert answer.status_code in (200, 204), (url, answer.text)
    assert projects.get(db.read, project)["name"] == "Renamed"
    assert tasks.get(db.read, task)["assignee_id"] == cy.id
    listing = main_part(browser.get(f"/p/{project}", headers=HTMX).text)
    assert {"grip", "sortable", "add-task", "add-section", "column +"} <= set(
        edit_controls(listing)
    )


def test_a_field_is_changed_by_an_editor_of_any_project_you_can_see_showing_it(
    db, people, world, browser
):
    """Design §3 → Editing: a field's name and options are project structure. An editor of any
    project the person can see that shows the field may change it; a private project they can't
    see showing it too doesn't lock them out. Someone who edits none of them can't."""
    ada, bo, _, _ = people
    w = world
    mine = make_project(db, bo, "Bo's fair")
    sign_in(browser, "bo")
    made = browser.post(
        f"/p/{mine}/fields",
        {"name": "Tent", "type": "text"},
        htmx=True,
        headers=on_list(f"/p/{mine}"),
    )
    assert made.status_code == 200
    (tent,) = [f.id for f in fields.library(db.read, bo.id) if f.name == "Tent"]
    assert browser.post(f"/f/{tent}", {"name": "Big tent"}, htmx=True).status_code == 204
    hidden = make_project(db, ada, "Ada's notes", visibility="private")
    with db.write() as conn:
        fields.add_column(conn, w.conference, tent)  # Ada shows it in her project too
        fields.add_column(conn, hidden, tent)  # and in one Bo can't see
    assert browser.post(f"/f/{tent}", {"name": "My tent"}, htmx=True).status_code == 204
    assert fields.get(db.read, tent).name == "My tent"
    sign_in(browser, "cy")  # Cy edits neither project
    refused = browser.post(f"/f/{tent}", {"name": "Cy's tent"}, htmx=True)
    assert refused.status_code == 403
    assert refused.text == "Only the editors of a project showing this field can change it."
    assert fields.get(db.read, tent).name == "My tent"


# The interface shows only what the viewer may use -------------------------------------------


def test_a_non_editor_reads_plain_text(db, people, world, browser):
    _ada, _, cy, _ = people
    w = world
    with db.write() as conn:
        fields.set_value(conn, w.stray, fields.get(conn, w.venue), "Hall A")
        tasks.update(conn, w.stray, {"due_date": "2026-12-24", "notes": "Call **first**."})
        # A sort of her own, so the page carries every button of her own view.
        views.set_own(conn, w.conference, cy.id, "sort", "due:asc")
        # A subtask she opened, so its row and its chevron are on the page too.
        sub = tasks.create(conn, title="Ask the caterer", created_by=_ada.id, parent_id=w.stray)
        fields.set_value(conn, sub, fields.get(conn, w.venue), "Hall B")
        views.set_own(conn, w.conference, cy.id, "expanded", [w.stray])
    sign_in(browser, "cy")
    listing = main_part(browser.get(f"/p/{w.conference}", headers=HTMX).text)
    assert "Book the hall" in listing and "Hall A" in listing and "View only" in listing
    assert f'id="kids-{w.stray}"' in listing and "Ask the caterer" in listing
    assert f"/view/expanded/{w.stray}" in listing and "Hall B" in listing
    assert "Reset to the project's view" in listing and "Clear sort" in listing
    assert edit_controls(listing) == []
    pane = browser.get(f"/t/{w.stray}", headers=HTMX).text
    assert "Book the hall" in pane and "<strong>first</strong>" in pane
    assert edit_controls(pane) == []
    assert 'name="body"' in pane  # but Cy can comment
    assert "Move to trash" not in pane and "chip__x" not in pane and "Add subtask" not in pane

    # The same views, for their editor, are full of controls.
    sign_in(browser, "ada")
    listing = main_part(browser.get(f"/p/{w.conference}", headers=HTMX).text)
    assert set(edit_controls(listing)) >= {
        "post",
        "input",
        "grip",
        "sortable",
        "add-task",
        "add-section",
        "column +",
        "column menu",
        "checkbox",
    }
    pane = browser.get(f"/t/{w.stray}", headers=HTMX).text
    assert {"select", "textarea", "notes editor"} <= set(edit_controls(pane))
    assert "Move to trash" in pane


def test_the_team_sees_content_controls_but_not_assignment_controls(db, people, world, browser):
    w = world
    sign_in(browser, "bo")
    listing = main_part(browser.get(f"/p/{w.conference}", headers=HTMX).text)
    row = listing.split(f'id="task-{w.owned}"')[1].split('<div class="task-row')[0]
    other = listing.split(f'id="task-{w.stray}"')[1].split("</div>")[0]
    assert 'name="title"' in row and 'role="checkbox"' in row and 'class="grip' not in row
    assert 'name="title"' not in other and 'role="checkbox"' not in other
    pane = browser.get(f"/t/{w.owned}", headers=HTMX).text
    assert 'name="title"' in pane and 'type="date"' in pane and "notes?edit=1" in pane
    assert 'name="assignee_id"' not in pane and 'name="team_id"' not in pane
    assert 'name="place"' not in pane and 'name="user"' not in pane


def test_the_editors_control(db, people, world, browser):
    ada, bo, cy, _ = people
    w = world
    sign_in(browser, "ada")
    dialog = browser.get(f"/p/{w.conference}/edit", headers=HTMX).text
    assert "Editors" in dialog and "owner" in dialog
    assert f'value="team:{w.committee}"' in dialog and f'value="user:{cy.id}"' in dialog
    assert f'value="user:{ada.id}"' not in dialog  # the owner always is one
    added = browser.post(f"/p/{w.conference}/editors", {"editor": f"user:{cy.id}"}, htmx=True)
    assert "Cy Example" in added.text and f'value="user:{cy.id}"' not in added.text
    browser.post(f"/p/{w.conference}/editors", {"editor": f"team:{w.committee}"}, htmx=True)
    listed = projects.editors(db.read, w.conference)
    assert [(e["user_id"], e["team_id"]) for e in listed] == [(cy.id, None), (None, w.committee)]
    again = browser.post(f"/p/{w.conference}/editors", {"editor": f"user:{cy.id}"}, htmx=True)
    assert again.status_code == 200 and len(projects.editors(db.read, w.conference)) == 2
    assert editing.can_edit(db.read, bo, w.conference, Action.PROJECT)  # through the team

    # Cy, now an editor, can change the list too; Di, who isn't, can't.
    sign_in(browser, "cy")
    team_row = next(e for e in listed if e["team_id"])
    removed = browser.post(f"/p/{w.conference}/editors/{team_row['id']}/remove", htmx=True)
    assert removed.status_code == 200
    assert not editing.can_edit(db.read, bo, w.conference, Action.PROJECT)
    sign_in(browser, "di")
    refused = browser.post(f"/p/{w.conference}/editors", {"editor": "user:4"}, htmx=True)
    assert refused.status_code == 403
    assert refused.text == "Only this project's editors can change its editors."
    fields_ = {r["field"] for r in activity.of_project(db.read, w.conference)}
    assert "editors" in fields_


# The activity log ---------------------------------------------------------------------------


def test_every_change_writes_its_activity_row(client, db, people, world, browser):
    ada, bo, cy, _ = people
    w = world
    api = api_for(client, browser, "ada")
    sign_in(browser, "ada")
    p = {"p": str(w.conference)}
    steps = [
        (f"/p/{w.conference}", {"name": "Conference 2027", "colour": "lilac", "icon": "🎤"}),
        (f"/p/{w.conference}/sections", {"name": "Done"}),
        (f"/s/{w.later}", {"name": "Someday"}),
        (f"/s/{w.later}/move", {"below": str(w.program)}),
        (f"/p/{w.conference}/fields/{w.venue}/move", {"to": "right"}),
        (f"/p/{w.conference}/editors", {"editor": f"user:{cy.id}"}),
        (f"/t/{w.stray}", {"title": "Book the big hall", "notes": "Soon.", **p}),
        (f"/t/{w.stray}", {"due_date": "2026-12-24", "start_date": "2026-12-01", **p}),
        (f"/t/{w.stray}", {"assignee_id": str(bo.id), "team_id": str(w.committee), **p}),
        (f"/t/{w.stray}/complete", {"done": "1", **p}),
        (f"/t/{w.stray}/people", {"user": str(cy.id), "role": "interested"}),
        (f"/t/{w.stray}/fields/{w.stage}", {"value": str(w.draft), **p}),
        (f"/t/{w.stray}/move", {"project": str(w.conference), "section": str(w.later)}),
        (f"/t/{w.stray}/homes", {"place": f"{w.inbox[ada.id]}:"}),
        (f"/t/{w.stray}/subtasks", {"title": "Sign the contract"}),
        (f"/t/{w.stray}/trash", {}),
        (f"/t/{w.stray}/restore", {}),
        (f"/p/{w.conference}/archive", {}),
        (f"/p/{w.conference}/unarchive", {}),
    ]
    for url, data in steps:
        assert browser.post(url, data, htmx=True).status_code in (200, 204), url
    api("PATCH", f"/tasks/{w.stray}", {"title": "Book it", "section_id": w.program})
    api("PATCH", f"/projects/{w.conference}", {"colour": "peach"})

    def logged(kind, target):
        rows = db.read.execute(
            "SELECT field, via_api, actor_id FROM activity WHERE target_kind = ? AND target_id = ?",
            (kind, target),
        ).fetchall()
        assert {r["actor_id"] for r in rows} == {ada.id}
        return {(r["field"], r["via_api"]) for r in rows}

    project_fields = {f for f, _ in logged("project", w.conference)}
    assert project_fields >= {
        "name",
        "colour",
        "icon",
        "section",
        "section_order",
        "column_order",
        "editors",
        "archived",
    }
    assert ("colour", 1) in logged("project", w.conference)
    task_fields = logged("task", w.stray)
    assert {f for f, _ in task_fields} >= {
        "title",
        "notes",
        "due_date",
        "start_date",
        "assignee_id",
        "team_id",
        "completed",
        "people",
        f"field:{w.stage}",
        "position",
        "homes",
        "subtask",
        "trashed",
    }
    assert {("title", 1), ("position", 1)} <= task_fields
    # A project's history: its own rows and its tasks' moves, newest first.
    history = activity.of_project(db.read, w.conference)
    assert [r["id"] for r in history] == sorted((r["id"] for r in history), reverse=True)
    assert {r["field"] for r in history} >= {"position", "name"}


def test_a_history_hides_projects_the_viewer_cannot_see(db, people, world, browser):
    ada, _bo, _, _ = people
    w = world
    secret = make_project(db, ada, "Ada's secret", visibility="private")
    sign_in(browser, "ada")
    browser.post(f"/t/{w.owned}/homes", {"place": f"{secret}:"}, htmx=True)
    assert "Ada&#39;s secret" in browser.get(f"/t/{w.owned}", headers=HTMX).text
    sign_in(browser, "bo")
    pane = browser.get(f"/t/{w.owned}", headers=HTMX).text
    assert "secret" not in pane and "added it to" not in pane


def test_restore_a_previous_value(client, db, people, world, browser):
    ada, bo, _, _ = people
    w = world
    sign_in(browser, "bo")  # the team edits the task's content
    browser.post(f"/t/{w.owned}", {"due_date": "2026-12-10"}, htmx=True)
    browser.post(f"/t/{w.owned}", {"due_date": "2027-01-15"}, htmx=True)
    browser.post(f"/t/{w.owned}/fields/{w.stage}", {"value": str(w.draft)}, htmx=True)
    rows = activity.of_task(db.read, bo.id, w.owned)
    last_due = next(r for r in rows if r["field"] == "due_date")
    stage = next(r for r in rows if r["field"] == f"field:{w.stage}")

    # The team can't restore: no button, and the route refuses.
    pane = browser.get(f"/t/{w.owned}", headers=HTMX).text
    assert "history__restore" not in pane
    url = f"/t/{w.owned}/history/{last_due['id']}/restore"
    refused = browser.post(url, htmx=True)
    assert refused.status_code == 403
    assert refused.text == "Only the project's editors can restore this task's history."
    assert tasks.get(db.read, w.owned)["due_date"] == "2027-01-15"

    # A project editor (the admin here) can, and the restore is itself a row.
    sign_in(browser, "ada")
    pane = browser.get(f"/t/{w.owned}", headers=HTMX).text
    assert f'hx-post="{url}"' in pane
    answer = browser.post(url, htmx=True, headers=on_list(f"/p/{w.conference}", f"/t/{w.owned}"))
    assert answer.status_code == 200 and "restored the due date" in answer.text
    assert tasks.get(db.read, w.owned)["due_date"] == "2026-12-10"
    browser.post(f"/t/{w.owned}/history/{stage['id']}/restore", htmx=True)
    assert fields.value(db.read, w.owned, w.stage) is None
    restores = db.read.execute(
        "SELECT field, restores, actor_id FROM activity WHERE restores IS NOT NULL ORDER BY id"
    ).fetchall()
    assert [tuple(r) for r in restores] == [
        ("due_date", last_due["id"], ada.id),
        (f"field:{w.stage}", stage["id"], ada.id),
    ]
    # Only rows of this task, that the history shows, and of fields that restore.
    elsewhere = f"/t/{w.stray}/history/{last_due['id']}/restore"
    assert browser.post(elsewhere, htmx=True).status_code == 404
    with db.write() as conn:
        made = activity.task(conn, activity.Actor(ada.id), w.owned, "created", None, True)
    assert browser.post(f"/t/{w.owned}/history/{made}/restore", htmx=True).status_code == 404


def test_comments_are_anyones_and_their_authors(client, db, people, world, browser):
    _ada, _bo, _cy, _ = people
    w = world
    sign_in(browser, "cy")  # neither editor, assignee nor on the team
    assert browser.post(f"/t/{w.stray}/comments", {"body": "Can I help?"}, htmx=True).is_success
    sign_in(browser, "bo")
    browser.post(f"/t/{w.stray}/comments", {"body": "Me too."}, htmx=True)
    cys, bos = (c["id"] for c in comments.of_task(db.read, w.stray))
    refused = browser.post(f"/c/{cys}/delete", htmx=True)
    assert refused.status_code == 403 and refused.text == "Only its author can change a comment."
    assert browser.post(f"/c/{bos}/delete", htmx=True).status_code == 200
    sign_in(browser, "ada")
    assert browser.post(f"/c/{cys}/delete", htmx=True).status_code == 200  # admins any
    assert comments.of_task(db.read, w.stray) == []


def test_project_editor_rows_name_one_user_or_one_team(db, people, world):
    ada, bo, _, _ = people
    w = world
    with pytest.raises(sqlite3.IntegrityError), db.write() as conn:
        conn.execute(
            "INSERT INTO project_editor (project_id, user_id, team_id, added_by) VALUES (?,?,?,?)",
            (w.conference, bo.id, w.committee, ada.id),
        )
    with pytest.raises(sqlite3.IntegrityError), db.write() as conn:
        conn.execute(
            "INSERT INTO project_editor (project_id, added_by) VALUES (?, ?)",
            (w.conference, ada.id),
        )
    make_editor(db, w.conference, bo)
    make_editor(db, w.conference, bo)  # once is enough
    assert len(projects.editors(db.read, w.conference)) == 1


def test_editing_queries_use_indexes(db, people, world):
    """The rule answers every row of a list, so its lookups must be index searches. A plan names
    a table by the alias the query gives it, so a plan may scan only what the query builds
    itself (its `WITH` tables and `json_each`'s ids), and a scan of anything else fails."""
    _, bo, _, _ = people
    ids = json.dumps([world.owned, world.stray])
    params = {"me": bo.id, "admin": 0, "target": world.owned, "ids": ids}
    for query in (editing._EDITS_A_HOME, editing._EDITABLE_TASKS, editing._HOME_NOT_EDITED):
        plan = [r["detail"] for r in db.read.execute(f"EXPLAIN QUERY PLAN {query}", params)]
        built = {"json_each", *re.findall(r"\b(\w+)(?:\([\w\s,]*\))? AS \(", query)}
        stray = set(re.findall(r"\bSCAN (?:TABLE )?(\w+)", "\n".join(plan))) - built
        assert plan and not stray, f"scans {sorted(stray)}:\n" + "\n".join(plan)
    history = "SELECT * FROM activity WHERE target_kind = 'task' AND target_id = 1 ORDER BY id DESC"
    plan = " ".join(r["detail"] for r in db.read.execute(f"EXPLAIN QUERY PLAN {history}"))
    assert "activity_target" in plan and "TEMP B-TREE" not in plan


# Every write route asks the rule ------------------------------------------------------------

# Unsafe routes that don't ask `can_edit`, each for a reason: signing in and out, the doors,
# your own settings, theme and keys, making a project of your own, adding to your own Inbox,
# and your own view of a project. Routes guarded by `admins_only` (all of /admin) are allowed
# by that guard, found below.
ALLOWED = {
    ("POST", "/login"),
    ("POST", "/logout"),
    ("POST", "/door/{token:str}"),
    ("POST", "/door/password"),
    ("POST", "/settings/password"),
    ("POST", "/settings/theme"),
    ("POST", "/settings/keys"),
    ("POST", "/settings/keys/{key_id:int}/revoke"),
    ("POST", "/projects"),
    ("POST", "/inbox/tasks"),
    ("POST", "/api/v1/auth/token"),
    ("POST", "/p/{project_id:int}/view"),
    ("POST", "/p/{project_id:int}/view/reset"),
    ("POST", "/p/{project_id:int}/view/width"),  # your own view of a project: a column's width
    ("POST", "/p/{project_id:int}/view/fold"),  # your own view of a project: its folds
    # your own view of a project: the rows you opened
    ("POST", "/p/{project_id:int}/view/expanded/{task_id:int}"),
}
# Routes whose rule lets anyone who can see the task through: commenting.
ANYONE_WHO_SEES = {
    ("POST", "/t/{task_id:int}/comments"),
    ("POST", "/api/v1/tasks/{task_id:int}/comments"),
}


@contextmanager
def watching(monkeypatch):
    """Record every `can_edit` asked from a handler's worker thread. Settling what a page
    draws (`http.settle`) goes through `can_edit_many`, which this doesn't watch, so it never
    counts as a route's ask; templates only read what was settled."""
    asked: list[str] = []
    real = editing.can_edit

    def spy(conn, user, target, action):
        if threading.current_thread().name.startswith("AnyIO worker"):
            asked.append(str(action))
        return real(conn, user, target, action)

    monkeypatch.setattr(editing, "can_edit", spy)
    yield asked
    monkeypatch.setattr(editing, "can_edit", real)


def test_every_write_route_asks_can_edit(client, db, people, world, browser, monkeypatch):
    from cairn.web.routes.admin import admins_only

    ada, bo, cy, _ = people
    w = world
    with db.write() as conn:
        comment = comments.add(conn, w.stray, ada.id, "Ada's note")
        tasks.set_person(conn, w.stray, cy.id, "interested")
        projects.add_editor(conn, w.conference, added_by=ada.id, team_id=w.volunteers)
        logged = activity.task(conn, activity.Actor(ada.id), w.stray, "title", "Old", "New")
        # An attachment on the task, and one on the project (B22), for their routes.
        attached = attachments.add_link(
            conn,
            activity.Actor(ada.id),
            attachments.Target("task", w.stray),
            "https://example.org/a",
            None,
        )
        attachments.add_link(
            conn,
            activity.Actor(ada.id),
            attachments.Target("project", w.conference),
            "https://example.org/b",
            None,
        )
        # A dependency for the remove routes to refuse: "Book the hall" waits on Bo's task.
        conn.execute(
            "INSERT INTO dependency (task_id, blocker_id) VALUES (?, ?)", (w.stray, w.owned)
        )
    (editor,) = projects.editors(db.read, w.conference)
    api = api_for(client, browser, "bo")
    sign_in(browser, "bo")
    values = {
        "project_id": w.conference,
        "task_id": w.stray,  # owned by no one Bo belongs to
        "section_id": w.program,
        "field_id": w.venue,
        "option_id": w.draft,
        "user_id": cy.id,
        "editor_id": editor["id"],
        "comment_id": comment,
        "activity_id": logged,
        "attachment_id": attached,
        "blocker_id": w.owned,
    }
    form = {
        "name": "x",
        "title": "x",
        "value": "x",
        "label": "x",
        "notes": "x",
        "body": "x",
        "done": "1",
        "to": "right",
        "role": "involved",
        "user": str(cy.id),
        "editor": f"user:{cy.id}",
        "place": f"{w.inbox[bo.id]}:",
        "project": str(w.conference),
        "section": str(w.program),
        "field": str(w.stage),
        "option": str(w.draft),
        "type": "text",
        "url": "https://example.org/c",
        "sort": "due:asc",
        "group": "assignee",
        "blocker": str(w.owned),
    }
    v1 = "/api/v1"
    bodies = {  # a body each API write would take, were it allowed
        ("PATCH", f"{v1}/projects/{{project_id:int}}"): {"name": "x"},
        ("POST", f"{v1}/projects/{{project_id:int}}/sections"): {"name": "x"},
        ("PATCH", f"{v1}/sections/{{section_id:int}}"): {"name": "x"},
        ("DELETE", f"{v1}/sections/{{section_id:int}}"): None,
        ("POST", f"{v1}/projects/{{project_id:int}}/tasks"): {"title": "x"},
        ("POST", f"{v1}/tasks/{{task_id:int}}/subtasks"): {"title": "x"},
        ("PATCH", f"{v1}/tasks/{{task_id:int}}"): {"title": "x"},
        ("POST", f"{v1}/tasks/{{task_id:int}}/homes"): {"project_id": w.inbox[bo.id]},
        ("DELETE", f"{v1}/tasks/{{task_id:int}}/homes/{{project_id:int}}"): None,
        ("POST", f"{v1}/tasks/{{task_id:int}}/comments"): {"body": "x"},
        ("PATCH", f"{v1}/comments/{{comment_id:int}}"): {"body": "x"},
        ("DELETE", f"{v1}/comments/{{comment_id:int}}"): None,
        ("POST", f"{v1}/tasks/{{task_id:int}}/links"): {"url": "https://example.org/d"},
        ("POST", f"{v1}/projects/{{project_id:int}}/links"): {"url": "https://example.org/e"},
        ("PATCH", f"{v1}/attachments/{{attachment_id:int}}"): {"name": "x"},
        ("DELETE", f"{v1}/attachments/{{attachment_id:int}}"): None,
        # Uploads are multipart; refused before the body is read, so any body will do.
        ("POST", f"{v1}/tasks/{{task_id:int}}/attachments"): None,
        ("POST", f"{v1}/projects/{{project_id:int}}/attachments"): None,
        # Venue is already one of Conference's columns: the rule is asked before the no-op.
        ("POST", f"{v1}/projects/{{project_id:int}}/fields"): {"field_id": w.venue},
        ("POST", f"{v1}/fields"): {"project_id": w.conference, "name": "x", "type": "text"},
        ("POST", f"{v1}/tasks/{{task_id:int}}/blocked-by"): {"blocked_by": w.owned},
        ("DELETE", f"{v1}/tasks/{{task_id:int}}/blocked-by/{{blocker_id:int}}"): None,
    }

    checked = []
    for route in client.app.routes:
        for handler in getattr(route, "route_handlers", []):
            for method in sorted(handler.http_methods - {"GET", "HEAD", "OPTIONS"}):
                key = (method, route.path)
                if key in ALLOWED or admins_only in (handler.guards or []):
                    continue
                params = re.findall(r"\{(\w+):\w+\}", route.path)
                missing = [p for p in params if p not in values]
                assert not missing, f"{key}: give this test a value for {missing}"
                url = re.sub(r"\{(\w+):\w+\}", lambda m: str(values[m[1]]), route.path)
                version = db.read.execute("PRAGMA data_version").fetchone()[0]
                before = snapshot(db)
                with watching(monkeypatch) as asked:
                    if url.startswith("/api/"):
                        assert key in bodies, f"{key}: give this test a body for it"
                        answer = api(method, url.removeprefix(v1), bodies[key])
                    else:
                        answer = browser.post(url, form, htmx=True)
                assert asked, f"{key} never asked can_edit"
                if key in ANYONE_WHO_SEES:
                    assert answer.is_success, (key, answer.text)
                else:
                    assert answer.status_code == 403, (key, answer.status_code, answer.text)
                    assert snapshot(db) == before, f"{key} changed something it refused"
                    assert db.read.execute("PRAGMA data_version").fetchone()[0] == version
                checked.append(key)
    # The walk reached the routes this slice is about, so it can't pass by finding none.
    assert len(checked) >= 40
    assert ("PATCH", "/api/v1/tasks/{task_id:int}") in checked
    assert ("DELETE", "/api/v1/tasks/{task_id:int}/homes/{project_id:int}") in checked
    assert ("POST", "/api/v1/projects/{project_id:int}/fields") in checked
    assert ("POST", "/api/v1/fields") in checked
    assert ("PATCH", "/api/v1/sections/{section_id:int}") in checked
    assert ("DELETE", "/api/v1/sections/{section_id:int}") in checked
    assert ("POST", "/api/v1/tasks/{task_id:int}/subtasks") in checked
    assert ("POST", "/api/v1/tasks/{task_id:int}/blocked-by") in checked
    assert ("DELETE", "/api/v1/tasks/{task_id:int}/blocked-by/{blocker_id:int}") in checked
    assert ("POST", "/t/{task_id:int}/blockers") in checked
    assert ("POST", "/t/{task_id:int}/blockers/{blocker_id:int}/remove") in checked
    for path in ("/t/{task_id:int}/attachments", "/api/v1/tasks/{task_id:int}/attachments"):
        assert ("POST", path) in checked
    assert ("POST", "/a/{attachment_id:int}/trash") in checked
    assert ("POST", "/p/{project_id:int}/view/default") in checked
    for comment_route in (  # editing and deleting a comment, on the pages and through the API
        ("POST", "/c/{comment_id:int}"),
        ("POST", "/c/{comment_id:int}/delete"),
        ("PATCH", "/api/v1/comments/{comment_id:int}"),
        ("DELETE", "/api/v1/comments/{comment_id:int}"),
    ):
        assert comment_route in checked


def test_a_project_editor_may_set_every_grouped_value_on_a_task_they_add(db):
    """B19 as a lane's add row relies on it: for every person of the rights matrix and every
    project and Inbox, being able to change the project (which adding a task needs) is
    exactly being able to assign, and to set the content of, a task just made there. The list
    shows a lane's add row from the project answer alone; a rule that splits the two fails
    here, beside the rule, before a page can offer a row the route would refuse."""
    from tests.test_row_html import matrix

    world = matrix(db)
    homes = {**world.projects, **{f"inbox-{p}": i for p, i in world.inboxes.items()}}
    with db.write() as conn:
        made = {
            name: tasks.create(
                conn,
                title=f"New in {name}",
                created_by=projects.get(conn, project)["owner_id"],
                project_id=project,
            )
            for name, project in homes.items()
        }
    checked = 0
    for person, user in world.people.items():
        for name, project in homes.items():
            may_add = editing.can_edit(db.read, user, project, Action.PROJECT)
            for action in (Action.ASSIGN, Action.TASK):
                got = editing.can_edit(db.read, user, made[name], action)
                assert got == may_add, (person, name, action)
            checked += may_add
    assert checked >= len(world.people)  # someone may add almost everywhere: not vacuous
