"""The search bench: how long a search takes on a database of the size search is held to.

    uv run python -m tests.bench.search

It builds, in a temporary directory, a database of 25,000 tasks with notes (some long, much of
it Markdown), 100,000 comments, 300 projects, 200 people and 50 teams, through the real
migrations: every migration before the search one, then the rows, then the search migration,
which indexes what is there as an upgrade would. The rows are made up from a seeded syllable
vocabulary, so every run builds the same database.

It then times `GET /api/v1/search` through the app, in process with a bearer token (the
server's work without the network: routing, the token, the search, the answer), twenty runs
of each query and shape, for three searchers: one who sees the public projects and their own,
an admin, and one who can see nothing at all (the same database with every project made
private, searched by someone who owns only an empty Inbox: the slowest case for the
visibility rule, every match filtered out one by one). It prints p50 and max per row, WARN
for a max of 100 ms or more, and exits 1 if any max reaches 200 ms. The MCP's `search` tool
is timed once per shape.

Last, it prints what keeping the index costs a task save (title, notes, completion; median
and p95 in microseconds, through `cairn.db.tasks` in one write each), with the index's
triggers and with them dropped, on a copy.

Footprint: one process, about 100 MB in its temporary directory (removed after), and a minute
or so. pytest doesn't collect it.
"""

from __future__ import annotations

import itertools
import random
import statistics
import sys
import tempfile
import time
from collections.abc import Callable
from contextlib import closing
from pathlib import Path
from urllib.parse import urlencode

from cairn.db import Database, api_keys, connect, migrate, tasks
from tests.conftest import make_settings

SEED = 20261201
TASKS, COMMENTS, PROJECTS, PEOPLE, TEAMS = 25_000, 100_000, 300, 200, 50
RUNS = 20
WARN_MS, LIMIT_MS = 100.0, 200.0
SAVES = 400

RARE = "quokkaridge"  # in three public tasks
HIDDEN = "zyxwarble"  # only in projects the first searcher can't see

SYLLABLES = [c + v for c in "bcdfghjklmnprstvwz" for v in ("a", "e", "i", "o", "u", "ai", "ou")]


class Words:
    """A seeded vocabulary of made-up words, drawn with a Zipf-like weight, a few accented."""

    def __init__(self, rng: random.Random, size: int = 6000) -> None:
        self.rng = rng
        made = set()
        while len(made) < size:
            made.add("".join(rng.choice(SYLLABLES) for _ in range(rng.choice((1, 2, 2, 3, 3, 4)))))
        self.words = sorted(made)
        rng.shuffle(self.words)
        for i in range(0, len(self.words), 97):  # some accents, as people type them
            self.words[i] = self.words[i].replace("e", "é", 1)
        self.cumulative = list(itertools.accumulate(1 / (rank + 1) for rank in range(size)))

    def some(self, n: int) -> list[str]:
        return self.rng.choices(self.words, cum_weights=self.cumulative, k=n)

    def sentence(self, n: int) -> str:
        return " ".join(self.some(n)).capitalize() + "."

    def notes(self, size: int) -> str:
        """Markdown of about `size` characters: headings, lists, emphasis, links, code."""
        parts: list[str] = []
        while sum(map(len, parts)) < size:
            pick = self.rng.random()
            if pick < 0.1:
                parts.append("## " + self.sentence(3)[:-1])
            elif pick < 0.3:
                parts.append("\n".join("- " + self.sentence(5) for _ in range(3)))
            elif pick < 0.4:
                word = self.some(1)[0]
                parts.append(f"See the [{word}](https://example.org/{word}) notes, **{word}**.")
            elif pick < 0.45:
                parts.append("```\n" + " ".join(self.some(6)) + "\n```")
            else:
                parts.append(" ".join(self.sentence(self.rng.randint(6, 14)) for _ in range(3)))
        return "\n\n".join(parts)


