"""The API's writes: change a project, add a section, add a task to a project, change a task
(its fields, custom-field values, section, completion), give it a home or take one away, say
what it waits on, comment on it, and edit or delete a comment.

Each write is one small action function (`change_project`, `add_section`, `add_task`,
`change_task`, `add_home`, `remove_home`, `add_dependency`, `remove_dependency`,
`comment_on`) that its route goes through, and that the MCP's tools (`cairn.web.mcp`) call
too; the task pane's dependency routes call the dependency pair as well. The route has already
answered 404 for anything the caller can't see; the action asks B19's rule
(`cairn.db.editing`) inside its transaction, exactly as the pages do, and a refusal answers
`403 {"error": …}` with the same sentence a page shows. An API key carries exactly its
owner's rights. Every change records itself in `cairn.db.activity` with `via_api`.

A task's custom-field values are keyed by a field's id or by its name as the task's
`field_ids` shows it, a select's option by its id or its label, and a team by its id or its
name, so a program or a model can use the names a person sees; ids mean exactly what they
always have, so digits that are one of the task's fields' ids are that field first. Any other
key `field_ids` shows reaches its field, but a bare name two of the task's fields share is
refused, not guessed: `Name #<id>` or the id says which. A value of a shape its field's type
doesn't take is refused too. `null` clears any value, and `""` a text, number, date,
date-and-time or person value, as it always has; a blank select label names no option and is
refused, and a team takes only `null` to clear.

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
    dependencies,
    editing,
    fields,
    projects,
    sections,
    tasks,
    teams,
    visibility,
)
from cairn.db.activity import Actor
from cairn.db.editing import Action
from cairn.db.fields import Field
from cairn.db.users import User
from cairn.web.api import read, schemas, shape
from cairn.web.api.read import live_task_or_404
from cairn.web.http import DB, FromPath, actor, delete, patch, post
from cairn.web.routes.fields import VALUES
from cairn.web.routes.projects import ARCHIVING, LOOK, SECTIONS, clean_project, project_or_404
from cairn.web.routes.tasks import TASKS, created, moved, place, require_changes

Invalid = tasks.Invalid
WAITS_ON = "what this task waits on"
_EDITABLE = ("title", "notes", "assignee_id", "team_id", "due_date", "start_date", "milestone")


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
    conn: sqlite3.Connection, me: User, who: Actor, task_id: int, values: dict[str, Any]
) -> None:
    """Custom-field values, each typed as the task's `fields` reads it, keyed by a field's id
    or its name as the task's `field_ids` shows it; a select's options by id or label, a team
    by id or name.

    Labels and team names become ids before `fields.set_value`, so the type checks, a multi select's
    replacing and the history rows are the ones an edit in the browser writes. A refusal names
    the key as it was sent, and rolls back the whole request with the write it is in.
    """
    editing.require(conn, me, task_id, Action.TASK, VALUES)
    shown = fields.of_task(conn, me.id, task_id)
    for key, value in values.items():
        fld = _field_for(key, shown)
        before = activity.raw(fld, fields.value(conn, task_id, fld.id))
        try:
            fields.set_value(conn, task_id, fld, _raw(fld, _by_id(conn, fld, value)))
        except Invalid as error:
            raise Invalid(f"fields: {key}: {error}") from None
        after = activity.raw(fld, fields.value(conn, task_id, fld.id))
        activity.task(conn, who, task_id, f"field:{fld.id}", before, after)


def _field_for(key: str, shown: list[Field]) -> Field:
    """The task's field a key names, or a refusal.

    Digits that are one of its fields' ids name that field first, so every request that worked
    with ids alone means what it did. A bare name more than one of its fields has is refused,
    naming a key for each that reaches it. Otherwise a key exactly as `field_ids` shows it
    reaches that field; then a name one field has; then `Name #<id>` for any of them.
    """
    by_id = {f.id: f for f in shown}
    if (ident := fields.parse_id(key)) in by_id:
        return by_id[ident]
    named = [f for f in shown if f.name == key]
    if len(named) > 1:
        keys = " or ".join(f'"{_key_of(f, shown)}"' for f in named)
        raise Invalid(
            f'fields: {key}: more than one of this task\'s fields is named "{key}"; give the'
            f" one you mean as {keys}, or by its id."
        )
    found = _named(key, shown)
    if found is None:
        raise Invalid(f"fields: {key} isn't one of this task's fields.")
    return found


def _named(key: str, shown: list[Field]) -> Field | None:
    """The field a key that isn't a bare shared name reaches: its `field_ids` key, a name one
    field has, or `Name #<id>`."""
    by_id = {f.id: f for f in shown}
    listed = shape.field_map(shown, {})[1]
    if key in listed:
        return by_id[listed[key]]
    named = [f for f in shown if f.name == key]
    if len(named) == 1:
        return named[0]
    name, mark, ident = key.rpartition(" #")
    found = by_id.get(fields.parse_id(ident)) if mark else None
    if found is not None and found.name == name:
        return found
    return None


def _key_of(fld: Field, shown: list[Field]) -> str:
    """A key that reaches this field: `Name #<id>`, unless another field takes that key (one
    named exactly that), then its id."""
    key = f"{fld.name} #{fld.id}"
    return key if _named(key, shown) is fld else str(fld.id)


def _by_id(conn: sqlite3.Connection, fld: Field, value: Any) -> Any:
    """A select's value with each label turned into its option's id, and a team field's name
    into its team's id; any other value, and a multi select's text (ids comma-joined, as
    before), as it came. A blank label or name names nothing, so it is refused rather than
    clearing."""
    if fld.type == "team":
        return _team_for(conn, fld, value)
    if fld.type == "single_select":
        return _option_for(conn, fld, value)
    if fld.type == "multi_select" and isinstance(value, list):
        return [_option_for(conn, fld, item) for item in value]
    if fld.type == "multi_select" and isinstance(value, str) and not value.strip():
        return _option_for(conn, fld, value)
    return value


def _option_for(conn: sqlite3.Connection, fld: Field, value: Any) -> Any:
    """One option of a select. An id stays as it came: a number, the `{id, label}` object a
    task reads back, or digits that are one of this field's options' ids (archived ones too,
    so `set_value` refuses those as before). Other text is a label, matched against the live
    options with case and extra spaces ignored; it must name exactly one (a blank one names
    none)."""
    if not isinstance(value, str):
        return value
    label = " ".join(value.split())
    every = fields.options(conn, fld.id, archived=True)
    if fields.parse_id(label) in {o["id"] for o in every}:
        return value
    named = [o for o in every if _folded(o["label"]) == _folded(label)]
    live = [o["id"] for o in named if not o["archived_at"]]
    if len(live) == 1:
        return live[0]
    if live:
        raise Invalid(f'more than one option is labelled "{label}"; give its id.')
    if named:
        raise Invalid(f'"{label}" is archived.')
    raise Invalid(f'no option is labelled "{label}".')


def _team_for(conn: sqlite3.Connection, fld: Field, value: Any) -> Any:
    """A team field's value. An id stays as it came: a number, the `{id, name}` object a task
    reads back, or digits that are a team's id, as a select's option's digits are. Other text
    is a name, matched against every team with case and extra spaces ignored
    (`teams.named`); it must name exactly one. A blank one names no team and is refused, not
    taken as a clear: only `null` clears a team."""
    if not isinstance(value, str):
        return value
    name = " ".join(value.split())
    if not name:
        raise _wrong(fld)
    team_id = fields.parse_id(name)
    if team_id is not None and teams.get(conn, team_id) is not None:
        return name
    found = teams.named(conn, name)
    if len(found) == 1:
        return found[0]["id"]
    if found:
        raise Invalid(f'{len(found)} teams are called "{name}"; give the one you mean by its id.')
    raise Invalid(f'No team is called "{name}".')


def _folded(text: str) -> str:
    return " ".join(text.split()).casefold()


# What a value of each type is, in a refusal's words, and the keys of the object a task reads
# back for the types that may be given one (a select's option, a person).
TAKES = {
    "text": "text",
    "number": "a number",
    "date": "a date, YYYY-MM-DD",
    "datetime": "a date and time, YYYY-MM-DDTHH:MM",
    "single_select": "an option's id or label",
    "multi_select": "a list of its options' ids or labels",
    "person": "a person's id",
    "team": "a team's id or name",
}
READ_BACK = {
    "single_select": {"id", "label"},
    "multi_select": {"id", "label"},
    "person": {"id", "name"},
    "team": {"id", "name"},
}
WORDS = ("text", "date", "datetime")  # these take text only: a number or true isn't one
WHOLE = ("team",)  # an id only: 1.5 is a number but no team's id


def _raw(fld: Field, value: Any) -> str:
    """A JSON value as the field editors send it, if it is a shape the field's type takes:
    `null` (which clears); text; a number, or an id, as a number or its digits; the `{id, …}`
    object a task reads back for a select's option, a person or a team; and for a multi select,
    a list of those (or ids comma-joined, as before). Anything else is refused, so a mistaken
    shape never clears or changes a value."""
    if value is None:
        return ""
    if fld.type == "multi_select" and isinstance(value, list):
        return ",".join(_one(fld, item) for item in value)
    return _one(fld, value)


def _one(fld: Field, value: Any) -> str:
    """One value (one item of a multi select's list) as text, or a refusal saying what the
    field takes."""
    if isinstance(value, str):
        return value
    number = isinstance(value, int | float) and not isinstance(value, bool)
    if number and fld.type not in WORDS and (isinstance(value, int) or fld.type not in WHOLE):
        return str(value)
    if isinstance(value, dict) and fld.type in READ_BACK:
        ident = value.get("id")
        if set(value) <= READ_BACK[fld.type] and type(ident) is int:
            return str(ident)
    raise _wrong(fld)


def _wrong(fld: Field) -> Invalid:
    """The refusal of a value of a shape the field's type doesn't take, saying what it takes."""
    return Invalid(f"this field takes {TAKES.get(fld.type, 'no value')}, or null to clear it.")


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


def add_dependency(db: Database, me: User, who: Actor, task_id: int, blocker_id: int) -> None:
    """Say a task waits on another. Both must be live and visible (else 404, the blocker
    before the rights, so a hidden task is not found for everyone); then whoever may change
    the waiting task may (B19). Adding one that is there changes nothing; one that would close
    a loop is refused (`cairn.db.dependencies`)."""
    with db.write() as conn:
        live_task_or_404(conn, me, task_id)
        live_task_or_404(conn, me, blocker_id)
        editing.require(conn, me, task_id, Action.TASK, WAITS_ON)
        dependencies.add(conn, who, task_id, blocker_id)


def remove_dependency(db: Database, me: User, who: Actor, task_id: int, blocker_id: int) -> None:
    """A task no longer waits on another, under `add_dependency`'s checks; removing one that
    isn't there changes nothing."""
    with db.write() as conn:
        live_task_or_404(conn, me, task_id)
        live_task_or_404(conn, me, blocker_id)
        editing.require(conn, me, task_id, Action.TASK, WAITS_ON)
        dependencies.remove(conn, who, task_id, blocker_id)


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


@post("/tasks/{task_id:int}/blocked-by")
def create_dependency(
    request: Request, db: DB, task_id: FromPath[int], data: JSONBody[schemas.NewDependency]
) -> schemas.TaskDetail:
    add_dependency(db, request.user, actor(request), task_id, data.blocked_by)
    return shape.task_detail(db.read, request.user, task_id)


@delete("/tasks/{task_id:int}/blocked-by/{blocker_id:int}")
def delete_dependency(
    request: Request, db: DB, task_id: FromPath[int], blocker_id: FromPath[int]
) -> schemas.TaskDetail:
    remove_dependency(db, request.user, actor(request), task_id, blocker_id)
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
    create_dependency,
    delete_dependency,
    add_comment,
    update_comment,
    delete_comment,
]
