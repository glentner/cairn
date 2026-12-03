"""Tasks: the detail pane at `/t/<id>`, and every edit made from a row or from the pane.

One task can be on screen many times: its row, its parent's count, its pane, its line in its
parent's pane. A change answers with the page, drawn by the code that draws it on a load
(`redraw`), and the browser morphs it in, so every copy is true at once and no route guesses
which of them the page shows.

The pane also holds a task's homes (B7: add it to another project's section, take it out of
one), its team (B9), the people involved or interested (B10), and what it waits on and what
waits on it (`cairn.db.dependencies`). A pane opened from My Tasks
carries `mine=1`, so its rows come back with their project chips and closing it returns there.

Every handler first checks `cairn.db.visibility` and answers 404 for a task the signed-in
person can't see. Then every change asks `cairn.db.editing` (B19) and is refused with a 403
naming the rule, and records itself in `cairn.db.activity` in the same transaction. The pane
offers only the edits the viewer may make, and shows the task's history, from which a project
editor can restore a previous value.
"""

from __future__ import annotations

import re
import sqlite3
from typing import Any
from urllib.parse import ParseResult, parse_qs, urlparse

from litestar import Request, Response
from litestar.exceptions import NotFoundException
from litestar.response import Template

from cairn import ids
from cairn.db import (
    activity,
    attachments,
    comments,
    dependencies,
    editing,
    fields,
    grouping,
    projects,
    sections,
    tasks,
    teams,
    users,
    visibility,
)
from cairn.db.editing import Action
from cairn.db.users import User
from cairn.web import history
from cairn.web.attached import item
from cairn.web.http import (
    DB,
    Form,
    FromPath,
    FromQuery,
    actor,
    fragment,
    get,
    is_htmx,
    post,
    settle,
)
from cairn.web.routes.mine import mine_page
from cairn.web.routes.people import person_page
from cairn.web.routes.projects import project_or_404, project_page
from cairn.web.routes.teams import team_page


def task_or_404(conn: sqlite3.Connection, me: User, task_id: int) -> sqlite3.Row:
    task = tasks.get(conn, task_id)
    if task is None or not visibility.can_see_task(conn, me.id, task_id):
        raise NotFoundException()
    return task


def pane_context(
    request: Request,
    conn: sqlite3.Connection,
    task: sqlite3.Row,
    back: int | None = None,
    *,
    mine: bool = False,
) -> dict[str, Any]:
    """Everything the pane shows, and under `asks` what its templates ask (`settle`'s
    keywords): the handler settles them, alone or with the list's when a page draws one
    around the pane, so each is asked once. `back` is the project the list shows, if the task
    is in it.

    Only the homes the viewer can see become chips, and only projects they can see are
    offered as new homes, so a private project's name never reaches a public view.
    """
    me = request.user
    homes = visibility.visible_homes(conn, me.id, task["id"])
    here = next((h for h in homes if h["id"] == back), homes[0])
    parent = tasks.get(conn, task["parent_id"]) if task["parent_id"] else None
    everyone = users.everyone(conn, include_disabled=False)
    task_fields = fields.of_task(conn, me.id, task["id"], first=here["id"])
    blocked_by, blocking = dependencies.of_task(conn, me.id, task["id"])
    subtasks = tasks.subtasks(conn, task["id"])
    said = comments.of_task(conn, task["id"])
    drawn = [task["id"], *(sub["id"] for sub in subtasks)]
    asks = {
        "task": drawn,
        "blockers": drawn,
        "assign": [task["id"]],
        "trash": [task["id"]],
        "restore": [task["id"]],
        "comment": [task["id"]],
        "comment_edit": [c["id"] for c in said],
        # A subtask's homes are its parent's, so its pane draws no control for them.
        "project": [] if parent else [home["id"] for home in homes],
    }
    return {
        "asks": asks,
        "detail": task,
        "homes": homes,
        "back": here,
        "parent": parent,
        "subtasks": subtasks,
        "blocked_by": blocked_by,
        "blocking": blocking,
        "people": everyone,
        "teams": teams.everything(conn),
        "places": [] if parent else _places(conn, me, task, homes),
        "history": history.lines(conn, me.id, task["id"], task_fields),
        "comments": said,
        **_attachments(conn, task["id"]),
        "view_only": view_only(conn, me, task["id"]),
        "note": sight_note(conn, me, task),
        "mine": mine,
        "task_fields": task_fields,
        "task_values": fields.values_of(conn, [task["id"]], [f.id for f in task_fields]).get(
            task["id"], {}
        ),
        **people_context(conn, task, everyone),
    }


