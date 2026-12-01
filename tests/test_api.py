"""Slice 7: API keys in settings, the token exchange, and the JSON API under `/api/v1`."""

from __future__ import annotations

import hashlib
import re

import pytest

from cairn.auth import doors, passwords
from cairn.db import api_keys, fields, sections, tasks, teams, users
from tests.conftest import Browser, join
from tests.test_auth import make_invite
from tests.test_projects import PASSWORD, make_editor, make_project, make_task, sign_in

ADMIN_PW = "correct horse battery"
SECOND_PW = "staple paper clip tree"
HTMX = {"hx-request": "true"}


@pytest.fixture
def db(client):
    return client.app.state.db


@pytest.fixture
def people(db):
    """Ada (an admin) and Bo, each with an Inbox."""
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
            for name in ("ada", "bo")
        ]
    return tuple(users.get(db.read, u) for u in made)


def mint(browser: Browser, label: str = "Laptop") -> tuple[str, str]:
    """Make a key on /settings as the signed-in person; read its id and secret off the page."""
    made = browser.post("/settings/keys", {"label": label}, htmx=True)
    assert made.status_code == 200, made.text
    key_id = re.search(r'id="new-key-id">(ck_[^<]+)<', made.text)[1]
    secret = re.search(r'id="new-key-secret">([^<]+)<', made.text)[1]
    return key_id, secret


def exchange(client, key_id: str, secret: str):
    return client.post("/api/v1/auth/token", json={"key_id": key_id, "secret": secret})


def bearer(client, key_id: str, secret: str) -> dict[str, str]:
    answer = exchange(client, key_id, secret)
    assert answer.status_code == 200, answer.text
    body = answer.json()
    assert body["token_type"] == "bearer" and body["expires_in"] == 3600
    return {"Authorization": f"Bearer {body['access_token']}"}


@pytest.fixture
def bo_api(client, people, browser):
    """Bo signed in, with a key minted in settings and a token for it; cookies cleared."""
    sign_in(browser, "bo")
    key_id, secret = mint(browser)
    client.cookies.clear()
    return key_id, secret, bearer(client, key_id, secret)


# §5 step 7, end to end -----------------------------------------------------------------------


