"""Tasks: the detail pane at `/t/<id>`, and every edit made from a row or from the pane.

One task can be on screen twice, as a row in the list and in the pane. An edit answers with
the piece that asked for it (`from`: row, pane or subtask) and sends the other copy along
out of band, so both stay true without reloading the list. The pane is known to show a task
when the page's URL (htmx sends it as `HX-Current-URL`) is that task's `/t/<id>`.

Every handler first checks `cairn.db.visibility` and answers 404 for a task the signed-in
person can't see.
"""

from __future__ import annotations

import sqlite3
from typing import Any
from urllib.parse import urlparse

from litestar import Request, Response
from litestar.exceptions import NotFoundException
from litestar.response import Template

from cairn.db import projects, tasks, users, visibility
from cairn.db.users import User
from cairn.web.http import DB, Form, FromPath, FromQuery, fragment, get, is_htmx, post
from cairn.web.routes.projects import project_or_404, project_page

CHANGED = "tasks/changed.html"


def task_or_404(conn: sqlite3.Connection, me: User, task_id: int) -> sqlite3.Row:
    task = tasks.get(conn, task_id)
    if task is None or not visibility.can_see_task(conn, me.id, task_id):
        raise NotFoundException()
    return task


def _int(value: str | None) -> int | None:
    return int(value) if value and value.isdigit() else None


def pane_context(
    conn: sqlite3.Connection, me: User, task: sqlite3.Row, back: int | None = None
) -> dict[str, Any]:
    """Everything the pane shows. `back` is the project the list shows, if the task is in it.

    Only the homes the viewer can see become chips, so a private project's name never
    reaches a public view.
    """
    homes = visibility.visible_homes(conn, me.id, task["id"])
    here = next((h for h in homes if h["id"] == back), homes[0])
    parent = tasks.get(conn, task["parent_id"]) if task["parent_id"] else None
    hidden = task["assignee_id"] is not None and not visibility.can_see_task(
        conn, task["assignee_id"], task["id"]
    )
    return {
        "detail": task,
        "homes": homes,
        "back": here,
        "parent": parent,
        "subtasks": tasks.subtasks(conn, task["id"]),
        "people": users.everyone(conn, include_disabled=False),
        "hidden_from_assignee": hidden,
    }


def _pane_shows(request: Request, task_id: int) -> bool:
    return urlparse(request.headers.get("hx-current-url", "")).path == f"/t/{task_id}"


@get("/t/{task_id:int}")
def task_view(
    request: Request, db: DB, task_id: FromPath[int], p: FromQuery[int | None] = None
) -> Template:
    """The pane alone for htmx; on a direct load, the task's project list with the pane open."""
    conn = db.read
    task = task_or_404(conn, request.user, task_id)
    context = pane_context(conn, request.user, task, back=p)
    if is_htmx(request):
        return fragment("components/task_detail.html", **context)
    project = projects.get(conn, context["back"]["id"])
    return project_page(
        request,
        conn,
        project,
        completed=bool(task["completed_at"]),  # so the open task's row is on the list
        open_id=task_id,
        **context,
    )


@post("/p/{project_id:int}/tasks")
def add_task(
    request: Request, db: DB, project_id: FromPath[int], data: Form
) -> Template | Response:
    """The add-task row: a new task at the end of its section, answered as its row."""
    project_or_404(db.read, request.user, project_id)
    section_id = _int(data.get("section"))
    if section_id is not None:
        section = db.read.execute(
            "SELECT 1 FROM section WHERE id = ? AND project_id = ?", (section_id, project_id)
        ).fetchone()
        if section is None:
            raise NotFoundException()
    try:
        with db.write() as conn:
            task_id = tasks.create(
                conn,
                title=data.get("title", ""),
                created_by=request.user.id,
                project_id=project_id,
                section_id=section_id,
            )
    except tasks.Invalid as error:
        return _refuse(error)
    return fragment("components/task_row.html", task=tasks.row(db.read, task_id), fresh=True)


@post("/t/{task_id:int}")
def update_task(
    request: Request, db: DB, task_id: FromPath[int], data: Form
) -> Template | Response:
    """Edit fields in place: the title from a row, anything from the pane."""
    task = task_or_404(db.read, request.user, task_id)
    try:
        with db.write() as conn:
            tasks.update(conn, task_id, data)
    except tasks.Invalid as error:
        return _refuse(error)
    return _changed(request, db, task, data, main=None)


@post("/t/{task_id:int}/complete")
def complete_task(request: Request, db: DB, task_id: FromPath[int], data: Form) -> Template:
    """The round checkbox (row, subtask) and the pane's button: the asker comes back filled."""
    task = task_or_404(db.read, request.user, task_id)
    done = data.get("done") == "1"
    with db.write() as conn:
        tasks.set_done(conn, task_id, done)
    main = {"row": "row", "subtask": "subtask"}.get(data.get("from", ""), "done")
    return _changed(request, db, task, data, main=main, just_done=done)


