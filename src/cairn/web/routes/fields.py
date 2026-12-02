"""Custom fields (B11): a project's columns, the shared library's fields and options, and the
value edits made from a list cell or from the pane.

Columns. The "+" at the end of the list's column header opens a dialog that adds a library
field, or a new one, as the project's last column. Each column's header has a small menu:
edit the field, move it left or right, or remove it (its values stay with the tasks). These
answer with the list, redrawn; a pane that is open stays open.

Fields and options. A field is shared by every project that shows it, and its name and options
are project structure, so renaming it or editing its options (add, rename, recolour, reorder,
archive) takes a project editor of any project the viewer can see that shows it
(`cairn.db.editing`, `Action.FIELD`). The library a person may add from holds the fields they
made and those a project they can see shows (`fields.usable`). Closing the dialog redraws the
list it was opened from.

Who may change what is B19's rule: a project's columns are its editors'; a task's values are
its content (`Action.TASK`). Each change to a column, a value, or a library field or option
records itself in `cairn.db.activity` in the same transaction. A library change's rows
(`activity.field`) belong to the field, not to the project whose list opened the dialog.

Values. A value belongs to the task, so one edit shows wherever the task's row or pane does:
the answer carries the row cell's and the pane's copies out of band, whichever asked. Pickers
(selects and person) load their choices when they open. Every value route first checks that
the viewer can see the task, and that the field is one of its visible homes' columns.
"""

from __future__ import annotations

import re
import sqlite3
from typing import Any
from urllib.parse import parse_qs, urlparse

from litestar import Request, Response
from litestar.exceptions import NotFoundException
from litestar.response import Template

from cairn.db import activity, editing, fields, tasks, teams, users, visibility
from cairn.db.activity import Actor
from cairn.db.editing import Action
from cairn.db.fields import Field
from cairn.db.users import User
from cairn.web.filters import COLOURS
from cairn.web.http import DB, Form, FromPath, FromQuery, actor, fragment, get, post, settle
from cairn.web.routes.projects import project_or_404, project_page
from cairn.web.routes.tasks import _pane_shows, _refuse, pane_context, task_or_404

_PANE_URL = re.compile(r"^/t/(\d+)$")


def _int(value: str | None) -> int | None:
    return fields.parse_id((value or "").strip())


def field_or_404(conn: sqlite3.Connection, field_id: int) -> Field:
    found = fields.get(conn, field_id)
    if found is None:
        raise NotFoundException()
    return found


def _list(request: Request, conn: sqlite3.Connection, project: sqlite3.Row) -> Template:
    """The project's list, redrawn after a column changed, as the page shows it now.

    The list keeps "show completed" from the page's URL, and a pane open on one of the
    project's tasks (`/t/<id>`) stays open beside it.
    """
    current = urlparse(request.headers.get("hx-current-url", ""))
    completed = parse_qs(current.query).get("completed", [""])[0] in ("1", "true")
    extra: dict[str, Any] = {}
    if (match := _PANE_URL.match(current.path)) and visibility.can_see_task(
        conn, request.user.id, int(match[1])
    ):
        task = tasks.get(conn, int(match[1]))
        context = pane_context(conn, request.user, task, back=project["id"])
        if context["back"]["id"] == project["id"]:
            extra = {**context, "open_id": task["id"]}
            completed = completed or bool(task["completed_at"])
    return project_page(request, conn, project, completed=completed, **extra)


def _to_list(template: Template) -> Template:
    """Send a redrawn list to the view, whatever element asked (a dialog, a menu)."""
    template.headers.update({"HX-Retarget": "#view", "HX-Reswap": "innerHTML"})
    return template


@get("/p/{project_id:int}/list")
def refresh_list(request: Request, db: DB, project_id: FromPath[int]) -> Template:
    """The list alone, as the page shows it: what a closing field dialog asks for."""
    return _list(request, db.read, project_or_404(db.read, request.user, project_id))


# Columns ----------------------------------------------------------------------------------


def _add_dialog(request: Request, conn: sqlite3.Connection, project: sqlite3.Row, **extra: Any):
    shown = {f.id for f in fields.columns(conn, project["id"])}
    return fragment(
        "fields/add.html",
        project=project,
        library=[f for f in fields.library(conn, request.user.id) if f.id not in shown],
        types=fields.TYPES,
        precisions=range(fields.PRECISION_MAX + 1),
        values=extra.pop("values", {"type": "text", "precision": "0"}),
        **extra,
    )