def test_spike_step_7(client, settings, browser: Browser):
    db = client.app.state.db
    first = doors.make(db, settings, purpose="join", email="ada@example.org", is_admin=True)
    join(browser, first, username="ada", name="Ada Example", password=ADMIN_PW)
    door = make_invite(browser, "bo@example.org")
    browser.post("/logout")
    client.cookies.clear()
    join(browser, door, username="bo", name="Bo Example", password=SECOND_PW)
    ada = users.by_email(db.read, "ada@example.org")
    bo = users.by_email(db.read, "bo@example.org")

    # Ada's public and private projects, a task homed in both, one only in private.
    public = make_project(db, ada, "Conference", "public")
    private = make_project(db, ada, "Chairs only", "private")
    with db.write() as conn:
        program = sections.create(conn, public, "Program")
        budget = sections.create(conn, private, "Budget")
        venue = fields.create(conn, name="Venue", type="text", created_by=ada.id)
        secret_note = fields.create(conn, name="Chairs' note", type="text", created_by=ada.id)
        fields.add_column(conn, public, venue)
        fields.add_column(conn, private, secret_note)
    shared = make_task(db, ada, public, "Draft the call", program)
    hidden = make_task(db, ada, private, "Pick the hotel", budget)
    with db.write() as conn:
        tasks.add_home(conn, shared, private, budget)
        fields.set_value(conn, shared, fields.get(conn, venue), "Hall B")
        fields.set_value(conn, shared, fields.get(conn, secret_note), "Chairs only")
        team = teams.create(conn, name="Program committee", colour="lilac")
        teams.add_member(conn, team, bo.id)
        tasks.update(conn, shared, {"team_id": team, "due_date": "2026-12-15"})

    # 7. Bo (signed in from joining) mints a key in settings; the secret is shown once.
    key_id, secret = mint(browser, "Bo's assistant")
    assert key_id.startswith("ck_") and len(key_id) == 19 and len(secret) >= 43
    stored = db.read.execute("SELECT * FROM api_key WHERE key_id = ?", (key_id,)).fetchone()
    assert stored["user_id"] == bo.id
    assert stored["secret_hash"] == hashlib.sha256(secret.encode()).hexdigest()
    listed = browser.get("/settings").text
    assert "Bo&#39;s assistant" in listed and key_id in listed and secret not in listed
    assert "never used" in listed

    # It trades the pair for a token and lists the public project's tasks.
    client.cookies.clear()
    auth = bearer(client, key_id, secret)
    assert db.read.execute(
        "SELECT last_used_at FROM api_key WHERE key_id = ?", (key_id,)
    ).fetchone()[0]
    assert client.get("/api/v1/me", headers=auth).json()["username"] == "bo"

    projects = client.get("/api/v1/projects", headers=auth).json()
    names = {p["name"] for p in projects}
    assert "Conference" in names and "Chairs only" not in names
    (conference,) = [p for p in projects if p["id"] == public]
    assert conference["sections"] == [{"id": program, "name": "Program"}]

    listing = client.get(f"/api/v1/projects/{public}/tasks", headers=auth)
    assert listing.status_code == 200
    (row,) = listing.json()
    assert row["id"] == shared and row["title"] == "Draft the call"
    assert row["section_id"] == program and row["section"] == "Program"
    assert row["team"] == {"id": team, "name": "Program committee"}
    assert row["due_date"] == "2026-12-15" and row["completed"] is False
    assert row["homes"] == [
        {"project_id": public, "project": "Conference", "section_id": program, "section": "Program"}
    ]
    assert row["fields"] == {"Venue": "Hall B"} and row["field_ids"] == {"Venue": venue}

    # Never the private project, its chip, its section or its field, by any route.
    for url in (f"/api/v1/projects/{private}", f"/api/v1/projects/{private}/tasks"):
        assert client.get(url, headers=auth).status_code == 404
    assert client.get(f"/api/v1/tasks/{hidden}", headers=auth).json() == {"error": "not found"}
    detail = client.get(f"/api/v1/tasks/{shared}", headers=auth)
    mine = client.get("/api/v1/my-tasks", headers=auth)
    assert [t["id"] for t in mine.json()] == [shared]  # through the team
    for answer in (listing, detail, mine):
        assert "Chairs" not in answer.text and "Budget" not in answer.text

    # Ada still sees both homes and both fields.
    client.cookies.clear()
    browser.sign_in("ada", ADMIN_PW)
    ada_key = mint(browser)
    client.cookies.clear()
    seen = client.get(f"/api/v1/tasks/{shared}", headers=bearer(client, *ada_key)).json()
    assert {h["project"] for h in seen["homes"]} == {"Conference", "Chairs only"}
    assert seen["fields"] == {"Venue": "Hall B", "Chairs' note": "Chairs only"}


# Keys and tokens -------------------------------------------------------------------------------


def test_minting_needs_a_label_and_lists_only_your_own_keys(people, browser, db):
    ada, _ = people
    sign_in(browser, "ada")
    refused = browser.post("/settings/keys", {"label": "  "}, htmx=True)
    assert "Give the key a label" in refused.text and "new-key-secret" not in refused.text
    ada_key, _ = mint(browser, "Ada's laptop")
    sign_in(browser, "bo")
    mint(browser, "Bo's phone")
    page = browser.get("/settings").text
    assert "Bo&#39;s phone" in page and "Ada&#39;s laptop" not in page and ada_key not in page
    (ada_row,) = api_keys.of_user(db.read, ada.id)
    # Bo can't revoke Ada's key.
    assert browser.post(f"/settings/keys/{ada_row['id']}/revoke", htmx=True).status_code == 404
    assert api_keys.of_user(db.read, ada.id)