def _attachments(conn: sqlite3.Connection, task_id: int) -> dict[str, Any]:
    """The pane's attachments (B22); routes/attachments.py answers their changes."""
    target = attachments.Target("task", task_id)
    return {
        "attachment_target": target,
        "attachment_items": [item(r) for r in attachments.of(conn, target)],
        "attachment_trashed": [item(r) for r in attachments.of(conn, target, trashed=True)],
    }


def view_only(conn: sqlite3.Connection, me: User, task_id: int) -> str | None:
    """The pane's quiet line for a task the viewer can't change (B19): whom to ask."""
    if editing.can_edit(conn, me, task_id, Action.TASK):
        return None
    who = editing.who_can_edit(conn, me, task_id)
    return f"{_and(who)} can change it" if who else "Only its project's editors can change it"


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
    conn: sqlite3.Connection, me: User, task: sqlite3.Row, homes: list[sqlite3.Row]
) -> list[tuple[sqlite3.Row, list[sqlite3.Row]]]:
    """Where else the task could live: projects the viewer edits, each with its sections, if
    they may change where this task lives at all (`add_home`)."""
    if not editing.can_edit(conn, me, task["id"], Action.ASSIGN):
        return []
    taken = {h["id"] for h in homes}
    candidates = [
        p
        for p in projects.sidebar(conn, me.id)
        if p["id"] not in taken and editing.can_edit(conn, me, p["id"], Action.PROJECT)
    ]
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


def redraw(request: Request, conn: sqlite3.Connection, **marks: Any) -> Template | Response:
    """The answer to a change to a task: the page as a load draws it, morphed into `<main>`.

    The list is the one the page shows when the change is sent (`Cairn-List`: cairn.js sends
    the list's `data-list-url`, where closing the pane returns), drawn by the function its GET
    route calls, "Show completed" from that URL alone; the pane is the task the pane shows
    (`Cairn-Pane`, `/t/<id>`), if the viewer can see it. Nothing else decides what is drawn,
    so the page shows what a reload would, every row. Both are named back, so the page morphs
    only a region still showing them. `marks` name the task just acted on, for motion only
    (`just_done`, `added`). A list the viewer can no longer see (the change is already
    written) or a page with no list answers with the pane alone; with no pane either, nothing.
    """
    listed = urlparse(request.headers.get("cairn-list", ""))
    kind, list_id = _named(listed.path)
    kind_shown, shown = _named(request.headers.get("cairn-pane", ""))
    pane: dict[str, Any] = {}
    if kind_shown == "t" and shown and visibility.can_see_task(conn, request.user.id, shown):
        back = list_id if kind == "p" else None
        task = tasks.get(conn, shown)
        pane = pane_context(request, conn, task, back, mine=bool(listed.path) and not back)
        pane["open_id"] = task["id"]
    try:
        answer = _draw(request, conn, listed, {**pane, **marks}) if listed.path else None
    except NotFoundException:
        answer = None
    if answer is not None:
        answer.context["layout"] = "layouts/redraw.html"
        answer.headers.update({"HX-Retarget": "#main", "Cairn-List": listed.geturl()})
    elif pane:
        settle(request, pane.pop("asks"))
        answer = fragment("components/task_detail.html", **pane, **marks)
        answer.headers["HX-Retarget"] = "#pane"
    else:
        return Response(None, status_code=204)
    answer.headers.update(
        {
            "HX-Reswap": "morph:innerHTML",
            "HX-Push-Url": "false",
            "Cairn-Pane": request.headers.get("cairn-pane", ""),
        }
    )
    return answer


def _named(path: str) -> tuple[str, int | None]:
    """A page URL's kind and the row id it names (`/p/12` → ("p", 12)); None for digits no
    id can be, which answer as a page the viewer can't see."""
    found = re.fullmatch(r"/(p|t|teams|people)/([^/]+)", path)
    return (found[1], ids.read(found[2])) if found else ("", None)


