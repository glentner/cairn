"""The list view: a project's sections and tasks, and the subtasks a person opened under them;
new and edited projects; sections; editors.

Every handler that touches a project or a section first asks `cairn.db.visibility` whether
the signed-in person can see it, and answers 404 when not, so a private project's URL never
confirms that it exists. Seeing is not editing (B19): every change then asks
`cairn.db.editing` and is refused with a 403 naming the rule, and records itself in
`cairn.db.activity` in the same transaction.
"""

from __future__ import annotations

import sqlite3
from collections import defaultdict
from collections.abc import Collection, Mapping, Sequence
from contextlib import suppress
from dataclasses import dataclass
from datetime import date
from typing import Any, Literal

from litestar import Request, Response
from litestar.exceptions import NotFoundException
from litestar.response import Template

from cairn import ids
from cairn.db import (
    activity,
    attachments,
    editing,
    fields,
    grouping,
    ordering,
    positions,
    projects,
    sections,
    tasks,
    teams,
    users,
    views,
    visibility,
    widths,
)
from cairn.db.dependencies import Blockers
from cairn.db.editing import Action
from cairn.db.users import User
from cairn.web import filters, timeline
from cairn.web.filters import COLOURS
from cairn.web.http import (
    DB,
    Form,
    FromPath,
    FromQuery,
    actor,
    blockers,
    fragment,
    get,
    page,
    post,
    settle,
)

NAME_MAX = 120
ICON_MAX = 8
LOOK = "its name and look"
ARCHIVING = "whether it's archived"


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


@dataclass(frozen=True)
class Step:
    """One step of drawing a branch: `open` before a task's row, `close` after everything
    under it. `shown` when its subtasks are drawn (it is open and has live subtasks)."""

    kind: Literal["open", "close"]
    task: sqlite3.Row
    depth: int
    shown: bool


def branch_steps(
    task: sqlite3.Row, kids: Mapping[int, Sequence[sqlite3.Row]], opened: Collection[int]
) -> list[Step]:
    """A task's branch as flat steps, its subtasks (`kids`, by parent, in order) drawn under
    it where it is `opened`, to any depth. An explicit stack, not recursion, so no depth makes
    Python or the template recurse; a task met twice is drawn once."""
    steps: list[Step] = []
    seen: set[int] = set()
    stack: list[tuple[sqlite3.Row, int, bool]] = [(task, 0, False)]
    while stack:
        node, depth, closing = stack.pop()
        shown = node["id"] in opened and bool(node["subtask_count"])
        if closing:
            steps.append(Step("close", node, depth, shown))
            continue
        if node["id"] in seen:
            continue
        seen.add(node["id"])
        steps.append(Step("open", node, depth, shown))
        stack.append((node, depth, True))
        if shown:
            stack.extend((kid, depth + 1, False) for kid in reversed(kids.get(node["id"], ())))
    return steps


def subtask_rows(
    conn: sqlite3.Connection,
    project_id: int,
    roots: Sequence[sqlite3.Row],
    opened: Collection[int],
    *,
    completed: bool,
) -> list[sqlite3.Row]:
    """The subtask rows under the open ones of `roots`, at every level, in one statement,
    sorted by id: the manual order, and the order ties keep under a sort."""
    open_roots = [r["id"] for r in roots if r["id"] in opened and r["subtask_count"]]
    walked = tasks.beneath(conn, project_id, open_roots, opened, completed=completed)
    return sorted(walked, key=lambda r: r["id"])


def by_parent(rows: Sequence[sqlite3.Row]) -> dict[int, list[sqlite3.Row]]:
    """Subtask rows by their parent, each parent's in the order given."""
    kids: dict[int, list[sqlite3.Row]] = defaultdict(list)
    for row in rows:
        kids[row["parent_id"]].append(row)
    return kids


