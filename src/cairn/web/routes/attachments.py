"""Attachments (B22): a task's or a project's files and links, their viewers, and the bytes.

Seeing an attachment is seeing its task or project (`cairn.db.visibility`): anything else is a
404, the file too. Adding, renaming and trashing ask B19's rule (`cairn.db.editing`): a task's
by whoever may change its content (`Action.TASK`), a project's by its editors
(`Action.PROJECT`). Every change is an activity row, in `cairn.db.attachments`.

**Uploads stream.** The upload handlers are async and parse the multipart body themselves as
it arrives (`receive_form`), so the rule is asked before a byte of the body is read, the file
goes straight to `files/.partial/` while it is hashed and counted, and the size cap
(`CAIRN_MAX_UPLOAD`) stops it mid-stream: nothing past the cap is read, nothing is kept. A
declared `Content-Length` past the cap is refused before reading at all. Their routes sit in
a router whose `request_max_body_size` is the cap plus room for the form around the file
(`upload_router`), which bounds anything else that would read the body.

**Serving** (`file_response`): from the store, after the visibility check, with
`X-Content-Type-Options: nosniff`, the type Cairn detected (never the browser's), `inline`
only for a detected PDF or raster image (and never with `?download=1`), `attachment` for
everything else, HTML and SVG above all; the name in `Content-Disposition` is made safe
(`files.disposition`); and `Cache-Control: private, no-store`, which the service worker leaves
alone too (it never handles `/a/`).
"""

from __future__ import annotations

import csv
import sqlite3
from collections.abc import Iterator
from dataclasses import dataclass
from functools import partial
from pathlib import Path, PurePosixPath, PureWindowsPath
from typing import Any

import anyio
import litestar
from litestar import Request, Response, Router
from litestar.exceptions import ClientException, NotFoundException
from litestar.exceptions.http_exceptions import RequestEntityTooLarge
from litestar.response import Stream, Template
from markupsafe import Markup
from multipart import MultipartSegment, ParserError, ParserLimitReached, PushMultipartParser
from pygments import highlight
from pygments.formatters import HtmlFormatter
from pygments.lexers import (
    HtmlLexer,
    MarkdownLexer,
    TextLexer,
    XmlLexer,
    get_lexer_for_filename,
)
from pygments.util import ClassNotFound

from cairn import files
from cairn.db import Database, attachments, editing
from cairn.db.activity import Actor
from cairn.db.attachments import Target
from cairn.db.editing import Action
from cairn.db.users import User
from cairn.files import Store
from cairn.web.attached import Item, item, section_context
from cairn.web.filters import markdown
from cairn.web.http import (
    DB,
    Form,
    FromPath,
    FromQuery,
    actor,
    fragment,
    get,
    is_htmx,
    page,
    post,
    settle,
)
from cairn.web.routes.projects import project_or_404
from cairn.web.routes.tasks import redraw, task_or_404

ENVELOPE = 64 * 1024  # room in an upload's body for the form around the file
FIELD_MAX = 4096  # a text field in an upload form (its name, the pane's hx-vals)
CSV_ROWS = 1000
CSV_COLUMNS = 100
TEXT_MAX = 2 * 2**20  # what the text and Markdown viewers show

WHAT = {"task": "this task's attachments", "project": "its attachments"}


# Who and what -------------------------------------------------------------------------------


def target_or_404(conn: sqlite3.Connection, me: User, target: Target, *, live: bool = False):
    """The task or project an attachment hangs on, if the viewer can see it (`live`: and,
    for the API, it isn't in the trash)."""
    if target.kind == "task":
        task = task_or_404(conn, me, target.id)
        if live and task["deleted_at"] is not None:
            raise NotFoundException()
        return task
    return project_or_404(conn, me, target.id)


def require_attach(conn: sqlite3.Connection, me: User, target: Target) -> None:
    """B19 for attachments: a task's content, or a project's structure."""
    action = Action.TASK if target.kind == "task" else Action.PROJECT
    editing.require(conn, me, target.id, action, WHAT[target.kind])


