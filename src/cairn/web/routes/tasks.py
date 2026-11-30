"""Tasks: the detail pane at `/t/<id>`, and every edit made from a row or from the pane.

One task can be on screen twice, as a row in the list and in the pane. An edit answers with
the piece that asked for it (`from`: row, pane or subtask) and sends the other copy along
out of band, so both stay true without reloading the list. The pane is known to show a task
when the page's URL (htmx sends it as `HX-Current-URL`) is that task's `/t/<id>`.

The pane also holds a task's homes (B7: add it to another project's section, take it out of
one), its team (B9) and the people involved or interested (B10). A pane opened from My Tasks
carries `mine=1`, so its rows come back with their project chips and closing it returns there.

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

from cairn.db import fields, projects, sections, tasks, teams, users, visibility
from cairn.db.users import User
from cairn.web.http import DB, Form, FromPath, FromQuery, fragment, get, is_htmx, post
from cairn.web.routes.mine import mine_page
from cairn.web.routes.projects import columns_context, project_or_404, project_page

CHANGED = "tasks/changed.html"


def task_or_404(conn: sqlite3.Connection, me: User, task_id: int) -> sqlite3.Row:
    task = tasks.get(conn, task_id)
    if task is None or not visibility.can_see_task(conn, me.id, task_id):
        raise NotFoundException()
    return task


def _int(value: str | None) -> int | None:
    return int(value) if value and value.isdigit() else None


def pane_context(
    conn: sqlite3.Connection,
    me: User,
    task: sqlite3.Row,
    back: int | None = None,
    *,
    mine: bool = False,
) -> dict[str, Any]:
    """Everything the pane shows. `back` is the project the list shows, if the task is in it.

    Only the homes the viewer can see become chips, and only projects they can see are
    offered as new homes, so a private project's name never reaches a public view.
    """
    homes = visibility.visible_homes(conn, me.id, task["id"])
    here = next((h for h in homes if h["id"] == back), homes[0])
    parent = tasks.get(conn, task["parent_id"]) if task["parent_id"] else None
    everyone = users.everyone(conn, include_disabled=False)
    task_fields = fields.of_task(conn, me.id, task["id"], first=here["id"])
    return {
        "detail": task,
        "homes": homes,
        "back": here,
        "parent": parent,
        "subtasks": tasks.subtasks(conn, task["id"]),
        "people": everyone,
        "teams": teams.everything(conn),
        "places": [] if parent else _places(conn, me, homes),
        "note": sight_note(conn, me, task),
        "mine": mine,
        "task_fields": task_fields,
        "task_values": fields.values_of(conn, [task["id"]], [f.id for f in task_fields]).get(
            task["id"], {}
        ),
        **people_context(conn, task, everyone),
    }


def people_context(
    conn: sqlite3.Connection, task: sqlite3.Row, everyone: list[User] | None = None
) -> dict[str, Any]:
    """The people listed on a task (B10), by role, and who else could be added."""
    listed = tasks.people(conn, task["id"])
    taken = {p["id"] for p in listed}
    everyone = everyone if everyone is not None else users.everyone(conn, include_disabled=False)
    return {
        "involved": [p for p in listed if p["role"] == "involved"],
        "interested": [p for p in listed if p["role"] == "interested"],
        "addable": [u for u in everyone if u.id not in taken],
    }


def _places(
    conn: sqlite3.Connection, me: User, homes: list[sqlite3.Row]
) -> list[tuple[sqlite3.Row, list[sqlite3.Row]]]:
    """Where else the task could live: the viewer's visible projects, each with its sections."""
    taken = {h["id"] for h in homes}
    candidates = [p for p in projects.sidebar(conn, me.id) if p["id"] not in taken]
    by_project: dict[int, list[sqlite3.Row]] = {p["id"]: [] for p in candidates}
    for section in sections.of_projects(conn, list(by_project)):
        by_project[section["project_id"]].append(section)
    return [(p, by_project[p["id"]]) for p in candidates]