def list_context(
    conn: sqlite3.Connection, project: sqlite3.Row, me: User, *, completed: bool = False
) -> dict[str, Any]:
    """What the list template needs: tasks under their sections, in the order the viewer sees
    the list (`cairn.db.ordering`), split into lanes when the viewer's list is grouped
    (`cairn.db.grouping`), the subtasks of the rows the viewer opened, and what the view
    control shows.

    The list query returns each section's rows in position order; they are laid out as the
    list reads, the tasks in no section first, then each section in its order, before a sort
    reorders them as one flat list (`flat_rows`). The sort is stable, and bucketing the rows
    keeps each row's place, so sections keep their own order and no task leaves its own;
    lanes split each section's rows the same stable way. The project's
    field columns and every row's values come in a few set queries of their own, read before
    sorting, which may sort and group by them. Each section is `(section, rows, lanes)`, its
    lanes None while the list isn't grouped.

    The person's view is read once, for the sort, the grouping, the column widths, how the
    page is drawn (`drawn_as`, one of `views.LAYOUTS`), the folds and the open rows
    (`cairn.db.widths`: each column's, the person's over the project's). The board draws these
    same rows as cards, and no subtask, so it opens none; grouped, its columns are the whole
    list split once, with every value a task may be moved to (`value_lanes`, `every`), in
    place of each section's lanes.
    Subtasks under open rows come from one walk, whatever the depth; they are ordered in one
    call (in id order first) and grouped by parent, so each parent's keep the sort among
    themselves, and they never form or join a lane. `branches` is each top-level row's steps
    (`branch_steps`), and `subtask_ids` every subtask row drawn.
    """
    columns = fields.columns(conn, project["id"])
    view = views.effective(conn, project["id"], me.id)
    sort, own = ordering.current(conn, project["id"], me.id, columns, view=view)
    group, group_own = grouping.current(conn, project["id"], me.id, columns, view=view)
    drawn_widths, widths_own = widths.current(view, columns, fields.widths(conn, columns))
    drawn_as, layout_own = views.layout(view)
    opened = frozenset() if drawn_as != "list" else views.expanded(view)
    homed: dict[int | None, list[sqlite3.Row]] = defaultdict(list)
    for row in tasks.for_project(conn, project["id"], completed=completed):
        homed[row["section_id"]].append(row)
    in_order = sections.of_project(conn, project["id"])
    rows = [*homed[None], *(row for s in in_order for row in homed[s["id"]])]
    subs = subtask_rows(conn, project["id"], rows, opened, completed=completed)
    drawn = [r["id"] for r in rows] + [r["id"] for r in subs]
    values = fields.values_of(conn, drawn, [f.id for f in columns])
    rows = ordering.ordered(conn, rows, sort, columns, values)
    kids = by_parent(ordering.ordered(conn, subs, sort, columns, values))
    grouped: dict[int | None, list[sqlite3.Row]] = defaultdict(list)
    for row in rows:
        grouped[row["section_id"]].append(row)
    folds = set(view.values.get(views.GROUP_FOLDS) or [])
    splitter = grouping.splitter(conn, group, values) if group.grouped else None

    def split(section_id: int | None, part: list[sqlite3.Row]) -> list[grouping.Lane] | None:
        """A section's lanes, each marked folded from the person's folds; None ungrouped."""
        if splitter is None:
            return None
        lanes = splitter(part)
        for lane in lanes:
            lane.folded = f"{section_id or grouping.NONE}/{lane.key}/{lane.slot}" in folds
        return lanes

    parts = [(s, grouped[s["id"]]) for s in in_order]
    choices = ordering.choices(columns)
    group_choices = grouping.choices(columns)
    return {
        "project": project,
        "loose": grouped[None],
        "loose_lanes": split(None, grouped[None]),
        "sections": [(s, part, split(s["id"], part)) for s, part in parts],
        "section_folds": set(view.values.get(views.SECTION_FOLDS) or []),
        "branches": {row["id"]: branch_steps(row, kids, opened) for row in rows},
        "subtask_ids": [r["id"] for r in subs],
        "flat_rows": rows,
        "value_lanes": splitter(rows, every=True) if drawn_as != "list" and splitter else None,
        "completed": completed,
        "is_empty": not rows and not parts,
        "drawn_as": drawn_as,
        "layouts": views.LAYOUTS,
        "layout_own": layout_own,
        "here": f"/p/{project['id']}",
        "attachment_count": attachments.count(conn, attachments.Target("project", project["id"])),
        "columns": columns,
        "widths": drawn_widths,
        "widths_own": widths_own,
        "width_bounds": {key: widths.bounds(key) for key in widths.keys(columns)},
        "values": values,
        "sort": sort,
        "sort_own": own,
        "sort_name": None if sort.manual else dict(choices)[sort.key],
        "sort_choices": choices,
        "list_sorted": not sort.manual,
        "grouping": group,
        "group_own": group_own,
        "group_name": grouping.label(group, group_choices),
        "group_choices": group_choices,
    }