COLUMNS = "its columns"


def _columns(conn: sqlite3.Connection, project_id: int) -> list[int]:
    return [f.id for f in fields.columns(conn, project_id)]


@get("/p/{project_id:int}/fields/new")
def new_column(request: Request, db: DB, project_id: FromPath[int]) -> Template:
    project = project_or_404(db.read, request.user, project_id)
    editing.require(db.read, request.user, project_id, Action.PROJECT, COLUMNS)
    return _add_dialog(request, db.read, project)


@post("/p/{project_id:int}/fields")
def add_column(request: Request, db: DB, project_id: FromPath[int], data: Form) -> Template:
    """Add a library field (`field`) as the last column, or make a new one and add it."""
    project = project_or_404(db.read, request.user, project_id)
    editing.require(db.read, request.user, project_id, Action.PROJECT, COLUMNS)
    who = actor(request)
    try:
        if "field" in data:
            existing = _int(data.get("field"))
            if existing is None or not fields.usable(db.read, request.user.id, existing):
                raise tasks.Invalid("Pick a field to add.")
            with db.write() as conn:
                show_field(conn, who, project_id, existing)
        else:
            kind = data.get("type", "")
            settings = fields.clean_settings(kind, data)
            labels = _labels(data.get("options", "")) if kind in fields.SELECTS else []
            options = [(label, COLOURS[i % len(COLOURS)]) for i, label in enumerate(labels)]
            with db.write() as conn:
                make_field(
                    conn,
                    who,
                    project_id,
                    name=data.get("name", ""),
                    kind=kind,
                    settings=settings,
                    options=options,
                    created_by=request.user.id,
                )
    except tasks.Invalid as error:
        return _add_dialog(request, db.read, project, values=data, error=str(error))
    return _to_list(_list(request, db.read, project))


def make_field(
    conn: sqlite3.Connection,
    who: Actor,
    project_id: int,
    *,
    name: str,
    kind: str,
    settings: dict[str, Any],
    options: list[tuple[str, str]],
    created_by: int,
) -> int:
    """A new library field with its options in order, each `(label, colour)`, logged in the
    library's history, then shown as the project's last column and logged there; its id.

    The one write behind making a field, shared by the "+" dialog and the API's
    `create_field`. The caller has asked the rule (the project's columns) and cleaned what it
    was given, each surface by its own lights: the dialog drops blank and repeated labels,
    the API refuses them.
    """
    field_id = fields.create(conn, name=name, type=kind, settings=settings, created_by=created_by)
    option_ids = [fields.add_option(conn, field_id, label, colour) for label, colour in options]
    _created(conn, who, field_id, option_ids)
    show_field(conn, who, project_id, field_id)
    return field_id


def _created(conn: sqlite3.Connection, who: Actor, field_id: int, option_ids: list[int]) -> None:
    """Log a new field and the options it starts with, as they were stored."""
    fld = fields.get(conn, field_id)
    made = {"name": fld.name, "type": fld.type, "settings": fld.settings}
    activity.field(conn, who, field_id, "created", None, made)
    for option_id in option_ids:
        _option_created(conn, who, option_id)


def _option_created(conn: sqlite3.Connection, who: Actor, option_id: int) -> None:
    option = fields.option(conn, option_id)
    made = {"label": option["label"], "colour": option["colour"]}
    activity.field(conn, who, option["field_id"], "created", None, made, option_id=option_id)


def show_field(conn: sqlite3.Connection, who: Actor, project_id: int, field_id: int) -> bool:
    """Show a library field as the project's last column and log it in the project's history;
    False, with nothing logged, when the project already shows it.

    The one write behind adding a column, shared by the "+" dialog and the API's
    `add_field_to_project`. The caller has asked the rule (the project's columns) and checked
    the field is in the person's library: each surface answers those its own way.
    """
    if not fields.add_column(conn, project_id, field_id):
        return False
    activity.project(conn, who, project_id, "column", None, {"field": field_id})
    return True


def _labels(text: str) -> list[str]:
    """Options typed one per line in the new-field dialog, blanks and repeats dropped."""
    labels = [" ".join(line.split()) for line in text.splitlines()]
    return list(dict.fromkeys(label for label in labels if label))


