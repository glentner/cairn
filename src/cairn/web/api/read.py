"""The API's reads: who I am, people, teams, projects, a project's tasks, a task, My Tasks.

Everything answers under the visibility rule: a project or task the caller can't see is a
404, the same as one that doesn't exist. Trashed tasks are gone as far as the API knows.
"""

from __future__ import annotations

import sqlite3

from litestar import Request
from litestar.exceptions import NotFoundException

from cairn.db import projects, sections, tasks, teams, users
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
    """Active people; their emails only for an admin."""
    admin = request.user.is_admin
    return [
        schemas.Person(
            id=u.id,
            username=u.username,
            display_name=u.display_name,
            **({"email": u.email} if admin else {}),
        )
        for u in users.everyone(db.read, include_disabled=False)
    ]


@get("/teams")
def all_teams(db: DB) -> list[schemas.Team]:
    conn = db.read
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
    """The caller's projects as the sidebar has them: public, then their own private ones."""
    conn = db.read
    rows = projects.sidebar(conn, request.user.id)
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
    request: Request, db: DB, project_id: FromPath[int], completed: FromQuery[bool] = False
) -> list[schemas.Task]:
    """A project's top-level tasks in the order the list shows them: those with no section,
    then each section's in turn."""
    conn = db.read
    project_or_404(conn, request.user, project_id)
    rows = tasks.for_project(conn, project_id, completed=completed)
    order = [None] + [s["id"] for s in sections.of_project(conn, project_id)]
    rank = {section_id: i for i, section_id in enumerate(order)}
    rows = sorted(rows, key=lambda r: rank.get(r["section_id"], len(order)))  # stable
    return shape.task_list(conn, request.user, [r["id"] for r in rows], in_project=project_id)


@get("/tasks/{task_id:int}")
def one_task(request: Request, db: DB, task_id: FromPath[int]) -> schemas.TaskDetail:
    conn = db.read
    live_task_or_404(conn, request.user, task_id)
    return shape.task_detail(conn, request.user, task_id)


@get("/my-tasks")
def my_tasks(request: Request, db: DB, completed: FromQuery[bool] = False) -> list[schemas.Task]:
    """Assigned to me or owned by a team I'm in, and visible to me (B9), soonest due first."""
    conn = db.read
    rows = tasks.mine(conn, request.user.id, completed=completed)
    return shape.task_list(conn, request.user, [r["id"] for r in rows])


ROUTES = [me, people, all_teams, all_projects, one_project, project_tasks, one_task, my_tasks]
