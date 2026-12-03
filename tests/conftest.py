"""Shared fixtures: a settings object on a temporary data directory, the database, the app.

Every test that made a database through `db` or `client` ends by checking the search index
agrees with what it indexes (`assert_index_in_step`), so a write that slips past the index's
triggers fails whichever test made it.

`--shard I/N` runs one of CI's shards of the suite: whole test files, split by `tests/shards.py`.

Starting the app or running `cairn` sets process-wide state a process sets once, as it starts: its
logging, and cmdkit's error map. Two fixtures keep that from carrying from one test to the next.
"""

from __future__ import annotations

import os
import sqlite3
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path

import litestar.app
import pytest
from cmdkit.app import Application
from litestar.logging.config import LoggingConfig
from litestar.testing import TestClient

from cairn.config import DEFAULTS, Settings
from cairn.db import Database
from cairn.db.migrate import available, migrate
from tests import shards


def pytest_addoption(parser: pytest.Parser) -> None:
    parser.addoption(
        "--shard",
        metavar="I/N",
        type=shards.option,
        help="run only shard I of N of the whole suite, as CI does (tests/shards.py)",
    )


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    """Under `--shard`, the tests of other shards are deselected, as `-k` deselects."""
    if config.getoption("shard") is None:
        return
    keep = shards.select([item.nodeid for item in items], *config.getoption("shard"))
    config.hook.pytest_deselected(items=[item for item in items if item.nodeid not in keep])
    items[:] = [item for item in items if item.nodeid in keep]


def make_settings(data: Path, **overrides) -> Settings:
    from cmdkit.config import Configuration, Namespace

    layer = {"mode": "development", "data": str(data), "backup": {"interval": "0", "keep": 5}}
    config = Configuration(default=Namespace(DEFAULTS), test=Namespace(layer))
    settings = Settings.build(config)
    return settings if not overrides else Settings(**{**settings.__dict__, **overrides})


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return make_settings(tmp_path / "data")


SEARCH_TABLES = {"task_fts", "project_fts", "user_fts", "team_fts", "comment_fts"}


def assert_index_in_step(conn: sqlite3.Connection) -> None:
    """The search index agrees with what it indexes: FTS5's own check, row by row, on every
    index (`PRAGMA quick_check` passes an index out of step). From the search migration on,
    all five must be there, so a missing one can't pass as nothing to check."""
    names = {
        r[0]
        for r in conn.execute(
            "SELECT name FROM sqlite_schema WHERE type = 'table' AND sql LIKE 'CREATE VIRTUAL%'"
        )
    }
    search = next((m.version for m in available() if m.name.endswith("_search.sql")), None)
    if search is not None and conn.execute("PRAGMA user_version").fetchone()[0] >= search:
        assert names >= SEARCH_TABLES, f"missing: {SEARCH_TABLES - names}"
    for name in sorted(names & SEARCH_TABLES):
        conn.execute(f"INSERT INTO {name} ({name}, rank) VALUES ('integrity-check', 1)")


def index_in_step(database: Database) -> None:
    """`assert_index_in_step` on an open database, on its writer: the check is an INSERT, which
    a read-only connection refuses."""
    with database.write() as conn:
        assert_index_in_step(conn)


@pytest.fixture
def db(settings: Settings) -> Iterator[Database]:
    with Database(settings.database) as database:
        migrate(database, settings.backups)
        yield database
        index_in_step(database)


@pytest.fixture
def client(settings: Settings) -> Iterator[TestClient]:
    from cairn.web import create_app

    with TestClient(app=create_app(settings), base_url="http://127.0.0.1:8000") as test_client:
        yield test_client
        index_in_step(test_client.app.state.db)


@dataclass
class LogsThroughPytest(LoggingConfig):
    """Litestar's default logging, except that the root logger stays pytest's and the `litestar`
    logger hands its records up to it rather than to a handler of its own."""

    configure_root_logger: bool = False
    loggers: dict = field(
        default_factory=lambda: {"litestar": {"level": "INFO", "handlers": [], "propagate": True}}
    )


@pytest.fixture(scope="session", autouse=True)
def _app_logs_through_pytest() -> Iterator[None]:
    """An app given no logging config takes Litestar's default, which binds a handler to whatever
    `sys.stderr` is (under `capsys`, a stream closed when the test ends) and puts it on the root
    logger in place of pytest's, `caplog`'s among them. So every app in the session gets
    `LogsThroughPytest` instead, through `litestar.app.LoggingConfig`, the name `Litestar.__init__`
    builds its default from: a Litestar internal. If an upgrade moves it, the patch raises; if
    Litestar stops building from it, `tests/test_isolation.py` fails. Session-wide, so
    module-scoped apps get it too."""
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(litestar.app, "LoggingConfig", LogsThroughPytest)
        yield


@pytest.fixture(autouse=True)
def _cmdkit_error_map_per_test(monkeypatch):
    """`cairn`'s `main` adds Cairn's errors to `Application.exceptions`, which every cmdkit
    command shares; each test gets its own copy."""
    monkeypatch.setattr(Application, "exceptions", dict(Application.exceptions))


@pytest.fixture(autouse=True)
def _no_bucket_from_the_environment(monkeypatch):
    """A developer's own `CAIRN_BUCKET_*` settings never reach a test, so no test can copy to a
    real bucket; tests that want one point it at the fake (`tests/s3fake.py`)."""
    for name in [name for name in os.environ if name.startswith("CAIRN_BUCKET_")]:
        monkeypatch.delenv(name)


@pytest.fixture(autouse=True)
def _fresh_rate_limits():
    from cairn.auth import limits

    for limit in (
        limits.SIGN_IN,
        limits.ACCOUNT,
        limits.DOORS,
        limits.TOKENS,
        limits.MCP,
    ):
        limit.reset()


class Browser:
    """A test client that behaves like a browser: it carries the CSRF token on writes."""

    def __init__(self, client: TestClient) -> None:
        self.client = client

    def csrf(self) -> str:
        if "cairn_csrf" not in self.client.cookies:
            self.client.get("/login")
        return self.client.cookies["cairn_csrf"]

    def get(self, url: str, **kwargs):
        return self.client.get(url, **kwargs)

    def post(self, url: str, data: dict | None = None, htmx: bool = False, **kwargs):
        headers = {"x-csrftoken": self.csrf(), **kwargs.pop("headers", {})}
        if htmx:
            headers["hx-request"] = "true"
        return self.client.post(url, data=data or {}, headers=headers, **kwargs)

    def sign_in(self, login: str, password: str):
        return self.post("/login", {"login": login, "password": password}, follow_redirects=False)


@pytest.fixture
def browser(client: TestClient) -> Browser:
    return Browser(client)


def join(browser: Browser, door, *, username: str, name: str, password: str):
    """Walk an invite door and choose a password; returns the final response."""
    token = door.link.rsplit("/", 1)[1]
    walked = browser.post(
        f"/door/{token}", {"email": door.email, "code": door.code}, follow_redirects=False
    )
    assert walked.status_code in (302, 303), walked.text
    return browser.post(
        "/door/password",
        {"username": username, "display_name": name, "password": password, "again": password},
        follow_redirects=False,
    )
