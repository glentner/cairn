"""A task's history as its pane shows it (B19): one short line per change, newest first.

The log (`cairn.db.activity`) keeps raw values; this names them: people, teams, options and
projects by their names, dates in relative words. Rows about a project, or a task waited on,
that the viewer can't see are already left out by the query, and a custom field's rows show
only while the pane shows that field, so a private project's columns never leak into a public
view.

`put_back` restores a previous value (a row's `before`) and logs the restore as its own row.
"""

from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass
from typing import Any

from cairn.db import activity, fields, projects, tasks, teams, users
from cairn.db.activity import RESTORABLE, Actor
from cairn.db.fields import Field
from cairn.web.filters import relative_date

LABELS = {
    "title": "the title",
    "notes": "the notes",
    "start_date": "the start date",
    "due_date": "the due date",
    "due_time": "the due time",
    "assignee_id": "the assignee",
    "team_id": "the team",
    "completed": "completion",
}
_COLUMNS = ("title", "notes", "start_date", "due_date", "due_time", "assignee_id", "team_id")


@dataclass(frozen=True)
class Line:
    id: int
    who: str
    colour: str
    at: str
    via_api: bool
    text: str
    before: str | None = None
    after: str | None = None
    restorable: bool = False
    completes: bool = False  # putting it back completes the task


class _Names:
    """Lookups for one history, each asked once."""

    def __init__(self, conn: sqlite3.Connection) -> None:
        self.conn = conn
        self._cache: dict[tuple[str, int], str] = {}

    def _get(self, kind: str, id_: int, find) -> str:
        key = (kind, id_)
        if key not in self._cache:
            self._cache[key] = find(id_)
        return self._cache[key]

    def person(self, id_: int | None) -> str:
        if id_ is None:
            return "No one"
        return self._get("user", id_, lambda i: (u := users.get(self.conn, i)) and u.display_name)

    def team(self, id_: int | None) -> str:
        if id_ is None:
            return "No team"
        return self._get("team", id_, lambda i: (t := teams.get(self.conn, i)) and t["name"])

    def project(self, id_: int) -> str:
        return self._get("project", id_, lambda i: (p := projects.get(self.conn, i)) and p["name"])

    def task(self, id_: int) -> str:
        return self._get("task", id_, lambda i: (t := tasks.get(self.conn, i)) and t["title"])

    def option(self, id_: int) -> str:
        return self._get("option", id_, lambda i: (o := fields.option(self.conn, i)) and o["label"])


def lines(conn: sqlite3.Connection, user_id: int, task_id: int, shown: list[Field]) -> list[Line]:
    """The pane's history of a task, for a viewer who sees the fields `shown`."""
    names = _Names(conn)
    by_id = {f.id: f for f in shown}
    out = []
    for row in activity.of_task(conn, user_id, task_id):
        described = _describe(
            row, json.loads(row["before"]), json.loads(row["after"]), names, by_id
        )
        if described is None:
            continue
        text, before, after = described
        completes = row["field"] == "completed" and bool(json.loads(row["before"]))
        out.append(
            Line(
                id=row["id"],
                who=row["actor_name"],
                colour=row["actor_colour"],
                at=row["at"],
                via_api=bool(row["via_api"]),
                text=text,
                before=before,
                after=after,
                restorable=restorable(row["field"]),
                completes=completes,
            )
        )
    return out


def restorable(field: str) -> bool:
    return field in RESTORABLE or field.startswith("field:")


