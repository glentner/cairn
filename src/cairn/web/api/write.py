"""The API's writes: change a project, add a section, add a task to a project, change a task
(its fields, custom-field values, section, completion), give it a home or take one away,
comment on it, and edit or delete a comment.

Each write is one small action function (`change_project`, `add_section`, `add_task`,
`change_task`, `add_home`, `remove_home`, `comment_on`) that its route goes through, and
that the MCP's tools (`cairn.web.mcp`) call too. The route has already
answered 404 for anything the caller can't see; the action asks B19's rule
(`cairn.db.editing`) inside its transaction, exactly as the pages do, and a refusal answers
`403 {"error": …}` with the same sentence a page shows. An API key carries exactly its
owner's rights. Every change records itself in `cairn.db.activity` with `via_api`.

A change that can't be stored raises `tasks.Invalid`, which rolls the write back and answers
400 with its message (`cairn.web.api`).
"""

from __future__ import annotations

import sqlite3
from typing import Any

from litestar import Request
from litestar.exceptions import NotFoundException
from litestar.params import JSONBody
from msgspec import UNSET

from cairn.db import (
    Database,
    activity,
    comments,
    editing,
    fields,
    projects,
    sections,
    tasks,
    visibility,
)
from cairn.db.activity import Actor
from cairn.db.editing import Action
from cairn.db.users import User
from cairn.web.api import read, schemas, shape
from cairn.web.api.read import live_task_or_404
from cairn.web.http import DB, FromPath, actor, delete, patch, post
from cairn.web.routes.fields import VALUES
from cairn.web.routes.projects import ARCHIVING, LOOK, SECTIONS, clean_project, project_or_404
from cairn.web.routes.tasks import TASKS, created, moved, place, require_changes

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


def add_task(db: Database, me: User, who: Actor, project: sqlite3.Row, new: schemas.NewTask) -> int:
    """Add a task to a project the caller can see and edit; returns its id."""
    with db.write() as conn:
        editing.require(conn, me, project["id"], Action.PROJECT, TASKS)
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
        created(conn, who, task_id, project["id"])
        edits = _edits(new)
        edits.pop("title")
        before = tasks.get(conn, task_id)
        activity.task_edits(conn, who, before, tasks.update(conn, task_id, edits))
    return task_id


def change_task(
    db: Database, me: User, who: Actor, task: sqlite3.Row, changes: schemas.TaskChanges
) -> None:
    """Change a task the caller can see: its fields, its section in one of its projects, and
    whether it is done; each part only if B19 lets the caller change it."""
    edits = _edits(changes)
    with db.write() as conn:
        require_changes(conn, me, task["id"], edits)
        if changes.completed is not UNSET:
            editing.require(conn, me, task["id"], Action.TASK, "whether this task is done")
        activity.task_edits(conn, who, task, tasks.update(conn, task["id"], edits))
        if changes.section_id is not UNSET:
            _move(conn, me, who, task, changes.section_id, changes.project_id)
        elif changes.project_id is not UNSET:
            raise Invalid("Send project_id only with section_id, to say where to move it.")
        if changes.completed is not UNSET and changes.completed != bool(task["completed_at"]):
            tasks.set_done(conn, task["id"], changes.completed)
            activity.task(
                conn, who, task["id"], "completed", bool(task["completed_at"]), changes.completed
            )
        if changes.fields is not UNSET:
            _set_values(conn, me, who, task["id"], changes.fields)


