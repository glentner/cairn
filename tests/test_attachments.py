"""Slice 8c: attachments (B22), through the pages and `/api/v1` alike; their files on disk,
the backups' blob check and the 30-day grace; and the pane's resize handle (B21)."""

# The made-up people and world of tests/test_editing.py are its fixtures, used here by name.
# ruff: noqa: F811

from __future__ import annotations

import asyncio
import json
import re
import socket
import sqlite3
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from litestar.testing import TestClient

from cairn import backup, files
from cairn.db import Database, activity, attachments, migrate
from cairn.db.attachments import Target
from cairn.files import Store
from tests import samples
from tests.conftest import Browser, make_settings
from tests.test_api import bearer, mint
from tests.test_editing import people, snapshot, world  # noqa: F401
from tests.test_projects import HTMX, ORIGIN, make_project, make_task, sign_in

PDF, PNG = samples.pdf(), samples.png()


@pytest.fixture
def db(client):
    return client.app.state.db


@pytest.fixture
def store(client) -> Store:
    return Store(client.app.state.config.files)


def upload(browser: Browser, url: str, name: str, content: bytes, ctype: str, **fields):
    files_ = {"file": (name, content, ctype)}
    return browser.post(url, fields, htmx=True, files=files_, headers=from_pane(url))


def from_pane(url: str) -> dict[str, str]:
    """A task's change sent from its open pane, over no list: the answer is the pane."""
    task = re.match(r"/t/\d+", url)
    return {"hx-current-url": ORIGIN + task[0]} if task else {}


def only_id(db, query: str = "SELECT id FROM attachment ORDER BY id DESC LIMIT 1") -> int:
    return db.read.execute(query).fetchone()[0]


def api_for(client, browser, username: str):
    """`/api/v1` as this person (a key minted in their settings); `.headers` has the token."""
    sign_in(browser, username)
    headers = bearer(client, *mint(browser))
    browser.client.cookies.clear()

    def call(method: str, url: str, body=None):
        return client.request(method, f"/api/v1{url}", headers=headers, json=body)

    call.headers = headers
    return call


def blobs(db) -> list[sqlite3.Row]:
    return db.read.execute("SELECT * FROM blob ORDER BY id").fetchall()


# Uploads, downloads, dedup -----------------------------------------------------------------


def test_upload_download_round_trip(client, db, people, world, browser, store):
    sign_in(browser, "ada")
    answer = upload(
        browser, f"/t/{world.owned}/attachments", "programme.pdf", PDF, "application/pdf"
    )
    assert answer.status_code in (200, 201), answer.text
    assert "programme.pdf" in answer.text and 'id="attachments-task-' in answer.text
    attachment = only_id(db)
    (blob,) = blobs(db)
    assert blob["mime"] == "application/pdf" and blob["bytes"] == len(PDF)
    on_disk = store.path(blob["sha256"])
    assert on_disk.read_bytes() == PDF
    assert on_disk.parent.name == blob["sha256"][:2]
    assert not list(store.partials.iterdir())  # nothing left half-written

    shown = browser.get(f"/a/{attachment}/file")
    assert shown.status_code == 200 and shown.content == PDF
    assert shown.headers["content-type"] == "application/pdf"
    assert shown.headers["content-disposition"].startswith("inline;")
    assert shown.headers["x-content-type-options"] == "nosniff"
    assert "no-store" in shown.headers["cache-control"]
    saved = browser.get(f"/a/{attachment}/file?download=1")
    assert saved.headers["content-disposition"].startswith("attachment;")
    assert saved.content == PDF

    # The pane lists it, with both icons; the row carries a paperclip with its count.
    pane = browser.get(f"/t/{world.owned}", headers=HTMX).text
    assert "programme.pdf" in pane and "Stored in Cairn" in pane and 'aria-label="PDF"' in pane
    listing = browser.get(f"/p/{world.conference}").text
    assert re.search(r'class="task-row__clip"[^>]*title="1 attachment"', listing)


def test_the_same_content_is_stored_once(client, db, people, world, browser, store):
    sign_in(browser, "ada")
    upload(browser, f"/t/{world.owned}/attachments", "a.csv", samples.CSV, "text/csv")
    upload(browser, f"/t/{world.stray}/attachments", "copy of a.txt", samples.CSV, "text/plain")
    upload(browser, f"/p/{world.conference}/attachments", "again.csv", samples.CSV, "text/csv")
    assert len(blobs(db)) == 1
    assert db.read.execute("SELECT count(*) FROM attachment").fetchone()[0] == 3
    assert store.stored() == [blobs(db)[0]["sha256"]]


