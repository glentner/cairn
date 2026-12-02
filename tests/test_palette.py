"""The search palette's answer, `GET /palette`: the search's results as a fragment, marked.

The world is the search's own (`tests.test_search.build`), with passwords so its people can
sign in, plus a kind with pages to spare and a title holding markup. What the palette shows is
compared with `search_for` for the same person and text, never with a list of its own.
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from html.parser import HTMLParser
from types import SimpleNamespace
from urllib.parse import urlencode

import pytest
from litestar.testing import TestClient

from cairn.db import search as index
from cairn.db import users
from cairn.web.api.search import GROUPS, search_for
from cairn.web.routes.palette import PAGE, mark
from tests.conftest import Browser, index_in_step, make_settings
from tests.test_projects import HTMX, sign_in
from tests.test_row_html import HASHED
from tests.test_search import build, task

REGIONS = ("palette__title", "palette__excerpt", "palette__meta")


@pytest.fixture(scope="module")
def pal(tmp_path_factory) -> Iterator[SimpleNamespace]:
    """The search's world, Ada and Bo signed in, and `pal.get("bo", q=…)` for the fragment."""
    from cairn.web import create_app

    settings = make_settings(tmp_path_factory.mktemp("palette") / "data")
    with TestClient(app=create_app(settings), base_url="http://127.0.0.1:8000") as client:
        db = client.app.state.db
        w = build(db)
        with db.write() as conn:
            conn.execute("UPDATE user SET password_hash = ?", (HASHED,))
            w.kites = [task(conn, w.ada, w.public, f"Kite {n}") for n in range(45)]
            w.markup = task(conn, w.ada, w.public, "<b>bold</b> **strong** &amp; kestrel")
        index_in_step(db)
        browser, cookies = Browser(client), {}
        for who in ("ada", "bo"):
            sign_in(browser, who)
            cookies[who] = dict(client.cookies)

        def get(who: str | None, **params: str):
            client.cookies.clear()
            client.cookies.update(cookies.get(who, {}))
            return client.get("/palette?" + urlencode(params), headers=HTMX)

        w.client, w.db, w.get = client, db, get
        w.user = lambda who: users.get(db.read, getattr(w, who))
        yield w
        index_in_step(db)


def fragment(pal, who: str, q: str, **more: str) -> str:
    answer = pal.get(who, q=q, **more)
    assert answer.status_code == 200, answer.text
    return answer.text


def groups(html: str) -> list[tuple[str, list[tuple[str, str]]]]:
    """Each group's kind, and its results' option ids and links, in the order shown."""
    shown = []
    for part in html.split('role="group"')[1:]:
        kind = re.search(r'aria-labelledby="palette-g-(\w+)"', part)[1]
        shown.append(
            (kind, re.findall(r'role="option" id="(palette-\w+-\d+)" href="([^"]*)"', part))
        )
    return shown


def expected(pal, who: str, q: str) -> list[tuple[str, list[tuple[str, str]]]]:
    found = search_for(pal.db.read, pal.user(who), q)
    return [
        (kind, [(f"palette-{kind}-{hit.id}", hit.url) for hit in got.results])
        for kind, name in GROUPS.items()
        if (got := getattr(found, name)).results
    ]


def option(html: str, kind: str, id: int) -> str:
    """One option's markup, to the next option or the end."""
    return re.split(
        r'(?=<a class="palette__item"|<div class="palette__item)',
        html.split(f'id="palette-{kind}-{id}"', 1)[1],
    )[0]


class Read(HTMLParser):
    """The markup as a browser reads it: each title's, excerpt's and meta's text, every `mark`
    element's text with the region it is in, and the other elements found inside them."""

    def __init__(self, html: str) -> None:
        super().__init__(convert_charrefs=True)
        self.spans: list[list[str]] = []
        self.marks: list[list[str]] = []
        self.inner: set[str] = set()
        self._depth, self._mark = 0, None
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        if self._depth:
            self.inner.add(tag)
            self._depth += tag == "span"
            if tag == "mark":
                self._mark = [self.spans[-1][0], ""]
                self.marks.append(self._mark)
        elif tag == "span" and dict(attrs).get("class") in REGIONS:
            self._depth = 1
            self.spans.append([dict(attrs)["class"], ""])

    def handle_endtag(self, tag):
        if tag == "mark":
            self._mark = None
        elif tag == "span" and self._depth:
            self._depth -= 1

    def handle_data(self, data):
        if self._depth:
            self.spans[-1][1] += data
        if self._mark:
            self._mark[1] += data

    def text(self, region: str) -> list[str]:
        return [text.strip() for name, text in self.spans if name == region]


