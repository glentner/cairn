"""Search: what `GET /api/v1/search` finds, for whom, and in what order.

The read-only cases share one world (`found`), built once for the module through the real
writers in `cairn.db`, so the index is filled the way every write fills it. The cases that
change data build their own. Everyone here is made up, at example.org.
"""

from __future__ import annotations

import dataclasses
import json
import time
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace
from urllib.parse import quote

import pytest
from litestar.testing import TestClient

from cairn.db import Database, api_keys, comments, projects, tasks, teams, users
from cairn.db import search as index
from cairn.web.api.search import search_for
from tests.conftest import index_in_step, make_settings
from tests.test_field_tools import Api, Mcp
from tests.test_mcp import Session

GROUPS = ["tasks", "projects", "people", "teams", "comments"]
EMPTY = {group: {"results": [], "more": False} for group in GROUPS}


# The world ---------------------------------------------------------------------------------


def person(conn, username: str, name: str, email: str, *, admin: bool = False) -> int:
    return users.create(
        conn,
        username=username,
        display_name=name,
        email=email,
        password_hash="not a real hash",
        is_admin=admin,
    )


def task(conn, who: int, project: int, title: str, notes: str = "") -> int:
    made = tasks.create(conn, title=title, created_by=who, project_id=project)
    if notes:
        tasks.update(conn, made, {"notes": notes})
    return made


def build(db: Database) -> SimpleNamespace:
    """Ada (an admin), Bo, Di, Augusta (`ada.pembry`) and Zed (disabled); Ada's public
    Harbor Festival and private Zephyr Orchard, Bo's archived Old Lantern; tasks, subtasks and
    comments for every rule search keeps."""
    w = SimpleNamespace()
    with db.write() as conn:
        w.ada = person(conn, "ada", "Ada Ash", "ada.quill@example.org", admin=True)
        w.bo = person(conn, "bo", "Bo Birch", "bo@example.org")
        w.di = person(conn, "di", "Di Dale", "di@example.org")
        w.augusta = person(conn, "ada.pembry", "Augusta Wren", "augusta@example.org")
        w.zed = person(conn, "zed", "Zed Gone", "zed@example.org")
        w.inbox = {who: projects.inbox_of(conn, who) for who in (w.ada, w.bo, w.di)}

        w.public = projects.create(
            conn, name="Harbor Festival", owner_id=w.ada, visibility="public"
        )
        w.private = projects.create(conn, name="Zephyr Orchard", owner_id=w.ada)
        w.walk = projects.create(conn, name="Lantern Walk", owner_id=w.ada, visibility="public")
        w.old = projects.create(conn, name="Old Lantern", owner_id=w.bo, visibility="public")
        w.program = teams.create(conn, name="Program committee", colour="sky")
        w.helpers = teams.create(
            conn, name="Volunteers", colour="mint", description="Helps the program at the door"
        )

        # Case, accents and word starts.
        w.budget = task(conn, w.ada, w.public, "Budget review", "Check the totals twice.")
        w.resume = task(conn, w.ada, w.public, "Résumé notes")
        w.report = task(conn, w.ada, w.public, "Write the report")

        # A task in a private and a public project, its subtask, and one in Ada's Inbox too.
        w.kiosk = task(conn, w.ada, w.private, "Shared kiosk plan")
        tasks.add_home(conn, w.kiosk, w.public)
        w.paint = tasks.create(conn, title="Kiosk paint", created_by=w.ada, parent_id=w.kiosk)
        w.wiring = comments.add(conn, w.kiosk, w.bo, "Kiosk wiring by Friday")
        w.lamp = task(conn, w.ada, w.inbox[w.ada], "Inbox mirror lamp")
        tasks.add_home(conn, w.lamp, w.public)

        # Hidden from everyone but Ada: a task, its comment, and a subtask of it Bo can see.
        w.secret = task(conn, w.ada, w.private, "Zephyr secret plan")
        w.whisper = comments.add(conn, w.secret, w.ada, "zephyr whispers")
        w.quokka = task(conn, w.ada, w.public, "Quokka child")
        conn.execute("UPDATE task SET parent_id = ? WHERE id = ?", (w.secret, w.quokka))

        # Trashed with its subtask and their comments; a deleted comment.
        w.walrus = task(conn, w.ada, w.public, "Trashed walrus")
        w.pup = tasks.create(conn, title="Walrus pup", created_by=w.ada, parent_id=w.walrus)
        comments.add(conn, w.walrus, w.bo, "walrus talk")
        comments.add(conn, w.pup, w.bo, "walrus pup talk")
        tasks.trash(conn, w.walrus)
        gone = comments.add(conn, w.budget, w.bo, "obsolete marmot")
        comments.delete(conn, gone)

        # A subtask brought back alone, under a parent still in the trash.
        w.den = task(conn, w.ada, w.public, "Ferret den")
        w.kit = tasks.create(conn, title="Ferret kit", created_by=w.ada, parent_id=w.den)
        w.kit_chat = comments.add(conn, w.kit, w.bo, "ferret sub chat")
        comments.add(conn, w.den, w.bo, "ferret parent chat")
        tasks.trash(conn, w.den)
        tasks.restore(conn, w.kit)

        # Completed, archived, and a disabled author's comment.
        w.banner = task(conn, w.ada, w.public, "Finished banner")
        tasks.set_done(conn, w.banner, True)
        w.repair = task(conn, w.ada, w.old, "Lantern repair")
        projects.archive(conn, w.old)
        w.ladders = comments.add(conn, w.budget, w.zed, "Checked the ladders quietly")
        w.tides = [comments.add(conn, w.report, w.bo, f"Tide note {n}") for n in range(3)]
        users.set_disabled(conn, w.zed, True)

        # The order within a kind: made in the reverse of the order they rank in.
        w.gamma = [
            task(conn, w.ada, w.public, "Gamma delta open"),
            task(conn, w.ada, w.public, "Gamma delta done"),
            task(conn, w.ada, w.public, "Gamma only", "and delta in the notes"),
            task(conn, w.ada, w.public, "Gamma partly", "with delta below"),
            task(conn, w.ada, w.public, "Nothing here", "gamma delta in the notes"),
            task(conn, w.ada, w.public, "Nothing there", "gamma and delta, done"),
        ]
        for done in (w.gamma[1], w.gamma[3], w.gamma[5]):
            tasks.set_done(conn, done, True)
        w.epsilon = [task(conn, w.ada, w.public, f"Epsilon {n}") for n in ("one", "two")]
        w.echo = [task(conn, w.ada, w.public, f"Echo {n}") for n in range(1, 6)]
        task(conn, w.ada, w.private, "Echo hidden")

        # A long note, in Markdown, matched deep inside.
        w.long = task(
            conn,
            w.ada,
            w.public,
            "Venue logistics",
            "# Plan\n\n"
            + "We met on **Monday** and agreed the order of things. " * 20
            + "\n\n- The [caterer](https://caterer.example.org) brings the urn.\n"
            + "- *Remember* the `extension` cables.\n\n"
            + "Everything else can wait until the week after the festival is over. " * 20,
        )
    return w


def token(client: TestClient, db: Database, who: int) -> dict[str, str]:
    """A bearer token for this person, from a key made for them."""
    with db.write() as conn:
        key = api_keys.mint(conn, who, "Search tests")
    answer = client.post("/api/v1/auth/token", json={"key_id": key.key_id, "secret": key.secret})
    assert answer.status_code == 200, answer.text
    return {"Authorization": f"Bearer {answer.json()['access_token']}"}