def test_revoking_a_key_ends_the_exchange_and_its_tokens(client, db, browser, bo_api):
    key_id, secret, auth = bo_api
    assert client.get("/api/v1/me", headers=auth).status_code == 200
    sign_in(browser, "bo")
    (row,) = api_keys.of_user(db.read, users.by_login(db.read, "bo").id)
    revoked = browser.post(f"/settings/keys/{row['id']}/revoke", htmx=True)
    assert revoked.status_code == 200 and key_id not in revoked.text
    client.cookies.clear()
    assert client.get("/api/v1/me", headers=auth).status_code == 401
    refused = exchange(client, key_id, secret)
    assert refused.status_code == 401
    assert refused.json() == {"error": "That key id and secret didn't work."}


def test_every_refusal_is_the_same(client, db, people, bo_api):
    key_id, secret, _ = bo_api
    wrong_secret = exchange(client, key_id, secret + "x")
    unknown = exchange(client, "ck_nothinghere000", secret)
    with db.write() as conn:
        users.set_disabled(conn, people[1].id, True)
    disabled = exchange(client, key_id, secret)
    for answer in (wrong_secret, unknown, disabled):
        assert answer.status_code == 401
        assert answer.json() == {"error": "That key id and secret didn't work."}


def test_a_new_password_ends_api_tokens(client, browser, bo_api):
    key_id, secret, auth = bo_api
    sign_in(browser, "bo")
    new_pw = "a brand new passphrase"
    changed = browser.post(
        "/settings/password",
        {"current": PASSWORD, "password": new_pw, "again": new_pw},
        htmx=True,
    )
    assert "Saved" in changed.text
    client.cookies.clear()
    assert client.get("/api/v1/me", headers=auth).status_code == 401
    # The key itself still works: a fresh token carries the new epoch.
    assert client.get("/api/v1/me", headers=bearer(client, key_id, secret)).status_code == 200


def test_a_session_cookie_does_not_open_the_api(client, people, browser):
    sign_in(browser, "bo")
    assert browser.get("/settings").status_code == 200
    for url in ("/api/v1/me", "/api/v1/projects", "/api/v1/my-tasks"):
        answer = client.get(url)
        assert answer.status_code == 401 and answer.json() == {"error": "not signed in"}
    session = client.cookies["cairn_session"]
    client.cookies.clear()
    assert client.get("/api/v1/me", headers={"Authorization": f"Bearer {session}"}).status_code == (
        401
    )


def test_an_api_token_does_not_open_pages(client, bo_api):
    _, _, auth = bo_api
    for url in ("/", "/settings", "/admin"):
        answer = client.get(url, headers=auth, follow_redirects=False)
        assert answer.status_code in (302, 303), url
        assert answer.headers["location"].startswith("/login")
    # Nor as a cookie.
    client.cookies.set("cairn_session", auth["Authorization"].split()[1])
    assert client.get("/settings", follow_redirects=False).status_code in (302, 303)


def test_token_exchange_counts_only_wrong_tries_per_address(client, bo_api):
    """The rule end to end from one address; `test_token_limits.py` covers two."""
    key_id, secret, _ = bo_api  # one exchange already
    for _ in range(19):  # nineteen of the twenty wrong tries that stop an address
        assert exchange(client, key_id, "wrong").status_code == 401
    # A right exchange costs nothing, so the address still has its last try.
    for _ in range(3):
        assert exchange(client, key_id, secret).status_code == 200
    assert exchange(client, "ck_onemore0000000", "wrong").status_code == 401
    slowed = exchange(client, key_id, secret)
    assert slowed.status_code == 429 and "Too many tries" in slowed.json()["error"]


# Reads -----------------------------------------------------------------------------------------


