"""The web app: `create_app()` builds the Litestar application.

Startup opens the database, applies migrations and starts the backup scheduler; shutdown
stops the scheduler and closes the database. Routes live in `cairn.web.routes`, one module
per area, and templates in `templates/`, one partial per component.
"""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from litestar import Litestar
from litestar.datastructures import State
from litestar.di import Provide
from litestar.plugins.jinja import JinjaTemplateEngine
from litestar.static_files import create_static_files_router
from litestar.template.config import TemplateConfig
from litestar_htmx import HTMXPlugin

from cairn import __version__
from cairn.backup import Scheduler
from cairn.config import Settings, settings
from cairn.db import Database
from cairn.db.migrate import migrate
from cairn.web import filters
from cairn.web.routes import ROUTES

log = logging.getLogger(__name__)

HERE = Path(__file__).parent


def create_app(config: Settings | None = None) -> Litestar:
    config = config or settings()
    db = Database(config.database)

    @asynccontextmanager
    async def lifespan(app: Litestar) -> AsyncIterator[None]:
        db.open()
        migrate(db, config.backups)
        scheduler = Scheduler(
            db, config.backups, interval=config.backup_interval, keep=config.backup_keep
        )
        scheduler.start()
        log.info("cairn %s serving %s", __version__, config.database)
        try:
            yield
        finally:
            scheduler.stop()
            db.close()

    def configure_jinja(engine: JinjaTemplateEngine) -> None:
        env = engine.engine
        env.globals.update(version=__version__, development=config.development)
        env.filters.update(filters.FILTERS)
        env.trim_blocks = True
        env.lstrip_blocks = True

    templates = TemplateConfig(
        directory=HERE / "templates",
        engine=JinjaTemplateEngine,
        engine_callback=configure_jinja,
    )

    return Litestar(
        route_handlers=[
            *ROUTES,
            create_static_files_router(path="/static", directories=[HERE / "static"]),
        ],
        dependencies={
            "db": Provide(lambda: db, sync_to_thread=False),
            "config": Provide(lambda: config, sync_to_thread=False),
        },
        template_config=templates,
        plugins=[HTMXPlugin()],
        lifespan=[lifespan],
        state=State({"db": db, "config": config}),
        debug=config.development,
    )