def attachment_or_404(
    conn: sqlite3.Connection, me: User, attachment_id: int, *, live: bool = False
) -> sqlite3.Row:
    row = attachments.get(conn, attachment_id)
    if row is None:
        raise NotFoundException()
    target_or_404(conn, me, attachments.target_of(row), live=live)
    if live and row["trashed_at"] is not None:
        raise NotFoundException()
    return row


def store_of(request: Request) -> Store:
    return Store(request.app.state.config.files)


def _section(request: Request, conn: sqlite3.Connection, target: Target) -> dict[str, Any]:
    """What the attachments list shows for a task or a project, its rights settled: a task's
    content or a project's structure, as `require_attach` asks."""
    settle(request, **{target.kind: [target.id]})
    return section_context(conn, target)


def _answer(request: Request, conn: sqlite3.Connection, target: Target) -> Template | Response:
    """After a change: a task's is a change to the task, answered with the page redrawn (its
    row's paperclip count, its pane's list and history); a project's, the list it came from and
    its header's paperclip out of band."""
    if target.kind == "task":
        return redraw(request, conn)
    context = _section(request, conn, target)
    return fragment("attachments/changed.html", **context, oob_clip=attachments.count(conn, target))


# Uploads: streamed, capped, hashed ------------------------------------------------------------


class Refused(Exception):
    """An upload the server won't take: its status and the reason, for a page or the API."""

    def __init__(self, status: int, message: str) -> None:
        super().__init__(message)
        self.status = status
        self.message = message


@dataclass
class Upload:
    fields: dict[str, str]
    received: files.Received
    filename: str


def basename(filename: str) -> str:
    """The last part of a file name as sent (old browsers sent whole paths; so may a client
    of the MCP's `upload_file`)."""
    return PureWindowsPath(PurePosixPath(filename).name).name


def too_large(cap: int) -> Refused:
    size = f"{cap // 2**20} MB" if cap >= 2**20 else f"{max(1, cap // 2**10)} KB"
    return Refused(413, f"Files stop at {size}.")


async def receive_form(request: Request, store: Store, cap: int) -> Upload:
    """Read a multipart upload as it arrives: one file (the `file` field) into the store,
    the few text fields beside it into memory. Raises `Refused` for anything else: no file,
    two files, a malformed body, or more than `cap` bytes of file (stopping right there)."""
    content_type, options = request.content_type
    if content_type != "multipart/form-data" or not options.get("boundary"):
        raise Refused(400, "Send the file as multipart/form-data, in a field named file.")
    length = request.content_length
    if length is not None and length > cap + ENVELOPE:
        raise too_large(cap)
    fields: dict[str, str] = {}
    incoming: files.Incoming | None = None
    upload: Upload | None = None
    segment: MultipartSegment | None = None
    text = bytearray()
    try:
        with PushMultipartParser(
            options["boundary"].encode(), max_segment_count=32, max_header_size=4096
        ) as parser:
            async for chunk in request.stream():
                for event in parser.parse(chunk):
                    if isinstance(event, MultipartSegment):
                        segment, text = event, bytearray()
                        if event.filename is not None:
                            if event.name != "file" or incoming or upload:
                                raise Refused(400, "One file at a time, in a field named file.")
                            incoming = store.incoming(cap)
                    elif event:
                        if incoming is not None:
                            incoming.write(event)
                        else:
                            text += event
                            if len(text) > FIELD_MAX:
                                raise Refused(400, "A form field is too long.")
                    elif segment is not None:
                        if incoming is not None:
                            received = incoming.finish()
                            incoming = None
                            upload = Upload(fields, received, basename(segment.filename or ""))
                        else:
                            fields[segment.name] = text.decode(
                                segment.charset or "utf-8", "replace"
                            )
                        segment = None
                if parser.closed:
                    break
    except BaseException as error:
        if upload is not None:  # a whole file, then something wrong after it
            store.drop(upload.received)
        if isinstance(error, files.TooLarge | RequestEntityTooLarge):
            raise too_large(cap) from None
        if isinstance(error, ParserError | ParserLimitReached | ClientException):
            raise Refused(400, "That upload was cut short or malformed.") from None
        raise
    finally:
        if incoming is not None:
            incoming.abort()
    if upload is None:
        raise Refused(400, "Choose a file to attach.")
    if not upload.filename and upload.received.bytes == 0:
        store.drop(upload.received)
        raise Refused(400, "Choose a file to attach.")
    return upload


