"""The list view: a project's sections and tasks; new and edited projects; sections.

Every handler that touches a project or a section first asks `cairn.db.visibility` whether
the signed-in person can see it, and answers 404 when not, so a private project's URL never
confirms that it exists. Seeing is editing: public projects are everyone's to change.
"""

from __future__ import annotations

import sqlite3
from collections import defaultdict
from typing import Any

from litestar import Request, Response
from litestar.exceptions import NotFoundException
from litestar.response import Template

from cairn.db import fields, projects, sections, tasks, visibility
from cairn.db.users import User
from cairn.web.filters import COLOURS
from cairn.web.http import DB, Form, FromPath, FromQuery, fragment, get, page, post

NAME_MAX = 120
ICON_MAX = 8


def project_or_404(conn: sqlite3.Connection, me: User, project_id: int) -> sqlite3.Row:
    project = projects.get(conn, project_id)
    if project is None or not visibility.can_see_project(conn, me.id, project_id):
        raise NotFoundException()
    return project


def section_or_404(conn: sqlite3.Connection, me: User, section_id: int) -> sqlite3.Row:
    section = sections.get(conn, section_id)
    if section is None or not visibility.can_see_project(conn, me.id, section["project_id"]):
        raise NotFoundException()
    return section


def list_context(
    conn: sqlite3.Connection, project: sqlite3.Row, *, completed: bool = False
) -> dict[str, Any]:
    """What the list template needs: tasks grouped under their sections, in order.

    The list query already returns rows grouped by section id and in position order, so
    grouping is one pass; sections come in their own order from their own query. The
    project's field columns and every row's values come in a few set queries of their own.
    """
    rows = tasks.for_project(conn, project["id"], completed=completed)
    grouped: dict[int | None, list[sqlite3.Row]] = defaultdict(list)
    for row in rows:
        grouped[row["section_id"]].append(row)
    groups = [(s, grouped[s["id"]]) for s in sections.of_project(conn, project["id"])]
    return {
        "project": project,
        "loose": grouped[None],
        "groups": groups,
        "completed": completed,
        "is_empty": not rows and not groups,
        "here": f"/p/{project['id']}",
        **columns_context(conn, project["id"], [r["id"] for r in rows]),
    }


def columns_context(
    conn: sqlite3.Connection, project_id: int, task_ids: list[int]
) -> dict[str, Any]:
    """A project's field columns and these tasks' values in them, for rows (B11)."""
    columns = fields.columns(conn, project_id)
    return {
        "columns": columns,
        "values": fields.values_of(conn, task_ids, [f.id for f in columns]),
    }


def project_page(
    request: Request, conn: sqlite3.Connection, project: sqlite3.Row, **extra: Any
) -> Template:
    context = list_context(conn, project, completed=extra.pop("completed", False))
    return page(request, "projects/list.html", **{**context, **extra})


@get("/p/{project_id:int}")
def project_view(
    request: Request, db: DB, project_id: FromPath[int], completed: FromQuery[bool] = False
) -> Template:
    conn = db.read
    return project_page(
        request, conn, project_or_404(conn, request.user, project_id), completed=completed
    )


# New and edited projects: a small dialog -----------------------------------------------------


def _clean_project(data: dict[str, str]) -> tuple[dict[str, str], str | None]:
    values = {
        "name": " ".join(data.get("name", "").split()),
        "icon": data.get("icon", "").strip(),
        "colour": data.get("colour", "sky"),
        "visibility": data.get("visibility", "private"),
    }
    if not values["name"]:
        return values, "A project needs a name."
    if len(values["name"]) > NAME_MAX:
        return values, f"Names stop at {NAME_MAX} characters."
    if len(values["icon"]) > ICON_MAX:
        return values, "One emoji is plenty."
    if values["colour"] not in COLOURS:
        return values, "Pick one of the colours."
    if values["visibility"] not in ("public", "private"):
        return values, "Public or private?"
    return values, None


def _go(url: str) -> Response:
    """After a dialog: load the page whole, so the sidebar shows the change too."""
    return Response(None, status_code=200, headers={"HX-Redirect": url})


def _form(request: Request, **context: Any) -> Template:
    return fragment("projects/form.html", me=request.user, colours=COLOURS, **context)