def _draw(
    request: Request, conn: sqlite3.Connection, listed: ParseResult, extra: dict[str, Any]
) -> Template:
    """The page a list URL names, by its GET route's function; a 404 for one the viewer can't
    see, and an error for a URL no page draws."""
    completed = parse_qs(listed.query).get("completed", [""])[0] in ("1", "true")
    kind, found = _named(listed.path)
    if listed.path == "/":
        return mine_page(request, conn, completed=completed, **extra)
    if kind in ("p", "teams", "people") and found is None:
        raise NotFoundException()
    if kind == "p":
        project = project_or_404(conn, request.user, found)
        return project_page(request, conn, project, completed=completed, **extra)
    if kind == "teams":
        return team_page(request, conn, found, **extra)
    if kind == "people":
        return person_page(request, conn, found, **extra)
    raise ValueError(f"no page draws the list {listed.path!r}")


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
    context = pane_context(request, conn, task, back=p, mine=mine)
    if is_htmx(request):
        settle(request, context.pop("asks"))
        return fragment("components/task_detail.html", **context)
    # The list page settles the pane's asks with its own.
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
    """The add-task row: a new task at the end of its section, answered with the page (`added`
    marks its row for the motion).

    A grouped list's lane sends its grouping (`group`) and its value's id (`value`), and the
    task is made with that value, asked of the rule on the new task inside the same write, so a
    refusal leaves no task behind; the value is logged after "created". "No value" sends no
    value, and sets nothing."""
    project_or_404(db.read, request.user, project_id)
    editing.require(db.read, request.user, project_id, Action.PROJECT, TASKS)
    section_id = ids.read(data.get("section"))
    if section_id is not None:
        section = db.read.execute(
            "SELECT 1 FROM section WHERE id = ? AND project_id = ?", (section_id, project_id)
        ).fetchone()
        if section is None:
            raise NotFoundException()
    try:
        group = None
        if "group" in data:
            group = grouping.parse(data["group"], fields.columns(db.read, project_id))
        value = (data.get("value") or "").strip()
        with db.write() as conn:
            who = actor(request)
            task_id = tasks.create(
                conn,
                title=data.get("title", ""),
                created_by=request.user.id,
                project_id=project_id,
                section_id=section_id,
            )
            created(conn, who, task_id, project_id)
            if group is not None and group.grouped and value:
                _give_lane_value(conn, request.user, who, task_id, group, value)
    except tasks.Invalid as error:
        return _refuse(error)
    return redraw(request, db.read, added=task_id)


@post("/inbox/tasks")
def add_to_inbox(request: Request, db: DB, data: Form) -> Template | Response:
    """My Tasks' quick-add: a new task in your Inbox, assigned to you; answered with the page
    (`added` marks its row for the motion), the box emptied for the next one."""
    me = request.user
    inbox = projects.inbox_of(db.read, me.id)
    editing.require(db.read, me, inbox, Action.PROJECT, "its tasks")  # your own: always
    try:
        with db.write() as conn:
            who = actor(request)
            task_id = tasks.create(
                conn, title=data.get("title", ""), created_by=me.id, project_id=inbox
            )
            activity.task(conn, who, task_id, "created", None, True, project_id=inbox)
            tasks.update(conn, task_id, {"assignee_id": me.id})
            activity.task(conn, who, task_id, "assignee_id", None, me.id)
    except tasks.Invalid as error:
        return _refuse(error)
    return redraw(request, db.read, added=task_id)


@post("/t/{task_id:int}")
def update_task(
    request: Request, db: DB, task_id: FromPath[int], data: Form
) -> Template | Response:
    """Edit fields in place: the title from a row, anything from the pane."""
    task = task_or_404(db.read, request.user, task_id)
    require_changes(db.read, request.user, task_id, data)
    try:
        with db.write() as conn:
            stored = tasks.update(conn, task_id, data)
            activity.task_edits(conn, actor(request), task, stored)
    except tasks.Invalid as error:
        return _refuse(error)
    return redraw(request, db.read)


