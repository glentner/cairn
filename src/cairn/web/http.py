"""Small helpers every route module uses.

Handlers are plain functions that run in a worker thread (SQLite calls are synchronous):
the route decorators here are Litestar's, wrapped by `threaded()`.

`page()` renders a view whole on a direct load and only its fragment on an htmx request:
view templates start with `{% extends layout %}`, and `layout` is the full app shell or a
bare fragment depending on who asked. Every view therefore has a URL that loads by itself.
A full page also gets `nav`, the sidebar's teams and projects, built here once instead of in
every handler; an htmx fragment doesn't need it, since the sidebar stays put.
"""

from __future__ import annotations

import ipaddress
from collections.abc import Callable, Iterable, Mapping
from functools import cache, partial, wraps
from typing import Annotated, Any

import anyio
import litestar
from jinja2 import pass_context
from litestar import Request
from litestar.di import NamedDependency
from litestar.enums import RequestEncodingType
from litestar.params import Body, FromPath, FromQuery
from litestar.response import Template

from cairn.config import Settings
from cairn.db import Database, dependencies, editing, projects, teams
from cairn.db.activity import Actor
from cairn.db.dependencies import Blockers

__all__ = ["FromPath", "FromQuery"]

# What a handler can ask for by name.
DB = NamedDependency[Database]
Config = NamedDependency[Settings]

# A submitted HTML form, as a plain dict of strings.
Form = Annotated[dict[str, str], Body(media_type=RequestEncodingType.URL_ENCODED)]


def threaded(fn: Callable[..., Any]) -> Callable[..., Any]:
    """Run a plain handler in a worker thread, so SQLite and argon2 never block the loop.

    Litestar's own `sync_to_thread=True` wraps a GET handler twice when a POST shares its
    path (2.25.0), so handlers reach Litestar already async, through this.
    """

    @wraps(fn)
    async def handler(*args: Any, **kwargs: Any) -> Any:
        return await anyio.to_thread.run_sync(partial(fn, *args, **kwargs))

    return handler


def _route(decorator: Callable[..., Any], **defaults: Any) -> Callable[..., Any]:
    def route(path: str, **options: Any) -> Callable[[Callable[..., Any]], Any]:
        def register(fn: Callable[..., Any]) -> Any:
            return decorator(path, **defaults, **options)(threaded(fn))

        return register

    return route


get = _route(litestar.get)
post = _route(litestar.post)
put = _route(litestar.put)
patch = _route(litestar.patch)
delete = _route(litestar.delete, status_code=200)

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
    me = context.setdefault("me", request.scope.get("user"))
    context.setdefault("path", request.url.path)
    if context["layout"] == APP_LAYOUT and me is not None:
        context.setdefault("nav", navigation(request.app.state.db, me.id))
    return Template(template_name=template, context=context, status_code=status)


def navigation(db: Database, user_id: int) -> dict[str, list[Any]]:
    """The sidebar's teams (the ones you're on) and projects, split the way it shows them:
    public, then private."""
    rows = projects.sidebar(db.read, user_id)
    return {
        "teams": teams.of_user(db.read, user_id),
        "public": [p for p in rows if p["visibility"] == "public"],
        "private": [p for p in rows if p["visibility"] == "private"],
    }


def fragment(template: str, *, status: int = 200, **context: Any) -> Template:
    """A component on its own, for htmx swaps (a row, a cell, the pane)."""
    return Template(template_name=template, context=context, status_code=status)


def client_ip(request: Request) -> str:
    """The client's address, for rate limits.

    The immediate peer is the client unless it is a trusted proxy (`CAIRN_TRUSTED_PROXIES`:
    addresses or CIDRs, comma-separated, or `*` for any). Only then are forwarded headers
    believed: the header `CAIRN_CLIENT_IP_HEADER` names (`CF-Connecting-IP` behind Cloudflare)
    if it is set and sent, else the nearest `X-Forwarded-For` entry that isn't itself a trusted
    proxy. uvicorn's own rewrite is off (`cairn serve`), so the peer here is the real one.
    Sign-in is also limited per account, so a forged header can't buy unlimited guesses.
    """
    config = request.app.state.config
    peer = request.client.host if request.client else ""
    if not (peer and trusted_proxy(peer, config.trusted_proxies)):
        return peer or "unknown"
    header = config.client_ip_header
    if header and (value := request.headers.get(header, "").strip()):
        return value
    chain = [a.strip() for a in request.headers.get("x-forwarded-for", "").split(",")]
    chain = [a for a in chain if a]
    for address in reversed(chain):
        if not trusted_proxy(address, config.trusted_proxies):
            return address
    return chain[0] if chain else peer


@cache
def _networks(trusted: str) -> tuple[ipaddress.IPv4Network | ipaddress.IPv6Network, ...] | None:
    """`CAIRN_TRUSTED_PROXIES` parsed: None for `*` (anyone), else the networks it lists."""
    items = [item.strip() for item in trusted.split(",") if item.strip()]
    if "*" in items:
        return None
    networks = []
    for item in items:
        try:
            networks.append(ipaddress.ip_network(item, strict=False))
        except ValueError:
            continue  # a host name or a typo trusts nothing
    return tuple(networks)