async def upload(request: Request, target: Target, *, live: bool = False) -> tuple[int, Upload]:
    """The whole upload: the rule first (before the body is read), then the stream, then the
    rows. Returns the new attachment's id and what was sent."""
    db = request.app.state.db
    config = request.app.state.config
    me = request.user

    def allowed() -> None:
        target_or_404(db.read, me, target, live=live)
        require_attach(db.read, me, target)

    await anyio.to_thread.run_sync(allowed)
    store = Store(config.files)
    sent = await receive_form(request, store, config.max_upload)
    name = attachments.clean_name(sent.fields.get("name"), sent.filename or "Untitled")
    attachment_id = await anyio.to_thread.run_sync(
        attach_file, db, store, me, actor(request), target, sent.received, name
    )
    return attachment_id, sent


def attach_file(
    db: Database,
    store: Store,
    me: User,
    who: Actor,
    target: Target,
    received: files.Received,
    name: str,
) -> int:
    """An upload once its bytes are in the store's partials, however they came (a multipart
    stream, or the MCP's decoded argument): the rule asked again and the rows made, and the
    partial dropped whatever happens. Returns the new attachment's id. Runs in a worker thread.
    """
    try:
        # The file goes into place (written, fsync'd, renamed) before the write lock; only the
        # rows are made inside it. A crash between leaves an unreferenced blob for upkeep.
        store.keep(received)
        with db.write() as conn:
            require_attach(conn, me, target)
            made = attachments.add_file(conn, who, target, received, name)
            if not store.has(received.sha256):
                # Upkeep removed the stored copy of these bytes since `keep`: put ours back.
                if not received.partial.exists():
                    raise Refused(503, "That upload crossed a clean-up. Try it again.")
                store.keep(received)
            return made
    finally:
        store.drop(received)  # the copy of bytes already stored, if one is left


def _refusal(error: Refused) -> Response:
    """For htmx: plain text, which the page shows in its toast."""
    return Response(error.message, status_code=error.status, media_type="text/plain")


async def _page_upload(request: Request, target: Target) -> Template | Response:
    # The page's own uploads carry the CSRF token in its header (htmx). A form that carried it
    # in a field instead has had its body read by the CSRF check already: refuse it rather
    # than wait for a body that will never come.
    if not request.headers.get("x-csrftoken"):
        return _refusal(Refused(400, "Upload from the page, which sends its CSRF header."))
    try:
        await upload(request, target)
    except Refused as error:
        return _refusal(error)
    db = request.app.state.db
    return await anyio.to_thread.run_sync(partial(_answer, request, db.read, target))


@litestar.post("/t/{task_id:int}/attachments")
async def upload_to_task(request: Request, task_id: FromPath[int]) -> Template | Response:
    """Attach a file to a task (the pane's *Attach file*, or a file dropped on the pane)."""
    return await _page_upload(request, Target("task", task_id))


@litestar.post("/p/{project_id:int}/attachments")
async def upload_to_project(request: Request, project_id: FromPath[int]) -> Template | Response:
    """Attach a file to a project (its attachments sheet)."""
    return await _page_upload(request, Target("project", project_id))


def upload_router(max_upload: int, *, path: str = "/", handlers=None, **options: Any) -> Router:
    """The upload routes, in a router whose body limit is the cap plus the form around it
    (Litestar's own default, 10 MB, is for everything else)."""
    return Router(
        path=path,
        route_handlers=handlers or UPLOADS,  # defined at the end
        request_max_body_size=max_upload + ENVELOPE,
        **options,
    )


# Links, the lists, rename, trash -------------------------------------------------------------


