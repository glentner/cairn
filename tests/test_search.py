"""Search: what `GET /api/v1/search` finds, for whom, and in what order.

The read-only cases share one world (`found`), built once for the module through the real
writers in `cairn.db`, so the index is filled the way every write fills it. The cases that
change data build their own. Everyone here is made up, at example.org.
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from types import SimpleNamespace
from urllib.parse import quote

import pytest
from litestar.testing import TestClient

from cairn.db import Database, api_keys, comments, projects, tasks, teams, users
from tests.conftest import index_in_step, make_settings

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
    """Ada (an admin), Bo, Di, Augusta (`ada.lovelace`) and Zed (disabled); Ada's public
    Harbor Festival and private Zephyr Orchard, Bo's archived Old Lantern; tasks, subtasks and
    comments for every rule search keeps."""
    w = SimpleNamespace()
    with db.write() as conn:
        w.ada = person(conn, "ada", "Ada Ash", "ada.quill@example.org", admin=True)
        w.bo = person(conn, "bo", "Bo Birch", "bo@example.org")
        w.di = person(conn, "di", "Di Dale", "di@example.org")
        w.augusta = person(conn, "ada.lovelace", "Augusta Wren", "augusta@example.org")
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
    assert ids(w.search("bo", "lovelace")["people"]) == [w.augusta]  # username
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
    assert ids(w.search("bo", "ada.lov")["people"]) == [w.augusta]
    assert w.search("bo", "ad.lov")["people"]["results"] == []  # only the last part is a start


def test_long_queries_keep_to_their_first_words(found):
    w = found
    assert w.search("bo", "b bud bud") == w.search("bo", "bud")
    assert w.search("bo", "Bud  BUD b") == w.search("bo", "bud")
    eight = "venue logistics plan monday agreed order things caterer"
    assert ids(w.search("bo", eight)["tasks"]) == [w.long]
    assert ids(w.search("bo", eight + " zzzzz")["tasks"]) == [w.long]  # the ninth isn't searched
    assert w.search("bo", "zzzzz " + eight) == EMPTY  # the first eight are
    assert w.search("bo", "b" * 10_000) == EMPTY
    assert ids(w.search("bo", "bud" + "g" * 70)["tasks"]) == []
    many = " ".join(f"w{n}" for n in range(400))
    assert w.search("bo", many) == EMPTY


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
            "url": None,
            "username": "bo",
        }
        assert bo.get("email") == ("bo@example.org" if who == "ada" else None)
        (augusta,) = w.search(who, "lovelace")["people"]["results"]
        assert augusta["excerpt"] == "ada.lovelace"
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
