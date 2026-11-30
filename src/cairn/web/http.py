"""Small helpers every route module uses.

Handlers are plain functions that run in a worker thread (SQLite calls are synchronous),
so the route decorators here are Litestar's with `sync_to_thread=True` already set.

`page()` renders a view whole on a direct load and only its fragment on an htmx request:
view templates start with `{% extends layout %}`, and `layout` is the full app shell or a
bare fragment depending on who asked. Every view therefore has a URL that loads by itself.
"""

from __future__ import annotations

from functools import partial
from typing import Any

import litestar
from litestar import Request
from litestar.di import NamedDependency
from litestar.response import Template

from cairn.config import Settings
from cairn.db import Database

# What a handler can ask for by name.
DB = NamedDependency[Database]
Config = NamedDependency[Settings]

get = partial(litestar.get, sync_to_thread=True)
post = partial(litestar.post, sync_to_thread=True)
put = partial(litestar.put, sync_to_thread=True)
patch = partial(litestar.patch, sync_to_thread=True)
delete = partial(litestar.delete, sync_to_thread=True, status_code=200)

APP_LAYOUT = "layouts/app.html"
BARE_LAYOUT = "layouts/bare.html"
FRAGMENT_LAYOUT = "layouts/fragment.html"


def is_htmx(request: Request) -> bool:
    return request.headers.get("hx-request") == "true" and not request.headers.get(
        "hx-history-restore-request"
    )


def page(
    request: Request, template: str, *, layout: str = APP_LAYOUT, status: int = 200, **context: Any
) -> Template:
    """A view: whole page on a direct load, fragment on an htmx request."""
    context.setdefault("layout", FRAGMENT_LAYOUT if is_htmx(request) else layout)
    return Template(template_name=template, context=context, status_code=status)


def fragment(template: str, *, status: int = 200, **context: Any) -> Template:
    """A component on its own, for htmx swaps (a row, a cell, the pane)."""
    return Template(template_name=template, context=context, status_code=status)