def _add_link(
    request: Request, db: DB, target: Target, data: dict[str, str]
) -> Template | Response:
    target_or_404(db.read, request.user, target)
    require_attach(db.read, request.user, target)
    try:
        with db.write() as conn:
            attachments.add_link(
                conn, actor(request), target, data.get("url", ""), data.get("name")
            )
    except attachments.Invalid as error:
        return Response(str(error), status_code=400, media_type="text/plain")
    return _answer(request, db.read, target)


@post("/t/{task_id:int}/links")
def link_on_task(
    request: Request, db: DB, task_id: FromPath[int], data: Form
) -> Template | Response:
    """*Add link*: a URL (http or https, never fetched) and an optional name."""
    return _add_link(request, db, Target("task", task_id), data)


@post("/p/{project_id:int}/links")
def link_on_project(
    request: Request, db: DB, project_id: FromPath[int], data: Form
) -> Template | Response:
    return _add_link(request, db, Target("project", project_id), data)


@get("/t/{task_id:int}/attachments")
def task_list(request: Request, db: DB, task_id: FromPath[int]) -> Template:
    target = Target("task", task_id)
    target_or_404(db.read, request.user, target)
    return fragment("components/attachments.html", **_section(request, db.read, target))


@get("/p/{project_id:int}/attachments")
def project_sheet(request: Request, db: DB, project_id: FromPath[int]) -> Template:
    """A project's attachments, as a sheet over the list (the header's paperclip)."""
    target = Target("project", project_id)
    project = target_or_404(db.read, request.user, target)
    return fragment(
        "projects/attachments.html", project=project, **_section(request, db.read, target)
    )


def _change(request: Request, db: DB, attachment_id: int, how) -> Template | Response:
    row = attachment_or_404(db.read, request.user, attachment_id)
    target = attachments.target_of(row)
    require_attach(db.read, request.user, target)
    with db.write() as conn:
        how(conn, actor(request), attachments.get(conn, attachment_id))
    return _answer(request, db.read, target)


@post("/a/{attachment_id:int}/trash")
def trash(request: Request, db: DB, attachment_id: FromPath[int]) -> Template | Response:
    return _change(request, db, attachment_id, attachments.trash)


@post("/a/{attachment_id:int}/restore")
def restore(request: Request, db: DB, attachment_id: FromPath[int]) -> Template | Response:
    return _change(request, db, attachment_id, attachments.restore)


@post("/a/{attachment_id:int}")
def rename(request: Request, db: DB, attachment_id: FromPath[int], data: Form) -> Template:
    """The viewer's name field: a new display name (nothing on disk changes); answered with
    the list it is in, out of band."""
    row = attachment_or_404(db.read, request.user, attachment_id)
    target = attachments.target_of(row)
    require_attach(db.read, request.user, target)
    with db.write() as conn:
        attachments.rename(conn, actor(request), row, data.get("name", ""))
    return fragment("attachments/renamed.html", **_section(request, db.read, target))


# Viewing ----------------------------------------------------------------------------------------


_FORMATTER = HtmlFormatter(cssclass="hl", wrapcode=True)


def highlighted(text: str, name: str, mime: str, *, lexer=None) -> Markup:
    """Text or code as HTML, highlighted by Pygments (everything escaped by it), coloured by
    the stylesheet's tokens (cairn.css → `.hl`), so light and dark both work."""
    if lexer is None:
        if mime == "text/html":
            lexer = HtmlLexer()
        elif mime in ("image/svg+xml", "application/xml"):
            lexer = XmlLexer()
        else:
            try:
                lexer = get_lexer_for_filename(name or "file.txt")
            except ClassNotFound:
                lexer = TextLexer()
    lexer.stripnl = False
    return Markup(highlight(text, lexer, _FORMATTER))


def read_text(path: Path, limit: int = TEXT_MAX) -> tuple[str, bool]:
    """The start of a text file (up to `limit` bytes) and whether there was more."""
    with path.open("rb") as file:
        data = file.read(limit + 1)
    return data[:limit].decode("utf-8", "replace"), len(data) > limit