def marked(q: str, text: str) -> list[str]:
    return re.findall(r"<mark>(.*?)</mark>", str(mark([text], index.words(q))[text]))


# What it shows ------------------------------------------------------------------------------


def test_the_palette_shows_what_the_search_answers(pal):
    texts = ("gamma delta", "kiosk", "a", "example", "echo", "lantern", "zephyr", "e", "kite")
    for who in ("ada", "bo"):
        for q in texts:
            assert groups(fragment(pal, who, q)) == expected(pal, who, q), (who, q)
    assert f"palette-task-{pal.secret}" in fragment(pal, "ada", "zephyr")
    assert f"palette-task-{pal.secret}" not in fragment(pal, "bo", "zephyr")


def test_details_per_kind(pal):
    def meta(who: str, q: str, kind: str, id: int) -> str:
        return Read(option(fragment(pal, who, q), kind, id)).text("palette__meta")[0]

    assert meta("bo", "kiosk plan", "task", pal.kiosk) == "Harbor Festival"
    assert meta("ada", "kiosk plan", "task", pal.kiosk) == "Harbor Festival · Zephyr Orchard"
    assert meta("bo", "finished banner", "task", pal.banner) == "Harbor Festival Done"
    comment = Read(option(fragment(pal, "bo", "wiring"), "comment", pal.wiring))
    assert comment.text("palette__title") == ["Shared kiosk plan"]
    assert comment.text("palette__meta") == ["by Bo Birch"]
    assert meta("ada", "birch", "person", pal.bo) == "bo · bo@example.org"
    assert meta("bo", "birch", "person", pal.bo) == "bo"
    assert meta("bo", "old lantern", "project", pal.old) == "Archived"
    assert meta("ada", "zephyr orchard", "project", pal.private) == "Private"
    assert meta("bo", "harbor festival", "project", pal.public) == ""
    assert meta("bo", "program committee", "team", pal.program) == ""


def test_the_excerpt_shows_only_when_it_differs(pal):
    same = Read(option(fragment(pal, "bo", "budget review"), "task", pal.budget))
    assert same.text("palette__title") == ["Budget review"] and same.text("palette__excerpt") == []
    notes = Read(option(fragment(pal, "bo", "totals"), "task", pal.budget))
    assert notes.text("palette__excerpt") == ["Check the totals twice."]


def test_nothing_found_has_no_groups(pal):
    for q in ("xylophone", "", "   "):
        html = fragment(pal, "bo", q)
        assert re.match(r"<div data-palette [^>]*data-none>", html.strip()), q
        assert 'role="group"' not in html and 'role="option"' not in html


# Marks --------------------------------------------------------------------------------------


def test_marks_follow_the_index_reading():
    assert marked("bud rev", "Budget review") == ["Budget", "review"]
    assert marked("resume", "Résumé notes") == ["Résumé"]
    assert marked("σισ", "Σίσυφος") == []  # noqa: RUF001 (Greek, on purpose)
    assert marked("a.b", "a.b and ab") == ["a.b"]
    assert marked("strasse", "Straße") == []


def test_marks_stop_where_the_search_stops():
    def starts(word: str, found: list[str]) -> bool:
        return any(index.reading(word).startswith(index.reading(f)) for f in found)

    nine = "alpha bravo charlie delta echo foxtrot golf hotel india"
    cases = [
        (nine, nine),
        ("bud b " + "x" * 1030 + " review", "Budget big review"),
        ("a" * 1020 + " bud review", "Budget review"),
        ("alpha " + " " * 1030 + "bravo", "alpha bravo"),
    ]
    for q, text in cases:
        found = index.words(q)
        assert marked(q, text) == [w for w in text.split() if starts(w, found)], q[:20]
    assert "india" not in marked(nine, nine) and "bravo" not in marked(*cases[3])