def branch_context(
    conn: sqlite3.Connection, project: sqlite3.Row, me: User, task_id: int, *, completed: bool
) -> dict[str, Any]:
    """What `components/task_branch.html` needs to draw one task's branch as the list does:
    the subtasks the viewer opened under it, walked, ordered and grouped as `list_context`
    does, the project's columns with every drawn row's values, and whether the list is
    sorted. `drawn` is every task id the branch draws. The person's view is read once."""
    columns = fields.columns(conn, project["id"])
    view = views.effective(conn, project["id"], me.id)
    sort, _ = ordering.current(conn, project["id"], me.id, columns, view=view)
    opened = views.expanded(view)
    top = tasks.row(conn, task_id)
    subs = subtask_rows(conn, project["id"], [top], opened, completed=completed)
    drawn = [task_id, *(r["id"] for r in subs)]
    values = fields.values_of(conn, drawn, [f.id for f in columns])
    kids = by_parent(ordering.ordered(conn, subs, sort, columns, values))
    return {
        "steps": branch_steps(top, kids, opened),
        "project": project,
        "columns": columns,
        "values": values,
        "list_sorted": not sort.manual,
        "drawn": drawn,
    }


def project_page(
    request: Request, conn: sqlite3.Connection, project: sqlite3.Row, **extra: Any
) -> Template:
    context = list_context(conn, project, request.user, completed=extra.pop("completed", False))
    drawn = [*(row["id"] for row in context["flat_rows"]), *context["subtask_ids"]]
    settle(
        request,
        extra.pop("asks", {}),  # an open pane's, settled with the list's
        task=drawn,
        blockers=drawn,
        project=[project["id"]],
        field=[field.id for field in context["columns"]],
    )
    if context["drawn_as"] == "graph":
        context["timeline"] = graph_of(request, context)
        context["graph_rows"] = {row["id"]: row for row in context["flat_rows"]}
        valued = context["value_lanes"] or []
        context["graph_tags"] = {graph_lane(lane): lane.tag for lane in valued}
    return page(request, "projects/list.html", **{**context, **extra})


def graph_lane(lane: grouping.Lane) -> str:
    """A value lane's key, as the board names its column: `{group key}-{value id|none}`."""
    return f"{lane.key.replace(':', '-')}-{lane.slot}"


def graph_mark(row: Any, waits: Blockers) -> str | None:
    """What a node shows after its title, as graph.html draws it: a milestone's count of its
    blockers done, or an open task's blocked mark while one of them is open."""
    if row["milestone"] and waits.total:
        return "count"
    if not row["milestone"] and waits.open and row["completed_at"] is None:
        return "blocked"
    return None