def _changed(
    request: Request,
    db: DB,
    task: sqlite3.Row,
    data: dict[str, str],
    *,
    main: str | None,
    just_done: bool = False,
) -> Template:
    """Answer an edit with the piece that asked (`main`), and the task's other copies.

    From a row, the pane is redrawn out of band when it shows this task. From the pane, the
    row is. From a subtask, its parent's row is, for the subtask count.
    """
    conn = db.read
    came_from = data.get("from", "pane")
    context = pane_context(conn, request.user, tasks.get(conn, task["id"]), _int(data.get("p")))
    row = tasks.row(conn, task["id"])
    in_list = task["parent_id"] is None
    return fragment(
        CHANGED,
        **context,
        main=main,
        came_from=came_from,
        task=row,
        sub=context["detail"],
        just_done=just_done,
        oob_row=row if came_from == "pane" and in_list else None,
        oob_parent_row=tasks.row(conn, task["parent_id"]) if came_from == "subtask" else None,
        oob_pane=came_from == "row" and _pane_shows(request, task["id"]),
    )


def _refuse(error: Exception) -> Response:
    """A change that can't be stored. htmx leaves the page as it was on a 4xx."""
    return Response(str(error), status_code=400, media_type="text/plain")


@post("/t/{task_id:int}/trash")
def trash_task(request: Request, db: DB, task_id: FromPath[int], data: Form) -> Template:
    task = task_or_404(db.read, request.user, task_id)
    with db.write() as conn:
        tasks.trash(conn, task_id)
    context = pane_context(db.read, request.user, tasks.get(db.read, task_id), _int(data.get("p")))
    return fragment("components/task_detail.html", **context, remove_row=task["parent_id"] is None)


@post("/t/{task_id:int}/restore")
def restore_task(request: Request, db: DB, task_id: FromPath[int], data: Form) -> Template:
    task_or_404(db.read, request.user, task_id)
    with db.write() as conn:
        tasks.restore(conn, task_id)
    context = pane_context(db.read, request.user, tasks.get(db.read, task_id), _int(data.get("p")))
    return fragment("components/task_detail.html", **context)


@post("/t/{task_id:int}/move")
def move_task(request: Request, db: DB, task_id: FromPath[int], data: Form) -> Response:
    """A drop in the list: into a section of the project, between two of its tasks."""
    conn = db.read
    task_or_404(conn, request.user, task_id)
    project_id = _int(data.get("project"))
    if project_id is None or tasks.home(conn, task_id, project_id) is None:
        raise NotFoundException()
    project_or_404(conn, request.user, project_id)
    section_id = _int(data.get("section"))
    if (
        section_id is not None
        and not conn.execute(
            "SELECT 1 FROM section WHERE id = ? AND project_id = ?", (section_id, project_id)
        ).fetchone()
    ):
        raise NotFoundException()
    with db.write() as write:
        tasks.move(
            write,
            task_id,
            project_id=project_id,
            section_id=section_id,
            above=_int(data.get("above")),
            below=_int(data.get("below")),
        )
    return Response(None, status_code=204)


@post("/t/{task_id:int}/subtasks")
def add_subtask(
    request: Request, db: DB, task_id: FromPath[int], data: Form
) -> Template | Response:
    """A subtask joins its parent's projects; answered as its line in the pane."""
    parent = task_or_404(db.read, request.user, task_id)
    try:
        with db.write() as conn:
            sub_id = tasks.create(
                conn, title=data.get("title", ""), created_by=request.user.id, parent_id=task_id
            )
    except tasks.Invalid as error:
        return _refuse(error)
    return fragment(
        CHANGED,
        main="subtask",
        sub=tasks.get(db.read, sub_id),
        oob_parent_row=tasks.row(db.read, task_id) if parent["parent_id"] is None else None,
    )


@get("/t/{task_id:int}/notes")
def notes(
    request: Request, db: DB, task_id: FromPath[int], edit: FromQuery[bool] = False
) -> Template:
    """Notes read as Markdown; a click swaps in the editor (`?edit=1`)."""
    task = task_or_404(db.read, request.user, task_id)
    return fragment("components/notes.html", detail=task, editing=edit)


@post("/t/{task_id:int}/notes")
def save_notes(request: Request, db: DB, task_id: FromPath[int], data: Form) -> Template:
    task_or_404(db.read, request.user, task_id)
    with db.write() as conn:
        tasks.update(conn, task_id, {"notes": data.get("notes", "")})
    return fragment("components/notes.html", detail=tasks.get(db.read, task_id), editing=False)


ROUTES = [
    task_view,
    add_task,
    update_task,
    complete_task,
    trash_task,
    restore_task,
    move_task,
    add_subtask,
    notes,
    save_notes,
]
