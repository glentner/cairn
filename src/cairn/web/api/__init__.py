"""The JSON API under `/api/v1`, for programs (first, an MCP client) rather than browsers.

A program mints a bearer token from an API key (`token`), then sends it as
`Authorization: Bearer …` on every other route. Browser session cookies don't work here and
API tokens don't work on pages (`cairn.auth.sessions`); CSRF doesn't apply under `/api/`.

Bodies both ways are msgspec Structs (`schemas`), shaped from rows in one place (`shape`).
Reads are in `read`, writes in `write`, custom fields (the library, a project's columns) in
`fields`, and the search over everything the caller can see in `search`. Errors are JSON,
`{"error": "…"}`: 400 for a body or a change that can't be taken, 401 for no valid token, 403
for a change the caller may not make (B19's rule, in words), 404 for anything missing or
invisible, 409 for a new field whose name is already in the caller's library (with that
field's `field_id`).
"""

from __future__ import annotations

from litestar import Request, Response, Router
from litestar.exceptions import ClientException

from cairn.db.tasks import Invalid
from cairn.web.api import attachments, fields, read, search, token, write
from cairn.web.routes.attachments import upload_router

PREFIX = "/api/v1"


def refused(request: Request, exc: ClientException) -> Response:
    """A request the API can't take (a malformed body, a bad query value), as plain JSON.

    msgspec names the problem, and Litestar where it is: "team_id: Expected `int | null`, got
    `str`".
    """
    message = exc.detail
    if isinstance(exc.extra, list) and exc.extra and isinstance(exc.extra[0], dict):
        problem = exc.extra[0]
        message = problem.get("message") or message
        if "RFC3339 encoded date" in message:
            message = "Dates are YYYY-MM-DD."
        if problem.get("key") not in (None, "", "data"):  # "data": the body as a whole
            message = f"{problem['key']}: {message}"
    return Response({"error": message}, status_code=exc.status_code)


def invalid(request: Request, exc: Invalid) -> Response:
    """A change that can't be stored; the message says why."""
    return Response({"error": str(exc)}, status_code=400)


def taken(request: Request, exc: fields.Taken) -> Response:
    """A new field's name already in the library: the field to add instead, by id."""
    return Response({"error": str(exc), "field_id": exc.field_id}, status_code=409)


# Litestar picks a handler by walking the exception's classes, so `Taken`'s wins over the
# `Invalid` it is.
EXCEPTIONS = {ClientException: refused, Invalid: invalid, fields.Taken: taken}

router = Router(
    path=PREFIX,
    route_handlers=[
        *token.ROUTES,
        *read.ROUTES,
        *write.ROUTES,
        *attachments.ROUTES,
        *fields.ROUTES,
        *search.ROUTES,
    ],
    exception_handlers=EXCEPTIONS,
)


def uploads(max_upload: int) -> Router:
    """The API's upload routes, with a body limit of the upload cap (B22) and the room
    around it; Litestar's default (10 MB) holds for every other route."""
    return upload_router(
        max_upload, path=PREFIX, handlers=attachments.UPLOADS, exception_handlers=EXCEPTIONS
    )