def test_people_and_teams(client, db, people, browser, bo_api):
    ada, _ = people
    _, _, auth = bo_api
    with db.write() as conn:
        team = teams.create(conn, name="Ethics board", colour="sage")
        teams.add_member(conn, team, ada.id)
        users.create(
            conn,
            username="cy",
            display_name="Cy Example",
            email="cy@example.org",
            password_hash="x",
        )
        users.set_disabled(conn, users.by_login(conn, "cy").id, True)
    listed = client.get("/api/v1/users", headers=auth).json()
    assert [p["username"] for p in listed] == ["ada", "bo"]
    assert all("email" not in p for p in listed)
    assert client.get("/api/v1/teams", headers=auth).json() == [
        {
            "id": team,
            "name": "Ethics board",
            "slug": "ethics-board",
            "colour": "sage",
            "description": "",
            "member_ids": [ada.id],
        }
    ]
    sign_in(browser, "ada")
    ada_key = mint(browser)
    client.cookies.clear()
    as_admin = client.get("/api/v1/users", headers=bearer(client, *ada_key)).json()
    assert [p["email"] for p in as_admin] == ["ada@example.org", "bo@example.org"]


def test_project_tasks_in_list_order_with_completed_on_request(client, db, people, bo_api):
    ada, _ = people
    _, _, auth = bo_api
    project = make_project(db, ada, "Workshop")
    with db.write() as conn:
        later = sections.create(conn, project, "Later")
        first = sections.create(conn, project, "First")
        sections.move(conn, first, above=None, below=later)
    a = make_task(db, ada, project, "In later", later)
    b = make_task(db, ada, project, "In first", first)
    c = make_task(db, ada, project, "Loose")
    d = make_task(db, ada, project, "Done already", first)
    with db.write() as conn:
        tasks.set_done(conn, d, True)
        tasks.create(conn, title="A subtask", created_by=ada.id, parent_id=b)
    url = f"/api/v1/projects/{project}/tasks"
    assert [t["id"] for t in client.get(url, headers=auth).json()] == [c, b, a]
    every = client.get(url, params={"completed": "true"}, headers=auth).json()
    assert [t["id"] for t in every] == [c, b, d, a]
    assert next(t for t in every if t["id"] == d)["completed"] is True
    detail = client.get(f"/api/v1/tasks/{b}", headers=auth).json()
    assert [s["title"] for s in detail["subtasks"]] == ["A subtask"]
    assert detail["people"] == [] and detail["comments"] == []
    assert client.get("/api/v1/tasks/99999", headers=auth).status_code == 404


def test_task_detail_has_people_comments_and_typed_fields(client, db, people, bo_api):
    ada, bo = people
    _, _, auth = bo_api
    project = make_project(db, ada, "Workshop")
    task = make_task(db, ada, project, "Book the room")
    with db.write() as conn:
        tasks.set_person(conn, task, bo.id, "interested")
        conn.execute(
            "INSERT INTO comment (task_id, author_id, body) VALUES (?, ?, ?)",
            (task, ada.id, "Room 2 is free."),
        )
        size = fields.create(
            conn, name="Seats", type="number", created_by=ada.id, settings={"precision": 0}
        )
        tags = fields.create(conn, name="Tags", type="multi_select", created_by=ada.id)
        who = fields.create(conn, name="Owner", type="person", created_by=ada.id)
        red = fields.add_option(conn, tags, "Urgent", "rose")
        for f in (size, tags, who):
            fields.add_column(conn, project, f)
        fields.set_value(conn, task, fields.get(conn, size), "40")
        fields.set_value(conn, task, fields.get(conn, tags), str(red))
    detail = client.get(f"/api/v1/tasks/{task}", headers=auth).json()
    assert detail["people"] == [{"id": bo.id, "display_name": "Bo Example", "role": "interested"}]
    assert detail["comments"][0]["author"] == {"id": ada.id, "name": "Ada Example"}
    assert detail["comments"][0]["body"] == "Room 2 is free."
    assert detail["fields"] == {
        "Seats": 40.0,
        "Tags": [{"id": red, "label": "Urgent"}],
        "Owner": None,
    }


# Writes ----------------------------------------------------------------------------------------


