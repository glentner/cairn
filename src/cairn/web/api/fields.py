"""The API's custom fields (B11): list the fields in the caller's library, list a project's
fields in column order, show a library field as a project's last column, and make a new field
there.

Each is a small function that its route goes through and that the MCP's tools
(`cairn.web.mcp`) call too, as in `cairn.web.api.write`. Seeing is visibility's: a project
the caller can't see, and a field outside their library (`fields.usable`: one they made, or
one a project they can see shows), answer 404 like one that doesn't exist. A project's columns
are its editors' (B19), asked inside the write before the field is looked up, so someone who
may not edit the project learns nothing about the field id they sent. The writes themselves
are the "+" dialog's (`cairn.web.routes.fields.show_field` and `make_field`), so a column or a
field made here is logged as one made there is, marked as made through the API.

Making a field is stricter than the dialog, which drops what it can't use without a word: here
a blank or repeated label, places or a unit off a number, options off a select, or an unknown
colour is refused with the reason (400), and a name already in the caller's library is refused
with that field's id (`Taken`, 409), so a setup run twice doesn't make a second "Stage".

`cairn.db.fields` is imported as `library` here, so this module's name and that one's never
meet.
"""

from __future__ import annotations

import sqlite3

from litestar import Request
from litestar.exceptions import NotFoundException
from litestar.params import JSONBody

from cairn.db import Database, editing
from cairn.db import fields as library
from cairn.db.activity import Actor
from cairn.db.editing import Action
from cairn.db.fields import Field
from cairn.db.tasks import Invalid
from cairn.db.users import User
from cairn.web.api import schemas
from cairn.web.filters import COLOURS
from cairn.web.http import DB, FromPath, actor, get, post
from cairn.web.routes.fields import COLUMNS, make_field, show_field
from cairn.web.routes.projects import project_or_404


class Taken(Invalid):
    """A name a field in the caller's library already has: a 409 naming that field's id."""

    def __init__(self, existing: Field) -> None:
        super().__init__(
            f'There\'s already a field named "{existing.name}" in your library'
            f" (id {existing.id}): add that one to the project instead."
        )
        self.field_id = existing.id


def listed(conn: sqlite3.Connection, found: list[Field]) -> list[schemas.CustomField]:
    """Fields as the API lists them, with their live options read in one query."""
    options = library.options_of(conn, [f.id for f in found])
    return [
        schemas.CustomField(
            id=f.id,
            name=f.name,
            type=f.type,
            precision=f.precision if f.type == "number" else None,
            unit=(f.unit or None) if f.type == "number" else None,
            options=[
                schemas.FieldOption(id=o["id"], label=o["label"], colour=o["colour"])
                for o in options.get(f.id, [])
            ],
        )
        for f in found
    ]


def library_for(conn: sqlite3.Connection, me: User) -> list[schemas.CustomField]:
    """The fields in the caller's library, by name."""
    return listed(conn, library.library(conn, me.id))


def columns_for(conn: sqlite3.Connection, me: User, project_id: int) -> list[schemas.CustomField]:
    """A project's fields in column order; 404 for a project the caller can't see."""
    project_or_404(conn, me, project_id)
    return listed(conn, library.columns(conn, project_id))


def add_field_to_project(
    db: Database, me: User, who: Actor, project_id: int, field_id: int
) -> None:
    """Show a field from the caller's library as the project's last column (its editors
    only). A field the project already shows changes nothing and logs nothing."""
    project_or_404(db.read, me, project_id)
    with db.write() as conn:
        editing.require(conn, me, project_id, Action.PROJECT, COLUMNS)
        if not library.usable(conn, me.id, field_id):
            raise NotFoundException()
        show_field(conn, who, project_id, field_id)


def create_field(db: Database, me: User, who: Actor, new: schemas.NewField) -> int:
    """Make a field on a project (its editors only) and show it as the last column; its id."""
    project_or_404(db.read, me, new.project_id)
    with db.write() as conn:
        editing.require(conn, me, new.project_id, Action.PROJECT, COLUMNS)
        name, settings, options = _clean(new)
        named = _folded(name)
        for existing in library.library(conn, me.id):
            if _folded(existing.name) == named:
                raise Taken(existing)
        return make_field(
            conn,
            who,
            new.project_id,
            name=name,
            kind=new.type,
            settings=settings,
            options=options,
            created_by=me.id,
        )


def _clean(new: schemas.NewField) -> tuple[str, dict, list[tuple[str, str]]]:
    """A new field's name, settings and `(label, colour)` options, or the reason not."""
    if new.type not in library.TYPES:  # read at run time, so a new type joins by itself
        *most, last = library.TYPES
        raise Invalid(f"Pick a kind of field: {', '.join(most)} or {last}.")
    name = library.clean_name(new.name)
    number = new.type == "number"
    if new.precision is not None and not number:
        raise Invalid("Only a number has decimal places.")
    if new.unit is not None and not number:
        raise Invalid("Only a number has a unit.")
    given = {"precision": "" if new.precision is None else str(new.precision)}
    settings = library.clean_settings(new.type, {**given, "unit": new.unit or ""})
    if new.options and new.type not in library.SELECTS:
        raise Invalid("Only a select has options.")
    if len(new.options) > library.OPTIONS_MAX:
        raise Invalid(f"A field holds up to {library.OPTIONS_MAX} options.")
    options: list[tuple[str, str]] = []
    seen: set[str] = set()
    for i, item in enumerate(new.options):
        given_label, colour = (item, None) if isinstance(item, str) else (item.label, item.colour)
        try:
            label = library.clean_name(given_label, "An option")
        except Invalid as error:
            raise Invalid(f"options[{i}]: {error}") from None
        if _folded(label) in seen:
            raise Invalid(f'options[{i}]: "{label}" is already an option.')
        if colour is not None and colour not in COLOURS:
            raise Invalid(f"options[{i}]: Pick a colour: {', '.join(COLOURS)}.")
        seen.add(_folded(label))
        options.append((label, colour or COLOURS[i % len(COLOURS)]))
    return name, settings, options


def _folded(text: str) -> str:
    return " ".join(text.split()).casefold()


def one(conn: sqlite3.Connection, field_id: int) -> schemas.CustomField:
    """One field as the lists show it."""
    return listed(conn, [library.get(conn, field_id)])[0]


# The routes -----------------------------------------------------------------------------


@post("/fields")
def new_field(request: Request, db: DB, data: JSONBody[schemas.NewField]) -> schemas.CustomField:
    field_id = create_field(db, request.user, actor(request), data)
    return one(db.read, field_id)


@get("/fields")
def all_fields(request: Request, db: DB) -> list[schemas.CustomField]:
    return library_for(db.read, request.user)


@get("/projects/{project_id:int}/fields")
def project_fields(
    request: Request, db: DB, project_id: FromPath[int]
) -> list[schemas.CustomField]:
    return columns_for(db.read, request.user, project_id)


@post("/projects/{project_id:int}/fields")
def add_project_field(
    request: Request, db: DB, project_id: FromPath[int], data: JSONBody[schemas.NewColumn]
) -> list[schemas.CustomField]:
    add_field_to_project(db, request.user, actor(request), project_id, data.field_id)
    return columns_for(db.read, request.user, project_id)


ROUTES = [all_fields, new_field, project_fields, add_project_field]
