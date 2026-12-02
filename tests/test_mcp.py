"""Slice 10: the MCP at `/mcp` (B20), driven by FastMCP's own client over HTTP, in process.

The client's HTTP calls go through the app's test client (`Bridge`), so they reach the same
Litestar app, lifespan and database the rest of the tests use; nothing listens on a port.
"""

from __future__ import annotations

import asyncio
import json
import socket
from typing import Any

import anyio
import httpx2
import pytest
from fastmcp import Client
from fastmcp.client.transports import StreamableHttpTransport
from fastmcp.exceptions import ToolError

from cairn.auth import limits
from cairn.db import activity, api_keys, attachments, comments, tasks
from cairn.web import mcp
from tests import test_editing
from tests.test_api import mint
from tests.test_editing import snapshot
from tests.test_projects import make_project, make_task, sign_in

URL = "http://127.0.0.1:8000/mcp"
TOOLS = {
    "my_tasks",
    "list_projects",
    "list_tasks",
    "get_task",
    "list_teams",
    "list_people",
    "create_task",
    "update_task",
    "complete_task",
    "add_comment",
    "list_attachments",
    "add_link",
    "list_fields",
    "add_field_to_project",
    "create_field",
    "search",
}


@pytest.fixture
def db(client):
    return client.app.state.db


# Ada (an admin), Bo, Cy and Di; Ada's public project, a task Bo's team owns and one no one does.
people = test_editing.people
world = test_editing.world


class Bridge(httpx2.AsyncBaseTransport):
    """An httpx2 transport (what FastMCP's client speaks) over the app's test client."""

    def __init__(self, client) -> None:
        self.client = client

    async def handle_async_request(self, request: httpx2.Request) -> httpx2.Response:
        body = await request.aread()
        headers = [(k, v) for k, v in request.headers.multi_items() if k.lower() != "host"]

        def send():
            return self.client.request(
                request.method, str(request.url), headers=headers, content=body
            )

        answer = await anyio.to_thread.run_sync(send)
        return httpx2.Response(
            answer.status_code, headers=answer.headers.multi_items(), content=answer.content
        )


def transport(client, credential: str | None) -> StreamableHttpTransport:
    headers = {"Authorization": f"Bearer {credential}"} if credential else {}

    def factory(**options: Any) -> httpx2.AsyncClient:
        return httpx2.AsyncClient(transport=Bridge(client), **options)

    return StreamableHttpTransport(URL, headers=headers, httpx_client_factory=factory)


class Session:
    """One person's MCP client: `call(tool, **arguments)` answers the tool's data, or raises
    `ToolError` with its message."""

    def __init__(self, client, credential: str | None) -> None:
        self.client = client
        self.credential = credential

    async def _run(self, work):
        async with Client(transport(self.client, self.credential)) as session:
            return await work(session)

    def run(self, work):
        return asyncio.run(self._run(work))

    def call(self, name: str, /, **arguments: Any) -> Any:
        async def work(session):
            return (await session.call_tool(name, arguments)).data

        return self.run(work)

    def refusal(self, name: str, /, **arguments: Any) -> str:
        with pytest.raises(ToolError) as refused:
            self.call(name, **arguments)
        return str(refused.value)


def key_for(client, browser, username: str) -> tuple[str, str]:
    """A key minted in this person's settings, cookies cleared after."""
    sign_in(browser, username)
    made = mint(browser, "Assistant")
    client.cookies.clear()
    return made


def session_for(client, browser, username: str) -> Session:
    key_id, secret = key_for(client, browser, username)
    return Session(client, f"{key_id}.{secret}")


def unchanged(db) -> list[str]:
    """`snapshot` without the keys' table, whose `last_used_at` every request stamps."""
    return [line for line in snapshot(db) if not line.startswith('INSERT INTO "api_key"')]


def history(db, task_id: int) -> list[tuple[str, bool, Any]]:
    """A task's activity, oldest first: (field, via_api, after)."""
    rows = db.read.execute(
        "SELECT field, via_api, after FROM activity WHERE target_kind = 'task' AND target_id = ?"
        " ORDER BY id",
        (task_id,),
    ).fetchall()
    return [(r["field"], bool(r["via_api"]), json.loads(r["after"])) for r in rows]


# Auth ---------------------------------------------------------------------------------------


def initialize(client, headers: dict[str, str]):
    """A raw MCP `initialize` POST, to see what the door answers before any MCP."""
    return client.post(
        "/mcp",
        headers={"Accept": "application/json, text/event-stream", **headers},
        json={
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {
                "protocolVersion": "2025-06-18",
                "capabilities": {},
                "clientInfo": {"name": "test", "version": "0"},
            },
        },
    )