def build(db: Database) -> dict:
    """The rows, written straight in one transaction (the search migration indexes them)."""
    rng = random.Random(SEED)
    words = Words(rng)
    made: dict = {}
    with db.write() as conn:
        people = []
        for n in range(PEOPLE):
            name = f"{words.some(1)[0].capitalize()} {words.some(1)[0].capitalize()}"
            people.append(
                conn.execute(
                    "INSERT INTO user (username, display_name, email, password_hash, is_admin,"
                    " disabled) VALUES (?, ?, ?, 'x', ?, ?) RETURNING id",
                    (f"person{n}", name, f"person{n}@example.org", int(n == 1), int(n % 40 == 39)),
                ).fetchone()[0]
            )
        inbox = {}
        for who in people:
            inbox[who] = conn.execute(
                "INSERT INTO project (name, owner_id, visibility, is_inbox) VALUES"
                " ('Inbox', ?, 'private', 1) RETURNING id",
                (who,),
            ).fetchone()[0]
        projects = []
        for n in range(PROJECTS):
            owner = people[0] if n < 3 else rng.choice(people)
            public = n >= 3 and rng.random() < 0.55
            projects.append(
                conn.execute(
                    "INSERT INTO project (name, owner_id, visibility, archived_at) VALUES"
                    " (?, ?, ?, ?) RETURNING id",
                    (
                        words.sentence(rng.randint(1, 3))[:-1],
                        owner,
                        "public" if public else "private",
                        "2026-01-01T00:00:00Z" if rng.random() < 0.1 else None,
                    ),
                ).fetchone()[0]
            )
        public = "SELECT id FROM project WHERE visibility = 'public'"
        visible = {p["id"] for p in conn.execute(public)}
        for n in range(TEAMS):
            conn.execute(
                "INSERT INTO team (name, slug, description) VALUES (?, ?, ?)",
                (words.sentence(2)[:-1], f"team-{n}", words.sentence(8)),
            )
        task_ids, homes = [], {}
        long_notes = set(rng.sample(range(TASKS), 5))
        hidden_projects = [p for p in projects[3:] if p not in visible]
        for n in range(TASKS):
            parent = rng.choice(task_ids[-500:]) if task_ids and rng.random() < 0.15 else None
            if n in long_notes:
                notes = words.notes(100_000)
            elif rng.random() < 0.2:
                notes = ""
            else:
                notes = words.notes(rng.randint(300, 1500))
            title = words.sentence(rng.randint(2, 7))[:-1]
            if n in (100, 5000, 20000):
                title += " " + RARE
            if n % 500 == 7:
                notes += " " + HIDDEN
            task_id = conn.execute(
                "INSERT INTO task (title, notes, created_by, parent_id, completed_at, deleted_at)"
                " VALUES (?, ?, ?, ?, ?, ?) RETURNING id",
                (
                    title,
                    notes,
                    rng.choice(people),
                    parent,
                    "2026-02-01T00:00:00Z" if rng.random() < 0.1 else None,
                    "2026-03-01T00:00:00Z" if rng.random() < 0.02 else None,
                ),
            ).fetchone()[0]
            if parent is not None:
                its = homes[parent]
            elif n % 500 == 7:
                its = [rng.choice(hidden_projects)]
            elif n in (100, 5000, 20000):
                its = [rng.choice(sorted(visible))]
            elif rng.random() < 0.08:
                its = [inbox[rng.choice(people)]]
            else:
                its = rng.sample(projects, rng.choice((1, 1, 1, 2)))
            homes[task_id] = its
            for position, project in enumerate(its):
                conn.execute(
                    "INSERT INTO task_home (task_id, project_id, position) VALUES (?, ?, ?)",
                    (task_id, project, float(n + position)),
                )
            task_ids.append(task_id)
        for n in range(COMMENTS):
            on = rng.choice(task_ids)
            body = (
                words.notes(rng.randint(80, 600))
                if rng.random() < 0.3
                else words.sentence(rng.randint(4, 40))
            )
            if n % 2000 == 11 and homes[on][0] in hidden_projects:
                body += " " + HIDDEN
            deleted = "2026-03-02T00:00:00Z" if rng.random() < 0.02 else None
            conn.execute(
                "INSERT INTO comment (task_id, author_id, body, deleted_at) VALUES (?, ?, ?, ?)",
                (on, rng.choice(people), body, deleted),
            )
        newcomer = conn.execute(
            "INSERT INTO user (username, display_name, email, password_hash) VALUES"
            " ('newcomer', 'New Comer', 'newcomer@example.org', 'x') RETURNING id"
        ).fetchone()[0]
        conn.execute(
            "INSERT INTO project (name, owner_id, visibility, is_inbox) VALUES"
            " ('Inbox', ?, 'private', 1)",
            (newcomer,),
        )
        made["newcomer"] = newcomer
        made["people"] = people
        made["common"] = words.words[0]
        made["second"] = words.words[1]
        made["eight"] = [w for w in words.words[:60] if len(w) == 2][:8] or words.words[:8]
        made["tasks"] = task_ids
    return made