@post("/t/{task_id:int}/complete")
def complete_task(
    request: Request, db: DB, task_id: FromPath[int], data: Form
) -> Template | Response:
    """The round checkbox (row, subtask) and the pane's button."""
    task = task_or_404(db.read, request.user, task_id)
    editing.require(db.read, request.user, task_id, Action.TASK, "whether this task is done")
    done = data.get("done") == "1"
    with db.write() as conn:
        tasks.set_done(conn, task_id, done)
        activity.task(conn, actor(request), task_id, "completed", bool(task["completed_at"]), done)
    return redraw(request, db.read, just_done=task_id if done else None)


TASKS = "its tasks"
VALUES = "this task's fields"
CONTENT = ("title", "notes", "start_date", "due_date", "due_time", "milestone")
ASSIGNMENTS = {"assignee_id": "who this task is assigned to", "team_id": "this task's team"}


def require_changes(
    conn: sqlite3.Connection, me: User, task_id: int, changes: dict[str, Any]
) -> None:
    """The rule for an edit of a task's own fields: its content (`Action.TASK`) and its
    assignments (`Action.ASSIGN`) are asked separately, each only if the edit touches it.
    Pages and the API share this, so a refusal reads the same in both."""
    if any(key in changes for key in CONTENT):
        editing.require(conn, me, task_id, Action.TASK)
    for key, what in ASSIGNMENTS.items():
        if key in changes:
            editing.require(conn, me, task_id, Action.ASSIGN, what)


def _give_lane_value(
    conn: sqlite3.Connection,
    me: User,
    who: activity.Actor,
    task_id: int,
    group: grouping.Group,
    value: str,
) -> None:
    """Give a task just made in a lane the lane's value, as editing it would: asked of the rule
    on the task (assigning, or its content for a field), then stored and logged."""
    if group.field is None:
        changes = {"team_id" if group.key == "team" else "assignee_id": value}
        require_changes(conn, me, task_id, changes)
        activity.task_edits(
            conn, who, tasks.get(conn, task_id), tasks.update(conn, task_id, changes)
        )
        return
    fld = group.field
    editing.require(conn, me, task_id, Action.TASK, VALUES)
    fields.set_value(conn, task_id, fld, value)
    activity.task(
        conn,
        who,
        task_id,
        f"field:{fld.id}",
        None,
        activity.raw(fld, fields.value(conn, task_id, fld.id)),
    )


def created(conn: sqlite3.Connection, who: activity.Actor, task_id: int, project_id: int) -> None:
    """Log a new task: its creation, in the project it was made in."""
    activity.task(conn, who, task_id, "created", None, True, project_id=project_id)


def _refuse(error: Exception) -> Response:
    """A change that can't be stored. htmx leaves the page as it was on a 4xx."""
    return Response(str(error), status_code=400, media_type="text/plain")


@post("/t/{task_id:int}/trash")
def trash_task(request: Request, db: DB, task_id: FromPath[int]) -> Template | Response:
    task = task_or_404(db.read, request.user, task_id)
    editing.require(db.read, request.user, task_id, Action.TRASH)
    with db.write() as conn:
        who = actor(request)
        for sub in tasks.trash(conn, task_id):
            activity.task(conn, who, sub, "trashed", False, True)
        activity.task(conn, who, task_id, "trashed", bool(task["deleted_at"]), True)
    return redraw(request, db.read)


@post("/t/{task_id:int}/restore")
def restore_task(request: Request, db: DB, task_id: FromPath[int]) -> Template | Response:
    task = task_or_404(db.read, request.user, task_id)
    editing.require(db.read, request.user, task_id, Action.TRASH, "bring it back")
    with db.write() as conn:
        who = actor(request)
        for sub in tasks.restore(conn, task_id):
            activity.task(conn, who, sub, "trashed", True, False)
        activity.task(conn, who, task_id, "trashed", bool(task["deleted_at"]), False)
    return redraw(request, db.read)


