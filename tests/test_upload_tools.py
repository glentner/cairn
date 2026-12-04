"""A file onto a task or a project through the MCP (`upload_file`): its bytes as base64 or as
text, and a name. Its `/api/v1` match is the multipart upload (`POST /tasks/{id}/attachments`,
`/projects/{id}/attachments`), and once the bytes are in hand both go through one function, so
the same bytes and name make the same attachment, with the same rights, refusals and history.
"""

# The made-up people and world of tests/test_editing.py are its fixtures, used here by name.
# ruff: noqa: F811

from __future__ import annotations

import base64
import dataclasses
import json

import pytest

from cairn.db import tasks
from cairn.files import Store
from cairn.web.routes import attachments as pages
from tests import samples
from tests.test_api import bearer, mint
from tests.test_editing import db, people, world  # noqa: F401
from tests.test_mcp import session_for, unchanged
from tests.test_projects import make_project, sign_in

PNG = samples.png()
NOT_FOUND = "not found"
TASK_RULE = (
    "Only the assignee, the owning team and the project's editors can change "
    "this task's attachments."
)
PROJECT_RULE = "Only this project's editors can change its attachments."
ONE_TARGET = "Give exactly one of task_id or project_id."
ONE_CONTENT = "Give exactly one of content_base64 or text."
NOT_BASE64 = "content_base64 isn't valid base64."


def b64(data: bytes) -> str:
    return base64.b64encode(data).decode()


@pytest.fixture
def store(client) -> Store:
    return Store(client.app.state.config.files)


def history(db, kind: str, target: int) -> list[tuple[str, bool]]:
    rows = db.read.execute(
        "SELECT field, via_api FROM activity WHERE target_kind = ? AND target_id = ? ORDER BY id",
        (kind, target),
    ).fetchall()
    return [(r["field"], bool(r["via_api"])) for r in rows]


def no_partials(store: Store) -> bool:
    return not store.partials.exists() or not list(store.partials.iterdir())


def rest_upload(client, browser, username: str, url: str, name: str, data: bytes):
    sign_in(browser, username)
    headers = bearer(client, *mint(browser))
    browser.client.cookies.clear()
    files = {"file": (name, data, "application/octet-stream")}
    return client.post(f"/api/v1{url}", headers=headers, files=files)


# Uploading -----------------------------------------------------------------------------------


def test_a_file_through_the_mcp_is_the_multipart_upload(client, browser, db, world, store):
    w = world
    session = session_for(client, browser, "ada")
    made = session.call("upload_file", task_id=w.owned, name="pic.txt", content_base64=b64(PNG))
    rest = rest_upload(client, browser, "ada", f"/tasks/{w.stray}/attachments", "pic.txt", PNG)
    assert rest.status_code == 201, rest.text
    other = rest.json()
    for shape in (made, other):
        for key in ("id", "added_at", "download", "task_id"):
            shape.pop(key)
    assert made == other
    assert made["kind"] == "file" and made["type"] == "image" and made["mime"] == "image/png"
    assert made["name"] == "pic.txt" and made["bytes"] == len(PNG)
    assert db.read.execute("SELECT count(*) FROM blob").fetchone()[0] == 1  # stored once
    assert history(db, "task", w.owned)[-1] == ("attachment", True)
    assert no_partials(store)


def test_text_is_stored_as_its_utf8_bytes(client, browser, db, world, store):
    w = world
    session = session_for(client, browser, "ada")
    note = "# Agenda\n\n- Café at ten\n"
    made = session.call("upload_file", project_id=w.conference, name="agenda.md", text=note)
    assert made["project_id"] == w.conference and made["type"] == "markdown"
    assert made["bytes"] == len(note.encode())
    sha = db.read.execute("SELECT sha256 FROM blob").fetchone()[0]
    assert store.path(sha).read_bytes() == note.encode()
    assert history(db, "project", w.conference)[-1] == ("attachment", True)


