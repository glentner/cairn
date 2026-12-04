"""The API's attachments (B22): list a task's or a project's, add a link, upload a file
(multipart, field `file`, optional `name`), read one, download its bytes, rename it, trash it
or bring it back.

The same rules as the pages, through the same functions (`cairn.web.routes.attachments`):
seeing the task or project to see its attachments (else 404; a trashed task is gone here, as
elsewhere in the API), `can_edit` to change them (else 403 naming the rule), an activity row
for every change, marked as made through the API. Uploads stream with the same cap (413 past
it). Downloads are always `attachment`, with the detected type and `nosniff`.
"""

from __future__ import annotations

import base64
import binascii
import sqlite3

import litestar
from litestar import Request, Response
from litestar.params import JSONBody
from litestar.response import Stream
from msgspec import UNSET

from cairn import files
from cairn.config import Settings
from cairn.db import Database, attachments
from cairn.db.activity import Actor
from cairn.db.attachments import Target
from cairn.db.tasks import Invalid
from cairn.db.users import User
from cairn.web.api import schemas
from cairn.web.http import DB, FromPath, actor, delete, get, patch, post
from cairn.web.routes import attachments as pages
from cairn.web.routes.attachments import (
    Refused,
    attachment_or_404,
    require_attach,
    target_or_404,
)


def shape(row: sqlite3.Row) -> schemas.Attachment:
    it = pages.item(row)
    common = {
        "id": it.id,
        "kind": it.kind,
        "name": it.name,
        "type": it.type,
        "task_id": row["task_id"],
        "project_id": row["project_id"],
        "added_by": schemas.Ref(id=row["added_by"], name=row["added_by_name"]),
        "added_at": row["added_at"],
        "trashed": row["trashed_at"] is not None,
    }
    if it.kind == "link":
        provider = schemas.Provider(it.provider.slug, it.provider.label) if it.provider else None
        return schemas.Attachment(**common, url=it.url, provider=provider)
    return schemas.Attachment(
        **common,
        bytes=row["bytes"],
        mime=row["mime"],
        sha256=row["sha256"],
        download=f"/api/v1/attachments/{it.id}/file",
    )


def _list(request: Request, db: DB, target: Target) -> list[schemas.Attachment]:
    return list_of(db.read, request.user, target)


def list_of(conn: sqlite3.Connection, me: User, target: Target) -> list[schemas.Attachment]:
    """The attachments of a live task or a project the caller can see (else 404)."""
    target_or_404(conn, me, target, live=True)
    return [shape(r) for r in attachments.of(conn, target)]


@get("/tasks/{task_id:int}/attachments")
def task_attachments(request: Request, db: DB, task_id: FromPath[int]) -> list[schemas.Attachment]:
    return _list(request, db, Target("task", task_id))


@get("/projects/{project_id:int}/attachments")
def project_attachments(
    request: Request, db: DB, project_id: FromPath[int]
) -> list[schemas.Attachment]:
    return _list(request, db, Target("project", project_id))


def _link(request: Request, db: DB, target: Target, body: schemas.NewLink) -> schemas.Attachment:
    return link_on(db, request.user, actor(request), target, body)


def link_on(
    db: Database, me: User, who: Actor, target: Target, body: schemas.NewLink
) -> schemas.Attachment:
    """Attach a link to a live task or a project the caller may change. Never fetched."""
    target_or_404(db.read, me, target, live=True)
    with db.write() as conn:
        require_attach(conn, me, target)
        try:
            attachment_id = attachments.add_link(conn, who, target, body.url, body.name)
        except attachments.Invalid as error:
            raise Invalid(str(error)) from None
    return shape(attachments.get(db.read, attachment_id))


@post("/tasks/{task_id:int}/links")
def link_on_task(
    request: Request, db: DB, task_id: FromPath[int], data: JSONBody[schemas.NewLink]
) -> schemas.Attachment:
    """Attach a link: `{url, name?}`. Cairn never fetches it."""
    return _link(request, db, Target("task", task_id), data)


@post("/projects/{project_id:int}/links")
def link_on_project(
    request: Request, db: DB, project_id: FromPath[int], data: JSONBody[schemas.NewLink]
) -> schemas.Attachment:
    return _link(request, db, Target("project", project_id), data)