def test_a_request_needs_a_live_key(client, db, people, browser):
    _ada, bo, *_ = people
    key_id, secret = key_for(client, browser, "bo")

    nothing = initialize(client, {})
    assert nothing.status_code == 401
    assert nothing.json() == {"error": mcp.NO_KEY}
    assert nothing.headers["www-authenticate"].startswith("Bearer")
    for wrong in (
        f"{key_id}.not-the-secret",
        f"{key_id}",
        "ck_unknownkey000000.whatever",
        secret,
    ):
        answer = initialize(client, {"Authorization": f"Bearer {wrong}"})
        assert answer.status_code == 401, wrong
        assert answer.json() == {"error": "That key id and secret didn't work."}
    # A JWT from the token exchange is not the key, and a session cookie is no key at all.
    token = client.post("/api/v1/auth/token", json={"key_id": key_id, "secret": secret}).json()
    assert (
        initialize(client, {"Authorization": f"Bearer {token['access_token']}"}).status_code == 401
    )
    sign_in(browser, "bo")
    assert initialize(client, {}).status_code == 401
    client.cookies.clear()

    # The right key gets in, and the key's last use is stamped.
    with db.write() as conn:
        conn.execute("UPDATE api_key SET last_used_at = NULL WHERE key_id = ?", (key_id,))
    session = Session(client, f"{key_id}.{secret}")
    names = session.run(lambda s: s.list_tools())
    assert {t.name for t in names} == TOOLS
    used = db.read.execute("SELECT last_used_at FROM api_key WHERE key_id = ?", (key_id,))
    assert used.fetchone()[0]
    ok = initialize(client, {"Authorization": f"Bearer {key_id}.{secret}"})
    assert ok.status_code == 200 and ok.json()["result"]["serverInfo"]["name"] == "Cairn"

    # Revoked: refused at once, the same 401.
    with db.write() as conn:
        (row,) = api_keys.of_user(conn, bo.id)
        api_keys.revoke(conn, bo.id, row["id"])
    answer = initialize(client, {"Authorization": f"Bearer {key_id}.{secret}"})
    assert answer.status_code == 401
    with pytest.raises(Exception, match="error response"):  # the client can't connect
        session.call("my_tasks")

    # A disabled person's key is refused too.
    key_id, secret = key_for(client, browser, "bo")
    with db.write() as conn:
        conn.execute("UPDATE user SET disabled = 1 WHERE id = ?", (bo.id,))
    assert initialize(client, {"Authorization": f"Bearer {key_id}.{secret}"}).status_code == 401


def test_failed_keys_are_rate_limited_per_address_only(client, db, people, browser):
    """Only wrong keys count, per address; no one can lock a key out by knowing its id."""
    key_id, secret = key_for(client, browser, "bo")
    good = {"Authorization": f"Bearer {key_id}.{secret}"}
    # The right key isn't counted: a standing connection sends it on every request.
    for _ in range(limits.MCP.attempts + 5):
        assert initialize(client, good).status_code == 200
    # Successful token exchanges don't spend /mcp's tries either.
    for _ in range(25):  # more than the exchange's twenty
        assert (
            client.post("/api/v1/auth/token", json={"key_id": key_id, "secret": secret}).status_code
            == 200
        )
    assert initialize(client, good).status_code == 200
    # Wrong secrets run out the address's tries, after which even the right key waits there.
    for _ in range(limits.MCP.attempts):
        assert initialize(client, {"Authorization": f"Bearer {key_id}.wrong"}).status_code == 401
    slowed = initialize(client, good)
    assert slowed.status_code == 429
    assert slowed.json() == {"error": "Too many tries. Wait a few minutes, then try again."}
    # From another address the real key still works: wrong tries for its id locked nothing.
    limits.MCP.reset()
    assert initialize(client, good).status_code == 200


def test_a_burst_of_wrong_keys_cant_slip_past_the_limit(client, db, people, browser):
    """Review finding: check, verify and record were separate steps, so concurrent requests
    got past the limit. A slot is now reserved before the key is checked."""
    from concurrent.futures import ThreadPoolExecutor

    from cairn.web.mcp import authenticate

    key_id, _ = key_for(client, browser, "bo")

    from litestar import Request

    def attempt(_):
        scope = {
            "type": "http",
            "app": client.app,
            "method": "POST",
            "path": "/mcp",
            "headers": [(b"authorization", f"Bearer {key_id}.wrong".encode())],
            "client": ("198.51.100.7", 1),
            "query_string": b"",
            "litestar_app": client.app,
        }
        return authenticate(Request(scope))[0]

    with ThreadPoolExecutor(max_workers=32) as pool:
        statuses = list(pool.map(attempt, range(100)))
    assert statuses.count(401) == limits.MCP.attempts
    assert statuses.count(429) == 100 - limits.MCP.attempts