def graph_of(request: Request, context: dict[str, Any]) -> timeline.Graph:
    """Where the graph draws the list's top-level rows: a lane per section, after a "No
    section" lane while one holds a task or the project has none, as the board's columns
    run; grouped, a lane per value across every section instead, as the board's value columns
    (`value_lanes`), "No value" last. Each row sits at its due date in its lane, or in the
    tray; an arrow for each blocker drawn too. The arrows are the blockers the page has just
    settled for the blocked marks, read through the template's own reader (it reads only the
    request), so they cost no statement and no hidden task is ever an end."""
    rows = context["flat_rows"]
    valued = context["value_lanes"]
    if valued is not None:
        lanes = [timeline.Lane(graph_lane(v), v.label or "No value") for v in valued]
        home = {row["id"]: graph_lane(v) for v in valued for row in v.rows}
    else:
        lanes = [timeline.Lane(f"s-{s['id']}", s["name"]) for s, _, _ in context["sections"]]
        if context["loose"] or not lanes:
            lanes.insert(0, timeline.Lane("s-none", "No section"))
        home = {row["id"]: f"s-{row['section_id'] or 'none'}" for row in rows}
    shown = {"request": request}  # the template global reads only this; `pass_context` tags it
    waits = {row["id"]: blockers(shown, row["id"]) for row in rows}
    items = [
        timeline.Item(
            id=row["id"],
            lane=home[row["id"]],
            due=date.fromisoformat(row["due_date"][:10]) if row["due_date"] else None,
            time=row["due_time"],
            title=row["title"],
            milestone=bool(row["milestone"]),
            done=row["completed_at"] is not None,
            mark=graph_mark(row, waits[row["id"]]),
        )
        for row in rows
    ]
    edges = [(b, row["id"]) for row in rows for b in waits[row["id"]].ids]
    return timeline.layout(lanes, items, edges, filters.today())


@get("/p/{project_id:int}")
def project_view(
    request: Request, db: DB, project_id: FromPath[int], completed: FromQuery[bool] = False
) -> Template:
    conn = db.read
    return project_page(
        request, conn, project_or_404(conn, request.user, project_id), completed=completed
    )


# New and edited projects: a small dialog -----------------------------------------------------


def clean_project(data: dict[str, str]) -> tuple[dict[str, str], str | None]:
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
    """A project's settings, or a new project's: only its owner moves an existing one between
    public and private."""
    if context.get("project"):
        settle(request, visibility=[context["project"]["id"]])
    return fragment("projects/form.html", me=request.user, colours=COLOURS, **context)


@get("/projects/new")
def new_project(request: Request) -> Template:
    return _form(request, values={"colour": "sky", "visibility": "private"})


@post("/projects")
def create_project(request: Request, db: DB, data: Form) -> Template | Response:
    values, error = clean_project(data)
    if error:
        return _form(request, values=values, error=error)
    with db.write() as conn:
        project_id = projects.create(conn, owner_id=request.user.id, **values)
        activity.project(conn, actor(request), project_id, "created", None, values["name"])
    return _go(f"/p/{project_id}")


@get("/p/{project_id:int}/edit")
def edit_project(request: Request, db: DB, project_id: FromPath[int]) -> Template:
    project = project_or_404(db.read, request.user, project_id)
    editing.require(db.read, request.user, project_id, Action.PROJECT, "its settings")
    return _form(
        request, project=project, values=dict(project), **editors_context(db.read, project)
    )


@post("/p/{project_id:int}")
def update_project(
    request: Request, db: DB, project_id: FromPath[int], data: Form
) -> Template | Response:
    project = project_or_404(db.read, request.user, project_id)
    editing.require(db.read, request.user, project_id, Action.PROJECT, LOOK)
    values, error = clean_project({"visibility": project["visibility"], **data})
    if error:
        return _form(
            request,
            project=project,
            values=values,
            error=error,
            **editors_context(db.read, project),
        )
    # Only the owner moves a project between public and private, and the Inbox stays private.
    if values["visibility"] != project["visibility"]:
        editing.require(db.read, request.user, project_id, Action.VISIBILITY)
    who = actor(request)
    with db.write() as conn:
        projects.update(
            conn,
            project_id,
            name=values["name"],
            icon=values["icon"],
            colour=values["colour"],
            visibility=values["visibility"],
        )
        for key in ("name", "icon", "colour", "visibility"):
            activity.project(conn, who, project_id, key, project[key], values[key])
    return _go(f"/p/{project_id}")


