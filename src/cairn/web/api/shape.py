"""Rows into the API's Structs: one place that decides what a task looks like as JSON.

A task's homes and custom fields are only those of projects the caller can see
(`cairn.db.visibility`), so a private project's name never reaches anyone who can't see it.
"""

from __future__ import annotations

import sqlite3
from collections import Counter
from typing import Any

from cairn import ids
from cairn.db import comments, dependencies, fields, tasks, visibility
from cairn.db.fields import Field, Value
from cairn.db.users import User
from cairn.web.api import schemas


def _ref(id_: int | None, name: str | None) -> schemas.Ref | None:
    return schemas.Ref(id=id_, name=name) if id_ is not None else None


def field_value(fld: Field, value: Value | None) -> Any:
    """One value as JSON, by the field's type; unset is null (or [] for a multi select)."""
    if fld.type == "multi_select":
        return [{"id": o["id"], "label": o["label"]} for o in value.options] if value else []
    if value is None:
        return None
    match fld.type:
        case "number":
            return value.number
        case "single_select":
            return {"id": value.option["id"], "label": value.option["label"]}
        case "person":
            return {"id": value.person["id"], "name": value.person["display_name"]}
        case "team":
            return {"id": value.team["id"], "name": value.team["name"]} if value.team else None
    return value.text  # text, date ('YYYY-MM-DD'), datetime ('YYYY-MM-DDTHH:MM')


def field_keys(shown: list[Field]) -> dict[int, str]:
    """Each field's key in a task's `fields` and `field_ids`, by field id, from the task's
    fields the caller can see: its name, or `Name #<id>` when the name doesn't pick it out.

    A name doesn't pick its field out when another of the fields has it, when it is digits that
    are another's id, or when it is a `Name #<id>` key this map shows for another field (which
    can make that field's key long too, so it runs until nothing changes). Only the set counts,
    never its order; no two fields share a key, and the write (`write._field_for`) takes each
    back to the field it was shown for.
    """
    named = Counter(f.name for f in shown)
    owner = {f.id for f in shown}
    long = {f.id for f in shown if named[f.name] > 1 or ids.read(f.name) in owner - {f.id}}
    while True:
        taken = {f"{f.name} #{f.id}" for f in shown if f.id in long}
        more = {f.id for f in shown if f.name in taken} - long
        if not more:
            return {f.id: f"{f.name} #{f.id}" if f.id in long else f.name for f in shown}
        long |= more


def field_map(
    shown: list[Field], values: dict[int, Value], among: list[Field] | None = None
) -> tuple[dict[str, Any], dict[str, int]]:
    """{key: value} and {key: field id} for the fields shown, keyed among `among` (the task's
    fields the caller can see; by default those shown)."""
    keys = field_keys(shown if among is None else among)
    named = {keys[f.id]: field_value(f, values.get(f.id)) for f in shown}
    return named, {keys[f.id]: f.id for f in shown}


def task(
    row: sqlite3.Row,
    homes: list[sqlite3.Row],
    shown: list[Field],
    values: dict[int, Value],
    *,
    in_project: int | None = None,
    among: list[Field] | None = None,
    detail: type[schemas.Task] = schemas.Task,
    **extra: Any,
) -> schemas.Task:
    """A task (a `tasks.get` row) with its visible homes and the fields `shown`, keyed among
    `among` (all its fields the caller can see, when only some are shown). `in_project` names
    the list it is shown in, whose section the task carries."""
    named, keyed = field_map(shown, values, among)
    here = next((h for h in homes if h["id"] == in_project), None)
    return detail(
        id=row["id"],
        title=row["title"],
        notes=row["notes"],
        parent_id=row["parent_id"],
        assignee=_ref(row["assignee_id"], row["assignee_name"]),
        team=_ref(row["team_id"], row["team_name"]),
        start_date=row["start_date"],
        due_date=row["due_date"],
        due_time=row["due_time"],
        completed=row["completed_at"] is not None,
        completed_at=row["completed_at"],
        milestone=bool(row["milestone"]),
        created_at=row["created_at"],
        updated_at=row["updated_at"],
        homes=[
            schemas.Home(
                project_id=h["id"],
                project=h["name"],
                section_id=h["section_id"],
                section=h["section_name"],
            )
            for h in homes
        ],
        fields=named,
        field_ids=keyed,
        section_id=here["section_id"] if here else None,
        section=here["section_name"] if here else None,
        **extra,
    )


def task_list(
    conn: sqlite3.Connection,
    me: User,
    task_ids: list[int],
    *,
    in_project: int | None = None,
    groups: dict[int, schemas.Group | None] | None = None,
) -> list[schemas.Task]:
    """Many tasks, in the order given. In a project's list the fields are that project's
    columns; elsewhere (My Tasks) each task's fields are those of its visible homes. Either
    way each is keyed among all of the task's visible fields, as the task itself is. `groups`,
    for a grouped list, is each task's lane, which it then carries."""
    rows = tasks.get_many(conn, task_ids)
    homes = visibility.visible_homes_of(conn, me.id, task_ids)
    visible = fields.of_tasks(conn, me.id, task_ids)
    if in_project is not None:
        columns = fields.columns(conn, in_project)
        shown = dict.fromkeys(task_ids, columns)
    else:
        shown = visible
    field_ids = list({f.id for fs in shown.values() for f in fs})
    values = fields.values_of(conn, task_ids, field_ids)
    return [
        task(
            rows[t],
            homes[t],
            shown[t],
            values.get(t, {}),
            in_project=in_project,
            among=visible[t],
            **({"group": groups[t]} if groups is not None else {}),
        )
        for t in task_ids
    ]


def task_detail(conn: sqlite3.Connection, me: User, task_id: int) -> schemas.TaskDetail:
    """One task with its subtasks, the people on it, its comments, and what it waits on and
    what waits on it (never in a list's rows)."""
    row = tasks.get(conn, task_id)
    blocked_by, blocking = dependencies.of_task(conn, me.id, task_id)
    shown = fields.of_task(conn, me.id, task_id)
    values = fields.values_of(conn, [task_id], [f.id for f in shown]).get(task_id, {})
    return task(
        row,
        visibility.visible_homes(conn, me.id, task_id),
        shown,
        values,
        detail=schemas.TaskDetail,
        subtasks=[
            schemas.Subtask(
                id=s["id"],
                title=s["title"],
                assignee=_ref(s["assignee_id"], s["assignee_name"]),
                due_date=s["due_date"],
                completed=s["completed_at"] is not None,
            )
            for s in tasks.subtasks(conn, task_id)
        ],
        people=[
            schemas.TaskPerson(id=p["id"], display_name=p["display_name"], role=p["role"])
            for p in tasks.people(conn, task_id)
        ],
        comments=[
            schemas.Comment(
                id=c["id"],
                author=schemas.Ref(id=c["author_id"], name=c["author_name"]),
                body=c["body"],
                created_at=c["created_at"],
                edited_at=c["edited_at"],
            )
            for c in comments.of_task(conn, task_id)
        ],
        blocked_by=[_dependency(d) for d in blocked_by],
        blocking=[_dependency(d) for d in blocking],
    )


def _dependency(row: sqlite3.Row) -> schemas.Dependency:
    return schemas.Dependency(
        id=row["id"], title=row["title"], completed=row["completed_at"] is not None
    )