def test_mcp_is_outside_csrf_and_sessions(client, people, browser):
    """A POST with no CSRF token and no cookie reaches the key check, not a CSRF refusal or
    a redirect to sign in; a trailing slash is the same endpoint."""
    key_id, secret = key_for(client, browser, "bo")
    for path in ("/mcp", "/mcp/"):
        answer = client.post(path, json={})
        assert answer.status_code == 401 and answer.json() == {"error": mcp.NO_KEY}
    ok = initialize(client, {"Authorization": f"Bearer {key_id}.{secret}"})
    assert ok.status_code == 200


# The tools ----------------------------------------------------------------------------------


def test_reads(client, db, people, world, browser):
    ada, bo, cy, _di = people
    w = world
    private = make_project(db, ada, "Chairs only", "private")
    hidden = make_task(db, ada, private, "Pick the hotel")
    with db.write() as conn:
        tasks.add_home(conn, w.owned, private, None)
        sub = tasks.create(conn, title="Ask the dean", created_by=ada.id, parent_id=w.owned)
        tasks.set_person(conn, w.owned, cy.id, "interested")
        comments.add(conn, w.owned, ada.id, "Draft by Friday")
        tasks.update(conn, w.owned, {"due_date": "2026-12-15"})
        attachments.add_link(
            conn,
            activity.Actor(ada.id),
            attachments.Target("task", w.owned),
            "https://docs.google.com/spreadsheets/d/1Xmpl/edit",
            "Budget",
        )
    bo_mcp = session_for(client, browser, "bo")

    mine = bo_mcp.call("my_tasks")
    assert [t["title"] for t in mine] == ["Draft the call"]  # through the Program committee
    (owned,) = mine
    assert owned["team"] == {"id": w.committee, "name": "Program committee"}
    assert owned["due_date"] == "2026-12-15"
    assert [h["project"] for h in owned["homes"]] == ["Conference"]  # never the private one

    listed = bo_mcp.call("list_projects")
    names = [p["name"] for p in listed]
    assert "Conference" in names and "Chairs only" not in names
    (conference,) = [p for p in listed if p["id"] == w.conference]
    assert conference["sections"] == [
        {"id": w.program, "name": "Program"},
        {"id": w.later, "name": "Later"},
    ]

    in_project = bo_mcp.call("list_tasks", project_id=w.conference)
    assert [t["title"] for t in in_project] == ["Draft the call", "Book the hall"]
    assert in_project[0]["section"] == "Program"
    with db.write() as conn:
        tasks.set_done(conn, w.stray, True)
    assert len(bo_mcp.call("list_tasks", project_id=w.conference)) == 1
    done = bo_mcp.call("list_tasks", project_id=w.conference, include_completed=True)
    assert len(done) == 2

    detail = bo_mcp.call("get_task", task_id=w.owned)
    assert detail["subtasks"][0]["id"] == sub
    assert detail["people"] == [{"id": cy.id, "display_name": "Cy Example", "role": "interested"}]
    assert [c["body"] for c in detail["comments"]] == ["Draft by Friday"]
    assert [h["project_id"] for h in detail["homes"]] == [w.conference]
    assert set(detail["fields"]) == {"Venue", "Stage"}
    (link,) = detail["attachments"]
    assert link["kind"] == "link" and link["provider"]["label"] == "Google Sheets"
    assert bo_mcp.call("list_attachments", task_id=w.owned) == detail["attachments"]
    assert bo_mcp.call("list_attachments", project_id=w.conference) == []
    assert "exactly one" in bo_mcp.refusal("list_attachments")

    teams_listed = {t["name"]: t for t in bo_mcp.call("list_teams")}
    assert teams_listed["Program committee"]["member_ids"] == [bo.id]
    everyone = bo_mcp.call("list_people")
    assert [p["username"] for p in everyone if p.get("you")] == ["bo"]
    assert all("email" not in p for p in everyone)  # an admin's view only
    ada_mcp = session_for(client, browser, "ada")
    assert all("email" in p for p in ada_mcp.call("list_people"))

    # Invisible is not found, exactly like missing.
    for name, arguments in (
        ("get_task", {"task_id": hidden}),
        ("get_task", {"task_id": 99999}),
        ("list_tasks", {"project_id": private}),
        ("list_attachments", {"project_id": private}),
        ("update_task", {"task_id": hidden, "title": "Mine now"}),
        ("complete_task", {"task_id": hidden}),
        ("add_comment", {"task_id": hidden, "body": "Hello"}),
        ("add_link", {"task_id": hidden, "url": "https://example.org/x"}),
        ("create_task", {"project_id": private, "title": "Sneak in"}),
    ):
        assert bo_mcp.refusal(name, **arguments) == "not found", name
    assert tasks.get(db.read, hidden)["title"] == "Pick the hotel"


