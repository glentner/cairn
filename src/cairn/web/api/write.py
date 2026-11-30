"""The API's writes: add a task to a project, change a task.

Each write is one small action function (`add_task`, `change_task`) that every route goes
through, so a rule about who may change what has one place to live. Today the rule is B8's:
seeing is editing, and the route has already answered 404 for anything the caller can't see.

A change that can't be stored raises `tasks.Invalid`, which rolls the write back and answers
400 with its message (`cairn.web.api`).
"""

from __future__ import annotations

import sqlite3
from typing import Any

from litestar import Request
from litestar.params import JSONBody
from msgspec import UNSET

from cairn.db import Database, sections, tasks, visibility
from cairn.db.users import User
from cairn.web.api import schemas, shape
from cairn.web.api.read import live_task_or_404
from cairn.web.http import DB, FromPath, patch, post
from cairn.web.routes.projects import project_or_404

Invalid = tasks.Invalid
_EDITABLE = ("title", "notes", "assignee_id", "team_id", "due_date", "start_date")


def _edits(body: schemas.NewTask | schemas.TaskChanges) -> dict[str, Any]:
    """The plain fields a body sets, as `tasks.update` takes them (dates as text)."""
    edits = {}
    for name in _EDITABLE:
        value = getattr(body, name)
        if value is not UNSET:
            edits[name] = value.isoformat() if hasattr(value, "isoformat") else value
    return edits


# The actions ----------------------------------------------------------------------------


def add_task(db: Database, me: User, project: sqlite3.Row, new: schemas.NewTask) -> int:
    """Add a task to a project the caller can see; returns its id."""
    with db.write() as conn:
        if new.section_id is not None:
            section = sections.get(conn, new.section_id)
            if section is None or section["project_id"] != project["id"]:
                raise Invalid("That section isn't in this project.")
        task_id = tasks.create(
            conn,
            title=new.title,
            created_by=me.id,
            project_id=project["id"],
            section_id=new.section_id,
        )
        edits = _edits(new)
        edits.pop("title")
        tasks.update(conn, task_id, edits)
    return task_id


def change_task(db: Database, me: User, task: sqlite3.Row, changes: schemas.TaskChanges) -> None:
    """Change a task the caller can see: its fields, its section in one of its projects, and
    whether it is done."""
    with db.write() as conn:
        tasks.update(conn, task["id"], _edits(changes))
        if changes.section_id is not UNSET:
            _move(conn, me, task, changes.section_id, changes.project_id)
        elif changes.project_id is not UNSET:
            raise Invalid("Send project_id only with section_id, to say where to move it.")
        if changes.completed is not UNSET and changes.completed != bool(task["completed_at"]):
            tasks.set_done(conn, task["id"], changes.completed)


def _move(
    conn: sqlite3.Connection,
    me: User,
    task: sqlite3.Row,
    section_id: int | None,
    project_id: int | object,
) -> None:
    """To the end of a section in one of the task's projects (`null`: no section, which
    needs `project_id` to say which project)."""
    if task["parent_id"]:
        raise Invalid("A subtask lives where its parent does.")
    if section_id is not None:
        section = sections.get(conn, section_id)
        if section is None or project_id not in (UNSET, section["project_id"]):
            raise Invalid("That section isn't in that project.")
        project_id = section["project_id"]
    elif project_id is UNSET:
        raise Invalid("To take a task out of its section, send the project_id too.")
    homes = {h["id"]: h for h in visibility.visible_homes(conn, me.id, task["id"])}
    if project_id not in homes:
        raise Invalid("The task isn't in that project.")
    if homes[project_id]["section_id"] != section_id:
        tasks.move_to_end(conn, task["id"], project_id=project_id, section_id=section_id)


# The routes -----------------------------------------------------------------------------


@post("/projects/{project_id:int}/tasks")
def create_task(
    request: Request, db: DB, project_id: FromPath[int], data: JSONBody[schemas.NewTask]
) -> schemas.TaskDetail:
    project = project_or_404(db.read, request.user, project_id)
    task_id = add_task(db, request.user, project, data)
    return shape.task_detail(db.read, request.user, task_id)


@patch("/tasks/{task_id:int}")
def update_task(
    request: Request, db: DB, task_id: FromPath[int], data: JSONBody[schemas.TaskChanges]
) -> schemas.TaskDetail:
    task = live_task_or_404(db.read, request.user, task_id)
    change_task(db, request.user, task, data)
    return shape.task_detail(db.read, request.user, task_id)


ROUTES = [create_task, update_task]
