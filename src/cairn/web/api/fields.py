"""The API's custom fields (B11): list the fields in the caller's library, list a project's
fields in column order, and show a library field as a project's last column.

Each is a small function that its route goes through and that the MCP's tools
(`cairn.web.mcp`) call too, as in `cairn.web.api.write`. Seeing is visibility's: a project
the caller can't see, and a field outside their library (`fields.usable`: one they made, or
one a project they can see shows), answer 404 like one that doesn't exist. A project's columns
are its editors' (B19), asked inside the write before the field is looked up, so someone who
may not edit the project learns nothing about the field id they sent. The write itself is the
"+" dialog's (`cairn.web.routes.fields.show_field`), so a column added here is logged in the
project's history as one added there is, marked as made through the API.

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
from cairn.db.users import User
from cairn.web.api import schemas
from cairn.web.http import DB, FromPath, actor, get, post
from cairn.web.routes.fields import COLUMNS, show_field
from cairn.web.routes.projects import project_or_404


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


# The routes -----------------------------------------------------------------------------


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


ROUTES = [all_fields, project_fields, add_project_field]
