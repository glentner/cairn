"""Probe: the SQLite statements the pane and its kin spend on editing rights, and their HTML.

Run from the worktree root on any checkout of cairn, base or branch (`pane_gate.py` runs it on
both and compares):

    uv run python spec/pane-rights-before-render/verify/pane_probe.py --out <fresh dir>

It builds a fresh database in a temporary directory, seeds one small world (`seed`), signs in
as each viewer, and requests each surface (`surfaces`) through the real app (Litestar's
TestClient). Every statement run on any of the app's connections is traced and classed by the
stack it ran on, the way `tests/test_row_rights.py` does it:

- `rights`: `cairn/db/editing.py` is on the stack (the rule ran it);
- `rights_in_render`: a rights statement with a template frame on the stack;
- `blockers_in_render`: `cairn/db/dependencies.py` and a template frame on the stack;
- `total`: every statement.

It writes `<out>/counts.json` (with the `cairn` package it imported, as `source`) and
`<out>/html/<surface>.html`, the body with CSRF tokens and instants normalised, so two runs
compare byte for byte. The pane and the conversation are measured at 2 and at 20 subtasks or
comments, so a cost per subtask or per comment shows as the difference.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from argon2 import PasswordHasher
from cmdkit.config import Configuration, Namespace
from litestar.testing import TestClient

import cairn.db
from cairn.config import DEFAULTS, Settings
from cairn.db import comments, fields, projects, tasks, teams, users, views
from cairn.db.activity import Actor
from cairn.db.attachments import Target, add_link

PASSWORD = "a long enough passphrase"
HASHED = PasswordHasher(time_cost=1, memory_cost=8, parallelism=1).hash(PASSWORD)
SRC = Path(cairn.db.__file__).resolve().parents[1]
EDITING = str(SRC / "db" / "editing.py")
DEPENDENCIES = str(SRC / "db" / "dependencies.py")
HTMX = {"hx-request": "true"}


def settings_in(data: Path) -> Settings:
    layer = {"mode": "development", "data": str(data), "backup": {"interval": "0", "keep": 5}}
    return Settings.build(Configuration(default=Namespace(DEFAULTS), probe=Namespace(layer)))


class Browser:
    """A client that carries the CSRF token on writes, signed in as one person."""

    def __init__(self, client: TestClient) -> None:
        self.client = client
        self.shows: dict[str, str] = {}  # the list and pane the page shows, for `redraw`

    def csrf(self) -> str:
        if "cairn_csrf" not in self.client.cookies:
            self.client.get("/login")
        return self.client.cookies["cairn_csrf"]

    def sign_in(self, login: str) -> None:
        from cairn.auth import limits

        for limit in (limits.SIGN_IN, limits.ACCOUNT, limits.DOORS):
            limit.reset()
        self.client.cookies.clear()
        r = self.post("/login", {"login": login, "password": PASSWORD}, follow_redirects=False)
        assert r.status_code in (302, 303), r.status_code

    def get(self, url: str, htmx: bool = True):
        return self.client.get(url, headers=HTMX if htmx else {})

    def post(self, url: str, data: dict | None = None, htmx: bool = True, **kwargs):
        headers = {"x-csrftoken": self.csrf(), **(HTMX if htmx else {}), **self.shows}
        return self.client.post(url, data=data or {}, headers=headers, **kwargs)


def seed(db, subtasks: int, n_comments: int) -> dict:
    """Owen owns Probe (public) and Other (public), Pat is listed as Probe's editor, Asa is
    assigned the task, Tom is on the Crew (the owning team), Vic only sees, Ada is an admin.
    Task `big` is in both projects, has `subtasks` subtasks (alternately Asa's and the Crew's),
    `n_comments` comments (by Asa, Vic and Owen in turn), two links, and the Stage column.
    Probe also lists `lone`, Asa's, with no subtasks, and `kin`, Asa's and the Crew's, with
    two subtasks Asa has expanded, so they are on her list: a pane whose task (and subtasks)
    the list around it settles too."""
    with db.write() as conn:
        ids = {
            name: users.create(
                conn,
                username=name,
                display_name=f"{name.capitalize()} Probe",
                email=f"{name}@example.org",
                password_hash=HASHED,
                is_admin=name == "ada",
            )
            for name in ("owen", "pat", "asa", "tom", "vic", "ada")
        }
        crew = teams.create(conn, name="Crew", colour="lilac")
        teams.add_member(conn, crew, ids["tom"])
        probe = projects.create(
            conn, name="Probe", owner_id=ids["owen"], visibility="public", colour="sky"
        )
        other = projects.create(
            conn, name="Other", owner_id=ids["owen"], visibility="public", colour="mint"
        )
        projects.add_editor(conn, probe, added_by=ids["owen"], user_id=ids["pat"])
        stage = fields.create(conn, name="Stage", type="single_select", created_by=ids["owen"])
        fields.add_option(conn, stage, "Draft", "sky")
        fields.add_option(conn, stage, "Final", "mint")
        fields.add_column(conn, probe, stage)
        big = tasks.create(conn, title="Big task", created_by=ids["owen"], project_id=probe)
        tasks.update(conn, big, {"assignee_id": ids["asa"], "team_id": crew})
        tasks.add_home(conn, big, other)
        for k in range(subtasks):
            sub = tasks.create(conn, title=f"Step {k}", created_by=ids["owen"], parent_id=big)
            tasks.update(conn, sub, {"assignee_id": ids["asa"]} if k % 2 else {"team_id": crew})
        authors = (ids["asa"], ids["vic"], ids["owen"])
        made = [comments.add(conn, big, authors[k % 3], f"Comment {k}") for k in range(n_comments)]
        who = Actor(ids["owen"])
        links = [
            add_link(conn, who, Target("task", big), f"https://example.org/{k}", f"Link {k}")
            for k in range(2)
        ]
        plink = add_link(conn, who, Target("project", probe), "https://example.org/p", "Plan")
        lone = tasks.create(conn, title="Lone task", created_by=ids["owen"], project_id=probe)
        tasks.update(conn, lone, {"assignee_id": ids["asa"]})
        kin = tasks.create(conn, title="Kin task", created_by=ids["owen"], project_id=probe)
        tasks.update(conn, kin, {"assignee_id": ids["asa"], "team_id": crew})
        for k in range(2):
            tasks.create(conn, title=f"Kin step {k}", created_by=ids["owen"], parent_id=kin)
        prune = views.live_tasks(probe)
        views.mark(conn, probe, ids["asa"], views.EXPANDED, kin, True, prune=prune)
    return {
        "probe": probe,
        "other": other,
        "stage": stage,
        "big": big,
        "comments": made,
        "links": links,
        "plink": plink,
        "lone": lone,
        "kin": kin,
    }


def frames() -> tuple[bool, bool, bool]:
    rights = counts = rendering = False
    frame = sys._getframe(2)
    while frame is not None:
        name = frame.f_code.co_filename
        if name == EDITING:
            rights = True
        elif name == DEPENDENCIES:
            counts = True
        elif name.endswith(".html"):
            rendering = True
        frame = frame.f_back
    return rights, counts, rendering


@contextmanager
def traced(database) -> Iterator[list[tuple[bool, bool, bool]]]:
    seen: list[tuple[bool, bool, bool]] = []

    def spy(sql: str) -> None:
        seen.append(frames())

    real = cairn.db.connect

    def connect(*args, **kwargs):
        conn = real(*args, **kwargs)
        conn.set_trace_callback(spy)
        return conn

    for conn in [database._writer, *database._readers]:
        conn.set_trace_callback(spy)
    cairn.db.connect = connect
    try:
        yield seen
    finally:
        cairn.db.connect = real
        for conn in [database._writer, *database._readers]:
            conn.set_trace_callback(None)


INSTANT = re.compile(r"\d{4}-\d\d-\d\d[T ]\d\d:\d\d:\d\d(?:Z| UTC)")


def normalise(html: str) -> str:
    html = re.sub(r'("x-csrftoken": ")[^"]+(")', r"\1CSRF\2", html)
    html = re.sub(r'(name="_csrf_token" value=")[^"]+(")', r"\1CSRF\2", html)
    return INSTANT.sub("INSTANT", html)


def surfaces(w: dict) -> list[tuple[str, str, str, str, dict | None, bool]]:
    """(name, viewer, method, url, form, htmx). A write is sent with Probe's list and the
    pane of the task it names open (`run`)."""
    big, probe, lone, kin = w["big"], w["probe"], w["lone"], w["kin"]
    first, second = w["comments"][0], w["comments"][1]
    out = []
    for viewer in ("asa", "vic", "owen", "pat", "tom", "ada"):
        out.append((f"pane.{viewer}", viewer, "GET", f"/t/{big}?p={probe}", None, True))
    out += [
        ("pane-page.asa", "asa", "GET", f"/t/{big}?p={probe}", None, False),
        ("comments.post.vic", "vic", "POST", f"/t/{big}/comments", {"body": "Probe note"}, True),
        ("comment.show.asa", "asa", "GET", f"/c/{first}", None, True),
        ("comment.edit.asa", "asa", "GET", f"/c/{first}/edit", None, True),
        ("comment.show.vic", "vic", "GET", f"/c/{second}", None, True),
        ("attachments.task.asa", "asa", "GET", f"/t/{big}/attachments", None, True),
        ("attachments.task.vic", "vic", "GET", f"/t/{big}/attachments", None, True),
        ("attachments.project.owen", "owen", "GET", f"/p/{probe}/attachments", None, True),
        ("attachments.viewer.asa", "asa", "GET", f"/a/{w['links'][0]}", None, True),
        ("attachments.viewer.vic", "vic", "GET", f"/a/{w['links'][0]}", None, True),
        ("notes.vic", "vic", "GET", f"/t/{big}/notes", None, True),
        ("notes.asa", "asa", "GET", f"/t/{big}/notes", None, True),
        (
            "redraw.link.asa",  # a task write with the list and the pane open: `redraw`
            "asa",
            "POST",
            f"/t/{big}/links",
            {"url": "https://example.org/new", "name": "New"},
            True,
        ),
        (
            "attachments.plink.owen",  # a project's: `attachments/changed.html`
            "owen",
            "POST",
            f"/p/{probe}/links",
            {"url": "https://example.org/q", "name": "Q"},
            True,
        ),
        ("project-form.owen", "owen", "GET", f"/p/{probe}/edit", None, True),
        ("project-form.pat", "pat", "GET", f"/p/{probe}/edit", None, True),
        (
            "picker.pane.asa",
            "asa",
            "GET",
            f"/t/{big}/fields/{w['stage']}/pick?where=pane&p={probe}",
            None,
            True,
        ),
        (
            "picker.pane.owen",
            "owen",
            "GET",
            f"/t/{big}/fields/{w['stage']}/pick?where=pane&p={probe}",
            None,
            True,
        ),
    ]
    for viewer in ("asa", "vic"):  # the pane in a page whose list settles its task too
        out += [
            (f"pane-page-lone.{viewer}", viewer, "GET", f"/t/{lone}?p={probe}", None, False),
            (f"pane-page-kin.{viewer}", viewer, "GET", f"/t/{kin}?p={probe}", None, False),
        ]
    out += [
        ("redraw-lone.asa", "asa", "POST", f"/t/{lone}", {"title": "Lone task"}, True),
        ("redraw-kin.asa", "asa", "POST", f"/t/{kin}", {"title": "Kin task"}, True),
    ]
    return out


def run(subtasks: int, n_comments: int, out: Path | None) -> dict:
    from cairn.db import Database
    from cairn.db.migrate import migrate
    from cairn.web import create_app

    results: dict[str, dict] = {}
    with tempfile.TemporaryDirectory() as tmp:
        settings = settings_in(Path(tmp) / "data")
        with Database(settings.database) as database:
            migrate(database, settings.backups)
        app = create_app(settings)
        with TestClient(app=app, base_url="http://127.0.0.1:8000") as client:
            db = client.app.state.db
            w = seed(db, subtasks, n_comments)
            browser = Browser(client)
            browser.shows = {"cairn-list": f"/p/{w['probe']}", "cairn-pane": f"/t/{w['big']}"}
            signed = None
            for name, viewer, method, url, form, htmx in surfaces(w):
                if signed != viewer:
                    browser.sign_in(viewer)
                    signed = viewer
                    browser.get(f"/t/{w['big']}", True)  # unmeasured: every reader opened
                task = re.match(r"/t/(\d+)", url)
                browser.shows["cairn-pane"] = f"/t/{task[1] if task else w['big']}"
                with traced(db) as seen:
                    get = method == "GET"
                    r = browser.get(url, htmx) if get else browser.post(url, form, htmx)
                results[name] = {
                    "status": r.status_code,
                    "total": len(seen),
                    "rights": sum(s[0] for s in seen),
                    "rights_in_render": sum(s[0] and s[2] for s in seen),
                    "blockers_in_render": sum(s[1] and s[2] for s in seen),
                }
                if out is not None:
                    (out / "html").mkdir(parents=True, exist_ok=True)
                    (out / "html" / f"{name}.html").write_text(normalise(r.text))
    return results


def main() -> None:
    import logging

    logging.disable(logging.WARNING)
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    if any((args.out / "html").glob("*.html")):
        parser.error(f"{args.out}/html already holds a run; name a fresh --out")
    sizes = {"base": (2, 2), "subtasks=20": (20, 2), "comments=20": (2, 20)}
    report: dict = {
        label: run(*n, args.out if label == "base" else None) for label, n in sizes.items()
    }
    report["source"] = cairn.db.__file__
    (args.out / "counts.json").write_text(json.dumps(report, indent=1) + "\n")
    small = report["base"]
    width = max(len(k) for k in small)
    print(
        f"{'surface (2 subtasks, 2 comments)':<{width}}  st  total  rights  r-render  b-render"
        "  | +18 subtasks: r-render b-render | +18 comments: r-render"
    )
    for name, a in small.items():
        sub, com = report["subtasks=20"][name], report["comments=20"][name]
        print(
            f"{name:<{width}}  {a['status']:<3} {a['total']:>5}  {a['rights']:>6}  "
            f"{a['rights_in_render']:>8}  {a['blockers_in_render']:>8}  | "
            f"{sub['rights_in_render']:>23} {sub['blockers_in_render']:>8} | "
            f"{com['rights_in_render']:>22}"
        )


if __name__ == "__main__":
    main()