@post("/p/{project_id:int}/fields/{field_id:int}/remove")
def remove_column(
    request: Request, db: DB, project_id: FromPath[int], field_id: FromPath[int]
) -> Template:
    """Stop showing a field here; every task keeps its value."""
    project = project_or_404(db.read, request.user, project_id)
    editing.require(db.read, request.user, project_id, Action.PROJECT, COLUMNS)
    with db.write() as conn:
        if field_id in _columns(conn, project_id):
            fields.remove_column(conn, project_id, field_id)
            activity.project(conn, actor(request), project_id, "column", {"field": field_id})
    return _to_list(_list(request, db.read, project))


@post("/p/{project_id:int}/fields/{field_id:int}/move")
def move_column(
    request: Request, db: DB, project_id: FromPath[int], field_id: FromPath[int], data: Form
) -> Template:
    project = project_or_404(db.read, request.user, project_id)
    editing.require(db.read, request.user, project_id, Action.PROJECT, COLUMNS)
    step = {"left": -1, "right": 1}.get(data.get("to", ""), 0)
    if step:
        with db.write() as conn:
            before = _columns(conn, project_id)
            fields.move_column(conn, project_id, field_id, step)
            after = _columns(conn, project_id)
            activity.project(conn, actor(request), project_id, "column_order", before, after)
    return _to_list(_list(request, db.read, project))


# A field and its options: the field's dialog ------------------------------------------------


def _field_dialog(conn: sqlite3.Connection, fld: Field, project_id: int | None, **extra: Any):
    return fragment(
        "fields/edit.html",
        field=fld,
        options=fields.options(conn, fld.id, archived=True),
        project_id=project_id,
        colours=COLOURS,
        precisions=range(fields.PRECISION_MAX + 1),
        **extra,
    )


def _back_to(request: Request, conn: sqlite3.Connection, p: int | None) -> int | None:
    """The list the dialog was opened from, if the viewer can see it (it gets redrawn)."""
    return p if p and visibility.can_see_project(conn, request.user.id, p) else None


@get("/f/{field_id:int}/edit")
def edit_field(
    request: Request,
    db: DB,
    field_id: FromPath[int],
    p: FromQuery[int | None] = None,
    mine: FromQuery[bool] = False,
) -> Template:
    """The field's dialog. Opened beside a project's list (`p`), closing it redraws that list;
    from My Tasks (`mine`) there is no list of columns to redraw."""
    conn = db.read
    back = None if mine else _back_to(request, conn, p)
    fld = field_or_404(conn, field_id)
    editing.require(conn, request.user, field_id, Action.FIELD)
    return _field_dialog(conn, fld, back)


@post("/f/{field_id:int}")
def update_field(
    request: Request, db: DB, field_id: FromPath[int], data: Form
) -> Template | Response:
    """Rename a field, and for a number its places and unit; saved as each one changes."""
    fld = field_or_404(db.read, field_id)
    editing.require(db.read, request.user, field_id, Action.FIELD)
    who = actor(request)
    try:
        # A number's cleaned settings are all of its settings, and no unit is no `unit` key, so
        # they replace the stored ones: merged over them, an emptied unit came back.
        settings = fld.settings
        if fld.type == "number":
            settings = fields.clean_settings(fld.type, {**fld.settings, **data})
        with db.write() as conn:
            old = fields.get(conn, field_id)
            fields.update(conn, field_id, name=data.get("name", fld.name), settings=settings)
            new = fields.get(conn, field_id)
            activity.field(conn, who, field_id, "name", old.name, new.name)
            if new.type == "number":
                activity.field(conn, who, field_id, "precision", old.precision, new.precision)
                unit = (old.settings.get("unit"), new.settings.get("unit"))
                activity.field(conn, who, field_id, "unit", *unit)
    except tasks.Invalid as error:
        return _refuse(error)
    return Response(None, status_code=204)


@post("/f/{field_id:int}/options")
def add_option(
    request: Request, db: DB, field_id: FromPath[int], data: Form
) -> Template | Response:
    """A new option at the end, in the next colour round the wheel; answered as its line."""
    fld = field_or_404(db.read, field_id)
    editing.require(db.read, request.user, field_id, Action.FIELD, "its options")
    if fld.type not in fields.SELECTS:
        raise NotFoundException()
    try:
        with db.write() as conn:
            colour = COLOURS[fields.option_count(conn, field_id) % len(COLOURS)]
            option_id = fields.add_option(conn, field_id, data.get("label", ""), colour)
            _option_created(conn, actor(request), option_id)
    except tasks.Invalid as error:
        return _refuse(error)
    return _option_line(db.read, option_id, fresh=True)