def migrated(path: Path, backups: Path) -> tuple[Database, dict, float]:
    """A database at the migration before search, filled, then upgraded; and the upgrade's
    time."""
    every = migrate.available()
    at = next(i for i, m in enumerate(every) if m.name.endswith("_search.sql"))
    db = Database(path).open()
    for m in every[:at]:
        with db.write() as conn:
            for statement in migrate._statements(m.sql):
                conn.execute(statement)
            conn.execute(f"PRAGMA user_version = {m.version}")
    made = build(db)
    started = time.perf_counter()
    for m in every[at:]:
        with db.write() as conn:
            for statement in migrate._statements(m.sql):
                conn.execute(statement)
            conn.execute(f"PRAGMA user_version = {m.version}")
    return db, made, time.perf_counter() - started


def timed(fn: Callable[[], object], runs: int = RUNS) -> tuple[float, float]:
    took = []
    for _ in range(runs):
        started = time.perf_counter()
        fn()
        took.append((time.perf_counter() - started) * 1000)
    return statistics.median(took), max(took)


def queries(made: dict) -> list[tuple[str, str]]:
    # Eight words of eleven tokens each, the two commonest alternating: a query is searched by
    # its first eight tokens, so this is one phrase of eight common tokens.
    pair = f"{made['common']}.{made['second']}"
    eleven = [".".join([pair] * 5 + [made["eight"][k]]) for k in range(8)]
    # Chains of prefixes of the two commonest words, eight tokens: every word but the last of
    # each chain starts another, and each is a common prefix.
    c, s = made["common"], made["second"]
    four_four = " ".join(w[: k + 1] for w in (c, s) for k in range(4))
    three_five = f"{c[:1]} {c[:3]} {c} {s[:1]} {s[:3]} {s[:4]} {s[:5]} {s}"
    long_chain = f"{c[:2]} {c[:3]} {c} {s[:2]} {s[:3]} {s[:4]} {s[:5]} {s}"
    return [
        ("one letter", "s"),
        ("two letters", "ba"),
        ("a common word", made["common"]),
        ("two words", f"{made['common']} {made['second']}"),
        ("a rare word", RARE),
        ("hidden only", HIDDEN),
        ("no match", "qqqzzzx"),
        ("eight short words", " ".join(made["eight"])),
        ("200 of one letter", "s" * 200),
        ("100 one-letter words", " ".join(["s"] * 100)),
        ("eight 11-token words", " ".join(eleven)),
        ("prefix chain, 4+4", four_four),
        ("prefix chain, 3+5", three_five),
        ("prefix chain, long", long_chain),
    ]


def main() -> int:
    from litestar.testing import TestClient

    from cairn.web import create_app
    from tests.test_mcp import Session

    with tempfile.TemporaryDirectory(prefix="cairn-bench-") as scratch:
        settings = make_settings(Path(scratch) / "data")
        started = time.perf_counter()
        db, made, upgrade = migrated(settings.database, settings.backups)
        size = settings.database.stat().st_size / 2**20
        print(
            f"built in {time.perf_counter() - started:.1f} s; the search migration took"
            f" {upgrade:.2f} s; {size:.0f} MB"
        )
        cost = save_cost(db, made, Path(scratch))
        db.close()

        rows: list[tuple[str, str, str, float, float]] = []
        with TestClient(app=create_app(settings), base_url="http://127.0.0.1:8000") as client:
            app_db = client.app.state.db
            searchers = {"sees public": made["people"][0], "admin": made["people"][1]}
            for label, who in searchers.items():
                rows += run_searches(client, app_db, label, who, made)
            with app_db.write() as conn:  # every project private: the slowest case
                conn.execute("UPDATE project SET visibility = 'private'")
            rows += run_searches(client, app_db, "sees nothing", made["newcomer"], made)
            mcp_rows = run_tool(client, app_db, made["people"][0], made, Session)

    print(f"\n{'searcher':<20} {'shape':<22} {'query':<22} {'p50 ms':>8} {'max ms':>8}")
    worst = 0.0
    for searcher, shape, query, p50, top in rows:
        flag = "  FAIL" if top >= LIMIT_MS else ("  WARN" if top >= WARN_MS else "")
        print(f"{searcher:<20} {shape:<22} {query:<22} {p50:8.1f} {top:8.1f}{flag}")
        worst = max(worst, top)
    print("\nThe MCP's search tool, once per shape (ms, the client's round trip in process):")
    for shape, took in mcp_rows:
        print(f"  {shape:<22} {took:8.1f}")
    print("\nA task save, through cairn.db.tasks in one write (µs):")
    print(f"  {'':<12} {'with the index':>22} {'without':>22}")
    for what, pair in cost.items():
        with_, without = (f"median {m:.0f}, p95 {p:.0f}" for m, p in pair)
        print(f"  {what:<12} {with_:>22} {without:>22}")
    print(f"\nworst max {worst:.1f} ms against {LIMIT_MS:.0f} ms")
    return 1 if worst >= LIMIT_MS else 0