def test_base64_may_be_wrapped(client, browser, world):
    session = session_for(client, browser, "ada")
    wrapped = "\n".join(b64(PNG)[i : i + 76] for i in range(0, len(b64(PNG)), 76))
    made = session.call("upload_file", task_id=world.owned, name="p.png", content_base64=wrapped)
    assert made["mime"] == "image/png"


def test_the_assignee_may_attach_to_their_task(client, browser, db, world):
    session = session_for(client, browser, "bo")  # Bo's team owns the task; not an editor
    made = session.call("upload_file", task_id=world.owned, name="n.txt", text="hello")
    assert made["task_id"] == world.owned


def test_the_tool_is_described_and_annotated(client, browser, world):
    session = session_for(client, browser, "ada")
    tools = {t.name: t for t in session.run(lambda s: s.list_tools())}
    tool = tools["upload_file"]
    assert tool.annotations.destructive_hint is False
    assert not tool.annotations.read_only_hint
    assert "3 MB" in tool.description and "/api/v1" in tool.description
    for argument in ("name", "task_id", "project_id", "content_base64", "text"):
        assert tool.input_schema["properties"][argument]["description"], argument


# Names -----------------------------------------------------------------------------------------

NAMES = [
    "  report.pdf  ",
    "two\nlines.md",
    "",
    "   ",
    "x" * 400 + ".txt",
    "dir/sub/report.txt",
    "C:\\Users\\x\\notes.md",
]


@pytest.mark.parametrize("name", NAMES, ids=range(len(NAMES)))
def test_a_name_is_kept_as_a_multipart_file_name_is(client, browser, world, name):
    """The MCP's name is a file name: what's stored is what a multipart upload stores when its
    file is sent under the same name (trimmed, one line, cut to length, its last part)."""
    session = session_for(client, browser, "ada")
    made = session.call("upload_file", task_id=world.owned, name=name, text="same")
    sent = name or " "  # a part with an empty file name isn't a file; a blank one is
    rest = rest_upload(client, browser, "ada", f"/tasks/{world.owned}/attachments", sent, b"same")
    assert rest.status_code == 201, rest.text
    assert made["name"] == rest.json()["name"]


def test_a_path_keeps_only_its_last_part(client, browser, world):
    session = session_for(client, browser, "ada")
    made = session.call("upload_file", task_id=world.owned, name="dir/sub/report.txt", text="r")
    assert made["name"] == "report.txt"


# Refusals ------------------------------------------------------------------------------------


def _refusals(db, people, world) -> dict[str, tuple]:
    """(who, arguments, the refusal)."""
    ada, di = people[0], people[3]
    w = world
    secret = make_project(db, di, "Secret", visibility="private")
    with db.write() as conn:
        trashed = tasks.create(conn, title="Gone", created_by=ada.id, project_id=w.conference)
        tasks.trash(conn, trashed)
    good = {"name": "n.txt", "text": "hi"}
    return {
        "no target": ("ada", good, ONE_TARGET),
        "two targets": (
            "ada",
            {**good, "task_id": w.owned, "project_id": w.conference},
            ONE_TARGET,
        ),
        "no content": ("ada", {"name": "n.txt", "task_id": w.owned}, ONE_CONTENT),
        "two contents": (
            "ada",
            {**good, "task_id": w.owned, "content_base64": b64(b"hi")},
            ONE_CONTENT,
        ),
        "bad base64": (
            "ada",
            {"name": "x", "task_id": w.owned, "content_base64": "@@"},
            NOT_BASE64,
        ),
        "a missing task": ("ada", {**good, "task_id": 999999}, NOT_FOUND),
        "a task in the trash": ("ada", {**good, "task_id": trashed}, NOT_FOUND),
        "a hidden project": ("ada", {**good, "project_id": secret}, NOT_FOUND),
        "a hidden project, bad base64": (
            "ada",
            {"name": "x", "project_id": secret, "content_base64": "@@"},
            NOT_FOUND,
        ),
        "not the task's": ("bo", {**good, "task_id": w.stray}, TASK_RULE),
        "not the project's editor": ("bo", {**good, "project_id": w.conference}, PROJECT_RULE),
        "the rule before the bytes": (
            "bo",
            {"name": "x", "project_id": w.conference, "content_base64": "@@"},
            PROJECT_RULE,
        ),
    }