def option_or_404(conn: sqlite3.Connection, me: User, option_id: int) -> sqlite3.Row:
    """An option of a field in the library, which the viewer may change (`Action.FIELD`)."""
    found = fields.option(conn, option_id)
    if found is None or fields.get(conn, found["field_id"]) is None:
        raise NotFoundException()
    editing.require(conn, me, found["field_id"], Action.FIELD, "its options")
    return found


def _option_line(conn: sqlite3.Connection, option_id: int, **extra: Any) -> Template:
    return fragment(
        "fields/option_row.html", option=fields.option(conn, option_id), colours=COLOURS, **extra
    )


@post("/o/{option_id:int}")
def update_option(
    request: Request, db: DB, option_id: FromPath[int], data: Form
) -> Template | Response:
    """Rename or recolour an option; answered as its line."""
    option_or_404(db.read, request.user, option_id)
    colour = data.get("colour")
    if colour is not None and colour not in COLOURS:
        return _refuse(tasks.Invalid("Pick one of the colours."))
    who = actor(request)
    try:
        with db.write() as conn:
            old = fields.option(conn, option_id)
            fields.update_option(conn, option_id, label=data.get("label"), colour=colour)
            new = fields.option(conn, option_id)
            for what in ("label", "colour"):
                activity.field(
                    conn, who, new["field_id"], what, old[what], new[what], option_id=option_id
                )
    except tasks.Invalid as error:
        return _refuse(error)
    return _option_line(db.read, option_id)


@post("/o/{option_id:int}/archive")
def archive_option(request: Request, db: DB, option_id: FromPath[int], data: Form) -> Template:
    """Archive an option (or, with `restore=1`, bring it back); tasks keep what they hold."""
    option_or_404(db.read, request.user, option_id)
    archived = data.get("restore") != "1"
    with db.write() as conn:
        old = fields.option(conn, option_id)
        fields.archive_option(conn, option_id, archived=archived)
        was = old["archived_at"] is not None
        activity.field(
            conn, actor(request), old["field_id"], "archived", was, archived, option_id=option_id
        )
    return _option_line(db.read, option_id)


@post("/o/{option_id:int}/move")
def move_option(request: Request, db: DB, option_id: FromPath[int], data: Form) -> Template:
    """Move an option up or down its field's list; answered as the whole list."""
    found = option_or_404(db.read, request.user, option_id)
    step = {"up": -1, "down": 1}.get(data.get("to", ""), 0)
    if step:
        field_id = found["field_id"]
        with db.write() as conn:
            before = _option_order(conn, field_id)
            fields.move_option(conn, option_id, step)
            after = _option_order(conn, field_id)
            activity.field(
                conn, actor(request), field_id, "order", before, after, option_id=option_id
            )
    return fragment(
        "fields/options.html",
        field=field_or_404(db.read, found["field_id"]),
        options=fields.options(db.read, found["field_id"], archived=True),
        colours=COLOURS,
    )


def _option_order(conn: sqlite3.Connection, field_id: int) -> list[int]:
    """A field's options in order, archived ones in their places, as its dialog shows them."""
    return [o["id"] for o in fields.options(conn, field_id, archived=True)]


# Values -------------------------------------------------------------------------------------


def _task_field(
    conn: sqlite3.Connection, me: User, task_id: int, field_id: int
) -> tuple[sqlite3.Row, Field]:
    """The task, if the viewer can see it, and the field, if one of its visible homes shows it."""
    task = task_or_404(conn, me, task_id)
    for fld in fields.of_task(conn, me.id, task_id):
        if fld.id == field_id:
            return task, fld
    raise NotFoundException()


@get("/t/{task_id:int}/fields/{field_id:int}/pick")
def pick(
    request: Request,
    db: DB,
    task_id: FromPath[int],
    field_id: FromPath[int],
    where: FromQuery[str] = "row",
    p: FromQuery[int | None] = None,
) -> Template:
    """A picker's choices, loaded as it opens: options or teams with pills, or people with
    avatars."""
    conn = db.read
    task, fld = _task_field(conn, request.user, task_id, field_id)
    editing.require(conn, request.user, task_id, Action.TASK, VALUES)
    return fragment("fields/picker.html", **_picker(conn, task, fld, where, p))