def trusted_proxy(address: str, trusted: str) -> bool:
    """Whether `address` is one of the trusted proxies `trusted` lists."""
    networks = _networks(trusted)
    if networks is None:
        return True
    try:
        ip = ipaddress.ip_address(address)
    except ValueError:
        return False
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped:
        ip = ip.ipv4_mapped
    return any(ip in network for network in networks)


def checked(form: dict[str, str], name: str) -> bool:
    return form.get(name) in ("on", "true", "1", "yes")


def actor(request: Request) -> Actor:
    """Who is changing something, for the activity log: the signed-in person, and whether
    the change came through `/api/v1`."""
    return Actor(request.user.id, via_api=request.url.path.startswith("/api/"))


class Unsettled(LookupError):
    """A template asked for an answer its handler didn't settle before rendering (`settle`):
    a mistake in the handler, never in the data."""


@pass_context
def can_edit(context: Any, target: int, action: str) -> bool:
    """`cairn.db.editing.can_edit` for templates, its arguments in the same order (the user
    comes from the request): `{% if can_edit(task.id, "task") %}`.

    The interface offers an edit only when the route behind it will take it, so a field the
    viewer can't change renders as plain text. The answer is the one the handler settled
    before rendering (`settle`); this reads it and never the database, and an answer nobody
    settled raises `Unsettled`.
    """
    request = context.get("request")
    user = request.scope.get("user") if request is not None else None
    if user is None:
        return False
    try:
        return request.scope.get(ANSWERS, {})[(action, target)]
    except KeyError:
        raise Unsettled(
            f"can_edit({target!r}, {action!r}) was asked while rendering and never settled:"
            f" settle it in the handler, http.settle(request, {action}=[...])"
        ) from None


def settle(
    request: Request,
    *drawn: Mapping[str, Iterable[int | None]],
    blockers: Iterable[int | None] = (),
    **asked: Iterable[int | None],
) -> None:
    """Answer, before rendering, everything the templates will ask `can_edit` and `blockers`.

    One keyword for each question a template asks: an action (`cairn.db.editing.Action`) and
    the ids its controls are drawn for, `task=[…]`, `project=[…]`, `assign=[…]`,
    `comment_edit=[…]` and so on, and `blockers=[…]`, the tasks whose blocker counts are drawn
    (a row's blocked mark, a tick's question). None ids are skipped. A part drawn inside
    another brings its asks as a mapping of the same keywords (`drawn`: the pane's, inside the
    list around it), so they are settled together. A handler calls it after its write, with
    every id it is about to draw, and the rule answers in one statement for each question
    however long the list, none for an answer the request already has; the templates read the
    answers. They are the rule's own (`cairn.db.editing.can_edit_many`), kept for the request;
    the counts are `cairn.db.dependencies`'.
    """
    user = request.scope.get("user")
    if user is None:
        return
    wanted: dict[str, list[int]] = {}
    for asks in (*drawn, {"blockers": blockers, **asked}):
        for name, targets in asks.items():
            wanted.setdefault(name, []).extend(t for t in targets if t is not None)
    _settle_blockers(request, user.id, wanted.pop("blockers", []))
    answers = request.scope.setdefault(ANSWERS, {})
    conn = request.app.state.db.read
    for name, targets in wanted.items():
        action = editing.Action(name)
        ids = [target for target in dict.fromkeys(targets) if (action.value, target) not in answers]
        if not ids:
            continue
        allowed = editing.can_edit_many(conn, user, ids, action)
        for target in ids:
            answers[(action.value, target)] = target in allowed


# Where a request keeps its answers: `can_edit`'s, and its tasks' blockers.
ANSWERS = "cairn.can_edit"
BLOCKERS = "cairn.blockers"


def _settle_blockers(request: Request, user_id: int, task_ids: list[int]) -> None:
    """The blockers of every task not yet counted, in one statement, an answer for each id
    (none included)."""
    counted = request.scope.setdefault(BLOCKERS, {})
    if ids := [task_id for task_id in dict.fromkeys(task_ids) if task_id not in counted]:
        counted.update(dependencies.blockers(request.app.state.db.read, user_id, ids))


@pass_context
def blockers(context: Any, task_id: int) -> Blockers:
    """A task's blockers as the viewer sees them (`cairn.db.dependencies.blockers`), for
    templates: `{% if blockers(task.id).open %}`. A row's blocked mark and a complete
    control's question both read it. The answer is the one the handler settled
    (`settle(request, blockers=[…])`); one nobody settled raises `Unsettled`."""
    request = context.get("request")
    user = request.scope.get("user") if request is not None else None
    if user is None:
        return Blockers(0, 0)
    try:
        return request.scope.get(BLOCKERS, {})[task_id]
    except KeyError:
        raise Unsettled(
            f"blockers({task_id!r}) was asked while rendering and never settled:"
            " settle it in the handler, http.settle(request, blockers=[...])"
        ) from None