@post("/t/{task_id:int}/move")
def move_task(request: Request, db: DB, task_id: FromPath[int], data: Form) -> Template | Response:
    """A drop in the list or on the board: into a section of the project, between two of its
    tasks, or, naming neither (a sorted board's column keeps no order), last in the section."""
    conn = db.read
    task_or_404(conn, request.user, task_id)
    project_id = ids.read(data.get("project"))
    if project_id is None or tasks.home(conn, task_id, project_id) is None:
        raise NotFoundException()
    project_or_404(conn, request.user, project_id)
    editing.require(conn, request.user, project_id, Action.PROJECT, "the order of its tasks")
    section_id = ids.read(data.get("section"))
    if (
        section_id is not None
        and not conn.execute(
            "SELECT 1 FROM section WHERE id = ? AND project_id = ?", (section_id, project_id)
        ).fetchone()
    ):
        raise NotFoundException()
    above, below = ids.read(data.get("above")), ids.read(data.get("below"))
    with db.write() as write:
        before = place(write, task_id, project_id)
        if above is None and below is None:
            tasks.move_to_end(write, task_id, project_id=project_id, section_id=section_id)
        else:
            tasks.move(
                write,
                task_id,
                project_id=project_id,
                section_id=section_id,
                above=above,
                below=below,
            )
        moved(write, actor(request), task_id, project_id, before)
    return redraw(request, db.read)


def place(conn: sqlite3.Connection, task_id: int, project_id: int) -> dict[str, Any] | None:
    """Where a task sits in one project, as the activity log keeps it."""
    row = conn.execute(
        "SELECT h.section_id, s.name, h.position FROM task_home h"
        " LEFT JOIN section s ON s.id = h.section_id"
        " WHERE h.task_id = ? AND h.project_id = ?",
        (task_id, project_id),
    ).fetchone()
    if row is None:
        return None
    return {
        "project": project_id,
        "section": row["section_id"],
        "name": row["name"],
        "position": row["position"],
    }


def moved(
    conn: sqlite3.Connection,
    who: activity.Actor,
    task_id: int,
    project_id: int,
    before: dict[str, Any] | None,
) -> None:
    """Log a move inside one project, from where it was (`place` before the move)."""
    after = place(conn, task_id, project_id)
    activity.task(conn, who, task_id, "position", before, after, project_id=project_id)


@post("/t/{task_id:int}/subtasks")
def add_subtask(
    request: Request, db: DB, task_id: FromPath[int], data: Form
) -> Template | Response:
    """A subtask joins its parent's projects, from the pane or the list's "Add subtask…" row."""
    task_or_404(db.read, request.user, task_id)
    editing.require(db.read, request.user, task_id, Action.TASK, "this task's subtasks")
    who = actor(request)
    try:
        with db.write() as conn:
            sub_id = tasks.create(
                conn, title=data.get("title", ""), created_by=request.user.id, parent_id=task_id
            )
            sub = tasks.get(conn, sub_id)
            activity.task(conn, who, sub_id, "created", None, True)
            activity.task(
                conn, who, task_id, "subtask", None, {"id": sub_id, "title": sub["title"]}
            )
    except tasks.Invalid as error:
        return _refuse(error)
    return redraw(request, db.read, added=sub_id)


@get("/t/{task_id:int}/notes")
def notes(
    request: Request, db: DB, task_id: FromPath[int], edit: FromQuery[bool] = False
) -> Template:
    """Notes read as Markdown; a click swaps in the editor (`?edit=1`), for those who may."""
    task = task_or_404(db.read, request.user, task_id)
    if edit:
        editing.require(db.read, request.user, task_id, Action.TASK, "this task's notes")
    return _notes(request, task, editing=edit)


@post("/t/{task_id:int}/notes")
def save_notes(request: Request, db: DB, task_id: FromPath[int], data: Form) -> Template:
    task = task_or_404(db.read, request.user, task_id)
    editing.require(db.read, request.user, task_id, Action.TASK, "this task's notes")
    with db.write() as conn:
        stored = tasks.update(conn, task_id, {"notes": data.get("notes", "")})
        activity.task_edits(conn, actor(request), task, stored)
    return _notes(request, tasks.get(db.read, task_id), editing=False)


def _notes(request: Request, task: sqlite3.Row, *, editing: bool) -> Template:
    settle(request, task=[task["id"]])
    return fragment("components/notes.html", detail=task, editing=editing)


# Homes (B7) --------------------------------------------------------------------------------