def bearer(client, db: Database, who: int) -> dict[str, str]:
    with db.write() as conn:
        key = api_keys.mint(conn, who, "Bench")
    answer = client.post("/api/v1/auth/token", json={"key_id": key.key_id, "secret": key.secret})
    assert answer.status_code == 200, answer.text
    return {"Authorization": f"Bearer {answer.json()['access_token']}"}


def run_searches(client, db: Database, searcher: str, who: int, made: dict) -> list:
    auth = bearer(client, db, who)

    def get(**params) -> dict:
        answer = client.get(f"/api/v1/search?{urlencode(params)}", headers=auth)
        assert answer.status_code == 200, answer.text
        return answer.json()

    rows = []
    for label, q in queries(made):
        get(q=q)  # warm
        rows.append((searcher, "grouped", label, *timed(lambda q=q: get(q=q))))
    paged = queries(made)
    for label, q in [*paged[:4], paged[5], paged[-2]]:
        for kind in ("task", "project", "person", "team", "comment"):
            page = {"q": q, "kind": kind, "limit": 50}
            first = get(**page)
            rows.append((searcher, f"{kind}, page 1", label, *timed(lambda p=page: get(**p))))
            if first["next"]:
                after = {**page, "cursor": first["next"]}
                rows.append((searcher, f"{kind}, page 2", label, *timed(lambda p=after: get(**p))))
    return rows


def run_tool(client, db: Database, who: int, made: dict, Session) -> list:
    with db.write() as conn:
        key = api_keys.mint(conn, who, "Bench MCP")
    session = Session(client, f"{key.key_id}.{key.secret}")
    rows = []
    shapes = [("grouped", {"query": made["common"]})] + [
        (f"{kind}, page 1", {"query": "s", "kind": kind, "limit": 50})
        for kind in ("task", "comment")
    ]
    for shape, arguments in shapes:
        started = time.perf_counter()
        session.call("search", **arguments)
        rows.append((shape, (time.perf_counter() - started) * 1000))
    return rows


def save_cost(db: Database, made: dict, scratch: Path) -> dict:
    """Median and p95 µs of a title, a notes and a completion save, with the index's triggers
    and, on a copy, without them."""
    copy = scratch / "no-index.db"
    with closing(connect(db.path)) as writer:  # VACUUM INTO writes; the readers can't
        writer.execute("VACUUM INTO ?", (str(copy),))
    bare = Database(copy).open()
    with bare.write() as conn:
        for (name,) in conn.execute(
            "SELECT name FROM sqlite_schema WHERE type = 'trigger' AND name LIKE '%\\_fts\\_%'"
            " ESCAPE '\\'"
        ).fetchall():
            conn.execute(f"DROP TRIGGER {name}")
    rng = random.Random(SEED + 1)
    picked = rng.sample(made["tasks"], SAVES)

    def measure(database: Database) -> dict[str, tuple[float, float]]:
        found = {}
        for what, change in (
            ("title", lambda conn, t, n: tasks.update(conn, t, {"title": f"Renamed {n}"})),
            ("notes", lambda conn, t, n: tasks.update(conn, t, {"notes": f"New notes {n}."})),
            ("completion", lambda conn, t, n: tasks.set_done(conn, t, n % 2 == 0)),
        ):
            took = []
            for n, task_id in enumerate(picked):
                started = time.perf_counter()
                with database.write() as conn:
                    change(conn, task_id, n)
                took.append((time.perf_counter() - started) * 1e6)
            took.sort()
            found[what] = (statistics.median(took), took[int(len(took) * 0.95)])
        return found

    with_index, without = measure(db), measure(bare)
    bare.close()
    return {what: (with_index[what], without[what]) for what in with_index}


if __name__ == "__main__":
    sys.exit(main())