def _picker(
    conn: sqlite3.Connection, task: sqlite3.Row, fld: Field, where: str, p: int | None
) -> dict[str, Any]:
    if not fld.picked:
        raise NotFoundException()
    return {
        "task_id": task["id"],
        "field": fld,
        "value": fields.value(conn, task["id"], fld.id),
        "where": "pane" if where == "pane" else "row",
        "choices": fields.options(conn, fld.id) if fld.type in fields.SELECTS else [],
        "people": users.everyone(conn, include_disabled=False) if fld.type == "person" else [],
        "teams": teams.everything(conn) if fld.type == "team" else [],
        "project_id": p,
    }


@post("/t/{task_id:int}/fields/{field_id:int}")
def set_value(
    request: Request, db: DB, task_id: FromPath[int], field_id: FromPath[int], data: Form
) -> Template | Response:
    """Set or clear one value (`value`; blank clears); answered with its copies out of band."""
    task, fld = _task_field(db.read, request.user, task_id, field_id)
    editing.require(db.read, request.user, task_id, Action.TASK, VALUES)
    who = actor(request)
    try:
        with db.write() as conn:
            before = activity.raw(fld, fields.value(conn, task_id, fld.id))
            fields.set_value(conn, task_id, fld, data.get("value", ""))
            _logged(conn, who, task_id, fld, before)
    except tasks.Invalid as error:
        return _refuse(error)
    return _value_changed(request, db.read, task, fld, data)


@post("/t/{task_id:int}/fields/{field_id:int}/toggle")
def toggle_option(
    request: Request, db: DB, task_id: FromPath[int], field_id: FromPath[int], data: Form
) -> Template | Response:
    """A multi select's option on or off; answered with the picker, which stays open."""
    task, fld = _task_field(db.read, request.user, task_id, field_id)
    editing.require(db.read, request.user, task_id, Action.TASK, VALUES)
    who = actor(request)
    try:
        with db.write() as conn:
            before = activity.raw(fld, fields.value(conn, task_id, fld.id))
            fields.toggle_option(conn, task_id, fld, data.get("option", ""))
            _logged(conn, who, task_id, fld, before)
    except tasks.Invalid as error:
        return _refuse(error)
    where = "pane" if data.get("from") == "pane" else "row"
    picker = _picker(db.read, task, fld, where, _int(data.get("p")))
    return _value_changed(request, db.read, task, fld, data, picker=picker)


VALUES = "this task's fields"


def _logged(conn: sqlite3.Connection, who: Actor, task_id: int, fld: Field, before) -> None:
    """Log a value's change, against what it was (`activity.raw` before the edit)."""
    after = activity.raw(fld, fields.value(conn, task_id, fld.id))
    activity.task(conn, who, task_id, f"field:{fld.id}", before, after)


def _value_changed(
    request: Request,
    conn: sqlite3.Connection,
    task: sqlite3.Row,
    fld: Field,
    data: dict[str, str],
    picker: dict[str, Any] | None = None,
) -> Template:
    """The value's copies on the page, out of band: the row's cell when the list shows this
    field (the one that asked, or the list beside the pane), and the pane's when it shows
    this task."""
    came_from = data.get("from", "row")
    project_id = _int(data.get("p"))
    in_list = came_from == "row" or (
        data.get("mine") != "1"
        and project_id is not None
        and any(c.id == fld.id for c in fields.columns(conn, project_id))
    )
    in_pane = came_from == "pane" or _pane_shows(request, task["id"])
    context = {"task_id": task["id"], "field": fld, "value": fields.value(conn, task["id"], fld.id)}
    settle(request, tasks=[task["id"]])
    return fragment(
        "fields/changed.html",
        **{**context, **(picker or {})},
        picker=picker is not None,
        in_list=in_list,
        in_pane=in_pane,
    )


ROUTES = [
    refresh_list,
    new_column,
    add_column,
    remove_column,
    move_column,
    edit_field,
    update_field,
    add_option,
    update_option,
    archive_option,
    move_option,
    pick,
    set_value,
    toggle_option,
]