DOORS = ("api", "mcp")


def door(client: TestClient, db: Database, name: str, who: int) -> Api | Mcp:
    """This person's calls through `/api/v1` or the MCP, with a key made for them."""
    if name == "api":
        auth = token(client, db, who)
        return Api(
            lambda method, url, body=None: client.request(
                method, f"/api/v1{url}", headers=auth, json=body
            )
        )
    with db.write() as conn:
        key = api_keys.mint(conn, who, "Search tests")
    return Mcp(Session(client, f"{key.key_id}.{key.secret}"))


@pytest.fixture(scope="module")
def found(tmp_path_factory) -> Iterator[SimpleNamespace]:
    """The module's world, its app, and each searcher's token: `found.search("bo", "kiosk")`."""
    from cairn.web import create_app

    settings = make_settings(tmp_path_factory.mktemp("search") / "data")
    with TestClient(app=create_app(settings), base_url="http://127.0.0.1:8000") as client:
        db = client.app.state.db
        w = build(db)
        index_in_step(db)
        w.client, w.db = client, db
        w.auth = {name: token(client, db, getattr(w, name)) for name in ("ada", "bo", "di")}
        w.doors = {
            name: {who: door(client, db, name, getattr(w, who)) for who in ("ada", "bo", "di")}
            for name in DOORS
        }
        w.get = lambda who, query: client.get(f"/api/v1/search{query}", headers=w.auth[who])
        w.search = lambda who, q: answer(w.get(who, f"?q={quote(q)}"))
        yield w
        index_in_step(db)


def answer(response) -> dict:
    assert response.status_code == 200, response.text
    return response.json()


def ids(group: dict) -> list[int]:
    return [hit["id"] for hit in group["results"]]


def titles(group: dict) -> list[str]:
    return [hit["title"] for hit in group["results"]]


# What is found, and how words match ----------------------------------------------------------


def test_each_kind_is_found_by_its_words(found):
    w = found
    assert ids(w.search("bo", "budget")["tasks"]) == [w.budget]  # by title
    assert ids(w.search("bo", "totals")["tasks"]) == [w.budget]  # by notes
    assert ids(w.search("bo", "kiosk paint")["tasks"]) == [w.paint]  # a subtask
    assert ids(w.search("bo", "harbor")["projects"]) == [w.public]
    assert ids(w.search("bo", "birch")["people"]) == [w.bo]  # display name
    assert ids(w.search("bo", "pembry")["people"]) == [w.augusta]  # username
    assert ids(w.search("bo", "committee")["teams"]) == [w.program]  # name
    assert ids(w.search("bo", "door")["teams"]) == [w.helpers]  # description
    assert ids(w.search("bo", "wiring")["comments"]) == [w.wiring]
    assert list(w.search("bo", "budget")) == GROUPS


def test_words_match_word_starts_in_any_case_and_accent(found):
    w = found
    assert ids(w.search("bo", "bud rev")["tasks"]) == [w.budget]
    assert ids(w.search("bo", "BUD Rev")["tasks"]) == [w.budget]
    for query in ("resume", "RÉSU", "résumé", "resu"):
        assert ids(w.search("bo", query)["tasks"]) == [w.resume], query
    assert w.search("bo", "port")["tasks"]["results"] == []  # not "report"
    assert ids(w.search("bo", "repo")["tasks"]) == [w.report]
    assert w.search("bo", "bud zzz") == EMPTY  # every word, or nothing
    assert ids(w.search("bo", "ᦰ bud rev")["tasks"]) == [w.budget]  # a word the index reads as none
    assert ids(w.search("bo", "ada.pem")["people"]) == [w.augusta]
    assert w.search("bo", "ad.pem")["people"]["results"] == []  # only the last part is a start


def test_accents_fold_in_every_kind(client):
    db = client.app.state.db
    with db.write() as conn:
        bo = person(conn, "bo", "Bo Birch", "bo@example.org")
        ines = person(conn, "ines", "Inès Café", "ines@example.org")
        corner = projects.create(conn, name="Café Corner", owner_id=bo, visibility="public")
        rota = task(conn, bo, corner, "Café rota")
        crew = teams.create(conn, name="Café crew", colour="sky")
        talk = comments.add(conn, rota, bo, "Meet at the café")
    auth = token(client, db, bo)
    expected = {
        "tasks": [rota],
        "projects": [corner],
        "people": [ines],
        "teams": [crew],
        "comments": [talk],
    }
    for q in ("cafe", "CAFE", "café"):
        found = answer(client.get(f"/api/v1/search?q={quote(q)}", headers=auth))
        assert {group: ids(found[group]) for group in GROUPS} == expected, q

    # A letter with two accents ("ở": a horn and a hook) folds too, in every kind.
    with db.write() as conn:
        fan = person(conn, "noodles", "Phở Fan", "noodles@example.org")
        stall = projects.create(conn, name="Phở Stall", owner_id=bo, visibility="public")
        order = task(conn, bo, stall, "Phở order")
        cooks = teams.create(conn, name="Phở cooks", colour="sky")
        note = comments.add(conn, order, bo, "Two bowls of phở")
    expected = {
        "tasks": [order],
        "projects": [stall],
        "people": [fan],
        "teams": [cooks],
        "comments": [note],
    }
    for q in ("pho", "PHO", "phở"):
        found = answer(client.get(f"/api/v1/search?q={quote(q)}", headers=auth))
        assert {group: ids(found[group]) for group in GROUPS} == expected, q


def test_a_query_is_searched_by_its_first_eight_distinct_words(found):
    w = found
    assert w.search("bo", "b bud bud") == w.search("bo", "bud")
    assert w.search("bo", "Bud  BUD b") == w.search("bo", "bud")
    seven = "venue logistics plan monday agreed order things"
    assert ids(w.search("bo", seven + " caterer")["tasks"]) == [w.long]
    assert w.search("bo", seven + " zzzzz") == EMPTY  # the eighth word is searched
    assert ids(w.search("bo", seven + " caterer zzzzz")["tasks"]) == [w.long]  # the ninth isn't
    assert w.search("bo", "zzzzz " + seven + " caterer") == EMPTY
    # A repeat isn't counted: nine words, eight of them distinct, and the eighth is searched.
    assert w.search("bo", "VENUE venue " + seven.removeprefix("venue ") + " zzzzz") == EMPTY
    assert w.search("bo", "b" * 10_000) == EMPTY
    assert ids(w.search("bo", "bud" + "g" * 70)["tasks"]) == []
    many = " ".join(f"w{n}" for n in range(400))
    assert w.search("bo", many) == EMPTY