def file_on(
    db: Database,
    config: Settings,
    me: User,
    who: Actor,
    target: Target,
    name: str,
    *,
    content_base64: str | None = None,
    text: str | None = None,
) -> schemas.Attachment:
    """A file whose bytes come whole in one request (the MCP's `upload_file`), on a live task
    or a project the caller may change: the rule before the content is touched, the cap before
    any of it is written, then the upload's own tail (`attach_file`), so it is stored, typed
    and logged exactly as the same bytes and name sent as multipart."""
    target_or_404(db.read, me, target, live=True)
    require_attach(db.read, me, target)
    if text is not None:
        data = text.encode("utf-8")
    else:
        try:
            data = base64.b64decode("".join((content_base64 or "").split()), validate=True)
        except binascii.Error:
            raise Invalid("content_base64 isn't valid base64.") from None
    if len(data) > config.max_upload:
        raise pages.too_large(config.max_upload)
    store = files.Store(config.files)
    incoming = store.incoming(config.max_upload)
    try:
        incoming.write(data)
        received = incoming.finish()
    except BaseException:
        incoming.abort()
        raise
    clean = attachments.clean_name(pages.basename(name), "Untitled")  # as a multipart file name
    attachment_id = pages.attach_file(db, store, me, who, target, received, clean)
    return shape(attachments.get(db.read, attachment_id))


async def _upload(request: Request, target: Target) -> Response:
    try:
        attachment_id, _ = await pages.upload(request, target, live=True)
    except Refused as error:
        return Response({"error": error.message}, status_code=error.status)
    db = request.app.state.db
    row = attachments.get(db.read, attachment_id)
    return Response(shape(row), status_code=201)


@litestar.post("/tasks/{task_id:int}/attachments")
async def upload_to_task(request: Request, task_id: FromPath[int]) -> Response:
    """Upload a file: multipart/form-data, the file in `file`, an optional `name`."""
    return await _upload(request, Target("task", task_id))


@litestar.post("/projects/{project_id:int}/attachments")
async def upload_to_project(request: Request, project_id: FromPath[int]) -> Response:
    return await _upload(request, Target("project", project_id))


@get("/attachments/{attachment_id:int}")
def one(request: Request, db: DB, attachment_id: FromPath[int]) -> schemas.Attachment:
    return shape(attachment_or_404(db.read, request.user, attachment_id))


def _visible(request: Request, db: DB, attachment_id: int) -> sqlite3.Row:
    row = attachment_or_404(db.read, request.user, attachment_id)
    target_or_404(db.read, request.user, attachments.target_of(row), live=True)
    return row


@get("/attachments/{attachment_id:int}/file")
def download(request: Request, db: DB, attachment_id: FromPath[int]) -> Stream:
    """A stored file's bytes, to save."""
    row = _visible(request, db, attachment_id)
    return pages.file_response(files.Store(request.app.state.config.files), row, inline=False)


@patch("/attachments/{attachment_id:int}")
def change(
    request: Request,
    db: DB,
    attachment_id: FromPath[int],
    data: JSONBody[schemas.AttachmentChanges],
) -> schemas.Attachment:
    """Rename it (`name`), or trash it or bring it back (`trashed`)."""
    _visible(request, db, attachment_id)
    who = actor(request)
    with db.write() as conn:
        row = attachments.get(conn, attachment_id)
        require_attach(conn, request.user, attachments.target_of(row))
        if data.name is not UNSET:
            attachments.rename(conn, who, row, data.name)
        if data.trashed is not UNSET:
            row = attachments.get(conn, attachment_id)
            (attachments.trash if data.trashed else attachments.restore)(conn, who, row)
    return shape(attachments.get(db.read, attachment_id))


@delete("/attachments/{attachment_id:int}")
def trash(request: Request, db: DB, attachment_id: FromPath[int]) -> schemas.Attachment:
    """Move it to the trash (soft: `PATCH {"trashed": false}` brings it back)."""
    _visible(request, db, attachment_id)
    with db.write() as conn:
        row = attachments.get(conn, attachment_id)
        require_attach(conn, request.user, attachments.target_of(row))
        attachments.trash(conn, actor(request), row)
    return shape(attachments.get(db.read, attachment_id))


ROUTES = [
    link_on_task,
    link_on_project,
    one,
    download,
    change,
    trash,
]

# Mounted apart (`cairn.web.api.uploads`), with the upload cap as their body limit; each
# list's GET shares its path with the upload.
UPLOADS = [task_attachments, upload_to_task, project_attachments, upload_to_project]