@post("/t/{task_id:int}/homes")
def add_home(request: Request, db: DB, task_id: FromPath[int], data: Form) -> Template | Response:
    """Add the task to another project the viewer can see, in one of its sections.

    The pane's picker sends `place` as `<project>:<section>` (no section: `<project>:`);
    `project` and `section` work too. Subtasks follow their parent and have no picker.
    """
    conn = db.read
    task = task_or_404(conn, request.user, task_id)
    editing.require(conn, request.user, task_id, Action.ASSIGN, "which projects this task is in")
    if task["parent_id"]:
        return _refuse(tasks.Invalid("A subtask lives where its parent does."))
    project, _, section = data.get("place", "").partition(":")
    project_id = ids.read(project) or ids.read(data.get("project"))
    section_id = ids.read(section) or ids.read(data.get("section"))
    if project_id is None:
        return _refuse(tasks.Invalid("Which project?"))
    project_or_404(conn, request.user, project_id)
    editing.require(conn, request.user, project_id, Action.PROJECT, TASKS)
    if section_id is not None:
        found = sections.get(conn, section_id)
        if found is None or found["project_id"] != project_id:
            raise NotFoundException()
    with db.write() as write:
        if tasks.add_home(write, task_id, project_id, section_id):
            home = {"project": project_id}
            activity.task(
                write, actor(request), task_id, "homes", None, home, project_id=project_id
            )
    return redraw(request, db.read)


@post("/t/{task_id:int}/homes/{project_id:int}/remove")
def remove_home(
    request: Request, db: DB, task_id: FromPath[int], project_id: FromPath[int]
) -> Template | Response:
    """Take the task out of one of its projects, with its subtasks.

    The last home the viewer can see stays: removing it is refused with a soft note, not an
    error, in the pane. Counting only visible homes means the answer never hints at private
    ones, and a task never slips out of sight of the person holding it.
    """
    conn = db.read
    task = task_or_404(conn, request.user, task_id)
    if task["parent_id"]:
        return _refuse(tasks.Invalid("A subtask lives where its parent does."))
    homes = visibility.visible_homes(conn, request.user.id, task_id)
    if project_id not in {h["id"] for h in homes}:
        raise NotFoundException()
    editing.require(conn, request.user, project_id, Action.PROJECT, TASKS)
    if len(homes) <= 1:
        note = "A task needs at least one project. Add it somewhere else first, then remove this."
        return redraw(request, conn, homes_note=note)
    with db.write() as write:
        if tasks.remove_home(write, task_id, project_id):
            home = {"project": project_id}
            activity.task(
                write, actor(request), task_id, "homes", home, None, project_id=project_id
            )
    return redraw(request, db.read)


# People (B10) -------------------------------------------------------------------------------


@post("/t/{task_id:int}/people")
def set_person(request: Request, db: DB, task_id: FromPath[int], data: Form) -> Template | Response:
    """List someone as involved or interested, or switch their role; answered as the block."""
    task = task_or_404(db.read, request.user, task_id)
    editing.require(db.read, request.user, task_id, Action.ASSIGN, PEOPLE)
    user_id = ids.read(data.get("user"))
    try:
        if user_id is None:
            raise tasks.Invalid("Who?")
        with db.write() as conn:
            before = _listed(conn, task_id, user_id)
            tasks.set_person(conn, task_id, user_id, data.get("role", "involved"))
            after = _listed(conn, task_id, user_id)
            activity.task(conn, actor(request), task_id, "people", before, after)
    except tasks.Invalid as error:
        return _refuse(error)
    return _people(request, db.read, task)


@post("/t/{task_id:int}/people/{user_id:int}/remove")
def remove_person(
    request: Request, db: DB, task_id: FromPath[int], user_id: FromPath[int]
) -> Template:
    task = task_or_404(db.read, request.user, task_id)
    editing.require(db.read, request.user, task_id, Action.ASSIGN, PEOPLE)
    with db.write() as conn:
        before = _listed(conn, task_id, user_id)
        tasks.remove_person(conn, task_id, user_id)
        activity.task(conn, actor(request), task_id, "people", before, None)
    return _people(request, db.read, task)


PEOPLE = "who is on this task"


def _people(request: Request, conn: sqlite3.Connection, task: sqlite3.Row) -> Template:
    """The people block alone, as a change to it answers."""
    settle(request, task=[task["id"]], assign=[task["id"]])
    return fragment("components/task_people.html", detail=task, **people_context(conn, task))