def test_only_titles_and_excerpts_are_marked(pal):
    for who, q in (("ada", "bo birch"), ("ada", "zephyr"), ("bo", "wiring")):
        read = Read(fragment(pal, who, q))
        assert read.marks, q
        assert {region for region, _ in read.marks} <= {"palette__title", "palette__excerpt"}


def test_text_is_never_markup(pal):
    html = option(fragment(pal, "bo", "kestrel"), "task", pal.markup)
    read = Read(html)
    assert read.text("palette__title") == ["<b>bold</b> **strong** &amp; kestrel"]
    assert [text for _, text in read.marks] == ["kestrel"]
    assert read.inner == {"mark"}


def test_marks_are_elements_not_text(pal):
    html = fragment(pal, "bo", "bud rev")
    assert "<mark>Budget</mark>" in html and "&lt;mark" not in html
    assert [text for _, text in Read(html).marks][:2] == ["Budget", "review"]


# The rest of a kind -------------------------------------------------------------------------


def test_more_ends_a_group_with_more(pal):
    for q in ("gamma", "epsilon", "e", "kite", "a"):
        found = search_for(pal.db.read, pal.user("bo"), q)
        html = fragment(pal, "bo", q)
        for part in html.split('role="group"')[1:]:
            kind = re.search(r'aria-labelledby="palette-g-(\w+)"', part)[1]
            more = getattr(found, GROUPS[kind]).more
            assert (f'id="palette-more-{kind}"' in part) is more, (q, kind)
            if more:  # last, after every result
                assert part.rindex("palette-more") > part.rindex('href="'), (q, kind)


def test_one_kind_pages_with_its_cursor(pal):
    shown, wanted, cursor, pages = [], [], None, []
    while True:
        more = {"cursor": cursor} if cursor else {}
        html = fragment(pal, "bo", "kite", kind="task", **more)
        page = search_for(
            pal.db.read, pal.user("bo"), "kite", kind="task", limit=PAGE, cursor=cursor
        )
        ((kind, options),) = groups(html)
        assert kind == "task" and 'id="palette-more-' not in html
        shown += options
        wanted += [(f"palette-task-{hit.id}", hit.url) for hit in page.results]
        pages.append(len(options))
        cursor = re.search(r'data-next="([^"]+)"', html)
        assert (cursor and cursor[1]) == (page.next or None)
        if not cursor:
            break
        cursor = cursor[1]
    assert shown == wanted and pages == [20, 20, 5]


def test_nothing_found_in_one_kind_has_no_group(pal):
    for q in ("kite", ""):
        html = fragment(pal, "bo", q, kind="person")
        assert "data-none" in html and 'role="group"' not in html and "data-next" not in html


def test_a_stale_page_token_is_a_bare_400(pal):
    first = fragment(pal, "bo", "kite", kind="task")
    cursor = re.search(r'data-next="([^"]+)"', first)[1]
    for args in (
        {"q": "gamma", "kind": "task", "cursor": cursor},
        {"q": "kite", "kind": "project", "cursor": cursor},
        {"q": "kite", "kind": "task", "cursor": "garbage"},
        {"q": "kite", "kind": "dog"},
    ):
        refused = pal.get("bo", **args)
        assert (refused.status_code, refused.content) == (400, b""), args


def test_signed_out_is_401_not_a_redirect(pal):
    answer = pal.get(None, q="kite")
    assert answer.status_code == 401
    assert "data-palette" not in answer.text


def test_the_answer_is_never_cached(pal):
    assert pal.get("bo", q="kite").headers["cache-control"] == "no-store"
    assert pal.get("bo", q="kite", kind="task").headers["cache-control"] == "no-store"


def test_the_api_still_refuses_a_session(pal):
    assert pal.get("ada", q="kite").status_code == 200  # Ada's session is the client's
    assert pal.client.get("/api/v1/search?q=kite").status_code == 401