@post("/p/{project_id:int}/archive")
def archive_project(request: Request, db: DB, project_id: FromPath[int]) -> Response:
    project = project_or_404(db.read, request.user, project_id)
    editing.require(db.read, request.user, project_id, Action.PROJECT, ARCHIVING)
    if project["is_inbox"]:
        return _go(f"/p/{project_id}")  # quick-add needs somewhere to land
    with db.write() as conn:
        projects.archive(conn, project_id)
        activity.project(conn, actor(request), project_id, "archived", False, True)
    return _go("/")


@post("/p/{project_id:int}/unarchive")
def unarchive_project(request: Request, db: DB, project_id: FromPath[int]) -> Response:
    project = project_or_404(db.read, request.user, project_id)
    editing.require(db.read, request.user, project_id, Action.PROJECT, ARCHIVING)
    with db.write() as conn:
        projects.unarchive(conn, project_id)
        activity.project(
            conn, actor(request), project_id, "archived", bool(project["archived_at"]), False
        )
    return _go(f"/p/{project_id}")


# Sections ---------------------------------------------------------------------------------
#
# Each change is made by its action in `cairn.web.api.write`, the one `/api/v1` and the MCP
# call; a route here only reads its form the forgiving way a page wants (a blank name does
# nothing, a long one is cut, a drop's stray neighbour is ignored). `write` imports this
# module, so it is imported inside each handler.


def _section_name(data: dict[str, str]) -> str:
    return " ".join(data.get("name", "").split())[:NAME_MAX]


@post("/p/{project_id:int}/sections")
def create_section(request: Request, db: DB, project_id: FromPath[int], data: Form) -> Template:
    """Add a section at the end; the list comes back whole with its add-task row focused."""
    from cairn.web.api import write

    project = project_or_404(db.read, request.user, project_id)
    try:
        section_id = write.add_section(
            db, request.user, actor(request), project, _section_name(data)
        )
    except tasks.Invalid:  # a blank name: nothing to add
        return project_page(request, db.read, project)
    return project_page(request, db.read, project, focus_section=section_id)


@post("/s/{section_id:int}")
def rename_section(request: Request, db: DB, section_id: FromPath[int], data: Form) -> Response:
    from cairn.web.api import write
    from cairn.web.api.schemas import SectionChanges

    section = section_or_404(db.read, request.user, section_id)
    changes = SectionChanges(name=_section_name(data))
    with suppress(tasks.Invalid):  # a blank name: the old one stays
        write.change_section(db, request.user, actor(request), section, changes)
    return Response(None, status_code=204)


@post("/s/{section_id:int}/delete")
def delete_section(request: Request, db: DB, section_id: FromPath[int]) -> Template:
    """Delete a section; its tasks move to the top of the project rather than vanish."""
    from cairn.web.api import write

    section = section_or_404(db.read, request.user, section_id)
    write.delete_section(db, request.user, actor(request), section)
    return project_page(request, db.read, projects.get(db.read, section["project_id"]))


@post("/s/{section_id:int}/move")
def move_section(request: Request, db: DB, section_id: FromPath[int], data: Form) -> Response:
    """A drop between the two sections drawn above and below it (`_dropped_after`), made by
    the action the API and the MCP call."""
    from cairn.web.api import write
    from cairn.web.api.schemas import SectionChanges

    section = section_or_404(db.read, request.user, section_id)
    rows = sections.of_project(db.read, section["project_id"])
    after = _dropped_after(rows, section_id, data.get("above"), data.get("below"))
    # The section it would follow deleted between this read and the action's write: the
    # action refuses, and the drop answers 204 with nothing moved.
    with suppress(tasks.Invalid):
        changes = SectionChanges() if after is NO_MOVE else SectionChanges(after_id=after)
        write.change_section(db, request.user, actor(request), section, changes)
    return Response(None, status_code=204)


NO_MOVE = object()