def test_a_word_another_starts_is_kept(client):
    db = client.app.state.db
    with db.write() as conn:
        bo = person(conn, "bo", "Bo Birch", "bo@example.org")
        harbor = projects.create(conn, name="Harbor", owner_id=bo, visibility="public")
        plain = task(conn, bo, harbor, "Bx Cx Dx Ex Fx Gx Hx Ix")
        budge = task(conn, bo, harbor, "Bx Cx Dx Ex Fx Gx Hx Ix", "Budge the crates")
        # Every word of `rev review` is in the first's title or notes; only `rev` is in its
        # title. The second, newer, has both words in its notes and neither in its title.
        forecast = task(conn, bo, harbor, "Revenue forecast", "Needs a review")
        task(conn, bo, harbor, "Quarterly numbers", "revenue review")
        desk = teams.create(conn, name="Revenue desk", colour="sky", description="Needs a review")
        teams.create(conn, name="Quarterly group", colour="sky", description="revenue review")
    auth = token(client, db, bo)
    # The ninth word isn't searched, even when it starts with one of the first eight.
    q = quote("b c d e f g h i budge")
    found = answer(client.get(f"/api/v1/search?q={q}", headers=auth))
    assert sorted(ids(found["tasks"])) == sorted([plain, budge])
    assert index.words("b c d e f g h i budge") == list("bcdefghi")
    assert index.words("b c d e f g h i budge zzz") == list("bcdefghi")
    # A word another one starts is searched as it is: it changes nothing that matches, but
    # a row with it in its title ranks above one with it only in its notes.
    assert index.words("b bud") == ["b", "bud"]
    assert index.words("bud B c") == ["bud", "B", "c"]
    assert index.words("rev review") == ["rev", "review"]
    for through in DOORS:
        door_ = door(client, db, through, bo)
        tasks_ = door_.search("rev review", kind="task").data["results"]
        assert [hit["id"] for hit in tasks_][:1] == [forecast], through
        assert len(tasks_) == 2, through
        teams_ = door_.search("rev review", kind="team").data["results"]
        assert [hit["id"] for hit in teams_][:1] == [desk], through
        assert len(teams_) == 2, through


def test_a_chain_of_prefixes_is_searched_by_its_ends():
    """A word between two others in a chain of prefixes (`bu` in `b bu bud`) changes neither
    what matches nor where it ranks, so every tier of every kind writes the same statement
    without it: a chain costs what its ends do, however long it is."""
    ends = index.words("w wéjo f fegefa")
    assert ends == ["w", "wéjo", "f", "fegefa"]
    written = 0
    # Prefixes as the index reads them: in any case, with or without Latin accents.
    for query in ("w wéj wéjo f feg fege fegef fegefa", "w WEJ wéjo f Feg FEGE fégef fegefa"):
        chain = index.words(query)
        assert len(chain) == 8, query
        for kind in index.KINDS:
            for admin in (False, True):
                for tier in index.tiers(kind, admin=admin):
                    assert tier.match(chain) == tier.match(ends), (query, kind, admin)
                    written += 1
    assert written == 2 * (2 * (6 + 2 + 3 + 1) + 1 + 3)
    # A phrase's start is a prefix too: `ada` of `ada.pem`, `ada.pe` of `ada.pem`.
    assert index.every(index.words("ada ada.pe ada.pem")) == index.every(["ada.pem"])
    assert index.some(index.words("ada ada.pe ada.pem")) == index.some(["ada"])
    # Words that don't start one another are all written.
    assert index.every(["ada", "pem"]) == '("ada"* "pem"*)'
    assert index.some(["ada", "pem"]) == '("ada"* OR "pem"*)'
    # A word inside another that doesn't start it (`ee` in `bee`) starts nothing; nor does a
    # word that differs from another only where the index splits it (`ab` and `a.b`).
    assert index.every(index.words("bee ee")) == '("bee"* "ee"*)'
    assert index.some(index.words("bee ee")) == '("bee"* OR "ee"*)'
    assert index.every(index.words("ab a.b")) == '("ab"* "a.b"*)'
    assert index.some(index.words("ab a.b")) == '("ab"* OR "a.b"*)'
    # A word's tokens before its last are whole: `v1.2` starts neither `v10.20` nor `v120`.
    assert index.every(index.words("v1.2 v10.20")) == '("v1.2"* "v10.20"*)'
    assert index.some(index.words("v1.2 v10.20")) == '("v1.2"* OR "v10.20"*)'
    assert index.every(index.words("v1.2 v120")) == '("v1.2"* "v120"*)'
    assert index.some(index.words("v1.2 v120")) == '("v1.2"* OR "v120"*)'