def test_create_and_patch_a_task(client, db, people, bo_api):
    ada, bo = people
    _, _, auth = bo_api
    project = make_project(db, ada, "Workshop")
    make_editor(db, project, bo)
    with db.write() as conn:
        first = sections.create(conn, project, "First")
        second = sections.create(conn, project, "Second")
        team = teams.create(conn, name="Program committee", colour="lilac")
    made = client.post(
        f"/api/v1/projects/{project}/tasks",
        headers=auth,
        json={
            "title": "  Write the   agenda ",
            "notes": "Two sessions.",
            "section_id": first,
            "assignee_id": bo.id,
            "team_id": team,
            "start_date": "2026-12-01",
            "due_date": "2026-12-10",
        },
    )
    assert made.status_code == 201, made.text
    task = made.json()
    assert task["title"] == "Write the agenda" and task["notes"] == "Two sessions."
    assert task["assignee"] == {"id": bo.id, "name": "Bo Example"}
    assert task["team"]["id"] == team
    assert (task["start_date"], task["due_date"]) == ("2026-12-01", "2026-12-10")
    assert task["homes"][0]["section_id"] == first
    assert tasks.get(db.read, task["id"])["created_by"] == bo.id
    mine = client.get("/api/v1/my-tasks", headers=auth).json()
    assert [t["id"] for t in mine] == [task["id"]]

    url = f"/api/v1/tasks/{task['id']}"
    changed = client.patch(
        url,
        headers=auth,
        json={"title": "Final agenda", "due_date": None, "section_id": second, "completed": True},
    )
    assert changed.status_code == 200, changed.text
    after = changed.json()
    assert after["title"] == "Final agenda" and after["due_date"] is None
    assert after["completed"] is True and after["completed_at"]
    assert after["homes"][0]["section_id"] == second
    assert after["start_date"] == "2026-12-01"  # untouched
    out = client.patch(url, headers=auth, json={"section_id": None, "project_id": project})
    assert out.json()["homes"][0]["section_id"] is None
    reopened = client.patch(url, headers=auth, json={"completed": False, "assignee_id": None})
    assert reopened.json()["completed"] is False and reopened.json()["assignee"] is None


def test_writes_follow_visibility(client, db, people, bo_api):
    ada, _ = people
    _, _, auth = bo_api
    private = make_project(db, ada, "Chairs only", "private")
    hidden = make_task(db, ada, private, "Pick the hotel")
    assert (
        client.post(
            f"/api/v1/projects/{private}/tasks", headers=auth, json={"title": "Sneak in"}
        ).status_code
        == 404
    )
    assert client.patch(f"/api/v1/tasks/{hidden}", headers=auth, json={"title": "x"}).json() == {
        "error": "not found"
    }
    assert tasks.get(db.read, hidden)["title"] == "Pick the hotel"


@pytest.mark.parametrize(
    ("body", "message"),
    [
        ({"title": "x", "due_date": "12/10/2026"}, "due_date: Dates are YYYY-MM-DD."),
        ({"title": "x", "start_date": "2026-13-01"}, "date"),
        ({"title": "x", "colour": "red"}, "unknown field `colour`"),
        ({"title": "x", "team_id": "one"}, "team_id: Expected `int | null`"),
        ({"notes": "no title"}, "missing required field `title`"),
        ({"title": "   "}, "A task needs a title."),
        ({"title": "x", "assignee_id": 99999}, "That person isn't here."),
        ({"title": "x", "team_id": 99999}, "That team isn't here."),
        ({"title": "x", "section_id": "OTHER"}, "That section isn't in this project."),
    ],
)
def test_create_validation(client, db, people, bo_api, body, message):
    ada, bo = people
    _, _, auth = bo_api
    project = make_project(db, ada, "Workshop")
    other = make_project(db, ada, "Elsewhere")
    make_editor(db, project, bo)
    with db.write() as conn:
        other_section = sections.create(conn, other, "There")
    if body.get("section_id") == "OTHER":
        body = {**body, "section_id": other_section}
    before = db.read.execute("SELECT count(*) FROM task").fetchone()[0]
    answer = client.post(f"/api/v1/projects/{project}/tasks", headers=auth, json=body)
    assert answer.status_code == 400, answer.text
    assert message in answer.json()["error"]
    assert db.read.execute("SELECT count(*) FROM task").fetchone()[0] == before