@get("/projects/new")
def new_project(request: Request) -> Template:
    return _form(request, values={"colour": "sky", "visibility": "private"})


@post("/projects")
def create_project(request: Request, db: DB, data: Form) -> Template | Response:
    values, error = _clean_project(data)
    if error:
        return _form(request, values=values, error=error)
    with db.write() as conn:
        project_id = projects.create(conn, owner_id=request.user.id, **values)
    return _go(f"/p/{project_id}")


@get("/p/{project_id:int}/edit")
def edit_project(request: Request, db: DB, project_id: FromPath[int]) -> Template:
    project = project_or_404(db.read, request.user, project_id)
    return _form(request, project=project, values=dict(project))


@post("/p/{project_id:int}")
def update_project(
    request: Request, db: DB, project_id: FromPath[int], data: Form
) -> Template | Response:
    project = project_or_404(db.read, request.user, project_id)
    values, error = _clean_project({"visibility": project["visibility"], **data})
    if error:
        return _form(request, project=project, values=values, error=error)
    # Only the owner moves a project between public and private, and the Inbox stays private.
    mine = project["owner_id"] == request.user.id and not project["is_inbox"]
    with db.write() as conn:
        projects.update(
            conn,
            project_id,
            name=values["name"],
            icon=values["icon"],
            colour=values["colour"],
            visibility=values["visibility"] if mine else None,
        )
    return _go(f"/p/{project_id}")


@post("/p/{project_id:int}/archive")
def archive_project(request: Request, db: DB, project_id: FromPath[int]) -> Response:
    project_or_404(db.read, request.user, project_id)
    with db.write() as conn:
        projects.archive(conn, project_id)
    return _go("/")


@post("/p/{project_id:int}/unarchive")
def unarchive_project(request: Request, db: DB, project_id: FromPath[int]) -> Response:
    project_or_404(db.read, request.user, project_id)
    with db.write() as conn:
        projects.unarchive(conn, project_id)
    return _go(f"/p/{project_id}")


# Sections ---------------------------------------------------------------------------------


def _section_name(data: dict[str, str]) -> str:
    return " ".join(data.get("name", "").split())[:NAME_MAX]


@post("/p/{project_id:int}/sections")
def create_section(request: Request, db: DB, project_id: FromPath[int], data: Form) -> Template:
    """Add a section at the end; the list comes back whole with its add-task row focused."""
    project = project_or_404(db.read, request.user, project_id)
    name = _section_name(data)
    if not name:
        return project_page(request, db.read, project)
    with db.write() as conn:
        section_id = sections.create(conn, project_id, name)
    return project_page(request, db.read, project, focus_section=section_id)


@post("/s/{section_id:int}")
def rename_section(request: Request, db: DB, section_id: FromPath[int], data: Form) -> Response:
    section_or_404(db.read, request.user, section_id)
    if name := _section_name(data):
        with db.write() as conn:
            sections.rename(conn, section_id, name)
    return Response(None, status_code=204)


@post("/s/{section_id:int}/delete")
def delete_section(request: Request, db: DB, section_id: FromPath[int]) -> Template:
    """Delete a section; its tasks move to the top of the project rather than vanish."""
    section = section_or_404(db.read, request.user, section_id)
    with db.write() as conn:
        sections.delete(conn, section_id)
    return project_page(request, db.read, projects.get(db.read, section["project_id"]))


@post("/s/{section_id:int}/move")
def move_section(request: Request, db: DB, section_id: FromPath[int], data: Form) -> Response:
    section = section_or_404(db.read, request.user, section_id)
    siblings = {s["id"] for s in sections.of_project(db.read, section["project_id"])}
    above, below = (_sibling(data.get(key), siblings) for key in ("above", "below"))
    with db.write() as conn:
        sections.move(conn, section_id, above=above, below=below)
    return Response(None, status_code=204)


def _sibling(value: str | None, allowed: set[int]) -> int | None:
    """A neighbour id from a drop, if it names one of the allowed rows."""
    return int(value) if value and value.isdigit() and int(value) in allowed else None


ROUTES = [
    project_view,
    new_project,
    create_project,
    edit_project,
    update_project,
    archive_project,
    unarchive_project,
    create_section,
    rename_section,
    delete_section,
    move_section,
]