def test_writes_as_the_owner_logged_via_the_api(client, db, people, world, browser):
    ada, _bo, cy, _di = people
    w = world
    ada_mcp = session_for(client, browser, "ada")

    made = ada_mcp.call(
        "create_task",
        project_id=w.conference,
        title="Order the badges",
        notes="Two hundred, *lanyards* too",
        section_id=w.later,
        assignee_id=cy.id,
        team_id=w.volunteers,
        due_date="2026-12-01",
        start_date="2026-11-20",
    )
    task_id = made["id"]
    assert made["assignee"] == {"id": cy.id, "name": "Cy Example"}
    assert made["team"]["id"] == w.volunteers and made["due_date"] == "2026-12-01"
    assert made["homes"][0]["section_id"] == w.later
    assert made["attachments"] == []

    changed = ada_mcp.call(
        "update_task",
        task_id=task_id,
        title="Order the name badges",
        section_id=w.program,
        clear=["due_date", "assignee_id"],
    )
    assert changed["title"] == "Order the name badges"
    assert changed["due_date"] is None and changed["assignee"] is None
    assert changed["homes"][0]["section_id"] == w.program
    assert ada_mcp.call("complete_task", task_id=task_id)["completed"] is True
    assert ada_mcp.call("complete_task", task_id=task_id, completed=False)["completed"] is False
    assert ada_mcp.call("update_task", task_id=task_id, completed=True)["completed"] is True

    comment = ada_mcp.call("add_comment", task_id=task_id, body="Ordered from the usual place")
    assert comment["author"] == {"id": ada.id, "name": "Ada Example"}
    link = ada_mcp.call(
        "add_link", task_id=task_id, url="https://drive.google.com/drive/folders/1Xmpl"
    )
    assert link["kind"] == "link" and link["provider"]["slug"] == "googledrive"
    on_project = ada_mcp.call(
        "add_link", project_id=w.conference, url="https://example.org/plan", title="Floor plan"
    )
    assert on_project["name"] == "Floor plan" and on_project["project_id"] == w.conference

    logged = history(db, task_id)
    assert logged and all(via for _, via, _ in logged), logged
    fields_logged = [f for f, _, _ in logged]
    for field in ("title", "due_date", "assignee_id", "completed", "comment", "attachment"):
        assert any(f.startswith(field) for f in fields_logged), (field, fields_logged)
    actors = db.read.execute(
        "SELECT DISTINCT actor_id FROM activity WHERE target_id = ? AND target_kind = 'task'",
        (task_id,),
    ).fetchall()
    assert [a[0] for a in actors] == [ada.id]
    project_rows = activity.of_project(db.read, w.conference)
    assert any(r["field"].startswith("attachment") and r["via_api"] for r in project_rows)

    # Validation answers with the API's reasons, and changes nothing.
    other = make_project(db, ada, "Elsewhere")
    before = unchanged(db)
    assert ada_mcp.refusal("create_task", project_id=w.conference, title="x", due_date="soon") == (
        "due_date: Dates are YYYY-MM-DD."
    )
    assert ada_mcp.refusal("update_task", task_id=task_id, start_date="2026-02-30") == (
        "start_date: Dates are YYYY-MM-DD."
    )
    assert "not both" in ada_mcp.refusal(
        "update_task", task_id=task_id, due_date="2026-12-02", clear=["due_date"]
    )
    assert ada_mcp.refusal("create_task", project_id=other, title="x", section_id=w.program) == (
        "That section isn't in this project."
    )
    assert "http" in ada_mcp.refusal("add_link", task_id=task_id, url="ftp://example.org/file")
    assert unchanged(db) == before


