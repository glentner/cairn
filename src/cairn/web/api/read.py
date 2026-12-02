"""The API's reads: who I am, people, teams, projects, a project's tasks, a task, My Tasks.

Each route is a thin wrapper over a function of the connection and the caller
(`projects_for`, `tasks_of_project`, `task_for`, …), which the MCP's tools (`cairn.web.mcp`)
call too. Everything answers under the visibility rule: a project or task the caller can't
see is a 404, the same as one that doesn't exist. Trashed tasks are gone as far as the API
knows.
"""

from __future__ import annotations

import itertools
import sqlite3

from litestar import Request
from litestar.exceptions import NotFoundException

from cairn.db import fields, grouping, ordering, projects, sections, tasks, teams, users
from cairn.db.users import User
from cairn.web.api import schemas, shape
from cairn.web.http import DB, FromPath, FromQuery, get
from cairn.web.routes.projects import project_or_404
from cairn.web.routes.tasks import task_or_404


def live_task_or_404(conn: sqlite3.Connection, me: User, task_id: int) -> sqlite3.Row:
    task = task_or_404(conn, me, task_id)
    if task["deleted_at"] is not None:
        raise NotFoundException()
    return task


@get("/me")
def me(request: Request) -> schemas.Me:
    user = request.user
    return schemas.Me(
        id=user.id,
        username=user.username,
        display_name=user.display_name,
        email=user.email,
        is_admin=user.is_admin,
    )


@get("/users")
def people(request: Request, db: DB) -> list[schemas.Person]:
    return people_for(db.read, request.user)


def people_for(conn: sqlite3.Connection, me: User) -> list[schemas.Person]:
    """Active people; their emails only for an admin."""
    return [
        schemas.Person(
            id=u.id,
            username=u.username,
            display_name=u.display_name,
            **({"email": u.email} if me.is_admin else {}),
        )
        for u in users.everyone(conn, include_disabled=False)
    ]


@get("/teams")
def all_teams(db: DB) -> list[schemas.Team]:
    return teams_all(db.read)


def teams_all(conn: sqlite3.Connection) -> list[schemas.Team]:
    return [
        schemas.Team(
            id=t["id"],
            name=t["name"],
            slug=t["slug"],
            colour=t["colour"],
            description=t["description"],
            member_ids=teams.member_ids(conn, t["id"]),
        )
        for t in teams.everything(conn)
    ]


def _project(row: sqlite3.Row, its_sections: list[sqlite3.Row]) -> schemas.Project:
    return schemas.Project(
        id=row["id"],
        name=row["name"],
        icon=row["icon"],
        colour=row["colour"],
        visibility=row["visibility"],
        owner_id=row["owner_id"],
        is_inbox=bool(row["is_inbox"]),
        archived=row["archived_at"] is not None,
        sections=[schemas.Section(id=s["id"], name=s["name"]) for s in its_sections],
    )


@get("/projects")
def all_projects(request: Request, db: DB) -> list[schemas.Project]:
    return projects_for(db.read, request.user)


def projects_for(conn: sqlite3.Connection, me: User) -> list[schemas.Project]:
    """The caller's projects as the sidebar has them: public, then their own private ones."""
    rows = projects.sidebar(conn, me.id)
    by_project: dict[int, list[sqlite3.Row]] = {p["id"]: [] for p in rows}
    for section in sections.of_projects(conn, list(by_project)):
        by_project[section["project_id"]].append(section)
    return [_project(p, by_project[p["id"]]) for p in rows]


@get("/projects/{project_id:int}")
def one_project(request: Request, db: DB, project_id: FromPath[int]) -> schemas.Project:
    project_or_404(db.read, request.user, project_id)
    return one_project_shape(db.read, project_id)


def one_project_shape(conn: sqlite3.Connection, project_id: int) -> schemas.Project:
    return _project(projects.get(conn, project_id), sections.of_project(conn, project_id))


@get("/projects/{project_id:int}/tasks")
def project_tasks(
    request: Request,
    db: DB,
    project_id: FromPath[int],
    completed: FromQuery[bool] = False,
    sort: FromQuery[str | None] = None,
    group: FromQuery[str | None] = None,
) -> list[schemas.Task]:
    return tasks_of_project(
        db.read, request.user, project_id, completed=completed, sort=sort, group=group
    )


def tasks_of_project(
    conn: sqlite3.Connection,
    me: User,
    project_id: int,
    *,
    completed: bool = False,
    sort: str | None = None,
    group: str | None = None,
) -> list[schemas.Task]:
    """A project's top-level tasks in the order the list shows them: those with no section,
    then each section's in turn; inside a section, by lane when the list is grouped
    (`cairn.db.grouping`), and by `sort` (`cairn.db.ordering`). Without a sort or a group,
    the caller's own view of the list. A given sort or group orders this answer only; neither
    is ever stored. A grouped answer gives each task its `group`; an ungrouped one gives none."""
    project_or_404(conn, me, project_id)
    columns = fields.columns(conn, project_id)
    if sort is None:
        by, _ = ordering.current(conn, project_id, me.id, columns)
    else:
        by = ordering.parse(sort, columns)
    if group is None:
        lanes_by, _ = grouping.current(conn, project_id, me.id, columns)
    else:
        lanes_by = grouping.parse(group, columns)
    rows = tasks.for_project(conn, project_id, completed=completed)
    values = None
    if lanes_by.field is not None:
        values = fields.values_of(conn, [r["id"] for r in rows], [lanes_by.field.id])
    rows = ordering.ordered(conn, rows, by, columns)
    order = [None] + [s["id"] for s in sections.of_project(conn, project_id)]
    rank = {section_id: i for i, section_id in enumerate(order)}
    rows = sorted(rows, key=lambda r: rank.get(r["section_id"], len(order)))  # stable
    if not lanes_by.grouped:
        return shape.task_list(conn, me, [r["id"] for r in rows], in_project=project_id)
    split = grouping.splitter(conn, lanes_by, values or {})
    laned: list[sqlite3.Row] = []
    groups: dict[int, schemas.Group | None] = {}
    for _, section_rows in itertools.groupby(rows, key=lambda r: r["section_id"]):
        for lane in split(list(section_rows)):
            laned.extend(lane.rows)
            tag = lane.tag
            for r in lane.rows:
                groups[r["id"]] = (
                    schemas.Group(key=lane.key, id=tag.id, name=tag.name) if tag else None
                )
    return shape.task_list(conn, me, [r["id"] for r in laned], in_project=project_id, groups=groups)


@get("/tasks/{task_id:int}")
def one_task(request: Request, db: DB, task_id: FromPath[int]) -> schemas.TaskDetail:
    return task_for(db.read, request.user, task_id)


def task_for(conn: sqlite3.Connection, me: User, task_id: int) -> schemas.TaskDetail:
    """One live task the caller can see, in detail (else 404)."""
    live_task_or_404(conn, me, task_id)
    return shape.task_detail(conn, me, task_id)


@get("/my-tasks")
def my_tasks(request: Request, db: DB, completed: FromQuery[bool] = False) -> list[schemas.Task]:
    return tasks_of_mine(db.read, request.user, completed=completed)


def tasks_of_mine(
    conn: sqlite3.Connection, me: User, *, completed: bool = False
) -> list[schemas.Task]:
    """Assigned to me or owned by a team I'm in, and visible to me (B9), soonest due first."""
    rows = tasks.mine(conn, me.id, completed=completed)
    return shape.task_list(conn, me, [r["id"] for r in rows])


ROUTES = [me, people, all_teams, all_projects, one_project, project_tasks, one_task, my_tasks]