CASES = [
    "no target",
    "two targets",
    "no content",
    "two contents",
    "bad base64",
    "a missing task",
    "a task in the trash",
    "a hidden project",
    "a hidden project, bad base64",
    "not the task's",
    "not the project's editor",
    "the rule before the bytes",
]


@pytest.mark.parametrize("case", CASES)
def test_refusals_change_nothing(client, browser, db, people, world, store, case):
    who, arguments, refusal = _refusals(db, people, world)[case]
    session = session_for(client, browser, who)
    before = unchanged(db)
    assert session.refusal("upload_file", **arguments) == refusal
    assert unchanged(db) == before
    assert no_partials(store)


def test_past_the_cap_is_refused_before_anything_is_written(client, browser, db, world, store):
    config = client.app.state.config
    client.app.state.config = dataclasses.replace(config, max_upload=1024)
    session = session_for(client, browser, "ada")
    before = unchanged(db)
    refused = session.refusal(
        "upload_file", task_id=world.owned, name="big.bin", content_base64=b64(b"x" * 1025)
    )
    assert refused == "Files stop at 1 KB."
    assert unchanged(db) == before
    assert no_partials(store)
    exact = session.call(
        "upload_file", task_id=world.owned, name="ok.bin", content_base64=b64(b"x" * 1024)
    )
    assert exact["bytes"] == 1024


def test_a_request_past_the_transport_limit_is_refused_whole(client, browser, db, world, store):
    from tests.test_mcp import key_for

    key_id, secret = key_for(client, browser, "ada")
    envelope = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "tools/call",
        "params": {
            "name": "upload_file",
            "arguments": {"task_id": world.owned, "name": "big.bin", "content_base64": ""},
        },
    }
    empty = len(json.dumps(envelope, separators=(",", ":")))
    envelope["params"]["arguments"]["content_base64"] = "A" * (4 * 2**20 + 1 - empty)
    body = json.dumps(envelope, separators=(",", ":")).encode()
    assert len(body) == 4 * 2**20 + 1
    before = unchanged(db)
    answer = client.post(
        "/mcp",
        content=body,
        headers={
            "Authorization": f"Bearer {key_id}.{secret}",
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
        },
    )
    assert answer.status_code == 413
    assert unchanged(db) == before
    assert no_partials(store)


# One function once the bytes are in hand --------------------------------------------------------


def test_every_upload_goes_through_the_shared_function(client, browser, world, monkeypatch):
    calls: list[str] = []
    real = pages.attach_file

    def spy(db, store, me, who, target, received, name):
        calls.append(f"{target.kind}:{name}:{who.via_api}")
        return real(db, store, me, who, target, received, name)

    monkeypatch.setattr(pages, "attach_file", spy)
    session = session_for(client, browser, "ada")
    session.call("upload_file", task_id=world.owned, name="m.txt", text="mcp")
    rest = rest_upload(client, browser, "ada", f"/tasks/{world.owned}/attachments", "r.txt", b"r")
    assert rest.status_code == 201, rest.text
    sign_in(browser, "ada")
    page = browser.post(
        f"/t/{world.owned}/attachments",
        {},
        htmx=True,
        files={"file": ("w.txt", b"web", "text/plain")},
        headers={"cairn-pane": f"/t/{world.owned}"},
    )
    assert page.status_code == 200, page.text
    assert calls == ["task:m.txt:True", "task:r.txt:True", "task:w.txt:False"]