def test_refusals_carry_the_rule(client, db, people, world, browser):
    """Bo is on the Program committee (which owns one task) and edits no project."""
    _ada, bo, _cy, _di = people
    w = world
    bo_mcp = session_for(client, browser, "bo")
    before = unchanged(db)

    refused = {
        ("create_task", "project"): bo_mcp.refusal(
            "create_task", project_id=w.conference, title="Mine"
        ),
        ("update_task", "stray"): bo_mcp.refusal("update_task", task_id=w.stray, title="Mine"),
        ("complete_task", "stray"): bo_mcp.refusal("complete_task", task_id=w.stray),
        ("update_task", "assignee"): bo_mcp.refusal(
            "update_task", task_id=w.owned, assignee_id=bo.id
        ),
        ("update_task", "team"): bo_mcp.refusal("update_task", task_id=w.owned, clear=["team_id"]),
        ("update_task", "section"): bo_mcp.refusal(
            "update_task", task_id=w.owned, section_id=w.later
        ),
        ("add_link", "project"): bo_mcp.refusal(
            "add_link", project_id=w.conference, url="https://example.org/x"
        ),
        ("add_link", "stray"): bo_mcp.refusal(
            "add_link", task_id=w.stray, url="https://example.org/x"
        ),
        ("add_field_to_project", "project"): bo_mcp.refusal(
            "add_field_to_project", project_id=w.conference, field_id=w.venue
        ),
        ("create_field", "project"): bo_mcp.refusal(
            "create_field", project_id=w.conference, name="Mine", type="text"
        ),
    }
    assert refused == {
        ("create_task", "project"): "Only this project's editors can change its tasks.",
        ("update_task", "stray"): (
            "Only the assignee, the owning team and the project's editors can change this task."
        ),
        ("complete_task", "stray"): (
            "Only the assignee, the owning team and the project's editors can change "
            "whether this task is done."
        ),
        ("update_task", "assignee"): (
            "Only the project's editors can change who this task is assigned to."
        ),
        ("update_task", "team"): "Only the project's editors can change this task's team.",
        ("update_task", "section"): (
            "Only this project's editors can change the order of its tasks."
        ),
        ("add_link", "project"): refused[("add_link", "project")],
        ("add_link", "stray"): refused[("add_link", "stray")],
        ("add_field_to_project", "project"): "Only this project's editors can change its columns.",
        ("create_field", "project"): "Only this project's editors can change its columns.",
    }
    assert refused[("add_link", "project")].startswith("Only this project's editors")
    assert refused[("add_link", "stray")].startswith("Only the assignee, the owning team")
    # A refusal of any part refuses the whole change.
    assert bo_mcp.refusal(
        "update_task", task_id=w.owned, title="Draft the call, v2", assignee_id=bo.id
    ).startswith("Only the project's editors")
    assert unchanged(db) == before

    # What the rule lets Bo do, through his team: the task's content, and comments anywhere.
    assert bo_mcp.call("update_task", task_id=w.owned, title="Draft the call, v2")["title"] == (
        "Draft the call, v2"
    )
    assert bo_mcp.call("complete_task", task_id=w.owned)["completed"] is True
    assert bo_mcp.call("add_comment", task_id=w.stray, body="I can help")["body"] == "I can help"
    assert bo_mcp.call("add_link", task_id=w.owned, url="https://example.org/draft")["id"]
    assert all(via for _, via, _ in history(db, w.owned))


def test_add_link_never_fetches(client, db, people, world, browser, monkeypatch):
    def no_network(*args, **kwargs):
        raise AssertionError("a link was fetched")

    ada_mcp = session_for(client, browser, "ada")
    with monkeypatch.context() as patched:
        patched.setattr(socket, "create_connection", no_network)
        patched.setattr(socket, "getaddrinfo", no_network)
        patched.setattr(socket.socket, "connect", no_network)
        link = ada_mcp.call(
            "add_link", task_id=world.owned, url="https://unreachable.example.org/report.pdf"
        )
    assert link["url"] == "https://unreachable.example.org/report.pdf"
    assert link["type"] == "pdf" and link["kind"] == "link"


def test_the_route_walk_leaves_mcp_to_this_file(client):
    """`tests/test_editing.py` walks every route's handlers for unsafe methods; `/mcp` is a
    mounted ASGI app with none it can see, so the walk passes it by. Its write tools are walked
    here instead (`test_refusals_carry_the_rule`), each through the same action functions, and
    so the same `can_edit`, as `/api/v1`. If the walk ever does see it, exempt it there."""
    (route,) = [r for r in client.app.routes if r.path == "/mcp"]
    assert not getattr(route, "route_handlers", [])
