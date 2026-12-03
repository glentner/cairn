"""How a person sees a project's list: their own sort, grouping and column widths, List, Board or
Graph, the sections and lanes they folded and the tasks they opened to show their subtasks, kept
on the server, and the project's default view, which its editors set.

A person's own view is theirs alone (`cairn.db.views`): picking, changing or clearing a sort, a
grouping or a column's width, picking List, Board or Graph, or going back to the project's view,
needs only that they can see the project, changes no one else's page and writes no activity,
because it changes nothing about the project. Making a sort (or the manual order), a grouping, the
widths and List, Board or Graph they see the project's view is a change to the project: it asks
`cairn.db.editing` first, is refused with a 403 naming the rule, and writes one activity row per
setting that changed, in the same transaction. Every route asks `cairn.db.visibility` before
anything else, so a project the person can't see answers 404 like one that doesn't exist.

Each answers with the page redrawn (`routes/tasks.py` → `redraw`), as the column routes in
`routes/fields.py` do; a fold answers nothing, and opening or closing a task answers with its
branch."""

from __future__ import annotations

import sqlite3

from litestar import Request, Response
from litestar.exceptions import NotFoundException
from litestar.response import Template

from cairn import ids
from cairn.db import activity, editing, fields, grouping, ordering, tasks, views, widths
from cairn.db.editing import Action
from cairn.db.grouping import Group
from cairn.db.ordering import Sort
from cairn.web.http import DB, Form, FromPath, actor, fragment, post, settle
from cairn.web.routes.projects import branch_context, project_or_404
from cairn.web.routes.tasks import _refuse, redraw, task_or_404

DEFAULT_VIEW = "its default view"


def _settings(
    conn: sqlite3.Connection, project_id: int, data: dict[str, str]
) -> tuple[Sort | None, Group | None, str | None]:
    """The sort, the grouping and the layout a request names, each if it names one and it is
    one of this list's (`tasks.Invalid` if not). A request that names none of them names a
    sort, and is refused as an empty one."""
    columns = fields.columns(conn, project_id)
    sort = group = layout = None
    if "sort" in data or not ({"group", "layout"} & data.keys()):
        sort = ordering.parse(data.get("sort", ""), columns)
    if "group" in data:
        group = grouping.parse(data["group"], columns)
    if "layout" in data:
        layout = data["layout"]
        if layout not in views.LAYOUTS:
            raise tasks.Invalid(f"layout: \"{layout}\" isn't one of this list's layouts.")
    return sort, group, layout


@post("/p/{project_id:int}/view")
def set_view(
    request: Request, db: DB, project_id: FromPath[int], data: Form
) -> Template | Response:
    """Pick, change or clear (`manual`, `none`) the sort or the grouping of your own view of a
    project, or pick its list, its board or its graph (`layout`)."""
    project_or_404(db.read, request.user, project_id)
    try:
        sort, group, layout = _settings(db.read, project_id, data)
    except tasks.Invalid as error:
        return _refuse(error)
    with db.write() as conn:
        if sort is not None:
            views.set_own(conn, project_id, request.user.id, "sort", str(sort))
        if group is not None:
            views.set_own(conn, project_id, request.user.id, "group", str(group))
        if layout is not None:
            views.set_own(conn, project_id, request.user.id, "layout", layout)
    return redraw(request, db.read)


@post("/p/{project_id:int}/view/width")
def set_width(
    request: Request, db: DB, project_id: FromPath[int], data: Form
) -> Template | Response:
    """Set one column's width in your own view of a project (`column`, its identity, and
    `width` in px), or put it back to the project's width or its starting one (an empty
    `width`)."""
    project_or_404(db.read, request.user, project_id)
    try:
        key, px = widths.parse(
            data.get("column"), data.get("width"), fields.columns(db.read, project_id)
        )
    except tasks.Invalid as error:
        return _refuse(error)
    with db.write() as conn:
        widths.set_own(conn, project_id, request.user.id, key, px)
    return redraw(request, db.read)


@post("/p/{project_id:int}/view/reset")
def reset_view(request: Request, db: DB, project_id: FromPath[int]) -> Template | Response:
    """Back to the project's view: drop your own sort, grouping, widths and List, Board or
    Graph, so you follow it from now on. Your folds are yours, not the view's, and stay."""
    project_or_404(db.read, request.user, project_id)
    with db.write() as conn:
        views.reset(conn, project_id, request.user.id)
    return redraw(request, db.read)