def _dropped_after(
    rows: Sequence[sqlite3.Row], section_id: int, above: str | None, below: str | None
) -> int | object | None:
    """Where a drop puts a section, as the section it then follows (`None`: first), or
    `NO_MOVE` when it stays where it is.

    The page sends the sections drawn above and below the drop; either may name none of the
    project's sections by now (deleted meanwhile, a stale page, the section itself counts).
    A drop has always meant the midpoint of the two neighbours' positions that still are the
    project's (`positions.between`, the next or previous whole step past a missing one), ties
    going to the older section, as the list orders them; this reads that order off and names
    the section before it, so the shared action makes the order the drop always made.
    """
    position = {row["id"]: row["position"] for row in rows}
    lo, hi = (position.get(ids.read(value)) for value in (above, below))
    if positions.crowded(lo, hi):  # as `sections.move` would, renumbered 1, 2, 3, … first
        position = {row["id"]: float(i) for i, row in enumerate(rows, start=1)}
        lo, hi = (position.get(ids.read(value)) for value in (above, below))
    position[section_id] = positions.between(lo, hi)
    now = [row["id"] for row in rows]
    then = sorted(now, key=lambda i: (position[i], i))
    if then == now:
        return NO_MOVE
    at = then.index(section_id)
    return then[at - 1] if at else None


SECTIONS = "its sections"


# Editors (B19) ------------------------------------------------------------------------------

EDITORS = "its editors"


def editors_context(conn: sqlite3.Connection, project: sqlite3.Row) -> dict[str, Any]:
    """The settings dialog's Editors control: the owner, who is listed, and who could be."""
    listed = projects.editors(conn, project["id"])
    people_on = {e["user_id"] for e in listed if e["user_id"]} | {project["owner_id"]}
    teams_on = {e["team_id"] for e in listed if e["team_id"]}
    return {
        "editors": listed,
        "owner": users.get(conn, project["owner_id"]),
        "addable_people": [
            u for u in users.everyone(conn, include_disabled=False) if u.id not in people_on
        ],
        "addable_teams": [t for t in teams.everything(conn) if t["id"] not in teams_on],
    }


def _editors(request: Request, conn: sqlite3.Connection, project_id: int, **extra: Any):
    project = projects.get(conn, project_id)
    return fragment(
        "projects/editors.html",
        me=request.user,
        project=project,
        **editors_context(conn, project),
        **extra,
    )


@post("/p/{project_id:int}/editors")
def add_editor(request: Request, db: DB, project_id: FromPath[int], data: Form) -> Template:
    """List a person (`user:<id>`) or a team (`team:<id>`) as an editor; answered as the block."""
    project = project_or_404(db.read, request.user, project_id)
    editing.require(db.read, request.user, project_id, Action.PROJECT, EDITORS)
    kind, _, value = data.get("editor", "").partition(":")
    picked = ids.read(value)
    user_id = team_id = None
    if kind == "user" and picked is not None and (person := users.get(db.read, picked)):
        user_id = None if person.disabled or person.id == project["owner_id"] else person.id
    elif kind == "team" and picked is not None and teams.get(db.read, picked):
        team_id = picked
    if user_id is None and team_id is None:
        return _editors(request, db.read, project_id, error="Pick someone, or a team, to add.")
    with db.write() as conn:
        if projects.add_editor(
            conn, project_id, added_by=request.user.id, user_id=user_id, team_id=team_id
        ):
            after = {"user": user_id} if user_id else {"team": team_id}
            activity.project(conn, actor(request), project_id, "editors", None, after)
    return _editors(request, db.read, project_id)


@post("/p/{project_id:int}/editors/{editor_id:int}/remove")
def remove_editor(
    request: Request, db: DB, project_id: FromPath[int], editor_id: FromPath[int]
) -> Template:
    project_or_404(db.read, request.user, project_id)
    editing.require(db.read, request.user, project_id, Action.PROJECT, EDITORS)
    listed = projects.editor(db.read, editor_id)
    if listed is None or listed["project_id"] != project_id:
        raise NotFoundException()
    with db.write() as conn:
        projects.remove_editor(conn, editor_id)
        before = {"user": listed["user_id"]} if listed["user_id"] else {"team": listed["team_id"]}
        activity.project(conn, actor(request), project_id, "editors", before, None)
    return _editors(request, db.read, project_id)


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
    add_editor,
    remove_editor,
]