@pytest.mark.parametrize(
    ("body", "message"),
    [
        ({"title": ""}, "A task needs a title."),
        ({"due_date": "tomorrow"}, "due_date: Dates are YYYY-MM-DD."),
        ({"completed": "yes"}, "Expected `bool`"),
        ({"section_id": None}, "send the project_id too"),
        ({"project_id": 1}, "Send project_id only with section_id"),
        ({"section_id": "OTHER"}, "The task isn't in that project."),
        ({"title": "Renamed", "assignee_id": 99999}, "That person isn't here."),
    ],
)
def test_patch_validation(client, db, people, bo_api, body, message):
    ada, bo = people
    _, _, auth = bo_api
    project = make_project(db, ada, "Workshop")
    other = make_project(db, ada, "Elsewhere")
    make_editor(db, project, bo)
    with db.write() as conn:
        other_section = sections.create(conn, other, "There")
    task = make_task(db, ada, project, "Keep me")
    if body.get("section_id") == "OTHER":
        body = {"section_id": other_section}
    answer = client.patch(f"/api/v1/tasks/{task}", headers=auth, json=body)
    assert answer.status_code == 400, answer.text
    assert message in answer.json()["error"]
    assert tasks.get(db.read, task)["title"] == "Keep me"  # nothing half-applied


def test_malformed_json_is_a_400(client, bo_api):
    _, _, auth = bo_api
    answer = client.post(
        "/api/v1/auth/token", content=b"{not json", headers={"content-type": "application/json"}
    )
    assert answer.status_code == 400 and "error" in answer.json()
    bad = client.get("/api/v1/my-tasks", params={"completed": "maybe"}, headers=auth)
    assert bad.status_code == 400 and "error" in bad.json()


def test_patch_logs_completion_once_and_takes_fields_alone(client, db, people, bo_api):
    """Review finding 4: completion was logged only beside `fields`, and `fields` alone crashed."""
    ada, bo = people
    _, _, auth = bo_api
    project = make_project(db, ada, "Workshop")
    make_editor(db, project, bo)
    task = make_task(db, ada, project, "Print badges")

    def completions() -> list[tuple[str, str]]:
        rows = db.read.execute(
            "SELECT before, after FROM activity WHERE target_kind = 'task' AND target_id = ?"
            " AND field = 'completed' ORDER BY id",
            (task,),
        )
        return [tuple(r) for r in rows]

    assert (
        client.patch(f"/api/v1/tasks/{task}", headers=auth, json={"fields": {}}).status_code == 200
    )
    assert completions() == []
    done = client.patch(f"/api/v1/tasks/{task}", headers=auth, json={"completed": True})
    assert done.status_code == 200, done.text
    assert completions() == [("false", "true")]
    again = client.patch(
        f"/api/v1/tasks/{task}", headers=auth, json={"completed": True, "fields": {}}
    )
    assert again.status_code == 200, again.text
    assert completions() == [("false", "true")]


def test_a_section_in_a_private_project_answers_like_a_missing_one(client, db, people, bo_api):
    """Review finding: moving a task to a section of a project you can't see said "the task
    isn't in that project", revealing that the section exists."""
    ada, bo = people
    _, _, auth = bo_api
    shared = make_project(db, ada, "Workshop")
    secret = make_project(db, ada, "Ada's private", visibility="private")
    make_editor(db, shared, bo)
    task = make_task(db, ada, shared, "Print badges")
    with db.write() as conn:
        hidden = sections.create(conn, secret, "Hidden")
    private = client.patch(f"/api/v1/tasks/{task}", headers=auth, json={"section_id": hidden})
    missing = client.patch(f"/api/v1/tasks/{task}", headers=auth, json={"section_id": 999999})
    assert private.status_code == missing.status_code == 400
    assert private.json() == missing.json()
