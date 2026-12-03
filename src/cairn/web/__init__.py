"""The web app: `create_app()` builds the Litestar application.

Startup opens the database, applies migrations, starts the backup scheduler and the MCP's
session manager; shutdown stops them and closes the database. Routes live in
`cairn.web.routes`, one module per area, and templates in `templates/`, one partial per
component; the JSON API under `/api/v1` is `cairn.web.api`, and the MCP at `/mcp`
(FastMCP, mounted in this app) is `cairn.web.mcp`. A browser session renews itself as it is
used, in one hook on every response (`cairn.auth.sessions.renew_session`). Answers go out
gzipped to a client that accepts it, except an attachment's bytes and the MCP's.
"""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from litestar import Litestar, Request, Response
from litestar.config.compression import CompressionConfig
from litestar.config.csrf import CSRFConfig
from litestar.datastructures import State
from litestar.di import Provide
from litestar.exceptions import (
    MethodNotAllowedException,
    NotAuthorizedException,
    NotFoundException,
    PermissionDeniedException,
)
from litestar.plugins.jinja import JinjaTemplateEngine
from litestar.response import Redirect, Template
from litestar.static_files import create_static_files_router
from litestar.template.config import TemplateConfig
from litestar_htmx import HTMXPlugin

from cairn import __version__
from cairn.auth.sessions import build_auth, renew_session
from cairn.backup import Scheduler
from cairn.config import Settings, settings
from cairn.db import Database
from cairn.db.migrate import migrate
from cairn.web import api, assets, filters, http, mcp
from cairn.web.routes import ROUTES
from cairn.web.routes.attachments import upload_router

log = logging.getLogger(__name__)

HERE = Path(__file__).parent


def create_app(config: Settings | None = None) -> Litestar:
    config = config or settings()
    db = Database(config.database)
    mcp_app = mcp.app()

    @asynccontextmanager
    async def lifespan(app: Litestar) -> AsyncIterator[None]:
        db.open()
        migrate(db, config.backups)
        scheduler = Scheduler(
            db,
            config.backups,
            interval=config.backup_interval,
            keep=config.backup_keep,
            files=config.files,
            bucket=config.bucket,
        )
        scheduler.start()
        log.info("cairn %s serving %s", __version__, config.database)
        try:
            async with mcp_app.router.lifespan_context(mcp_app):
                yield
        finally:
            scheduler.stop()
            db.close()

    def configure_jinja(engine: JinjaTemplateEngine) -> None:
        env = engine.engine
        env.globals.update(
            version=__version__,
            assets=assets,
            development=config.development,
            can_edit=http.can_edit,
            blockers=http.blockers,
            max_upload=config.max_upload,
            site_name=config.site_name,
            icons=assets.icons(config.site_colour),
        )
        env.filters.update(filters.FILTERS)
        env.trim_blocks = True
        env.lstrip_blocks = True

    templates = TemplateConfig(
        directory=HERE / "templates",
        engine=JinjaTemplateEngine,
        engine_callback=configure_jinja,
    )

    auth = build_auth(config)
    csrf = CSRFConfig(
        secret=config.secret,
        cookie_name="cairn_csrf",
        header_name="x-csrftoken",
        cookie_secure=config.secure_cookies,
        cookie_samesite="lax",
        exclude=["^/api/", "^/healthz$", mcp.EXCLUDE],
    )

    return Litestar(
        route_handlers=[
            *ROUTES,
            upload_router(config.max_upload),
            api.router,
            api.uploads(config.max_upload),
            mcp.endpoint(mcp_app),
            create_static_files_router(path="/static", directories=[HERE / "static"]),
        ],
        dependencies={
            "db": Provide(lambda: db, sync_to_thread=False),
            "config": Provide(lambda: config, sync_to_thread=False),
        },
        template_config=templates,
        plugins=[HTMXPlugin()],
        on_app_init=[auth.on_app_init],
        before_send=[renew_session],
        csrf_config=csrf,
        compression_config=CompressionConfig(
            backend="gzip",
            gzip_compress_level=6,
            exclude=[r"^/a/\d+/file$", r"^/api/v1/attachments/\d+/file$", mcp.EXCLUDE],
        ),
        exception_handlers={
            NotAuthorizedException: not_signed_in,
            PermissionDeniedException: not_allowed,
            NotFoundException: not_found,
            OverflowError: too_large,
            MethodNotAllowedException: wrong_method,
        },
        lifespan=[lifespan],
        state=State({"db": db, "config": config}),
        debug=config.development,
    )


def not_signed_in(request: Request, exc: NotAuthorizedException) -> Response:
    """The API answers 401; a page sends the browser to sign in, and comes back after."""
    if request.url.path.startswith("/api/"):
        return Response({"error": "not signed in"}, status_code=401)
    target = "/login" if request.url.path == "/" else f"/login?next={request.url.path}"
    if request.headers.get("hx-request"):
        return Response(None, status_code=401, headers={"HX-Redirect": target})
    return Redirect(target)


def not_allowed(request: Request, exc: PermissionDeniedException) -> Response:
    """A refused change (B19): the API names the rule in JSON; an htmx request gets the same
    sentence as plain text, which the page shows in its toast and changes nothing."""
    if request.url.path.startswith("/api/"):
        return Response({"error": exc.detail}, status_code=403)
    if request.headers.get("hx-request"):
        return Response(exc.detail, status_code=403, media_type="text/plain")
    return Template("errors/forbidden.html", context={"message": exc.detail}, status_code=403)


def not_found(request: Request, exc: NotFoundException) -> Response:
    """Missing and invisible look the same: a private project's URL never confirms it exists."""
    if request.url.path.startswith("/api/"):
        return Response({"error": "not found"}, status_code=404)
    if request.headers.get("hx-request"):
        return Response(None, status_code=404)
    return Template("errors/not_found.html", status_code=404)


def too_large(request: Request, exc: OverflowError) -> Response:
    """An integer a framework parsed (a path or query value, a JSON number) that is too large
    for SQLite to store names nothing, and answers 404 wherever it came from. It answers when
    SQLite refuses to bind it, before any check of the route's own, so it need not match the
    answer that route gives a missing id. Ids read from text never get here (`cairn.ids`). No
    request value reaches date or float arithmetic, so binding is the only way one overflows."""
    return not_found(request, NotFoundException())


def wrong_method(request: Request, exc: MethodNotAllowedException) -> Response:
    """A 405 keeps its `Allow` header; the API says so in its own `{"error": …}` shape."""
    headers = dict(exc.headers or {})
    if request.url.path.startswith("/api/"):
        return Response({"error": "method not allowed"}, status_code=405, headers=headers)
    return Response("Method not allowed", status_code=405, media_type="text/plain", headers=headers)