def _move(
    conn: sqlite3.Connection,
    me: User,
    who: Actor,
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
        if section is not None and not visibility.can_see_project(
            conn, me.id, section["project_id"]
        ):
            section = None  # a private project's section answers like a missing one
        if section is None or project_id not in (UNSET, section["project_id"]):
            raise Invalid("That section isn't in that project.")
        project_id = section["project_id"]
    elif project_id is UNSET:
        raise Invalid("To take a task out of its section, send the project_id too.")
    homes = {h["id"]: h for h in visibility.visible_homes(conn, me.id, task["id"])}
    if project_id not in homes:
        raise Invalid("The task isn't in that project.")
    editing.require(conn, me, project_id, Action.PROJECT, "the order of its tasks")
    if homes[project_id]["section_id"] != section_id:
        before = place(conn, task["id"], project_id)
        tasks.move_to_end(conn, task["id"], project_id=project_id, section_id=section_id)
        moved(conn, who, task["id"], project_id, before)


def _set_values(
    conn: sqlite3.Connection, me: User, who: Actor, task_id: int, values: dict[int, Any]
) -> None:
    """Custom-field values by field id, each typed as the task's `fields` reads it."""
    editing.require(conn, me, task_id, Action.TASK, VALUES)
    shown = {f.id: f for f in fields.of_task(conn, me.id, task_id)}
    for field_id, value in values.items():
        fld = shown.get(field_id)
        if fld is None:
            raise Invalid(f"fields: {field_id} isn't one of this task's fields.")
        before = activity.raw(fld, fields.value(conn, task_id, fld.id))
        fields.set_value(conn, task_id, fld, _raw(value))
        after = activity.raw(fld, fields.value(conn, task_id, fld.id))
        activity.task(conn, who, task_id, f"field:{fld.id}", before, after)


def _raw(value: Any) -> str:
    """A JSON value as the field editors send it: ids for selects and people (a list, or the
    `{id, …}` objects a task reads back, for a multi select), text and numbers as they are."""
    if value is None:
        return ""
    if isinstance(value, dict):
        return str(value.get("id", ""))
    if isinstance(value, list):
        return ",".join(_raw(v) for v in value)
    if isinstance(value, bool):
        raise Invalid("fields: a value can't be true or false.")
    return str(value)


def change_project(
    db: Database, me: User, who: Actor, project: sqlite3.Row, changes: schemas.ProjectChanges
) -> None:
    """Rename, restyle, archive or unarchive a project; make it public or private (its owner)."""
    looks = {
        key: getattr(changes, key)
        for key in ("name", "icon", "colour", "visibility")
        if getattr(changes, key) is not UNSET
    }
    with db.write() as conn:
        if looks:
            editing.require(conn, me, project["id"], Action.PROJECT, LOOK)
            values, error = clean_project({**dict(project), **looks})
            if error:
                raise Invalid(error)
            if values["visibility"] != project["visibility"]:
                editing.require(conn, me, project["id"], Action.VISIBILITY)
            projects.update(conn, project["id"], **values)
            for key in ("name", "icon", "colour", "visibility"):
                activity.project(conn, who, project["id"], key, project[key], values[key])
        if changes.archived is not UNSET:
            editing.require(conn, me, project["id"], Action.PROJECT, ARCHIVING)
            was = project["archived_at"] is not None
            if changes.archived and project["is_inbox"]:
                raise Invalid("The Inbox can't be archived.")
            if changes.archived != was:
                (projects.archive if changes.archived else projects.unarchive)(conn, project["id"])
                activity.project(conn, who, project["id"], "archived", was, changes.archived)


def add_section(db: Database, me: User, who: Actor, project: sqlite3.Row, name: str) -> int:
    """A new section at the end of a project."""
    with db.write() as conn:
        editing.require(conn, me, project["id"], Action.PROJECT, SECTIONS)
        name = " ".join(name.split())
        if not name:
            raise Invalid("A section needs a name.")
        section_id = sections.create(conn, project["id"], name)
        after = {"id": section_id, "name": name}
        activity.project(conn, who, project["id"], "section", None, after)
    return section_id


def add_home(db: Database, me: User, who: Actor, task: sqlite3.Row, new: schemas.NewHome) -> None:
    """Put a task in another project, at the end of one of its sections (or of none)."""
    with db.write() as conn:
        editing.require(conn, me, task["id"], Action.ASSIGN, "which projects this task is in")
        if task["parent_id"]:
            raise Invalid("A subtask lives where its parent does.")
        project_or_404(conn, me, new.project_id)
        editing.require(conn, me, new.project_id, Action.PROJECT, TASKS)
        if new.section_id is not None:
            section = sections.get(conn, new.section_id)
            if section is None or section["project_id"] != new.project_id:
                raise Invalid("That section isn't in that project.")
        if tasks.add_home(conn, task["id"], new.project_id, new.section_id):
            home = {"project": new.project_id}
            activity.task(conn, who, task["id"], "homes", None, home, project_id=new.project_id)


def remove_home(db: Database, me: User, who: Actor, task: sqlite3.Row, project_id: int) -> None:
    """Take a task out of one of its projects; its last one you can see stays."""
    with db.write() as conn:
        homes = {h["id"] for h in visibility.visible_homes(conn, me.id, task["id"])}
        if project_id not in homes:
            raise NotFoundException()
        editing.require(conn, me, project_id, Action.PROJECT, TASKS)
        if task["parent_id"]:
            raise Invalid("A subtask lives where its parent does.")
        if len(homes) <= 1 or not tasks.remove_home(conn, task["id"], project_id):
            raise Invalid("A task needs at least one project. Add it somewhere else first.")
        home = {"project": project_id}
        activity.task(conn, who, task["id"], "homes", home, None, project_id=project_id)


# The routes -----------------------------------------------------------------------------


@patch("/projects/{project_id:int}")
def update_project(
    request: Request, db: DB, project_id: FromPath[int], data: JSONBody[schemas.ProjectChanges]
) -> schemas.Project:
    project = project_or_404(db.read, request.user, project_id)
    change_project(db, request.user, actor(request), project, data)
    return read.one_project_shape(db.read, project_id)


@post("/projects/{project_id:int}/sections")
def create_section(
    request: Request, db: DB, project_id: FromPath[int], data: JSONBody[schemas.NewSection]
) -> schemas.Section:
    project = project_or_404(db.read, request.user, project_id)
    section_id = add_section(db, request.user, actor(request), project, data.name)
    return schemas.Section(id=section_id, name=sections.get(db.read, section_id)["name"])


@post("/tasks/{task_id:int}/homes")
def create_home(
    request: Request, db: DB, task_id: FromPath[int], data: JSONBody[schemas.NewHome]
) -> schemas.TaskDetail:
    task = live_task_or_404(db.read, request.user, task_id)
    add_home(db, request.user, actor(request), task, data)
    return shape.task_detail(db.read, request.user, task_id)


@delete("/tasks/{task_id:int}/homes/{project_id:int}")
def delete_home(
    request: Request, db: DB, task_id: FromPath[int], project_id: FromPath[int]
) -> schemas.TaskDetail:
    task = live_task_or_404(db.read, request.user, task_id)
    remove_home(db, request.user, actor(request), task, project_id)
    return shape.task_detail(db.read, request.user, task_id)


@post("/projects/{project_id:int}/tasks")
def create_task(
    request: Request, db: DB, project_id: FromPath[int], data: JSONBody[schemas.NewTask]
) -> schemas.TaskDetail:
    project = project_or_404(db.read, request.user, project_id)
    task_id = add_task(db, request.user, actor(request), project, data)
    return shape.task_detail(db.read, request.user, task_id)


@patch("/tasks/{task_id:int}")
def update_task(
    request: Request, db: DB, task_id: FromPath[int], data: JSONBody[schemas.TaskChanges]
) -> schemas.TaskDetail:
    task = live_task_or_404(db.read, request.user, task_id)
    change_task(db, request.user, actor(request), task, data)
    return shape.task_detail(db.read, request.user, task_id)


@post("/tasks/{task_id:int}/comments")
def add_comment(
    request: Request, db: DB, task_id: FromPath[int], data: JSONBody[schemas.NewComment]
) -> schemas.Comment:
    """Comment on a task the caller can see (anyone who sees it may)."""
    comment_id = comment_on(db, request.user, actor(request), task_id, data.body)
    return comment_shape(db.read, comment_id)


def comment_on(db: Database, me: User, who: Actor, task_id: int, body: str) -> int:
    """Comment on a live task the caller can see; returns the comment's id."""
    live_task_or_404(db.read, me, task_id)
    with db.write() as conn:
        editing.require(conn, me, task_id, Action.COMMENT)
        try:
            comment_id = comments.add(conn, task_id, me.id, body)
        except comments.Invalid as error:
            raise Invalid(str(error)) from None
        comments.log(conn, who, task_id, None, comments.ref(comments.get(conn, comment_id)))
    return comment_id


def comment_shape(conn: sqlite3.Connection, comment_id: int) -> schemas.Comment:
    made = conn.execute(
        "SELECT c.id, c.author_id, u.display_name AS author_name, c.body, c.created_at,"
        " c.edited_at FROM comment c JOIN user u ON u.id = c.author_id WHERE c.id = ?",
        (comment_id,),
    ).fetchone()
    return schemas.Comment(
        id=made["id"],
        author=schemas.Ref(id=made["author_id"], name=made["author_name"]),
        body=made["body"],
        created_at=made["created_at"],
        edited_at=made["edited_at"],
    )


def _live_comment_or_404(conn: sqlite3.Connection, me: User, comment_id: int) -> sqlite3.Row:
    """A live comment on a live task the caller can see."""
    found = comments.get(conn, comment_id)
    if found is None or found["deleted_at"] is not None:
        raise NotFoundException()
    live_task_or_404(conn, me, found["task_id"])
    return found


@patch("/comments/{comment_id:int}")
def update_comment(
    request: Request, db: DB, comment_id: FromPath[int], data: JSONBody[schemas.NewComment]
) -> schemas.Comment:
    """Change a comment's words: its author's, or an admin's."""
    found = _live_comment_or_404(db.read, request.user, comment_id)
    with db.write() as conn:
        editing.require(conn, request.user, comment_id, Action.COMMENT_EDIT, "a comment")
        try:
            comments.edit(conn, comment_id, data.body)
        except comments.Invalid as error:
            raise Invalid(str(error)) from None
        after = comments.ref(comments.get(conn, comment_id))
        comments.log(conn, actor(request), found["task_id"], comments.ref(found), after)
    return comment_shape(db.read, comment_id)


@delete("/comments/{comment_id:int}")
def delete_comment(request: Request, db: DB, comment_id: FromPath[int]) -> schemas.TaskDetail:
    """Delete a comment (softly): its author's, or an admin's. Answers with the task."""
    found = _live_comment_or_404(db.read, request.user, comment_id)
    with db.write() as conn:
        editing.require(conn, request.user, comment_id, Action.COMMENT_EDIT, "a comment")
        comments.delete(conn, comment_id)
        comments.log(conn, actor(request), found["task_id"], comments.ref(found), None)
    return shape.task_detail(db.read, request.user, found["task_id"])


ROUTES = [
    update_project,
    create_section,
    create_task,
    update_task,
    create_home,
    delete_home,
    add_comment,
    update_comment,
    delete_comment,
]