def sight_note(conn: sqlite3.Connection, me: User, task: sqlite3.Row) -> str | None:
    """B8's gentle note: the assignee, or someone on the task's team, can't see the task.

    "Only you can see this one" when none of them can; otherwise it names who can't.
    Nothing is refused: the task is still assigned, and they'll see it once it has a home
    they can see.
    """
    others = [task["assignee_id"]] if task["assignee_id"] else []
    if task["team_id"]:
        others += teams.member_ids(conn, task["team_id"])
    others = [u for u in dict.fromkeys(others) if u != me.id]
    blind = visibility.who_cannot_see(conn, others, task["id"])
    if not blind:
        return None
    names = [users.get(conn, u).display_name.split()[0] for u in blind]
    who = _and(names)
    if len(blind) == len(others):
        return f"Only you can see this one: it lives only in private projects, so {who} can't yet."
    return f"{who} can't see this one yet: it lives only in private projects."


def _and(names: list[str], most: int = 3) -> str:
    """'Bo', 'Bo and Cy', 'Bo, Cy and Di', 'Bo, Cy, Di and 2 more'."""
    if len(names) > most + 1:
        return f"{', '.join(names[:most])} and {len(names) - most} more"
    if len(names) == 1:
        return names[0]
    return f"{', '.join(names[:-1])} and {names[-1]}"


def _pane_shows(request: Request, task_id: int) -> bool:
    return urlparse(request.headers.get("hx-current-url", "")).path == f"/t/{task_id}"


@get("/t/{task_id:int}")
def task_view(
    request: Request,
    db: DB,
    task_id: FromPath[int],
    p: FromQuery[int | None] = None,
    mine: FromQuery[bool] = False,
) -> Template:
    """The pane alone for htmx; on a direct load, the list it was opened from with the pane
    open: My Tasks for `?mine=1`, otherwise the task's project."""
    conn = db.read
    task = task_or_404(conn, request.user, task_id)
    context = pane_context(conn, request.user, task, back=p, mine=mine)
    if is_htmx(request):
        return fragment("components/task_detail.html", **context)
    if mine:
        return mine_page(
            request, conn, completed=bool(task["completed_at"]), open_id=task_id, **context
        )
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
    return fragment(
        "components/task_row.html",
        task=tasks.row(db.read, task_id),
        fresh=True,
        **columns_context(db.read, project_id, [task_id]),
    )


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
    context = _pane_after(conn, request.user, task["id"], data)
    row = tasks.row(conn, task["id"])
    in_list = task["parent_id"] is None or context["mine"]  # My Tasks lists subtasks too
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


def _pane_after(
    conn: sqlite3.Connection, me: User, task_id: int, data: dict[str, str], **extra: Any
) -> dict[str, Any]:
    """The pane's context after an edit, for the list it sits beside (`p`, `mine`).

    In My Tasks a row shows the viewer's chips, so the row copies sent with it get them too.
    """
    mine = data.get("mine") == "1"
    context = pane_context(conn, me, tasks.get(conn, task_id), _int(data.get("p")), mine=mine)
    rows = row_context(conn, data, [task_id, context["detail"]["parent_id"]])
    return {**context, "row_homes": context["homes"], **rows, **extra}


def row_context(
    conn: sqlite3.Connection, data: dict[str, str], task_ids: list[int | None]
) -> dict[str, Any]:
    """What a redrawn row needs besides the task: in a project's list (`p`), its field
    columns and the task's values in them, so the row keeps its cells. My Tasks has none."""
    project_id = _int(data.get("p"))
    if data.get("mine") == "1" or project_id is None:
        return {"columns": [], "values": {}}
    return columns_context(conn, project_id, [t for t in task_ids if t is not None])


def _refuse(error: Exception) -> Response:
    """A change that can't be stored. htmx leaves the page as it was on a 4xx."""
    return Response(str(error), status_code=400, media_type="text/plain")


@post("/t/{task_id:int}/trash")
def trash_task(request: Request, db: DB, task_id: FromPath[int], data: Form) -> Template:
    task = task_or_404(db.read, request.user, task_id)
    with db.write() as conn:
        tasks.trash(conn, task_id)
    context = _pane_after(db.read, request.user, task_id, data)
    return fragment("components/task_detail.html", **context, remove_row=task["parent_id"] is None)


