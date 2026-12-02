"""The search palette's answer: what the search finds for the signed-in person, as the fragment
`static/js/palette.js` shows.

`GET /palette?q=…` is the grouped answer, up to five of each kind; with `kind=` it is one kind,
`PAGE` at a time, `cursor=` taking the next page. It calls the same `search_for` as
`/api/v1/search` and the MCP tool, so it can never show more than they would, and adds nothing
of its own but the marks: each title and excerpt with the words a searched word starts in
`<mark>`, found by FTS5's own `highlight()` with the index's tokenizer and the search's own
MATCH, so a word is marked exactly where the search would match it. A page token that doesn't
fit is a bare 400, which the palette swallows; the answer is never cached.
"""

from __future__ import annotations

import sqlite3
import threading
from collections.abc import Iterable
from functools import cache

from litestar import Request, Response
from litestar.datastructures import CacheControlHeader
from litestar.response import Template
from markupsafe import Markup, escape

from cairn.db import connect
from cairn.db import search as index
from cairn.db.tasks import Invalid
from cairn.web.api.schemas import Page
from cairn.web.api.search import GROUPS, search_for
from cairn.web.http import DB, FromQuery, fragment, get

PAGE = 20  # one kind's results a page
HEADINGS = {"task": "Tasks", "project": "Projects", "person": "People", "team": "Teams"}
HEADINGS["comment"] = "Comments"

_SENTINELS = str.maketrans("\x00\x01\x02", "   ")  # separators to the tokenizer, as a space is


@cache
def _marker() -> tuple[sqlite3.Connection, threading.Lock]:
    """A private in-memory table with the index's tokenizer, and the lock that shares it."""
    conn = connect(":memory:")
    conn.execute(f"CREATE VIRTUAL TABLE marked USING fts5(text, tokenize = '{index.TOKENIZER}')")
    return conn, threading.Lock()


def mark(texts: Iterable[str], found: list[str]) -> dict[str, Markup]:
    """Each text, escaped, with every word one of `found` starts in `<mark>`. The text is
    escaped before the marks go in, so HTML or Markdown in it shows as its characters."""
    texts = list(dict.fromkeys(texts))
    shown = {text: escape(text) for text in texts}
    if not found or not texts:
        return shown
    conn, lock = _marker()
    with lock:
        try:
            conn.executemany(
                "INSERT INTO marked (rowid, text) VALUES (?, ?)",
                [(i, text.translate(_SENTINELS)) for i, text in enumerate(texts)],
            )
            rows = conn.execute(
                "SELECT rowid, highlight(marked, 0, char(1), char(2)) FROM marked"
                " WHERE marked MATCH ?",
                (index.some(found),),
            ).fetchall()
        except sqlite3.Error:  # the search ran this MATCH already; unmarked, never refused
            rows = []
        finally:
            conn.execute("DELETE FROM marked")
    for i, highlighted in rows:
        html = str(escape(highlighted)).replace("\x01", "<mark>").replace("\x02", "</mark>")
        shown[texts[i]] = Markup(html)
    return shown


@get("/palette", cache_control=CacheControlHeader(no_store=True))
def palette(
    request: Request,
    db: DB,
    q: FromQuery[str | None] = None,
    kind: FromQuery[str | None] = None,
    cursor: FromQuery[str | None] = None,
) -> Template | Response:
    """The search's answer for `q`, grouped, or one kind a page at a time."""
    try:
        found = search_for(
            db.read, request.user, q, kind=kind, limit=PAGE if kind else None, cursor=cursor
        )
    except Invalid:
        return Response(b"", status_code=400)
    if isinstance(found, Page):
        groups = [(kind, found.results, False)] if found.results else []
    else:
        groups = [
            (each, got.results, got.more)
            for each, name in GROUPS.items()
            if (got := getattr(found, name)).results
        ]
    texts = [text for _, hits, _ in groups for hit in hits for text in (hit.title, hit.excerpt)]
    return fragment(
        "palette/results.html",
        q=q or "",
        kind=kind or "",
        next=found.next if isinstance(found, Page) else None,
        groups=groups,
        headings=HEADINGS,
        marked=mark(texts, index.words(q)),
    )


ROUTES = [palette]