@post("/p/{project_id:int}/view/default")
def set_default_view(
    request: Request, db: DB, project_id: FromPath[int], data: Form
) -> Template | Response:
    """Make a sort (or the manual order), a grouping (or none), the column widths and List or
    Board the editor sees the project's view: what everyone without their own sees. The editor
    who makes it follows it too, so their own sort, grouping, widths and layout go."""
    project_or_404(db.read, request.user, project_id)
    editing.require(db.read, request.user, project_id, Action.PROJECT, DEFAULT_VIEW)
    try:
        sort, group, layout = _settings(db.read, project_id, data)
    except tasks.Invalid as error:
        return _refuse(error)
    made = {
        "sort": (sort, ordering.MANUAL),
        "group": (group, grouping.NONE),
        "layout": (layout, views.LAYOUTS[0]),
    }
    view = views.effective(db.read, project_id, request.user.id)
    seen, _ = widths.current(view, fields.columns(db.read, project_id))
    with db.write() as conn:
        for key, (value, unset) in made.items():
            if value is None:
                continue
            before = views.set_default(conn, project_id, key, str(value), unset)
            activity.project(conn, actor(request), project_id, key, before, str(value))
            views.drop_own(conn, project_id, request.user.id, [key])
        before = views.set_default(conn, project_id, widths.KEY, seen, {})
        activity.project(conn, actor(request), project_id, widths.KEY, before, seen)
        views.drop_own(conn, project_id, request.user.id, [widths.KEY])
    return redraw(request, db.read)


@post("/p/{project_id:int}/view/fold")
def fold_view(request: Request, db: DB, project_id: FromPath[int], data: Form) -> Response:
    """Fold or unfold a section, or one lane in one section, in your own view of a project.

    `section` is a section of this project, or empty for the tasks in no section (which fold
    only by lane); `lane` is `<grouping key>/<value id|none>`; `folded` is 1 or 0. The value
    is never looked up, only kept and matched against your own list, so it tells nothing.
    """
    project_or_404(db.read, request.user, project_id)
    section = data.get("section", "")
    section_id = ids.read(section)
    if section and not (
        section_id is not None
        and db.read.execute(
            "SELECT 1 FROM section WHERE id = ? AND project_id = ?", (section_id, project_id)
        ).fetchone()
    ):
        raise NotFoundException()
    folded = data.get("folded")
    lane = data.get("lane")
    if folded not in ("0", "1") or (lane is None and not section):
        return _refuse(tasks.Invalid("That isn't a fold of this list."))
    key, entry = views.SECTION_FOLDS, section_id
    if lane is not None:
        group_key, _, value = lane.rpartition("/")
        try:
            group = grouping.parse(group_key, fields.columns(db.read, project_id))
        except tasks.Invalid as error:
            return _refuse(error)
        if value != grouping.NONE:
            value_id = ids.read(value)
            value = str(value_id) if value_id is not None and value_id >= 0 else None
        if not group.grouped or value is None:
            return _refuse(tasks.Invalid(f"lane: \"{lane}\" isn't one of this list's lanes."))
        key, entry = views.GROUP_FOLDS, f"{section or grouping.NONE}/{group}/{value}"
    with db.write() as conn:
        views.mark(
            conn,
            project_id,
            request.user.id,
            key,
            entry,
            folded == "1",
            prune=views.live_sections(project_id),
            cap=views.FOLD_CAP,
        )
    return Response(None, status_code=204)


@post("/p/{project_id:int}/view/expanded/{task_id:int}")
def expand_view(
    request: Request, db: DB, project_id: FromPath[int], task_id: FromPath[int], data: Form
) -> Template:
    """Open a task in your own view of a project's list, to show its subtasks beneath it
    (`open` 1), or close it (anything else); answered with its branch, drawn as the list draws
    it.

    A project you can't see, a task you can't see or that doesn't exist, and a task that is
    in the trash or has no home in this project all answer 404, before anything is written,
    whether opening or closing. "Show completed" comes from the request (`completed`), which
    the list sends while it is on: the page's URL can't say, once a pane has pushed /t/<id>.
    """
    conn = db.read
    project = project_or_404(conn, request.user, project_id)
    task = task_or_404(conn, request.user, task_id)
    if task["deleted_at"] is not None or tasks.home(conn, task_id, project_id) is None:
        raise NotFoundException()
    with db.write() as write:
        views.mark(
            write,
            project_id,
            request.user.id,
            views.EXPANDED,
            task_id,
            data.get("open") == "1",
            prune=views.live_tasks(project_id),
        )
    completed = data.get("completed") in ("1", "true")
    context = branch_context(conn, project, request.user, task_id, completed=completed)
    drawn = context.pop("drawn")
    settle(request, task=drawn, blockers=drawn, project=[project_id])
    return fragment("components/task_branch.html", **context)


ROUTES = [set_view, set_width, reset_view, set_default_view, fold_view, expand_view]