def _listed(conn: sqlite3.Connection, task_id: int, user_id: int) -> dict[str, Any] | None:
    """Someone's place on a task (B10), as the activity log keeps it."""
    row = conn.execute(
        "SELECT role FROM task_person WHERE task_id = ? AND user_id = ?", (task_id, user_id)
    ).fetchone()
    return {"user": user_id, "role": row["role"]} if row else None


# Dependencies -------------------------------------------------------------------------------
# What a task waits on, from its pane: the same action functions as `/api/v1` and the MCP
# (`cairn.web.api.write`), so the checks are theirs: both tasks live and visible (else 404),
# then whoever may change the waiting task, then no loop. They are imported where they're
# called, since the API's writes import this module.


@get("/t/{task_id:int}/blockers/choices")
def blocker_choices(
    request: Request, db: DB, task_id: FromPath[int], q: FromQuery[str] = ""
) -> Template:
    """The tasks the pane's "Blocked by" offers for what was typed: what the search palette
    would find (`search_for`, the tasks the viewer sees, none in the trash), less the task
    itself and those it already waits on, eight at most."""
    from cairn.web.api.search import LIMIT_MAX, search_for

    conn = db.read
    task_or_404(conn, request.user, task_id)
    blocked_by, _ = dependencies.of_task(conn, request.user.id, task_id)
    taken = {task_id, *(d["id"] for d in blocked_by)}
    limit = min(CHOICES + 1 + len(blocked_by), LIMIT_MAX)
    found = search_for(conn, request.user, q, kind="task", limit=limit)
    choices = [hit for hit in found.results if hit.id not in taken][:CHOICES]
    return fragment("components/blocker_choices.html", task_id=task_id, choices=choices, q=q)


CHOICES = 8


@post("/t/{task_id:int}/blockers")
def add_blocker(
    request: Request, db: DB, task_id: FromPath[int], data: Form
) -> Template | Response:
    """The task waits on the one chosen (`blocker`); answered with the page."""
    from cairn.web.api import write

    blocker = ids.read(data.get("blocker"))
    if blocker is None:
        return _refuse(tasks.Invalid("Which task?"))
    try:
        write.add_dependency(db, request.user, actor(request), task_id, blocker)
    except tasks.Invalid as error:
        return _refuse(error)
    return redraw(request, db.read)


@post("/t/{task_id:int}/blockers/{blocker_id:int}/remove")
def remove_blocker(
    request: Request, db: DB, task_id: FromPath[int], blocker_id: FromPath[int]
) -> Template | Response:
    """The task no longer waits on that one; answered with the page."""
    from cairn.web.api import write

    write.remove_dependency(db, request.user, actor(request), task_id, blocker_id)
    return redraw(request, db.read)


# Comments ---------------------------------------------------------------------------------


def _comments(
    request: Request, conn: sqlite3.Connection, task: sqlite3.Row, **extra: Any
) -> Template:
    said = comments.of_task(conn, task["id"])
    settle(request, comment=[task["id"]], comment_edit=[c["id"] for c in said])
    return fragment("components/task_comments.html", detail=task, comments=said, **extra)


@post("/t/{task_id:int}/comments")
def add_comment(request: Request, db: DB, task_id: FromPath[int], data: Form) -> Template:
    """Anyone who can see a task may comment on it (B19); answered as the conversation."""
    task = task_or_404(db.read, request.user, task_id)
    editing.require(db.read, request.user, task_id, Action.COMMENT)
    try:
        with db.write() as conn:
            made = comments.add(conn, task_id, request.user.id, data.get("body", ""))
            comments.log(
                conn, actor(request), task_id, None, comments.ref(comments.get(conn, made))
            )
    except comments.Invalid as error:
        return _comments(request, db.read, task, error=str(error), draft=data.get("body", ""))
    return _comments(request, db.read, task)


def comment_or_404(
    conn: sqlite3.Connection, me: User, comment_id: int
) -> tuple[sqlite3.Row, sqlite3.Row]:
    """A live comment on a task the viewer can see, and that task."""
    found = comments.get(conn, comment_id)
    if found is None or found["deleted_at"] is not None:
        raise NotFoundException()
    return found, task_or_404(conn, me, found["task_id"])