def table(path: Path, name: str) -> dict[str, Any] | None:
    """A CSV or TSV's first `CSV_ROWS` rows under its header, and how many rows it has;
    None when it doesn't parse as one (the text viewer shows it instead)."""
    delimiter = "\t" if files.extension(name) == "tsv" else ","
    rows: list[list[str]] = []
    total = 0
    try:
        with path.open(encoding="utf-8", errors="replace", newline="") as file:
            for row in csv.reader(file, delimiter=delimiter):
                total += 1
                if len(rows) <= CSV_ROWS:
                    rows.append(row[:CSV_COLUMNS])
    except csv.Error:
        return None
    if not rows:
        return {"header": [], "rows": [], "total": 0, "width": 0}
    width = max(len(r) for r in rows)
    pad = [r + [""] * (width - len(r)) for r in rows]
    return {"header": pad[0], "rows": pad[1:], "total": total - 1, "width": width}


def viewer_context(store: Store, it: Item, row: sqlite3.Row) -> dict[str, Any]:
    context: dict[str, Any] = {"item": it}
    if it.kind != "file":
        return context
    path = store.path(row["sha256"])
    if not path.is_file():
        return context | {"missing": True}
    viewer = it.viewer
    if viewer == "csv":
        found = table(path, it.name)
        if found is None:
            viewer = "text"
        else:
            context["table"] = found
    if viewer in ("text", "markdown"):
        text, cut = read_text(path)
        context["truncated"] = cut
        if viewer == "markdown":
            context["rendered"] = markdown(text)
            context["source"] = highlighted(text, it.name, it.mime, lexer=MarkdownLexer())
        else:
            context["source"] = highlighted(text, it.name, it.mime)
    context["viewer"] = viewer
    return context


@get("/a/{attachment_id:int}")
def view(request: Request, db: DB, attachment_id: FromPath[int]) -> Template:
    """A stored file's viewer, read-only: a sheet over the page (htmx), or a page of its own
    (a direct load, *Open in new tab*)."""
    row = attachment_or_404(db.read, request.user, attachment_id)
    it = item(row)
    # A link opens where it lives; its viewer only names it.
    context = {"item": it} if it.kind == "link" else viewer_context(store_of(request), it, row)
    settle(request, **{it.target.kind: [it.target.id]})
    if is_htmx(request):
        return fragment("attachments/viewer.html", **context)
    return page(request, "attachments/page.html", **context)


def _chunks(path: Path, size: int = 1 << 16) -> Iterator[bytes]:
    with path.open("rb") as file:
        while chunk := file.read(size):
            yield chunk


def file_response(store: Store, row: sqlite3.Row, *, inline: bool) -> Stream:
    """A stored file's bytes, served safely (see the module's docstring)."""
    if row["kind"] != "file":
        raise NotFoundException()
    path = store.path(row["sha256"])
    if not path.is_file():
        raise NotFoundException()
    mime = row["mime"]
    shown = inline and mime in files.INLINE
    headers = {
        "Content-Disposition": files.disposition("inline" if shown else "attachment", row["name"]),
        "Content-Length": str(path.stat().st_size),
        "X-Content-Type-Options": "nosniff",
        "Cache-Control": "private, no-store",
        "Cross-Origin-Resource-Policy": "same-origin",
    }
    if mime != "application/pdf":  # the browser's PDF viewer won't run in a sandbox
        headers["Content-Security-Policy"] = "default-src 'none'; img-src 'self'; sandbox"
    return Stream(_chunks(path), media_type=files.served_type(mime, row["name"]), headers=headers)


@get("/a/{attachment_id:int}/file")
def download(
    request: Request, db: DB, attachment_id: FromPath[int], download: FromQuery[bool] = False
) -> Stream:
    """The bytes: inline for a detected PDF or raster image (the viewers' frame and <img>,
    *Open in new tab*), otherwise, or with `?download=1`, to save."""
    row = attachment_or_404(db.read, request.user, attachment_id)
    return file_response(store_of(request), row, inline=not download)


ROUTES = [
    link_on_task,
    link_on_project,
    trash,
    restore,
    rename,
    view,
    download,
]

# Mounted by `upload_router`, with the upload cap as their body limit. Each list's GET shares
# its path with the upload, so it is mounted there too.
UPLOADS = [task_list, upload_to_task, project_sheet, upload_to_project]