def test_a_query_is_read_to_its_first_1024_characters(client):
    db = client.app.state.db
    word = "résuméplanningés"
    with db.write() as conn:
        bo = person(conn, "bo", "Bo Birch", "bo@example.org")
        harbor = projects.create(conn, name="Harbor", owner_id=bo, visibility="public")
        budget = task(conn, bo, harbor, "Budget review")
        draft = task(conn, bo, harbor, word.capitalize() + " draft")
    auth = token(client, db, bo)

    def tasks_for(q: str) -> list[int]:
        return ids(answer(client.get(f"/api/v1/search?q={quote(q)}", headers=auth))["tasks"])

    # The 1,024th character is read, the 1,025th isn't: `bud` is searched, not `budz`.
    assert tasks_for(" " * 1021 + "budzzz") == [budget]
    assert tasks_for(" " * 1020 + "budzzz") == []
    # A word past them isn't searched at all.
    assert tasks_for("bud " * 256 + "zzzzz") == [budget]
    assert tasks_for("bud " * 255 + "zzzzz") == []

    # About 600 KB of words the index reads alike, each one new, sent to the MCP: only the
    # first 1,024 characters are read, so it answers as fast as a short query does.
    letters = [i for i, c in enumerate(word) if c.isalpha()]
    variants = []
    for bits in range(2 ** len(letters)):
        chars = list(word)
        for n, at in enumerate(letters):
            if bits >> n & 1:
                chars[at] = chars[at].upper()
        variants.append("".join(chars))
    query = " ".join(variants[: 600_000 // (len(word) + 1)])
    assert len(query) > 590_000
    mcp = door(client, db, "mcp", bo)
    took = []
    for _ in range(3):
        index.reading.cache_clear()
        started = time.perf_counter()
        found = mcp.search(query, kind="task").data
        took.append(time.perf_counter() - started)
        assert ids(found) == [draft]
    assert min(took) < 0.2, took
    read = []
    real = index.tokenize
    index.reading.cache_clear()
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(index, "tokenize", lambda w: read.append(w) or real(w))
        # The first word, and the start of the one the 1,024th character is in.
        assert index.words(query) == [variants[0], query[1020:1024]]
    assert 0 < len(read) <= 1024 // (len(word) + 1) + 1


def test_a_query_is_searched_by_its_first_eight_tokens(client):
    db = client.app.state.db
    with db.write() as conn:
        bo = person(conn, "bo", "Bo Birch", "bo@example.org")
        harbor = projects.create(conn, name="Harbor", owner_id=bo, visibility="public")
        light = task(conn, bo, harbor, "Bx Cx Dx Ex Fx Gx Hx harbor light")
        backwards = task(conn, bo, harbor, "Bx Cx Dx Ex Fx Gx Hx light harbor")
    auth = token(client, db, bo)

    def tasks_for(q: str) -> list[int]:
        return ids(answer(client.get(f"/api/v1/search?q={quote(q)}", headers=auth))["tasks"])

    # A word of several tokens counts each: the eighth word here would be the ninth token,
    # so it is cut to the tokens that fit, and stays a phrase of those, in their order.
    assert index.words("b c d e f g harbor.light.zzz") == [*"bcdefg", "harbor light"]
    assert tasks_for("b c d e f g harbor.light.zzz") == [light]
    assert index.words("b c d e f g h harbor.zzz") == [*"bcdefgh", "harbor"]
    assert sorted(tasks_for("b c d e f g h harbor.zzz")) == sorted([light, backwards])
    assert tasks_for("b c d e f g h.zzz") == []  # the eighth token is searched
    # A word cut to tokens an earlier word already is adds nothing.
    assert index.words("b c d e f g h b.zzz i") == list("bcdefgh")
    # Eight words of eleven tokens each: the first word's first eight, one phrase.
    eleven = [".".join(["wéjo", "fegefa"] * 5) + f".x{n}" for n in range(8)]
    assert index.words(" ".join(eleven)) == [" ".join(["wejo", "fegefa"] * 4)]
    # Eight words of eight tokens each: the first word, as it was typed.
    eights = [".".join(f"{t}{n}" for t in "pqrstuvw") for n in range(8)]
    assert index.words(" ".join(eights)) == [eights[0]]


# A Greek word with an accent, and its first three letters without it (ruff would flag them
# written out, as letters that look Latin).
WORD = "\u03c3\u03af\u03c3\u03c5\u03c6\u03bf\u03c2"
STEM = "\u03c3\u03b9\u03c3"


def test_words_are_the_same_only_when_the_index_reads_them_so(client):
    # The index folds case and Latin accents, and nothing more: "ß" isn't "ss", and a Greek
    # accent stays. Two words are one only when the index reads them alike.
    db = client.app.state.db
    with db.write() as conn:
        bo = person(conn, "bo", "Bo Birch", "bo@example.org")
        harbor = projects.create(conn, name="Harbor", owner_id=bo, visibility="public")
        street = task(conn, bo, harbor, "Straße repaving")
        rock = task(conn, bo, harbor, WORD.capitalize() + " boulder")
        for n in (1, 2):
            task(conn, bo, harbor, f"Fuss {n}")
            task(conn, bo, harbor, f"Ada pembry list {n}")
    auth = token(client, db, bo)

    def search(q: str, more: str = "") -> dict:
        return answer(client.get(f"/api/v1/search?q={quote(q)}{more}", headers=auth))

    assert search("strass") == EMPTY
    assert search("strass straße") == search("strass")
    assert ids(search("straße")["tasks"]) == [street]
    assert search(STEM) == EMPTY
    assert search(f"{STEM} {WORD}") == search(STEM)
    assert ids(search(WORD[:3])["tasks"]) == [rock]
    # A page token is for the words the index read: "fuss" and "fuß" are two searches.
    cursor = search("fuss", "&kind=task&limit=1")["next"]
    stale = client.get(f"/api/v1/search?q=fu%C3%9F&kind=task&cursor={cursor}", headers=auth)
    assert (stale.status_code, stale.json()["error"]) == (400, STALE)
    assert search("FUSS", f"&kind=task&limit=1&cursor={cursor}")["results"]  # read alike
    # A word of two tokens is one search, two words of those tokens another.
    cursor = search("ada.pem", "&kind=task&limit=1")["next"]
    stale = client.get(f"/api/v1/search?q=ada%20pem&kind=task&cursor={cursor}", headers=auth)
    assert (stale.status_code, stale.json()["error"]) == (400, STALE)
    assert search("ada.pem", f"&kind=task&limit=1&cursor={cursor}")["results"]
    # A word's tokens keep their order and their repeats.
    assert index.words("café.bar bar.café") == ["café.bar", "bar.café"]
    assert index.reading("café.café.bar") == "cafe cafe bar"
    assert index.words("ss ß") == ["ss", "ß"]
    assert index.words("strass straße") == ["strass", "straße"]
    assert index.words(f"{STEM} {WORD}") == [STEM, WORD]
    assert index.words("Café CAFE cafe") == ["Café"]
    assert index.words(f"{WORD.upper()} {WORD}") == [WORD.upper()]
    assert index.words("Straße STRASSE") == ["Straße", "STRASSE"]


def test_query_words_are_read_by_the_index_tokenizer(db):
    # Every table of the index declares the tokenizer query words are read by.
    declared = db.read.execute(
        "SELECT name, sql FROM sqlite_schema WHERE sql LIKE 'CREATE VIRTUAL TABLE %USING fts5(%'"
    ).fetchall()
    assert len(declared) == 5
    for name, sql in declared:
        assert f"tokenize = '{index.TOKENIZER}'" in sql, name
    # A word in ASCII is read without asking the tokenizer, and reads as the tokenizer reads it.
    for code in range(1, 128):
        ch = chr(code)
        for word in (f"a{ch}b", f"{ch}b", f"a{ch}", ch, f"{ch.upper()}Z9"):
            assert index.reading(word) == " ".join(index.tokenize(word)), repr(word)
    assert index.reading("Ada.Pembry-2") == "ada pembry 2"
    assert index.reading("Straße") == "straße"
    assert index.reading("ᦰ") == ""
    # A word the index reads as nothing is no word: it neither filters nor empties a search.
    assert index.words("ᦰ bud") == ["bud"]
    assert index.words("ᦰ") == []


def test_words_are_read_alike_under_concurrent_requests():
    # Sixteen requests at once share the index's tokenizer; each reads its own words.
    def mine(n: int) -> list[str]:
        return [f"é{n}x{k}.ü{k}" for k in range(300)]

    def read(n: int) -> list[str]:
        return [index.reading(word) for word in mine(n)]

    expected = {n: [f"e{n}x{k} u{k}" for k in range(300)] for n in range(16)}
    index.reading.cache_clear()
    with ThreadPoolExecutor(max_workers=16) as pool:
        got = dict(zip(range(16), pool.map(read, range(16)), strict=True))
    assert got == expected
    assert read(0) == expected[0]


def test_each_word_is_searched_by_its_first_64_characters(client):
    db = client.app.state.db
    stem = "k" * 63
    with db.write() as conn:
        bo = person(conn, "bo", "Bo Birch", "bo@example.org")
        harbor = projects.create(conn, name="Harbor", owner_id=bo, visibility="public")
        long = task(conn, bo, harbor, "Long word", stem + "azzz")
    auth = token(client, db, bo)

    def tasks_for(q: str) -> list[int]:
        return ids(answer(client.get(f"/api/v1/search?q={quote(q)}", headers=auth))["tasks"])

    assert tasks_for(stem + "azzz") == [long]
    assert tasks_for(stem + "b") == []  # the 64th character counts
    assert tasks_for(stem + "aq") == [long]  # the 65th doesn't
    assert tasks_for("long " + stem + "aq") == [long]
    assert index.words(stem + "azzz " + stem + "aq") == [stem + "a"]  # two words, cut alike


# Nothing hidden ------------------------------------------------------------------------------


def test_nothing_hidden_is_found_or_hinted(found):
    w = found
    nothing = w.search("bo", "qqqzzz")
    assert nothing == EMPTY
    for who in ("bo", "di"):
        assert w.search(who, "zephyr") == nothing  # a private project, its task, its comment
        assert w.get(who, "?q=zephyr").content == w.get(who, "?q=qqqzzz").content
        assert w.search(who, "echo hidden") == nothing
    seen = w.search("ada", "zephyr")
    assert ids(seen["projects"]) == [w.private]
    assert ids(seen["tasks"]) == [w.secret]
    assert ids(seen["comments"]) == [w.whisper]

    # A task's homes are only those the searcher can see.
    kiosk = w.search("bo", "shared kiosk")["tasks"]["results"]
    assert [h["project_id"] for h in kiosk[0]["homes"]] == [w.public]
    assert {
        h["project_id"] for h in w.search("ada", "shared kiosk")["tasks"]["results"][0]["homes"]
    } == {
        w.public,
        w.private,
    }
    lamp = w.search("bo", "mirror lamp")["tasks"]["results"]
    assert [h["project_id"] for h in lamp[0]["homes"]] == [w.public]
    assert [p["id"] for p in w.search("bo", "inbox")["projects"]["results"]] == [w.inbox[w.bo]]

    # A parent the searcher can't see, or one in the trash, reads as no parent.
    assert w.search("bo", "quokka")["tasks"]["results"][0]["parent"] is None
    assert w.search("ada", "quokka")["tasks"]["results"][0]["parent"] == {
        "id": w.secret,
        "title": "Zephyr secret plan",
    }
    for who in ("ada", "bo"):
        assert w.search(who, "ferret kit")["tasks"]["results"][0]["parent"] is None


def test_hidden_matches_change_nothing(client):
    """Bo's answers, recorded; then more newer matches than a page holds, of every kind, that
    Bo can't see. His answers stay byte for byte the same, and the oldest match still shows."""
    db = client.app.state.db
    with db.write() as conn:
        ada = person(conn, "ada", "Ada Ash", "ada@example.org", admin=True)
        bo = person(conn, "bo", "Bo Birch", "bo@example.org")
        atlas = projects.create(conn, name="Atlas", owner_id=ada, visibility="public")
        oldest = task(conn, ada, atlas, "Nebula alpha", "nebula notes")
        comments.add(conn, oldest, bo, "nebula chatter")
        projects.create(conn, name="Nebula Hall", owner_id=ada, visibility="public")
        person(conn, "neb", "Nebula Watcher", "neb@example.org")
        teams.create(conn, name="Nebula crew", colour="sky")
    auth = token(client, db, bo)
    queries = ["nebula", "neb", "n", "nebula alpha", "nebula chatter", "watcher"]

    def answers() -> list[bytes]:
        found = [client.get(f"/api/v1/search?q={quote(q)}", headers=auth) for q in queries]
        assert [r.status_code for r in found] == [200] * len(queries), found[0].text
        return [r.content for r in found]

    before = answers()
    with db.write() as conn:
        hidden = projects.create(conn, name="Nebula vault", owner_id=ada)
        shown = projects.create(conn, name="Plain", owner_id=ada, visibility="public")
        bin_ = task(conn, ada, shown, "Nebula bin")
        for n in range(7):
            projects.create(conn, name=f"Nebula secret {n}", owner_id=ada)
            secret = task(conn, ada, hidden, f"Nebula hidden {n}", "nebula notes")
            comments.add(conn, secret, ada, f"nebula hidden note {n}")
            trashed = task(conn, ada, shown, f"Nebula trashed {n}")
            comments.add(conn, trashed, ada, f"nebula on the trash {n}")
            tasks.trash(conn, trashed)
            comments.add(conn, bin_, ada, f"nebula deleted {n}")
            ghost = person(conn, f"nebula{n}", f"Nebula Ghost {n}", f"ghost{n}@example.org")
            users.set_disabled(conn, ghost, True)
        tasks.trash(conn, bin_)
        conn.execute(
            "UPDATE comment SET deleted_at = '2026-12-01T00:00:00Z' WHERE body LIKE 'nebula del%'"
        )
    assert answers() == before
    first = json.loads(before[0])
    assert titles(first["tasks"]) == ["Nebula alpha"]
    assert titles(first["projects"]) == ["Nebula Hall"]
    assert [h["excerpt"] for h in first["comments"]["results"]] == ["nebula chatter"]


# What is left out, and what is marked --------------------------------------------------------


def test_a_person_links_to_their_page(found):
    w = found
    for name in ("api", "mcp"):
        for who in ("ada", "bo"):
            caller = w.doors[name][who]
            (grouped,) = caller.search("birch").data["people"]["results"]
            (alone,) = caller.search("birch", kind="person").data["results"]
            assert grouped["url"] == alone["url"] == f"/people/{w.bo}", (name, who)


def test_trashed_deleted_and_disabled_are_left_out(found):
    w = found
    for who in ("ada", "bo"):
        assert w.search(who, "walrus") == EMPTY  # the task, its subtask, comments on both
        assert w.search(who, "marmot") == EMPTY  # a deleted comment
        assert w.search(who, "zed") == EMPTY  # a disabled person
        assert w.search(who, "gone")["people"]["results"] == []
        ferret = w.search(who, "ferret")
        assert ids(ferret["tasks"]) == [w.kit]  # restored alone; its parent is still trashed
        assert ids(ferret["comments"]) == [w.kit_chat]
    assert w.search("ada", "zed@example")["people"]["results"] == []


def test_completed_and_archived_are_found_and_marked(found):
    w = found
    banner = w.search("bo", "finished banner")["tasks"]["results"]
    assert [(h["id"], h["completed"]) for h in banner] == [(w.banner, True)]
    assert w.search("bo", "budget review")["tasks"]["results"][0]["completed"] is False
    lantern = w.search("bo", "old lantern")["projects"]["results"]
    assert [(h["id"], h["archived"]) for h in lantern] == [(w.old, True)]
    assert ids(w.search("bo", "lantern repair")["tasks"]) == [w.repair]  # in an archived project
    ladders = w.search("bo", "ladders")["comments"]["results"]
    assert [(h["id"], h["author"]) for h in ladders] == [
        (w.ladders, {"id": w.zed, "name": "Zed Gone"})
    ]


def test_email_matches_and_shows_for_admins_only(client):
    db = client.app.state.db
    w = build(db)
    auth = {name: token(client, db, getattr(w, name)) for name in ("ada", "bo")}

    def search(who: str, q: str) -> dict:
        return answer(client.get(f"/api/v1/search?q={quote(q)}", headers=auth[who]))

    assert search("bo", "example")["people"]["results"] == []
    assert sorted(ids(search("ada", "example")["people"])) == sorted([w.ada, w.bo, w.di, w.augusta])
    assert search("bo", "ada quill")["people"]["results"] == []
    assert ids(search("ada", "ada quill")["people"]) == [w.ada]
    assert ids(search("ada", "quill")["people"]) == [w.ada]
    assert search("bo", "quill") == EMPTY

    queries = ["ada", "a", "ada ash", "ash", "example", "quill", "augusta"]
    bo_before = [search("bo", q)["people"] for q in queries]
    for group in bo_before:
        for hit in group["results"]:
            assert "email" not in hit and "@" not in hit["excerpt"]
    for hit in search("ada", "a")["people"]["results"]:
        assert hit["email"].endswith("@example.org")
    with db.write() as conn:
        conn.execute(
            "UPDATE user SET email = 'ash.ada.augusta.example@example.org' WHERE id = ?", (w.ada,)
        )
    assert [search("bo", q)["people"] for q in queries] == bo_before
    assert ids(search("ada", "augusta")["people"]) == [w.augusta, w.ada]


def test_an_email_never_reaches_who_isnt_an_admin(client):
    """Whichever field matched, a searcher who isn't an admin gets no email, as a field or as
    the excerpt. `ᦰ` (U+19B0) is a letter to Python but splits words for the index, so the index
    finds `rch` in "Maᦰrch Rhee" though no word of either name starts with it: the excerpt
    falls back to the name, never to the email that does hold it."""
    db = client.app.state.db
    with db.write() as conn:
        ada = person(conn, "ada", "Ada Ash", "ada@example.org", admin=True)
        bo = person(conn, "bo", "Bo Birch", "bo@example.org")
        rhee = person(conn, "mrhee", "Maᦰrch Rhee", "secret.rch@example.org")
    callers = {(name, who): door(client, db, name, who) for name in DOORS for who in (ada, bo)}

    def people(name: str, who: int, q: str) -> list[dict]:
        grouped = callers[name, who].search(q).data["people"]["results"]
        page = callers[name, who].search(q, kind="person").data["results"]
        assert page == grouped, (name, q)
        return grouped

    for name in DOORS:
        (hit,) = people(name, bo, "rch")
        assert hit["id"] == rhee and hit["excerpt"] == "Maᦰrch Rhee", name
        for q in ("rch", "rhee", "mrhee", "maᦰrch", "secret", "example", "r", "m"):
            for hit in people(name, bo, q):
                assert "email" not in hit and "@" not in hit["excerpt"], (name, q, hit)
        (seen,) = people(name, ada, "rch")
        assert seen["email"] == "secret.rch@example.org", name


# Order ---------------------------------------------------------------------------------------


def test_results_come_grouped_and_ranked(found):
    w = found
    gamma = w.search("bo", "gamma delta")
    assert list(gamma) == GROUPS
    # Every word in the title, then some, then none; open before completed within each, so a
    # completed title match comes before an open match in the notes alone.
    assert ids(gamma["tasks"]) == w.gamma[:5]
    assert gamma["tasks"]["more"] is True  # six match
    assert ids(w.search("bo", "echo")["tasks"]) == w.echo[::-1]  # five: newest first
    assert w.search("bo", "echo")["tasks"]["more"] is False
    assert ids(w.search("bo", "epsilon")["tasks"]) == w.epsilon[::-1]
    assert ids(w.search("bo", "lantern")["projects"]) == [w.walk, w.old]  # live, then archived
    assert ids(w.search("bo", "program")["teams"]) == [w.program, w.helpers]  # name, description


def test_one_search_reads_one_snapshot(db, monkeypatch):
    """A write landing between two tiers' reads isn't seen by the later one: a task completed
    while its open tier has been read isn't listed again among the completed."""
    with db.write() as conn:
        bo = person(conn, "bo", "Bo Birch", "bo@example.org")
        harbor = projects.create(conn, name="Harbor", owner_id=bo, visibility="public")
        audit = task(conn, bo, harbor, "Ledger audit")
    me = users.get(db.read, bo)
    real = index.tiers
    completed = []

    def tiers(kind: str, *, admin: bool) -> tuple[index.Tier, ...]:
        made = real(kind, admin=admin)
        if kind != "task":
            return made
        assert not made[0].done and made[1].done

        def completing(found: list[str], match=made[1].match) -> str:
            with db.write() as conn:
                tasks.set_done(conn, audit, True)
            completed.append(audit)
            return match(found)

        return (made[0], dataclasses.replace(made[1], match=completing), *made[2:])

    monkeypatch.setattr(index, "tiers", tiers)
    for kind in (None, "task"):
        with db.write() as conn:
            tasks.set_done(conn, audit, False)
        answered = search_for(db.read, me, "ledger", kind=kind)
        results = answered.results if kind else answered.tasks.results
        assert [(h.id, h.completed) for h in results] == [(audit, False)], kind
    assert completed == [audit, audit]  # the write did land between the two reads, each time


# Every character is text ---------------------------------------------------------------------

OPERATORS = [
    '"',
    '"budget',
    "*",
    "bud*",
    "-x",
    "budget -review",
    "a:b",
    "title:budget",
    "^x",
    "^budget",
    "(x)",
    "[x]",
    "{title}:x",
    "{title} : budget",
    "AND",
    "or",
    "NOT",
    "budget NOT review",
    "NEAR(a b)",
    "budget OR zzz",
    "%00",
    "%ED%A0%80",
    "a%00b",
]


@pytest.mark.parametrize("query", OPERATORS)
def test_operators_and_punctuation_are_plain_text(found, query):
    w = found
    response = w.get("bo", f"?q={query if '%' in query else quote(query)}")
    assert response.status_code == 200, response.text
    assert list(response.json()) == GROUPS


def test_operators_are_searched_as_the_words_they_are(found):
    w = found
    assert w.resume in ids(w.search("bo", "NOT")["tasks"])  # "notes"
    assert ids(w.search("bo", "résumé NOT")["tasks"]) == [w.resume]  # a word, not an operator
    assert w.search("bo", "budget OR zzz") == EMPTY
    assert w.search("bo", "{title} : budget") == EMPTY  # no word starts "title"
    assert ids(w.search("bo", '"budget')["tasks"]) == [w.budget]
    assert ids(w.search("bo", "^budget")["tasks"]) == [w.budget]


def test_a_blank_query_finds_nothing(found):
    w = found
    for query in ("", "?q=", "?q=%20%20%20", "?q=%3F!-%20*", "?q=%22%22", "?q=%00"):
        assert answer(w.get("bo", query)) == EMPTY, query


# The answer's fields -------------------------------------------------------------------------


def test_each_result_carries_its_fields(found):
    w = found
    for who in ("ada", "bo"):
        sees = w.search(who, "kiosk")
        paint, kiosk = sees["tasks"]["results"]
        assert list(paint) == [
            "kind",
            "id",
            "title",
            "excerpt",
            "url",
            "homes",
            "completed",
            "parent",
        ]
        assert paint == {
            "kind": "task",
            "id": w.paint,
            "title": "Kiosk paint",
            "excerpt": "Kiosk paint",
            "url": f"/t/{w.paint}",
            "homes": paint["homes"],
            "completed": False,
            "parent": {"id": w.kiosk, "title": "Shared kiosk plan"},
        }
        assert {
            "project_id": w.public,
            "project": "Harbor Festival",
            "section_id": None,
            "section": None,
        } in paint["homes"]
        assert kiosk["id"] == w.kiosk and kiosk["parent"] is None
        (wiring,) = sees["comments"]["results"]
        assert wiring == {
            "kind": "comment",
            "id": w.wiring,
            "title": "Shared kiosk plan",
            "excerpt": "Kiosk wiring by Friday",
            "url": f"/t/{w.kiosk}#comment-{w.wiring}",
            "task": {"id": w.kiosk, "title": "Shared kiosk plan"},
            "author": {"id": w.bo, "name": "Bo Birch"},
        }
        assert list(wiring) == ["kind", "id", "title", "excerpt", "url", "task", "author"]
        (harbor,) = w.search(who, "harbor")["projects"]["results"]
        assert harbor == {
            "kind": "project",
            "id": w.public,
            "title": "Harbor Festival",
            "excerpt": "Harbor Festival",
            "url": f"/p/{w.public}",
            "archived": False,
            "visibility": "public",
        }
        assert list(harbor) == ["kind", "id", "title", "excerpt", "url", "archived", "visibility"]
        (team,) = w.search(who, "committee")["teams"]["results"]
        assert team == {
            "kind": "team",
            "id": w.program,
            "title": "Program committee",
            "excerpt": "Program committee",
            "url": f"/teams/{w.program}",
        }
        (helpers,) = w.search(who, "door")["teams"]["results"]
        assert helpers["title"] == "Volunteers"
        assert helpers["excerpt"] == "Helps the program at the door"
        (bo,) = w.search(who, "birch")["people"]["results"]
        assert {k: v for k, v in bo.items() if k != "email"} == {
            "kind": "person",
            "id": w.bo,
            "title": "Bo Birch",
            "excerpt": "Bo Birch",
            "url": f"/people/{w.bo}",
            "username": "bo",
        }
        assert bo.get("email") == ("bo@example.org" if who == "ada" else None)
        (augusta,) = w.search(who, "pembry")["people"]["results"]
        assert augusta["excerpt"] == "ada.pembry"
    (private,) = w.search("ada", "zephyr orchard")["projects"]["results"]
    assert private["visibility"] == "private"
    (quill,) = w.search("ada", "quill")["people"]["results"]
    assert quill["excerpt"] == "ada.quill@example.org"


def test_an_excerpt_is_plain_text_around_the_match(found):
    w = found
    (hit,) = w.search("bo", "extension")["tasks"]["results"]
    excerpt = hit["excerpt"]
    assert hit["title"] == "Venue logistics"
    assert "extension" in excerpt and excerpt.startswith("…") and excerpt.endswith("…")
    assert len(excerpt) <= 170
    for mark in ("**", "`", "](", "](https", "\n", "- ", "*R", "#"):
        assert mark not in excerpt, mark
    assert "caterer brings the urn" in excerpt  # a link keeps its words
    (start,) = w.search("bo", "plan monday")["tasks"]["results"]
    assert start["excerpt"].startswith("Plan We met on Monday")  # from the top, cleaned


# One kind, page by page; and the MCP's tool --------------------------------------------------

KINDS = ["task", "project", "person", "team", "comment"]
STALE = "cursor: This page token doesn't fit this search; search again without it."


@pytest.fixture(params=DOORS)
def through(request, found):
    """`through("bo")`: Bo's calls through one door, the API's or the MCP's."""
    return lambda who: found.doors[request.param][who]


def walk(caller, query: str, kind: str, limit: int | None = None) -> list[dict]:
    """Every page of one kind, following `next` until it is null."""
    pages, cursor = [], None
    while True:
        args = {"kind": kind, "limit": limit, "cursor": cursor}
        answered = caller.search(query, **{k: v for k, v in args.items() if v is not None})
        assert answered.ok, answered.error
        pages.append(answered.data)
        cursor = answered.data["next"]
        if cursor is None:
            return pages
        assert len(pages) < 60, "a walk that doesn't end"


def joined(pages: list[dict]) -> list[dict]:
    return [hit for page in pages for hit in page["results"]]


def test_a_blank_query_keeps_its_shape(found, through):
    for kind in KINDS:
        for query in ("", "   ", "?! *"):
            answered = through("bo").search(query, kind=kind)
            assert answered.ok and answered.data == {"results": [], "next": None}, kind
    assert through("bo").search("").data == EMPTY


def test_one_kind_pages_with_a_cursor(found, through):
    w = found
    bo = through("bo")
    first = bo.search("gamma delta", kind="task").data
    assert list(first) == ["results", "next"]
    assert [h["id"] for h in first["results"]] == w.gamma[:5] and first["next"]
    six = bo.search("gamma delta", kind="task", limit=6).data
    assert [h["id"] for h in six["results"]] == w.gamma and six["next"] is None
    for who, query, kind in (
        ("bo", "gamma", "task"),
        ("bo", "lantern", "project"),
        ("ada", "example", "person"),
        ("bo", "a", "person"),
        ("bo", "program", "team"),
        ("bo", "tide", "comment"),
        ("ada", "e", "task"),
    ):
        caller = through(who)
        whole = caller.search(query, kind=kind, limit=50).data
        assert whole["next"] is None and len(whole["results"]) >= 2, (query, kind)
        for limit in (1, 2, 5):
            pages = walk(caller, query, kind, limit)
            assert joined(pages) == whole["results"], (query, kind, limit)
            assert all(len(p["results"]) == limit for p in pages[:-1])
    assert len(walk(bo, "gamma", "task")) == 2  # five a page unless asked


def test_a_page_goes_on_when_its_last_row_is_hidden(client):
    """A cursor holds the last row it showed; if that row is trashed, or its project made
    private, before the next page is asked for, the next page still starts below it."""
    db = client.app.state.db
    w = build(db)
    for name in DOORS:
        bo = door(client, db, name, w.bo)
        page = bo.search("gamma delta", kind="task", limit=2).data
        assert [h["id"] for h in page["results"]] == w.gamma[:2]
        with db.write() as conn:
            tasks.trash(conn, w.gamma[1])
        rest = bo.search("gamma delta", kind="task", limit=2, cursor=page["next"])
        assert rest.ok and [h["id"] for h in rest.data["results"]] == w.gamma[2:4]
        with db.write() as conn:
            tasks.restore(conn, w.gamma[1])

        page = bo.search("lantern", kind="project", limit=1).data
        assert [h["id"] for h in page["results"]] == [w.walk]
        with db.write() as conn:
            conn.execute("UPDATE project SET visibility = 'private' WHERE id = ?", (w.walk,))
        rest = bo.search("lantern", kind="project", limit=1, cursor=page["next"])
        assert rest.ok and rest.data == {
            "results": rest.data["results"],
            "next": None,
        }
        assert [h["id"] for h in rest.data["results"]] == [w.old]
        with db.write() as conn:
            conn.execute("UPDATE project SET visibility = 'public' WHERE id = ?", (w.walk,))


@pytest.mark.parametrize("name", DOORS)
def test_hidden_matches_change_no_page(client, name):
    """Every kind's pages, at limits 1, 2 and 5, walked to the end; then more newer hidden
    matches than a page holds, of every kind that can be hidden. Bo's walks stay the same, and
    each is exactly the matches he can see, in order."""
    db = client.app.state.db
    with db.write() as conn:
        ada = person(conn, "ada", "Ada Ash", "ada@example.org", admin=True)
        bo = person(conn, "bo", "Bo Birch", "bo@example.org")
        atlas = projects.create(conn, name="Nebula Atlas", owner_id=ada, visibility="public")
        seen = {"task": [], "project": [atlas], "person": [], "team": [], "comment": []}
        for n in range(3):
            made = task(conn, ada, atlas, f"Nebula visible {n}")
            seen["task"].append(made)
            seen["comment"].append(comments.add(conn, made, bo, f"nebula said {n}"))
            seen["person"].append(
                person(conn, f"neb{n}", f"Nebula Watcher {n}", f"w{n}@example.org")
            )
            seen["team"].append(teams.create(conn, name=f"Nebula crew {n}", colour="sky"))
        for n in range(2):
            seen["project"].append(
                projects.create(conn, name=f"Nebula Hall {n}", owner_id=ada, visibility="public")
            )
    caller = door(client, db, name, bo)

    def walks() -> dict:
        return {
            (kind, limit): walk(caller, "nebula", kind, limit)
            for kind in KINDS
            for limit in (1, 2, 5)
        }

    before = walks()
    for kind in KINDS:
        expected = sorted(seen[kind], reverse=True)
        for limit in (1, 2, 5):
            assert [h["id"] for h in joined(before[kind, limit])] == expected, (kind, limit)
    with db.write() as conn:
        hidden = projects.create(conn, name="Plain", owner_id=ada)
        shown = projects.create(conn, name="Plainly", owner_id=ada, visibility="public")
        for n in range(7):
            projects.create(conn, name=f"Nebula secret {n}", owner_id=ada)
            secret = task(conn, ada, hidden, f"Nebula hidden {n}")
            comments.add(conn, secret, ada, f"nebula hidden {n}")
            trashed = task(conn, ada, shown, f"Nebula trashed {n}")
            comments.add(conn, trashed, ada, f"nebula on the trash {n}")
            tasks.trash(conn, trashed)
            ghost = person(conn, f"nebula{n}", f"Nebula Ghost {n}", f"g{n}@example.org")
            users.set_disabled(conn, ghost, True)
            gone = comments.add(conn, seen["task"][0], ada, f"nebula deleted {n}")
            comments.delete(conn, gone)
    assert walks() == before


def bad(found, who: str = "bo") -> dict[str, tuple[dict, str]]:
    """Each refused set of arguments, and the parameter the refusal names."""
    w = found
    api = w.doors["api"]
    gamma = api[who].search("gamma", kind="task", limit=1).data["next"]
    email = api["ada"].search("example", kind="person", limit=1).data["next"]
    assert gamma and email
    return {
        "kind-bogus": ({"query": "gamma", "kind": "bogus"}, "kind"),
        "kind-plural": ({"query": "gamma", "kind": "tasks"}, "kind"),
        "kind-capitals": ({"query": "gamma", "kind": "PERSON"}, "kind"),
        "kind-with-a-blank-query": ({"query": "", "kind": "bogus"}, "kind"),
        "limit-0": ({"query": "gamma", "limit": 0}, "limit"),
        "limit-51": ({"query": "gamma", "kind": "task", "limit": 51}, "limit"),
        "limit-negative": ({"query": "gamma", "limit": -1}, "limit"),
        "limit-words": ({"query": "gamma", "limit": "abc"}, "limit"),
        "cursor-garbage": ({"query": "gamma", "kind": "task", "cursor": "!!not one"}, "cursor"),
        "cursor-version": (
            {"query": "gamma", "kind": "task", "cursor": "WzIsInRhc2siLCJ4IiwwLDFd"},
            "cursor",
        ),
        "cursor-another-query": ({"query": "echo", "kind": "task", "cursor": gamma}, "cursor"),
        "cursor-another-kind": ({"query": "gamma", "kind": "project", "cursor": gamma}, "cursor"),
        "cursor-without-kind": ({"query": "gamma", "cursor": gamma}, "cursor"),
        "cursor-a-tier-not-yours": (
            {"query": "example", "kind": "person", "cursor": email},
            "cursor",
        ),
    }


BAD = [
    "kind-bogus",
    "kind-plural",
    "kind-capitals",
    "kind-with-a-blank-query",
    "limit-0",
    "limit-51",
    "limit-negative",
    "limit-words",
    "cursor-garbage",
    "cursor-version",
    "cursor-another-query",
    "cursor-another-kind",
    "cursor-without-kind",
    "cursor-a-tier-not-yours",
]


def test_an_empty_kind_or_cursor_is_none(found):
    w = found
    grouped = answer(w.get("bo", "?q=gamma+delta"))
    for empty in ("&kind=", "&cursor=", "&kind=&cursor="):
        assert answer(w.get("bo", "?q=gamma+delta" + empty)) == grouped, empty
    page = answer(w.get("bo", "?q=gamma+delta&kind=task"))
    assert answer(w.get("bo", "?q=gamma+delta&kind=task&cursor=")) == page
    assert answer(w.get("bo", "?q=&kind=")) == EMPTY


@pytest.mark.parametrize("case", BAD)
def test_bad_arguments_name_the_parameter(found, case):
    args, parameter = bad(found)[case]
    by_api = found.doors["api"]["bo"].search(**args)
    by_mcp = found.doors["mcp"]["bo"].search(**args)
    assert (by_api.ok, by_api.status) == (False, 400), by_api.data
    assert by_mcp.ok is False
    assert by_api.error == by_mcp.error
    assert by_api.error.startswith(f"{parameter}: "), by_api.error
    sentences = {
        "kind": "kind: Pick one of task, project, person, team or comment.",
        "cursor": STALE,
    }
    if parameter in sentences:
        assert by_api.error == sentences[parameter]
    elif case != "limit-words":
        assert by_api.error == "limit: Give a number from 1 to 50."


def structured(found, who: str, **arguments) -> dict:
    """The tool's answer as it came, its keys in the order they were sent."""
    session = found.doors["mcp"][who].session
    answered = session.run(lambda s: s.call_tool("search", arguments))
    return answered.structured_content


def test_the_tool_answers_as_the_route_does(found):
    w = found
    for who in ("ada", "bo", "di"):
        api = w.doors["api"][who]
        for query in ("gamma delta", "kiosk", "a", "example", "zephyr", "ferret", "e", "quill"):
            route = api.search(query).data
            assert json.dumps(structured(w, who, query=query)) == json.dumps(route), query
            for kind in KINDS:
                route = api.search(query, kind=kind, limit=2).data
                tool = structured(w, who, query=query, kind=kind, limit=2)
                assert json.dumps(tool) == json.dumps(route), (who, query, kind)
        cursor, pages = None, 0
        while True:
            more = {"cursor": cursor} if cursor else {}
            route = api.search("e", kind="task", limit=3, **more).data
            tool = structured(w, who, query="e", kind="task", limit=3, **more)
            assert json.dumps(tool) == json.dumps(route)
            pages += 1
            if not (cursor := route["next"]):
                break
        assert pages > 2


def test_search_describes_itself(found):
    from pathlib import Path

    from cairn.web import mcp

    session = found.doors["mcp"]["bo"].session
    tools = {t.name: t for t in session.run(lambda s: s.list_tools())}
    search = tools["search"]
    assert search.annotations.read_only_hint is True
    for phrase in (
        "tasks",
        "projects",
        "people",
        "teams",
        "comments",
        "task, project, person, team or comment",
        "limit",
        "cursor",
        "next",
        "more",
        "excerpt",
        "url",
        "can see",
    ):
        assert phrase in search.description, phrase
    for argument in ("query", "kind", "limit", "cursor"):
        assert search.input_schema["properties"][argument]["description"], argument
    assert search.input_schema["required"] == ["query"]
    assert "search" in mcp.INSTRUCTIONS

    docs = Path(__file__).resolve().parent.parent / "docs"
    assert "search(query, kind?, limit?, cursor?)" in (docs / "mcp.md").read_text()
    api_doc = (docs / "api.md").read_text()
    for phrase in (
        "GET /search",
        "newest first",
        "kind: Pick one of task, project, person, team or comment.",
        "limit: Give a number from 1 to 50.",
        STALE,
    ):
        assert phrase in api_doc, phrase


# What keeps it fast --------------------------------------------------------------------------


def test_search_streams_without_sorting(found):
    """Each kind's statement, as `cairn.db.search` runs it for every tier, reads the index in
    rowid order and stops at its limit: the plan scans the FTS table and never sorts."""
    from cairn.db import search

    conn = found.db.read
    planned = 0
    for kind in search.KINDS:
        for admin in (False, True):
            for tier in search.tiers(kind, admin=admin):
                params = {
                    "match": tier.match(["gamma", "de"]),
                    "after": search.BEYOND,
                    "done": int(tier.done),
                    "me": found.bo,
                    "n": 6,
                }
                plan = [
                    r["detail"]
                    for r in conn.execute("EXPLAIN QUERY PLAN " + search.STATEMENTS[kind], params)
                ]
                assert any(d.startswith("SCAN f VIRTUAL TABLE") for d in plan), (kind, plan)
                assert not any("TEMP B-TREE" in d for d in plan), (kind, plan)
                planned += 1
    assert planned == 2 * (6 + 2 + 3 + 1) + 1 + 3