def _comment(
    request: Request,
    conn: sqlite3.Connection,
    comment_id: int,
    task: sqlite3.Row,
    *,
    editing_comment: bool = False,
    **extra: Any,
):
    shown = next(c for c in comments.of_task(conn, task["id"]) if c["id"] == comment_id)
    settle(request, comment_edit=[] if editing_comment else [comment_id])  # its editor offers none
    return fragment(
        "components/comment.html",
        comment=shown,
        detail=task,
        editing_comment=editing_comment,
        **extra,
    )


@get("/c/{comment_id:int}")
def show_comment(request: Request, db: DB, comment_id: FromPath[int]) -> Template:
    """One comment as the conversation shows it (what *Cancel* on its editor asks for)."""
    _, task = comment_or_404(db.read, request.user, comment_id)
    return _comment(request, db.read, comment_id, task)


@get("/c/{comment_id:int}/edit")
def edit_comment_form(request: Request, db: DB, comment_id: FromPath[int]) -> Template:
    """The comment, as a box to change its words in; its author's, or an admin's."""
    _, task = comment_or_404(db.read, request.user, comment_id)
    editing.require(db.read, request.user, comment_id, Action.COMMENT_EDIT, "a comment")
    return _comment(request, db.read, comment_id, task, editing_comment=True)


@post("/c/{comment_id:int}")
def edit_comment(request: Request, db: DB, comment_id: FromPath[int], data: Form) -> Template:
    """Its author, or an admin, edits a comment; answered as the conversation."""
    found, task = comment_or_404(db.read, request.user, comment_id)
    editing.require(db.read, request.user, comment_id, Action.COMMENT_EDIT, "a comment")
    try:
        with db.write() as conn:
            comments.edit(conn, comment_id, data.get("body", ""))
            after = comments.ref(comments.get(conn, comment_id))
            comments.log(conn, actor(request), task["id"], comments.ref(found), after)
    except comments.Invalid as error:
        return _comment(request, db.read, comment_id, task, editing_comment=True, error=str(error))
    return _comments(request, db.read, task)


@post("/c/{comment_id:int}/delete")
def delete_comment(request: Request, db: DB, comment_id: FromPath[int]) -> Template:
    """Its author, or an admin, deletes a comment (softly); answered as the conversation."""
    found, task = comment_or_404(db.read, request.user, comment_id)
    editing.require(db.read, request.user, comment_id, Action.COMMENT_EDIT, "a comment")
    with db.write() as conn:
        comments.delete(conn, comment_id)
        comments.log(conn, actor(request), task["id"], comments.ref(found), None)
    return _comments(request, db.read, task)


# History (B19) ------------------------------------------------------------------------------


@post("/t/{task_id:int}/history/{activity_id:int}/restore")
def restore_value(
    request: Request, db: DB, task_id: FromPath[int], activity_id: FromPath[int]
) -> Template | Response:
    """Put back a field's value from before one change in the history; answered with the page.

    Project editors and admins only. The restore is itself a change, logged like any other.
    """
    conn = db.read
    task_or_404(conn, request.user, task_id)
    editing.require(conn, request.user, task_id, Action.RESTORE)
    shown = {
        line.id
        for line in history.lines(
            conn, request.user.id, task_id, _fields(conn, request.user, task_id)
        )
    }
    row = activity.get(conn, activity_id)
    if row is None or activity_id not in shown or not history.restorable(row["field"]):
        raise NotFoundException()
    try:
        with db.write() as write:
            history.put_back(write, actor(request), task_id, row)
    except tasks.Invalid as error:
        return _refuse(error)
    return redraw(request, db.read)


def _fields(conn: sqlite3.Connection, me: User, task_id: int) -> list[fields.Field]:
    return fields.of_task(conn, me.id, task_id)


ROUTES = [
    task_view,
    add_task,
    add_to_inbox,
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
    blocker_choices,
    add_blocker,
    remove_blocker,
    set_person,
    remove_person,
    add_comment,
    show_comment,
    edit_comment_form,
    edit_comment,
    delete_comment,
    restore_value,
]