def _describe(
    row: sqlite3.Row, before: Any, after: Any, names: _Names, shown: dict[int, Field]
) -> tuple[str, str | None, str | None] | None:
    """(what happened, from, to) in words; None for a row this viewer shouldn't see."""
    field = row["field"]
    restored = row["restores"] is not None
    match field:
        case "created":
            return "created this task", None, None
        case "title":
            return ("restored" if restored else "renamed it"), before, after
        case "notes":
            return ("restored the notes" if restored else "edited the notes"), None, None
        case "start_date" | "due_date":
            return _changed(field, restored), _day(before), _day(after)
        case "due_time":
            return _changed(field, restored), before or "none", after or "none"
        case "assignee_id":
            return _changed(field, restored), names.person(before), names.person(after)
        case "team_id":
            return _changed(field, restored), names.team(before), names.team(after)
        case "completed":
            return ("completed it" if after else "reopened it"), None, None
        case "milestone":
            return ("marked it a milestone" if after else "unmarked it as a milestone"), None, None
        case "trashed":
            return ("moved it to the trash" if after else "took it out of the trash"), None, None
        case "homes":
            if after:
                return f"added it to {names.project(after['project'])}", None, None
            return f"took it out of {names.project(before['project'])}", None, None
        case "position":
            where = names.project(after["project"])
            if before and before.get("section") == after.get("section"):
                return f"reordered it in {where}", None, None
            return f"moved it in {where}", _section(before), _section(after)
        case "people":
            person = names.person((after or before)["user"])
            if before is None:
                return f"added {person} as {after['role']}", None, None
            if after is None:
                return f"took {person} off", None, None
            return f"made {person} {after['role']}", None, None
        case "blocked_by":
            if after:
                return f"waits on “{names.task(after['task'])}”", None, None
            return f"no longer waits on “{names.task(before['task'])}”", None, None
        case "subtask":
            return f"added the subtask “{after['title']}”", None, None
        case "attachment":
            return _attachment(before, after)
        case "comment":
            if before is None:
                return "commented", None, None
            return ("deleted a comment" if after is None else "edited a comment"), None, None
    if field.startswith("field:"):
        fld = shown.get(int(field.removeprefix("field:")))
        if fld is None:
            return None
        verb = "restored" if restored else "changed"
        return f"{verb} {fld.name}", _value(fld, before, names), _value(fld, after, names)
    return None


def _attachment(before: Any, after: Any) -> tuple[str, str | None, str | None]:
    """An attachment's add, rename, trash or restore (B22), as `cairn.db.attachments` logs
    them: `{id, kind, name}` before and after, `restored` on a restore."""
    if before is None and after and after.get("restored"):
        return f"restored the attachment “{after['name']}”", None, None
    if before is None:
        noun = "a link" if after["kind"] == "link" else "a file"
        return f"attached {noun}, “{after['name']}”", None, None
    if after is None:
        return f"moved the attachment “{before['name']}” to the trash", None, None
    return "renamed the attachment", before["name"], after["name"]


def _changed(field: str, restored: bool) -> str:
    return f"{'restored' if restored else 'changed'} {LABELS[field]}"


def _day(value: str | None) -> str:
    return relative_date(value) if value else "none"


def _section(place: dict[str, Any] | None) -> str | None:
    if not place:
        return None
    return place.get("name") or "No section"


def _value(fld: Field, value: Any, names: _Names) -> str:
    if value is None or value == []:
        return "empty"
    match fld.type:
        case "number":
            return fld.number(value)
        case "single_select":
            return names.option(value)
        case "multi_select":
            return ", ".join(names.option(v) for v in value)
        case "person":
            return names.person(value)
        case "team":
            return names.team(value)
        case "date":
            return relative_date(value)
        case "datetime":
            return value.replace("T", " ")
    return str(value)


# Restoring ---------------------------------------------------------------------------------


def put_back(conn: sqlite3.Connection, who: Actor, task_id: int, row: sqlite3.Row) -> None:
    """Set a task's field back to a history row's `before`, and log that as a restore."""
    field, value = row["field"], json.loads(row["before"])
    current = tasks.get(conn, task_id)
    if field in _COLUMNS:
        stored = tasks.update(conn, task_id, {field: "" if value is None else value})
        activity.task_edits(conn, who, current, stored, restores=row["id"])
    elif field == "completed":
        tasks.set_done(conn, task_id, bool(value))
        was = current["completed_at"] is not None
        activity.task(conn, who, task_id, field, was, bool(value), restores=row["id"])
    elif field.startswith("field:"):
        fld = fields.get(conn, int(field.removeprefix("field:")))
        if fld is None:
            raise tasks.Invalid("That field isn't here any more.")
        was = activity.raw(fld, fields.value(conn, task_id, fld.id))
        if isinstance(value, list):
            text = ",".join(str(v) for v in value)
        else:
            text = "" if value is None else str(value)
        fields.set_value(conn, task_id, fld, text)
        now = activity.raw(fld, fields.value(conn, task_id, fld.id))
        activity.task(conn, who, task_id, field, was, now, restores=row["id"])
    else:
        raise tasks.Invalid("That change can't be restored.")