@post("/t/{task_id:int}/restore")
def restore_task(request: Request, db: DB, task_id: FromPath[int], data: Form) -> Template:
    task_or_404(db.read, request.user, task_id)
    with db.write() as conn:
        tasks.restore(conn, task_id)
    return fragment(
        "components/task_detail.html", **_pane_after(db.read, request.user, task_id, data)
    )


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
        **row_context(db.read, data, [task_id]),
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


# Homes (B7) --------------------------------------------------------------------------------


@post("/t/{task_id:int}/homes")
def add_home(request: Request, db: DB, task_id: FromPath[int], data: Form) -> Template | Response:
    """Add the task to another project the viewer can see, in one of its sections.

    The pane's picker sends `place` as `<project>:<section>` (no section: `<project>:`);
    `project` and `section` work too. Subtasks follow their parent and have no picker.
    """
    conn = db.read
    task = task_or_404(conn, request.user, task_id)
    if task["parent_id"]:
        return _refuse(tasks.Invalid("A subtask lives where its parent does."))
    project, _, section = data.get("place", "").partition(":")
    project_id = _int(project) or _int(data.get("project"))
    section_id = _int(section) or _int(data.get("section"))
    if project_id is None:
        return _refuse(tasks.Invalid("Which project?"))
    project_or_404(conn, request.user, project_id)
    if section_id is not None:
        found = sections.get(conn, section_id)
        if found is None or found["project_id"] != project_id:
            raise NotFoundException()
    with db.write() as write:
        tasks.add_home(write, task_id, project_id, section_id)
    context = _pane_after(db.read, request.user, task_id, data)
    return fragment(
        "components/task_detail.html",
        **context,
        oob_row=tasks.row(db.read, task_id) if context["mine"] else None,
    )


@post("/t/{task_id:int}/homes/{project_id:int}/remove")
def remove_home(
    request: Request, db: DB, task_id: FromPath[int], project_id: FromPath[int], data: Form
) -> Template | Response:
    """Take the task out of one of its projects, with its subtasks.

    The last home the viewer can see stays: removing it is refused with a soft note, not an
    error. Counting only visible homes means the answer never hints at private ones, and a
    task never slips out of sight of the person holding it.
    """
    conn = db.read
    task = task_or_404(conn, request.user, task_id)
    if task["parent_id"]:
        return _refuse(tasks.Invalid("A subtask lives where its parent does."))
    homes = visibility.visible_homes(conn, request.user.id, task_id)
    if project_id not in {h["id"] for h in homes}:
        raise NotFoundException()
    if len(homes) <= 1:
        note = "A task needs at least one project. Add it somewhere else first, then remove this."
        return fragment(
            "components/task_detail.html",
            **_pane_after(conn, request.user, task_id, data, homes_note=note),
        )
    with db.write() as write:
        tasks.remove_home(write, task_id, project_id)
    context = _pane_after(db.read, request.user, task_id, data)
    in_this_list = data.get("mine") != "1" and _int(data.get("p")) == project_id
    return fragment(
        "components/task_detail.html",
        **context,
        remove_row=in_this_list,
        oob_row=tasks.row(db.read, task_id) if context["mine"] else None,
    )


# People (B10) -------------------------------------------------------------------------------


@post("/t/{task_id:int}/people")
def set_person(request: Request, db: DB, task_id: FromPath[int], data: Form) -> Template | Response:
    """List someone as involved or interested, or switch their role; answered as the block."""
    task = task_or_404(db.read, request.user, task_id)
    user_id = _int(data.get("user"))
    try:
        if user_id is None:
            raise tasks.Invalid("Who?")
        with db.write() as conn:
            tasks.set_person(conn, task_id, user_id, data.get("role", "involved"))
    except tasks.Invalid as error:
        return _refuse(error)
    return fragment("components/task_people.html", detail=task, **people_context(db.read, task))


@post("/t/{task_id:int}/people/{user_id:int}/remove")
def remove_person(
    request: Request, db: DB, task_id: FromPath[int], user_id: FromPath[int]
) -> Template:
    task = task_or_404(db.read, request.user, task_id)
    with db.write() as conn:
        tasks.remove_person(conn, task_id, user_id)
    return fragment("components/task_people.html", detail=task, **people_context(db.read, task))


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
    add_home,
    remove_home,
    set_person,
    remove_person,
]