def test_type_comes_from_the_bytes_not_the_browser(client, db, people, world, browser):
    sign_in(browser, "ada")
    # A page that says it is a PDF, and a PDF that says it is text.
    upload(browser, f"/t/{world.owned}/attachments", "agenda.pdf", samples.HTML, "application/pdf")
    lying_html = only_id(db)
    upload(browser, f"/t/{world.owned}/attachments", "notes.txt", PDF, "text/plain")
    real_pdf = only_id(db)
    mimes = {a: attachments.get(db.read, a)["mime"] for a in (lying_html, real_pdf)}
    assert mimes == {lying_html: "text/html", real_pdf: "application/pdf"}
    page = browser.get(f"/a/{lying_html}/file")
    assert page.headers["content-type"] == "application/octet-stream"
    assert page.headers["content-disposition"].startswith("attachment;")
    pdf = browser.get(f"/a/{real_pdf}/file")
    assert pdf.headers["content-type"] == "application/pdf"
    assert pdf.headers["content-disposition"].startswith("inline;")


@pytest.mark.parametrize(
    ("name", "content"),
    [("page.html", samples.HTML), ("drawing.svg", samples.SVG), ("page.png", samples.HTML)],
)
def test_html_and_svg_are_never_served_inline(client, db, people, world, browser, name, content):
    sign_in(browser, "ada")
    upload(browser, f"/t/{world.owned}/attachments", name, content, "text/html")
    attachment = only_id(db)
    for url in (f"/a/{attachment}/file", f"/a/{attachment}/file?download=1"):
        served = browser.get(url)
        assert served.headers["content-disposition"].startswith("attachment;"), url
        assert served.headers["content-type"] == "application/octet-stream"
        assert served.headers["x-content-type-options"] == "nosniff"
        assert "sandbox" in served.headers["content-security-policy"]
    # Its viewer shows the source as text, escaped, never the page.
    viewer = browser.get(f"/a/{attachment}", headers=HTMX).text
    assert "<script>alert" not in viewer and "&lt;" in viewer and "<iframe" not in viewer


def test_names_are_display_text_and_headers_are_safe(client, db, people, world, browser, store):
    sign_in(browser, "ada")
    name = 'Ré"sumé;\r\nX-Evil: 1.pdf'
    upload(browser, f"/t/{world.owned}/attachments", name, PDF, "application/pdf")
    attachment = attachments.get(db.read, only_id(db))
    assert "\n" not in attachment["name"] and "\r" not in attachment["name"]
    served = browser.get(f"/a/{attachment['id']}/file?download=1")
    header = served.headers["content-disposition"]
    assert "x-evil" not in {k.lower() for k in served.headers}
    assert header.isascii() and "\r" not in header and "\n" not in header
    fallback = re.search(r'filename="([^"]*)"', header)[1]
    assert '"' not in fallback and fallback.isascii()
    assert "filename*=UTF-8''" in header and "R%C3%A9" in header
    # Nothing on disk is named from the upload: only hashes.
    for path in store.root.rglob("*"):
        assert path.is_dir() or re.fullmatch(r"[0-9a-f]{64}", path.name), path
    assert (
        files.disposition("inline", "")
        == "inline; filename=\"download\"; filename*=UTF-8''download"
    )
    raw = files.disposition("attachment", 'a"b\\c;\r\nSet-Cookie: x=1 é')
    assert "\r" not in raw and "\n" not in raw and raw.isascii()
    assert re.search(r'filename="([^"]*)"', raw)[1] == "a_b_c_Set-Cookie: x=1 _"
    assert attachments.clean_name("one\r\ntwo\tthree", "x") == "one two three"
    assert attachments.clean_name("  ", "fallback.pdf") == "fallback.pdf"
    upload(browser, f"/t/{world.owned}/attachments", "../../etc/passwd", b"x", "text/plain")
    assert attachments.get(db.read, only_id(db))["name"] == "passwd"


# The cap ---------------------------------------------------------------------------------------


@pytest.fixture
def small(tmp_path):
    """An app whose upload cap is 64 KiB, and Ada signed in to it."""
    from cairn.web import create_app

    settings = make_settings(tmp_path / "small")
    settings = type(settings)(**{**settings.__dict__, "max_upload": 64 * 1024})
    with TestClient(app=create_app(settings), base_url="http://127.0.0.1:8000") as client:
        yield client


def _raw_post(client: TestClient, path: str, chunks: list[bytes], headers: dict[str, str]):
    """Send a body to the app chunk by chunk, straight through ASGI, counting what the app
    reads; returns (status, body, chunks read)."""
    pulled = 0
    sent: list[dict] = []

    async def receive():
        nonlocal pulled
        if pulled < len(chunks):
            pulled += 1
            return {"type": "http.request", "body": chunks[pulled - 1], "more_body": True}
        pulled += 1
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(message):
        sent.append(message)

    cookie = "; ".join(f"{k}={v}" for k, v in client.cookies.items())
    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": "POST",
        "scheme": "http",
        "path": path,
        "raw_path": path.encode(),
        "root_path": "",
        "query_string": b"",
        "headers": [(b"host", b"127.0.0.1:8000"), (b"cookie", cookie.encode())]
        + [(k.lower().encode(), v.encode()) for k, v in headers.items()],
        "client": ("127.0.0.1", 50000),
        "server": ("127.0.0.1", 8000),
        "extensions": {},
    }
    client.blocking_portal.call(client.app, scope, receive, send)
    start = next(m for m in sent if m["type"] == "http.response.start")
    body = b"".join(m.get("body", b"") for m in sent if m["type"] == "http.response.body")
    return start["status"], body, pulled


