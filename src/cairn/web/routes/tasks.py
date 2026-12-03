"""Tasks: the detail pane at `/t/<id>`, and every edit made from a row or from the pane.

One task can be on screen twice, as a row in the list and in the pane. An edit answers with
the piece that asked for it (`from`: row, pane, subtask, or branch for the list's "Add
subtask…" row) and sends the other copies along out of band, so all stay true without
reloading the list: `_around` decides every piece around a changed task (its row, its
parent's row or branch, a new subtask's branch, the parent pane's line, a trashed branch's
removal), and `tasks/oob.html` draws them. A row is sent only where the list beside the answer
draws it. The pane is known to show a task when the page's URL (htmx sends it as
`HX-Current-URL`) is that task's `/t/<id>`.

The pane also holds a task's homes (B7: add it to another project's section, take it out of
one), its team (B9) and the people involved or interested (B10). A pane opened from My Tasks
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

from cairn.db import (
    activity,
    attachments,
    comments,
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
from cairn.web.routes.projects import branch_steps, columns_context, project_or_404, project_page
from cairn.web.routes.teams import team_page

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
        "places": [] if parent else _places(conn, me, task, homes),
        "history": history.lines(conn, me.id, task["id"], task_fields),
        "comments": comments.of_task(conn, task["id"]),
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


def _pane_shows(request: Request, task_id: int) -> bool:
    return urlparse(request.headers.get("hx-current-url", "")).path == f"/t/{task_id}"


def redraw(request: Request, conn: sqlite3.Connection, **marks: Any) -> Template | Response:
    """The answer to a change to a task: the page as a load draws it, morphed into `<main>`.

    The list is the one the page names as its own (`Cairn-List`: cairn.js sends the list's
    `data-list-url`, where closing the pane returns), drawn by the function its GET route
    calls, "Show completed" from that URL alone; the pane is the task the page's URL opens
    (`/t/<id>`), if the viewer can see it. Nothing else decides what is drawn, so the page
    shows what a reload would, every row. `marks` name the task just acted on, for motion
    only (`just_done`, `added`). A list the viewer can no longer see (the change is already
    written) or a page with no list answers with the pane alone; with no pane either, nothing.
    """
    listed = urlparse(request.headers.get("cairn-list", ""))
    project = re.fullmatch(r"/p/(\d+)", listed.path)
    shown = re.fullmatch(r"/t/(\d+)", urlparse(request.headers.get("hx-current-url", "")).path)
    pane: dict[str, Any] = {}
    if shown and visibility.can_see_task(conn, request.user.id, int(shown[1])):
        back = int(project[1]) if project else None
        task = tasks.get(conn, int(shown[1]))
        pane = pane_context(conn, request.user, task, back, mine=bool(listed.path) and not back)
        pane["open_id"] = task["id"]
    try:
        answer = _draw(request, conn, listed, {**pane, **marks}) if listed.path else None
    except NotFoundException:
        answer = None
    if answer is not None:
        answer.context["layout"] = "layouts/redraw.html"
        answer.headers.update({"HX-Retarget": "#main", "Cairn-List": listed.geturl()})
    elif pane:
        answer = fragment("components/task_detail.html", **pane, **marks)
        answer.headers["HX-Retarget"] = "#pane"
    else:
        return Response(None, status_code=204)
    answer.headers.update({"HX-Reswap": "morph:innerHTML", "HX-Push-Url": "false"})
    return answer


def _draw(
    request: Request, conn: sqlite3.Connection, listed: ParseResult, extra: dict[str, Any]
) -> Template:
    """The page a list URL names, by its GET route's function; a 404 for one the viewer can't
    see, and an error for a URL no page draws."""
    completed = parse_qs(listed.query).get("completed", [""])[0] in ("1", "true")
    if found := re.fullmatch(r"/p/(\d+)", listed.path):
        project = project_or_404(conn, request.user, int(found[1]))
        return project_page(request, conn, project, completed=completed, **extra)
    if listed.path == "/":
        return mine_page(request, conn, completed=completed, **extra)
    if found := re.fullmatch(r"/teams/(\d+)", listed.path):
        return team_page(request, conn, int(found[1]), **extra)
    if found := re.fullmatch(r"/people/(\d+)", listed.path):
        return person_page(request, conn, int(found[1]), **extra)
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
    """The add-task row: a new task at the end of its section, answered as its branch (its row,
    with no subtasks yet), so it opens, drags and goes to the trash like the others.

    A grouped list's lane sends its grouping (`group`) and its value's id (`value`), and the
    task is made with that value, asked of the rule on the new task inside the same write, so a
    refusal leaves no task behind; the value is logged after "created". "No value" sends no
    value, and sets nothing."""
    project_or_404(db.read, request.user, project_id)
    editing.require(db.read, request.user, project_id, Action.PROJECT, TASKS)
    section_id = _int(data.get("section"))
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
    settle(request, tasks=[task_id], project=project_id)
    return fragment(
        "components/task_branch.html",
        steps=branch_steps(tasks.row(db.read, task_id), {}, ()),
        project=projects.get(db.read, project_id),
        fresh=True,
        **columns_context(db.read, project_id, [task_id], request.user),
    )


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


# What moves a parent's count: its subtasks' done/total.
COUNTED = ("complete", "add", "trash", "restore")
# The live count a parent has just after an event that crosses 0 and 1.
CROSSING = {"add": 1, "restore": 1, "trash": 0}


def _around(
    conn: sqlite3.Connection,
    request: Request,
    data: dict[str, str],
    task: sqlite3.Row,
    event: str,
    rows: dict[str, Any],
) -> dict[str, Any]:
    """The pieces around a changed task that the page beside the answer shows, out of band.

    `task` is the task as it is now; `event` is `edit`, `complete`, `add` (the task is the new
    subtask), `trash` or `restore`; `rows` is `row_context`'s answer (the list's project, kept
    only when it is a visible home, and the viewer's open rows). A row is drawn beside the
    answer in My Tasks when the task is one of the viewer's there (`tasks.is_mine`, which a
    subtask's parent often isn't, nor a subtask whose line was ticked in its parent's pane),
    except that the task's own row, changed from that row or from the task's own pane, is
    sent as before subtasks opened; or in the project's list when the task is top-level or
    every task above it is open (`expanded`, from the store, so a second tab can be a step
    behind; a piece with no target is dropped). Nothing is sent for a row that isn't drawn:

    - the task's row, after a change that didn't come from it;
    - on trash, its branch's removal (`#branch-N`, or My Tasks' bare `#task-N`);
    - its parent's row, when the parent's count moved; in a project's list, the parent's
      whole branch instead when its live count crossed 0 and 1, so the chevron, the kids and
      the add row come or go (a branch holding only the new subtask, or nothing);
    - a subtask added from the pane, as a branch at the end of its open parent's kids;
    - the parent pane's line for the task, when that pane is open and the change came from
      elsewhere (a subtask added from the list, at the end of the pane's subtasks).

    `drawn` is every task those pieces draw, to settle before rendering.
    """
    came_from = data.get("from", "pane")
    mine = data.get("mine") == "1"
    project = None if mine else rows.get("project")
    opened = rows.get("expanded", frozenset())

    def is_drawn(task_id: int, *, own: bool = False) -> bool:
        if mine:
            # A subtask line's task is another task than the pane's, so its row is drawn
            # only where My Tasks lists it.
            own_pane = own and came_from != "subtask"
            return own_pane or tasks.is_mine(conn, request.user.id, task_id)
        return project is not None and all(a in opened for a in tasks.ancestors(conn, task_id))

    task_id, parent_id = task["id"], task["parent_id"]
    out: dict[str, Any] = {"drawn": []}
    if event == "trash":
        if is_drawn(task_id, own=True):
            out["oob_remove"] = task_id
    elif event in ("edit", "complete") and came_from != "row" and is_drawn(task_id, own=True):
        out["oob_row"] = tasks.row(conn, task_id)
        out["drawn"].append(task_id)
    if parent_id is None:
        return out
    if event in COUNTED and is_drawn(parent_id):
        parent = tasks.row(conn, parent_id)
        out["drawn"].append(parent_id)
        crossed = CROSSING.get(event) == parent["subtask_count"]
        if crossed and project is not None:
            kids = [] if event == "trash" else [tasks.row(conn, task_id)]
            out["oob_parent_branch"] = branch_steps(parent, {parent_id: kids}, opened)
            out["drawn"].append(task_id)
        else:
            out["oob_parent_row"] = parent
        joins = event == "add" and came_from != "branch" and project is not None
        if joins and not crossed and parent_id in opened:
            out["oob_kid"] = branch_steps(tasks.row(conn, task_id), {}, ())
            out["oob_kid_parent"] = parent_id
            out["drawn"].append(task_id)
    if came_from != "subtask" and _pane_shows(request, parent_id):
        if event == "add" and came_from == "branch":
            out["oob_sub_append"] = (parent_id, task)
        elif event in ("edit", "complete"):
            out["oob_sub_line"] = task
    return out


def _pane_after(
    conn: sqlite3.Connection, me: User, task_id: int, data: dict[str, str], **extra: Any
) -> dict[str, Any]:
    """The pane's context after an edit, for the list it sits beside (`p`, `mine`).

    In My Tasks a row shows the viewer's chips, so the row copies sent with it get them too.
    """
    mine = data.get("mine") == "1"
    context = pane_context(conn, me, tasks.get(conn, task_id), _int(data.get("p")), mine=mine)
    rows = row_context(conn, me, data, [task_id, context["detail"]["parent_id"]])
    return {**context, "row_homes": context["homes"], **rows, **extra}


def row_context(
    conn: sqlite3.Connection, me: User, data: dict[str, str], task_ids: list[int | None]
) -> dict[str, Any]:
    """What a redrawn row needs besides the task: in a project's list (`p`), the project (its
    editors get the grip, unless the viewer's list is sorted), its field columns with the
    task's values in them, so the row keeps its cells, and the viewer's open rows, so its
    chevron does too. My Tasks has none.

    `p` comes from the client, so it counts only when it names one of the task's homes the
    viewer can see; anything else would render another project's columns and values.
    """
    project_id = _int(data.get("p"))
    task_id = next((t for t in task_ids if t is not None), None)
    if project_id is not None and task_id is not None:
        homes = {home["id"] for home in visibility.visible_homes(conn, me.id, task_id)}
        if project_id not in homes:
            project_id = None
    if data.get("mine") == "1" or project_id is None:
        return {"columns": [], "values": {}, "expanded": frozenset()}
    return {
        "project": projects.get(conn, project_id),
        **columns_context(conn, project_id, [t for t in task_ids if t is not None], me),
    }


def settle_rows(request: Request, context: dict[str, Any], *task_ids: int | None) -> None:
    """Settle the editing answers of the rows a fragment redraws, and of the list's project
    when `row_context` kept one (its editors get the grip), before the fragment renders."""
    project = context.get("project")
    settle(request, tasks=task_ids, project=project["id"] if project else None)


TASKS = "its tasks"
VALUES = "this task's fields"
CONTENT = ("title", "notes", "start_date", "due_date", "due_time")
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
def trash_task(request: Request, db: DB, task_id: FromPath[int], data: Form) -> Template:
    task = task_or_404(db.read, request.user, task_id)
    editing.require(db.read, request.user, task_id, Action.TRASH)
    with db.write() as conn:
        who = actor(request)
        for sub in tasks.trash(conn, task_id):
            activity.task(conn, who, sub, "trashed", False, True)
        activity.task(conn, who, task_id, "trashed", bool(task["deleted_at"]), True)
    context = _pane_after(db.read, request.user, task_id, data)
    around = _around(db.read, request, data, context["detail"], "trash", context)
    settle_rows(request, context, *around.pop("drawn"))
    return fragment("components/task_detail.html", **context, **around)


@post("/t/{task_id:int}/restore")
def restore_task(request: Request, db: DB, task_id: FromPath[int], data: Form) -> Template:
    task = task_or_404(db.read, request.user, task_id)
    editing.require(db.read, request.user, task_id, Action.TRASH, "bring it back")
    with db.write() as conn:
        who = actor(request)
        for sub in tasks.restore(conn, task_id):
            activity.task(conn, who, sub, "trashed", True, False)
        activity.task(conn, who, task_id, "trashed", bool(task["deleted_at"]), False)
    context = _pane_after(db.read, request.user, task_id, data)
    around = _around(db.read, request, data, context["detail"], "restore", context)
    settle_rows(request, context, *around.pop("drawn"))
    return fragment("components/task_detail.html", **context, **around)


@post("/t/{task_id:int}/move")
def move_task(request: Request, db: DB, task_id: FromPath[int], data: Form) -> Response:
    """A drop in the list: into a section of the project, between two of its tasks."""
    conn = db.read
    task_or_404(conn, request.user, task_id)
    project_id = _int(data.get("project"))
    if project_id is None or tasks.home(conn, task_id, project_id) is None:
        raise NotFoundException()
    project_or_404(conn, request.user, project_id)
    editing.require(conn, request.user, project_id, Action.PROJECT, "the order of its tasks")
    section_id = _int(data.get("section"))
    if (
        section_id is not None
        and not conn.execute(
            "SELECT 1 FROM section WHERE id = ? AND project_id = ?", (section_id, project_id)
        ).fetchone()
    ):
        raise NotFoundException()
    with db.write() as write:
        before = place(write, task_id, project_id)
        tasks.move(
            write,
            task_id,
            project_id=project_id,
            section_id=section_id,
            above=_int(data.get("above")),
            below=_int(data.get("below")),
        )
        moved(write, actor(request), task_id, project_id, before)
    return Response(None, status_code=204)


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
    """A subtask joins its parent's projects; answered as its line in the pane, or, from the
    list's "Add subtask…" row (`from` branch), as its branch, appended to its parent's kids."""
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
    rows = row_context(db.read, request.user, data, [sub_id, task_id])
    sub = tasks.get(db.read, sub_id)
    around = _around(db.read, request, data, sub, "add", rows)
    settle_rows(request, rows, task_id, sub_id, *around.pop("drawn"))
    if data.get("from") == "branch":
        steps = branch_steps(tasks.row(db.read, sub_id), {}, ())
        return fragment(CHANGED, main="branch", steps=steps, **around, **rows)
    return fragment(CHANGED, main="subtask", sub=sub, **around, **rows)


@get("/t/{task_id:int}/notes")
def notes(
    request: Request, db: DB, task_id: FromPath[int], edit: FromQuery[bool] = False
) -> Template:
    """Notes read as Markdown; a click swaps in the editor (`?edit=1`), for those who may."""
    task = task_or_404(db.read, request.user, task_id)
    if edit:
        editing.require(db.read, request.user, task_id, Action.TASK, "this task's notes")
    return fragment("components/notes.html", detail=task, editing=edit)


@post("/t/{task_id:int}/notes")
def save_notes(request: Request, db: DB, task_id: FromPath[int], data: Form) -> Template:
    task = task_or_404(db.read, request.user, task_id)
    editing.require(db.read, request.user, task_id, Action.TASK, "this task's notes")
    with db.write() as conn:
        stored = tasks.update(conn, task_id, {"notes": data.get("notes", "")})
        activity.task_edits(conn, actor(request), task, stored)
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
    editing.require(conn, request.user, task_id, Action.ASSIGN, "which projects this task is in")
    if task["parent_id"]:
        return _refuse(tasks.Invalid("A subtask lives where its parent does."))
    project, _, section = data.get("place", "").partition(":")
    project_id = _int(project) or _int(data.get("project"))
    section_id = _int(section) or _int(data.get("section"))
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
    context = _pane_after(db.read, request.user, task_id, data)
    settle_rows(request, context, task_id)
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
    editing.require(conn, request.user, project_id, Action.PROJECT, TASKS)
    if len(homes) <= 1:
        note = "A task needs at least one project. Add it somewhere else first, then remove this."
        return fragment(
            "components/task_detail.html",
            **_pane_after(conn, request.user, task_id, data, homes_note=note),
        )
    with db.write() as write:
        if tasks.remove_home(write, task_id, project_id):
            home = {"project": project_id}
            activity.task(
                write, actor(request), task_id, "homes", home, None, project_id=project_id
            )
    context = _pane_after(db.read, request.user, task_id, data)
    settle_rows(request, context, task_id)
    in_this_list = data.get("mine") != "1" and _int(data.get("p")) == project_id
    return fragment(
        "components/task_detail.html",
        **context,
        oob_remove=task_id if in_this_list else None,
        oob_row=tasks.row(db.read, task_id) if context["mine"] else None,
    )


# People (B10) -------------------------------------------------------------------------------


@post("/t/{task_id:int}/people")
def set_person(request: Request, db: DB, task_id: FromPath[int], data: Form) -> Template | Response:
    """List someone as involved or interested, or switch their role; answered as the block."""
    task = task_or_404(db.read, request.user, task_id)
    editing.require(db.read, request.user, task_id, Action.ASSIGN, PEOPLE)
    user_id = _int(data.get("user"))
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
    return fragment("components/task_people.html", detail=task, **people_context(db.read, task))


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
    return fragment("components/task_people.html", detail=task, **people_context(db.read, task))


PEOPLE = "who is on this task"


def _listed(conn: sqlite3.Connection, task_id: int, user_id: int) -> dict[str, Any] | None:
    """Someone's place on a task (B10), as the activity log keeps it."""
    row = conn.execute(
        "SELECT role FROM task_person WHERE task_id = ? AND user_id = ?", (task_id, user_id)
    ).fetchone()
    return {"user": user_id, "role": row["role"]} if row else None


# Comments ---------------------------------------------------------------------------------


def _comments(conn: sqlite3.Connection, task: sqlite3.Row, **extra: Any) -> Template:
    return fragment(
        "components/task_comments.html",
        detail=task,
        comments=comments.of_task(conn, task["id"]),
        **extra,
    )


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
        return _comments(db.read, task, error=str(error), draft=data.get("body", ""))
    return _comments(db.read, task)


def comment_or_404(
    conn: sqlite3.Connection, me: User, comment_id: int
) -> tuple[sqlite3.Row, sqlite3.Row]:
    """A live comment on a task the viewer can see, and that task."""
    found = comments.get(conn, comment_id)
    if found is None or found["deleted_at"] is not None:
        raise NotFoundException()
    return found, task_or_404(conn, me, found["task_id"])


def _comment(conn: sqlite3.Connection, comment_id: int, task: sqlite3.Row, **extra: Any):
    shown = next(c for c in comments.of_task(conn, task["id"]) if c["id"] == comment_id)
    return fragment("components/comment.html", comment=shown, detail=task, **extra)


@get("/c/{comment_id:int}")
def show_comment(request: Request, db: DB, comment_id: FromPath[int]) -> Template:
    """One comment as the conversation shows it (what *Cancel* on its editor asks for)."""
    _, task = comment_or_404(db.read, request.user, comment_id)
    return _comment(db.read, comment_id, task)


@get("/c/{comment_id:int}/edit")
def edit_comment_form(request: Request, db: DB, comment_id: FromPath[int]) -> Template:
    """The comment, as a box to change its words in; its author's, or an admin's."""
    _, task = comment_or_404(db.read, request.user, comment_id)
    editing.require(db.read, request.user, comment_id, Action.COMMENT_EDIT, "a comment")
    return _comment(db.read, comment_id, task, editing_comment=True)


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
        return _comment(db.read, comment_id, task, editing_comment=True, error=str(error))
    return _comments(db.read, task)


@post("/c/{comment_id:int}/delete")
def delete_comment(request: Request, db: DB, comment_id: FromPath[int]) -> Template:
    """Its author, or an admin, deletes a comment (softly); answered as the conversation."""
    found, task = comment_or_404(db.read, request.user, comment_id)
    editing.require(db.read, request.user, comment_id, Action.COMMENT_EDIT, "a comment")
    with db.write() as conn:
        comments.delete(conn, comment_id)
        comments.log(conn, actor(request), task["id"], comments.ref(found), None)
    return _comments(db.read, task)


# History (B19) ------------------------------------------------------------------------------


@post("/t/{task_id:int}/history/{activity_id:int}/restore")
def restore_value(
    request: Request, db: DB, task_id: FromPath[int], activity_id: FromPath[int], data: Form
) -> Template | Response:
    """Put back a field's value from before one change in the history; answered as the pane.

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
    context = _pane_after(db.read, request.user, task_id, data)
    event = "complete" if row["field"] == "completed" else "edit"
    around = _around(db.read, request, data, context["detail"], event, context)
    settle_rows(request, context, task_id, *around.pop("drawn"))
    return fragment("components/task_detail.html", **context, **around)


def _fields(conn: sqlite3.Connection, me: User, task_id: int) -> list[fields.Field]:
    return fields.of_task(conn, me.id, task_id)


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
    add_comment,
    show_comment,
    edit_comment_form,
    edit_comment,
    delete_comment,
    restore_value,
]