def _multipart(boundary: str, name: str, size: int, chunk: int = 8192) -> list[bytes]:
    head = (
        f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="{name}"\r\n'
        "Content-Type: application/octet-stream\r\n\r\n"
    ).encode()
    tail = f"\r\n--{boundary}--\r\n".encode()
    body = [head] + [b"x" * chunk for _ in range(size // chunk)] + [tail]
    return body


def test_an_upload_past_the_cap_is_refused_without_reading_it(small):
    from cairn.auth import passwords
    from cairn.db import projects, tasks, users

    db = small.app.state.db
    with db.write() as conn:
        ada = users.create(
            conn,
            username="ada",
            display_name="Ada Example",
            email="ada@example.org",
            password_hash=passwords.hash_password("a long enough passphrase"),
            is_admin=True,
        )
        project = projects.create(conn, name="Venue", owner_id=ada, visibility="public")
        task = tasks.create(conn, title="Book it", created_by=ada, project_id=project)
    browser = Browser(small)
    assert browser.sign_in("ada", "a long enough passphrase").status_code in (302, 303)
    store = Store(small.app.state.config.files)
    boundary = "cairnboundary"
    headers = {
        "content-type": f"multipart/form-data; boundary={boundary}",
        "x-csrftoken": browser.csrf(),
        "hx-request": "true",
    }
    chunks = _multipart(boundary, "huge.bin", 4 * 2**20)  # 4 MiB against a 64 KiB cap

    # Declared too large: refused before a byte of the body is read.
    declared = {**headers, "content-length": str(sum(map(len, chunks)))}
    status, body, pulled = _raw_post(small, f"/t/{task}/attachments", chunks, declared)
    assert status == 413 and body == b"Files stop at 64 KB.", (status, body)
    assert pulled == 0

    # Streamed with no length: it stops right after the cap, not at the end of the body.
    status, body, pulled = _raw_post(small, f"/t/{task}/attachments", chunks, headers)
    assert status == 413, (status, body)
    assert pulled <= (64 * 1024) // 8192 + 3 < len(chunks)
    assert db.read.execute("SELECT count(*) FROM attachment").fetchone()[0] == 0
    assert db.read.execute("SELECT count(*) FROM blob").fetchone()[0] == 0
    assert not store.partials.exists() or not list(store.partials.iterdir())

    # Just under the cap is fine.
    fits = browser.post(
        f"/t/{task}/attachments",
        {},
        htmx=True,
        files={"file": ("fits.bin", b"y" * (64 * 1024), "application/octet-stream")},
        headers=from_pane(f"/t/{task}"),
    )
    assert fits.status_code in (200, 201), fits.text


def test_a_page_upload_needs_the_csrf_header(client, db, people, world, browser):
    sign_in(browser, "ada")
    token = browser.csrf()
    answer = browser.client.post(
        f"/t/{world.owned}/attachments",
        data={"_csrf_token": token},
        files={"file": ("a.txt", b"hi", "text/plain")},
        headers=HTMX,
    )
    assert answer.status_code == 400 and "CSRF header" in answer.text
    assert db.read.execute("SELECT count(*) FROM attachment").fetchone()[0] == 0


def test_the_store_stops_reading_at_the_cap(tmp_path):
    store = Store(tmp_path / "files")
    read = 0

    async def chunks():
        nonlocal read
        for _ in range(100):
            read += 1
            yield b"z" * 1000

    with pytest.raises(files.TooLarge):
        asyncio.run(store.receive(chunks(), cap=5000))
    assert read == 6
    assert not list(store.partials.iterdir())
    received = asyncio.run(store.receive(_aiter([b"%PDF-1.4 ", b"rest"]), cap=5000))
    assert received.mime == "application/pdf" and received.bytes == 13
    store.keep(received)
    assert store.has(received.sha256) and not received.partial.exists()


async def _aiter(items):
    for item in items:
        yield item


def test_detection():
    assert files.detect(PDF[:100]) == "application/pdf"
    assert files.detect(PNG) == "image/png"
    assert files.detect(b"\xff\xd8\xff\xe0rest") == "image/jpeg"
    assert files.detect(b"RIFF\x00\x00\x00\x00WEBPVP8 ") == "image/webp"
    assert files.detect(samples.HTML) == "text/html"
    assert files.detect(b"\xef\xbb\xbf  <HTML><body>") == "text/html"
    assert files.detect(samples.SVG) == "image/svg+xml"
    assert files.detect(b'<?xml version="1.0"?><svg/>') == "image/svg+xml"
    assert files.detect(samples.CSV) == "text/plain"
    assert files.detect("naïve, ünïcödé".encode()[:9]) == "text/plain"  # cut mid-character
    assert files.detect(b"\x00\x01\x02binary") == "application/octet-stream"
    assert files.viewer_of("text/plain", "x.csv") == "csv"
    assert files.viewer_of("text/plain", "x.md") == "markdown"
    assert files.viewer_of("text/plain", "x.py") == "text"
    assert files.viewer_of("text/html", "x.html") == "text"
    assert files.viewer_of("application/zip", "x.xlsx") is None
    assert files.kind_of_file("application/zip", "budget.xlsx") == files.TABLE
    assert files.kind_of_file("application/zip", "deck.pptx") == files.SLIDES
    assert files.kind_of_file("image/svg+xml", "logo.svg") == files.IMAGE
    assert files.served_type("image/svg+xml", "logo.svg") == "application/octet-stream"


# Links ---------------------------------------------------------------------------------------


@pytest.fixture
def no_network(monkeypatch):
    """Any attempt to open a connection fails the test: Cairn never fetches a link."""
    tried: list[object] = []

    def refuse(*args, **kwargs):
        tried.append(args)
        raise AssertionError(f"a network connection was attempted: {args!r}")

    monkeypatch.setattr(socket, "create_connection", refuse)
    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket.socket, "connect_ex", refuse)
    monkeypatch.setattr(socket, "getaddrinfo", refuse)
    return tried


def test_links_are_never_fetched(client, db, people, world, browser, no_network):
    sign_in(browser, "ada")
    sheet = "https://docs.google.com/spreadsheets/d/1AbCdEf/edit#gid=0"
    links, pane = f"/t/{world.owned}/links", from_pane(f"/t/{world.owned}")
    added = browser.post(links, {"url": sheet, "name": "Budget"}, htmx=True, headers=pane)
    assert added.status_code in (200, 201), added.text
    assert 'data-mark="googlesheets"' in added.text and 'href="' + sheet + '"' in added.text
    browser.post(f"/t/{world.owned}/links", {"url": "https://example.org/some/thing"}, htmx=True)
    pane = browser.get(f"/t/{world.owned}", headers=HTMX).text
    assert "Budget" in pane and "example.org/…/thing" in pane and 'aria-label="Web page"' in pane
    link = only_id(db)
    assert browser.get(f"/a/{link}", headers=HTMX).status_code == 200
    assert browser.get(f"/a/{link}/file").status_code == 404  # a link has no bytes here
    for bad in ("javascript:alert(1)", "data:text/html,hi", "file:///etc/passwd", "hall b", ""):
        refused = browser.post(f"/t/{world.owned}/links", {"url": bad}, htmx=True)
        assert refused.status_code == 400, bad
    assert no_network == []


@pytest.mark.parametrize(
    ("url", "slug", "kind"),
    [
        ("https://docs.google.com/document/d/x/edit", "googledocs", "web"),
        ("https://docs.google.com/spreadsheets/d/x", "googlesheets", "web"),
        ("https://docs.google.com/presentation/d/x", "googleslides", "web"),
        ("https://drive.google.com/drive/folders/abc", "googledrive", "web"),
        ("https://drive.google.com/file/d/abc/view", "googledrive", "web"),
        ("https://github.com/example/repo/blob/main/README.md", "github", "markdown"),
        ("https://app.box.com/s/abc", "box", "web"),
        ("https://www.dropbox.com/s/abc/plan.pdf", "dropbox", "pdf"),
        ("https://1drv.ms/x/abc", "onedrive", "web"),
        ("https://example-my.sharepoint.com/personal/x", "onedrive", "web"),
        ("https://example.sharepoint.com/sites/x", "sharepoint", "web"),
        ("https://example.zoom.us/j/123", "zoom", "web"),
        ("https://www.overleaf.com/project/abc", "overleaf", "web"),
        ("https://example.org/data/rooms.csv", None, "table"),
        ("https://notgithub.com/x", None, "web"),
    ],
)
def test_providers_from_host_and_path(url, slug, kind):
    found = files.provider_of(url)
    assert (found.slug if found else None) == slug
    assert files.kind_of_link(url) == kind


# Who sees, who changes ---------------------------------------------------------------------


def test_invisible_attachments_are_404(client, db, people, world, browser):
    ada, *_ = people
    private = make_project(db, ada, "Chairs only", visibility="private")
    hidden = make_task(db, ada, private, "Shortlist")
    with db.write() as conn:
        on_task = attachments.add_link(
            conn, activity.Actor(ada.id), Target("task", hidden), "https://example.org/x", None
        )
        on_project = attachments.add_link(
            conn, activity.Actor(ada.id), Target("project", private), "https://example.org/y", None
        )
    api = api_for(client, browser, "bo")
    sign_in(browser, "bo")
    for url in (
        f"/a/{on_task}",
        f"/a/{on_task}/file",
        f"/a/{on_project}",
        f"/t/{hidden}/attachments",
        f"/p/{private}/attachments",
    ):
        assert browser.get(url).status_code == 404, url
    for url in (
        f"/attachments/{on_task}",
        f"/attachments/{on_project}/file",
        f"/tasks/{hidden}/attachments",
        f"/projects/{private}/attachments",
    ):
        assert api("GET", url).status_code == 404, url
    upload_refused = browser.post(
        f"/t/{hidden}/attachments", {}, htmx=True, files={"file": ("a.txt", b"hi", "text/plain")}
    )
    assert upload_refused.status_code == 404


def test_only_those_who_may_change_add_or_trash(client, db, people, world, browser, store):
    ada, *_ = people
    w = world
    with db.write() as conn:
        mine = attachments.add_link(
            conn,
            activity.Actor(ada.id),
            Target("task", w.stray),
            "https://example.org/x",
            "Hall plan",
        )
    sign_in(browser, "ada")
    upload(browser, f"/p/{w.conference}/attachments", "rooms.csv", samples.CSV, "text/csv")
    on_project = only_id(db)
    api = api_for(client, browser, "bo")
    sign_in(browser, "bo")
    before = snapshot(db)

    # Bo sees the stray task (no team he is on) and the project, views and downloads...
    assert browser.get(f"/a/{on_project}", headers=HTMX).status_code == 200
    csv = browser.get(f"/a/{on_project}/file")
    assert csv.content == samples.CSV
    assert csv.headers["content-type"] == "text/csv; charset=utf-8"
    assert csv.headers["content-disposition"].startswith("attachment;")
    assert api("GET", f"/attachments/{on_project}/file").content == samples.CSV
    pane = browser.get(f"/t/{w.stray}", headers=HTMX).text
    section = re.search(r'<section class="attachments".*?</section>', pane, re.S)[0]
    assert "Hall plan" in section and "hx-post" not in section and "<input" not in section
    sheet = browser.get(f"/p/{w.conference}/attachments").text
    assert "rooms.csv" in sheet and "hx-post" not in sheet

    # ...but adds, renames and trashes nothing, in either path, with the rule's words.
    task_rule = (
        "Only the assignee, the owning team and the project's editors"
        " can change this task's attachments."
    )
    project_rule = "Only this project's editors can change its attachments."
    tries = [
        (upload(browser, f"/t/{w.stray}/attachments", "x.txt", b"x", "text/plain"), task_rule),
        (browser.post(f"/t/{w.stray}/links", {"url": "https://example.org"}, htmx=True), task_rule),
        (browser.post(f"/a/{mine}/trash", {}, htmx=True), task_rule),
        (browser.post(f"/a/{mine}", {"name": "x"}, htmx=True), task_rule),
        (
            upload(browser, f"/p/{w.conference}/attachments", "x.txt", b"x", "text/plain"),
            project_rule,
        ),
        (browser.post(f"/a/{on_project}/trash", {}, htmx=True), project_rule),
    ]
    for answer, rule in tries:
        assert answer.status_code == 403 and answer.text == rule, answer.text
    api_tries = [
        api("POST", f"/tasks/{w.stray}/links", {"url": "https://example.org"}),
        api("PATCH", f"/attachments/{mine}", {"name": "x"}),
        api("DELETE", f"/attachments/{mine}"),
        api("DELETE", f"/attachments/{on_project}"),
    ]
    for answer in api_tries:
        assert answer.status_code == 403 and answer.json()["error"] in (task_rule, project_rule)
    refused = client.post(
        f"/api/v1/tasks/{w.stray}/attachments",
        headers=api.headers,
        files={"file": ("x.txt", b"x", "text/plain")},
    )
    assert refused.status_code == 403 and refused.json() == {"error": task_rule}
    assert snapshot(db) == before
    assert len(store.stored()) == 1  # the refused uploads left nothing on disk

    # On the task his team owns he may: its content is theirs (B19).
    added = upload(browser, f"/t/{w.owned}/attachments", "seating.png", PNG, "image/png")
    assert added.status_code in (200, 201)


def test_every_change_is_in_the_activity_log(client, db, people, world, browser):
    sign_in(browser, "ada")
    w = world
    upload(browser, f"/t/{w.owned}/attachments", "plan.md", samples.MARKDOWN, "text/markdown")
    attachment = only_id(db)
    browser.post(f"/a/{attachment}", {"name": "Programme notes"}, htmx=True)
    browser.post(f"/a/{attachment}/trash", {}, htmx=True)
    browser.post(f"/a/{attachment}/restore", {}, htmx=True)
    browser.post(f"/p/{w.conference}/links", {"url": "https://example.org/venue"}, htmx=True)
    api = api_for(client, browser, "ada")
    made = api(
        "POST", f"/tasks/{w.owned}/links", {"url": "https://github.com/example/x", "name": "Code"}
    )
    assert made.status_code == 201

    rows = db.read.execute(
        "SELECT target_kind, target_id, before, after, via_api FROM activity"
        " WHERE field = 'attachment' ORDER BY id"
    ).fetchall()
    shapes = [
        (
            r["target_kind"],
            json.loads(r["before"]) is None,
            json.loads(r["after"]) is None,
            r["via_api"],
        )
        for r in rows
    ]
    assert shapes == [
        ("task", True, False, 0),  # added
        ("task", False, False, 0),  # renamed
        ("task", False, True, 0),  # trashed
        ("task", True, False, 0),  # restored
        ("project", True, False, 0),  # a link on the project
        ("task", True, False, 1),  # a link through the API
    ]
    sign_in(browser, "ada")
    history = browser.get(f"/t/{w.owned}", headers=HTMX).text
    for words in (
        "attached a file, “plan.md”",
        "renamed the attachment",
        "moved the attachment “Programme notes” to the trash",
        "restored the attachment “Programme notes”",
        "attached a link, “Code”",
    ):
        assert words in history, words


# Viewers ---------------------------------------------------------------------------------------


def test_viewers(client, db, people, world, browser):
    sign_in(browser, "ada")
    w = world

    def viewer(name, content, ctype="application/octet-stream"):
        upload(browser, f"/t/{w.owned}/attachments", name, content, ctype)
        answer = browser.get(f"/a/{only_id(db)}", headers=HTMX)
        assert answer.status_code == 200
        return answer.text

    pdf = viewer("programme.pdf", PDF)
    assert 'data-viewer="pdf"' in pdf and re.search(
        r'<iframe class="viewer__pdf" src="/a/\d+/file"', pdf
    )

    rows = "a,b\n" + "".join(f"{i},<script>x</script>\n" for i in range(1500))
    table = viewer("big.csv", rows.encode(), "text/csv")
    assert 'data-viewer="csv"' in table and "The first 1,000 of 1,500 rows" in table
    assert "<script>x</script>" not in table and "&lt;script&gt;x&lt;/script&gt;" in table
    assert table.count("<tr>") == 1001  # the header and 1,000 rows

    md = viewer("notes.md", samples.MARKDOWN, "text/markdown")
    assert 'data-viewer="markdown"' in md and "<strong>colloquium</strong>" in md
    assert "<b>raw html" not in md and "&lt;b&gt;raw html" in md
    assert 'class="viewer__code viewer__source"><div class="hl">' in md  # source, highlighted

    code = viewer("check.py", b"def hello():\n    return 'hi'  # greet\n", "text/x-python")
    assert 'data-viewer="text"' in code and '<span class="k">def</span>' in code
    assert '<span class="c1"># greet</span>' in code

    image = viewer("seating.png", PNG, "image/png")
    assert re.search(r'<img class="viewer__image" src="/a/\d+/file"', image)

    other = viewer("archive.zip", b"PK\x03\x04" + b"\x00" * 40, "application/zip")
    assert 'data-viewer="none"' in other and "Download" in other

    # A direct load is a page of its own, with a way back.
    whole = browser.get(f"/a/{only_id(db)}").text
    assert "<html" in whole and f'href="/t/{w.owned}"' in whole


def test_the_service_worker_leaves_attachments_alone(client):
    worker = client.get("/sw.js").text
    assert 'url.pathname.startsWith("/a/")' in worker
    assert "/attachments" in worker


# The API -----------------------------------------------------------------------------------


def test_the_api_lists_uploads_links_downloads_and_trashes(client, db, people, world, browser):
    api = api_for(client, browser, "ada")
    w = world
    sent = client.post(
        f"/api/v1/tasks/{w.owned}/attachments",
        headers=api.headers,
        files={"file": ("seating.png", PNG, "text/plain")},
        data={"name": "Seating plan"},
    )
    assert sent.status_code == 201, sent.text
    body = sent.json()
    assert (
        body["name"] == "Seating plan" and body["mime"] == "image/png" and body["type"] == "image"
    )
    assert (
        body["bytes"] == len(PNG) and body["download"] == f"/api/v1/attachments/{body['id']}/file"
    )
    link = api(
        "POST", f"/tasks/{w.owned}/links", {"url": "https://drive.google.com/drive/folders/x"}
    )
    assert link.status_code == 201
    assert link.json()["provider"] == {"slug": "googledrive", "label": "Google Drive folder"}
    listed = api("GET", f"/tasks/{w.owned}/attachments").json()
    assert [a["kind"] for a in listed] == ["file", "link"]
    got = client.get(body["download"], headers=api.headers)
    assert got.content == PNG and got.headers["content-disposition"].startswith("attachment;")
    assert got.headers["x-content-type-options"] == "nosniff"
    renamed = api("PATCH", f"/attachments/{body['id']}", {"name": "Seats"})
    assert renamed.json()["name"] == "Seats"
    gone = api("DELETE", f"/attachments/{body['id']}")
    assert gone.status_code == 200 and gone.json()["trashed"] is True
    assert [a["kind"] for a in api("GET", f"/tasks/{w.owned}/attachments").json()] == ["link"]
    back = api("PATCH", f"/attachments/{body['id']}", {"trashed": False})
    assert back.json()["trashed"] is False
    bad = api("POST", f"/tasks/{w.owned}/links", {"url": "ftp://example.org/x"})
    assert bad.status_code == 400 and "https://" in bad.json()["error"]
    form = b'--b\r\nContent-Disposition: form-data; name="name"\r\n\r\nno file\r\n--b--\r\n'
    none = client.post(
        f"/api/v1/tasks/{w.owned}/attachments",
        headers={**api.headers, "content-type": "multipart/form-data; boundary=b"},
        content=form,
    )
    assert none.status_code == 400 and none.json() == {"error": "Choose a file to attach."}


# Backups and upkeep ----------------------------------------------------------------------------


def test_a_backup_checks_every_blob_its_copy_names(client, db, people, world, browser, store):
    config = client.app.state.config
    sign_in(browser, "ada")
    upload(browser, f"/t/{world.owned}/attachments", "a.pdf", PDF, "application/pdf")
    upload(browser, f"/t/{world.owned}/attachments", "b.png", PNG, "image/png")
    made = backup.run(db, config.backups, files=config.files)
    copy = sqlite3.connect(made)
    named = {r[0] for r in copy.execute("SELECT sha256 FROM blob")}
    copy.close()
    assert named == set(store.stored()) and len(named) == 2
    assert backup.last_runs(db.read, 1)[0]["ok"] == 1

    pdf_sha = next(r["sha256"] for r in blobs(db) if r["mime"] == "application/pdf")
    png_sha = next(r["sha256"] for r in blobs(db) if r["mime"] == "image/png")
    path = store.path(png_sha)
    path.chmod(0o640)
    path.write_bytes(PNG + b"tampered")
    with pytest.raises(backup.BackupError, match="corrupted"):
        backup.run(db, config.backups, files=config.files)
    store.path(pdf_sha).unlink()
    with pytest.raises(backup.BackupError, match="missing"):
        backup.run(db, config.backups, files=config.files)
    last = backup.last_runs(db.read, 1)[0]
    assert last["ok"] == 0 and "2 attachment file(s)" in last["error"]
    # The admin's page says so.
    sign_in(browser, "ada")
    assert "The last backup failed" in browser.get("/admin/system").text


def test_unreferenced_blobs_wait_thirty_days(client, db, people, world, browser, store):
    sign_in(browser, "ada")
    upload(browser, f"/t/{world.owned}/attachments", "kept.pdf", PDF, "application/pdf")
    kept = attachments.get(db.read, only_id(db))
    browser.post(f"/a/{kept['id']}/trash", {}, htmx=True)  # trashed still names its blob
    # A file nobody names: written, then its attachment never made (or a newer state lost).
    orphan = asyncio.run(store.receive(_aiter([PNG]), cap=2**20))
    store.keep(orphan)
    now = datetime.now(UTC)

    def sweep(at):
        return attachments.upkeep(db, store, at=at)

    assert sweep(now) == []
    marked = db.read.execute("SELECT * FROM blob WHERE sha256 = ?", (orphan.sha256,)).fetchone()
    assert marked["unreferenced_since"] is not None
    assert sweep(now + timedelta(days=29)) == []
    assert store.has(orphan.sha256) and store.has(kept["sha256"])
    assert sweep(now + timedelta(days=31)) == [orphan.sha256]
    assert not store.has(orphan.sha256) and store.has(kept["sha256"])
    assert db.read.execute("SELECT count(*) FROM blob").fetchone()[0] == 1

    # A blob named again before the grace ends is kept, and its clock cleared.
    with db.write() as conn:
        conn.execute(
            "UPDATE attachment SET blob_id = NULL, kind = 'link', url = 'https://example.org'"
        )
    sweep(now)
    with db.write() as conn:
        blob = conn.execute("SELECT id FROM blob").fetchone()[0]
        conn.execute("UPDATE attachment SET kind = 'file', url = NULL, blob_id = ?", (blob,))
    sweep(now + timedelta(days=5))
    assert db.read.execute("SELECT unreferenced_since FROM blob").fetchone()[0] is None
    assert sweep(now + timedelta(days=60)) == []
    # A half-written upload a crash left behind goes after a day.
    store.partials.mkdir(exist_ok=True)
    stale = store.partials / "abc.partial"
    stale.write_bytes(b"half")
    sweep(now)
    assert stale.exists()
    sweep(now + timedelta(days=2))
    assert not stale.exists()


def test_restore_says_whether_the_files_are_there(tmp_path, capsys, monkeypatch):
    from cairn.cli.data import Restore
    from cairn.config import settings as cached

    source = tmp_path / "old"
    settings = make_settings(source)
    with Database(settings.database) as database:
        migrate.migrate(database, settings.backups)
        store = Store(settings.files)
        received = asyncio.run(store.receive(_aiter([PDF]), cap=2**20))
        store.keep(received)
        with database.write() as conn:
            conn.execute(
                "INSERT INTO blob (sha256, bytes, mime) VALUES (?, ?, ?)",
                (received.sha256, received.bytes, received.mime),
            )
        made = backup.run(database, settings.backups, files=settings.files)
    fresh = tmp_path / "fresh"
    monkeypatch.setenv("CAIRN_MODE", "development")
    monkeypatch.setenv("CAIRN_DATA", str(fresh))
    cached.cache_clear()
    try:
        Restore.main([str(made)])
    finally:
        cached.cache_clear()
    said = capsys.readouterr().out
    assert "1 of 1 attachment file(s) are not in" in said and "copy the files/ directory" in said


# The schema ----------------------------------------------------------------------------------


def test_the_migration_is_additive(tmp_path, monkeypatch):
    path = tmp_path / "cairn.db"
    up_to_4 = migrate.available()[:4]
    monkeypatch.setattr(migrate, "available", lambda: up_to_4)
    with Database(path) as database:
        for m in migrate.available()[:3]:
            with database.write() as conn:
                for statement in migrate._statements(m.sql):
                    conn.execute(statement)
                conn.execute(f"PRAGMA user_version = {m.version}")
        with database.write() as conn:
            conn.execute(
                "INSERT INTO user (username, display_name, email, password_hash)"
                " VALUES ('ada', 'Ada Example', 'ada@example.org', 'x')"
            )
            conn.execute(
                "INSERT INTO project (name, owner_id, visibility) VALUES ('P', 1, 'public')"
            )
        before_tables = _schema(database.read)
        before_rows = list(database.read.iterdump())
        applied = migrate.migrate(database, tmp_path / "backups")
        assert [m.name for m in applied] == ["004_attachments.sql"]
        after_tables = _schema(database.read)
        # Nothing that was there changed; only new tables and indexes.
        assert {k: v for k, v in after_tables.items() if k in before_tables} == before_tables
        assert set(after_tables) - set(before_tables) == {
            "blob",
            "attachment",
            "attachment_task",
            "attachment_project",
            "attachment_blob",
            "attachment_added_by",
            "attachment_trashed_by",
        }
        rows_now = [r for r in database.read.iterdump() if not _new(r)]
        assert rows_now == [r for r in before_rows if not _new(r)]
        for table in ("blob", "attachment"):
            sql = database.read.execute(
                "SELECT sql FROM sqlite_schema WHERE name = ?", (table,)
            ).fetchone()[0]
            assert sql.rstrip().endswith("STRICT") and "INTEGER PRIMARY KEY" in sql
        # Every foreign key has an index that starts with it.
        for fk in database.read.execute("SELECT * FROM pragma_foreign_key_list('attachment')"):
            firsts = {
                database.read.execute(f"PRAGMA index_info('{i['name']}')").fetchone()["name"]
                for i in database.read.execute("PRAGMA index_list('attachment')")
            }
            assert fk["from"] in firsts, fk["from"]


def _schema(conn) -> dict[str, str]:
    """Cairn's own tables and indexes (SQLite's internal ones, like its statistics, aside)."""
    return {
        r["name"]: r["sql"]
        for r in conn.execute("SELECT name, sql FROM sqlite_schema")
        if not r["name"].startswith("sqlite_")
    }


def _new(line: str) -> bool:
    """A dump line the migration may add: its own tables, SQLite's statistics, and the record
    of the backup taken before it."""
    if "sqlite_stat" in line or "ANALYZE" in line or line.startswith('INSERT INTO "backup_run"'):
        return True
    return any(
        word in line for word in ('"blob"', '"attachment"', "attachment_", "blob ", "attachment ")
    )


def test_the_row_count_query_uses_an_index(db, people, world):
    plan = " ".join(
        r["detail"]
        for r in db.read.execute(
            "EXPLAIN QUERY PLAN SELECT count(*) FROM attachment a"
            " WHERE a.task_id = ? AND a.trashed_at IS NULL",
            (world.owned,),
        )
    )
    assert "attachment_task" in plan and "SCAN attachment" not in plan


# The resize handle (B21) --------------------------------------------------------------------


def test_the_pane_has_a_resize_handle(client, db, people, world, browser):
    sign_in(browser, "ada")
    page = browser.get(f"/t/{world.owned}").text
    handle = re.search(r'<div class="pane-handle"[^>]*>', page, re.S)[0]
    for attribute in (
        'role="separator"',
        'aria-orientation="vertical"',
        'aria-controls="pane"',
        'tabindex="0"',
        "aria-valuenow=",
    ):
        assert attribute in handle, attribute
    # The chosen width is applied before first paint, from this browser's own storage.
    head = page.split("</head>")[0]
    assert 'localStorage.getItem("cairn:pane-w")' in head and "try{" in head
    css = (Path(files.__file__).parent / "web/static/css/cairn.css").read_text()
    # On a wide screen it lies over the list (which keeps its width), up to 70% of the view.
    assert "--pane-now: clamp(360px, var(--pane-w, min(480px, 46vw)), max(360px, (100vw" in css
    wide = css.split("@media (min-width: 1100px) {\n  :root {\n    --pane-now")[1]
    wide = wide.split("\n}\n")[0]
    assert "position: absolute" in wide and "right: var(--pane-now)" in wide


def test_project_header_paperclip(client, db, people, world, browser):
    sign_in(browser, "ada")
    page = browser.get(f"/p/{world.conference}").text
    assert 'id="project-clip-' in page and "project__clip-count" not in page
    answer = browser.post(
        f"/p/{world.conference}/links", {"url": "https://www.overleaf.com/project/x"}, htmx=True
    )
    assert re.search(r'id="project-clip-\d+"[^>]*hx-swap-oob="true"', answer.text)
    assert '<span class="project__clip-count">1</span>' in answer.text
    assert 'data-mark="overleaf"' in answer.text
