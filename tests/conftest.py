"""Shared fixtures: a settings object on a temporary data directory, the database, the app."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from litestar.testing import TestClient

from cairn.config import DEFAULTS, Settings
from cairn.db import Database
from cairn.db.migrate import migrate


def make_settings(data: Path, **overrides) -> Settings:
    from cmdkit.config import Configuration, Namespace

    layer = {"mode": "development", "data": str(data), "backup": {"interval": "0", "keep": 5}}
    config = Configuration(default=Namespace(DEFAULTS), test=Namespace(layer))
    settings = Settings.build(config)
    return settings if not overrides else Settings(**{**settings.__dict__, **overrides})


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return make_settings(tmp_path / "data")


@pytest.fixture
def db(settings: Settings) -> Iterator[Database]:
    with Database(settings.database) as database:
        migrate(database, settings.backups)
        yield database


@pytest.fixture
def client(settings: Settings) -> Iterator[TestClient]:
    from cairn.web import create_app

    with TestClient(app=create_app(settings), base_url="http://127.0.0.1:8000") as test_client:
        yield test_client


@pytest.fixture(autouse=True)
def _fresh_rate_limits():
    from cairn.auth import limits

    for limit in (
        limits.SIGN_IN,
        limits.ACCOUNT,
        limits.DOORS,
        limits.TOKENS,
        limits.TOKEN_KEYS,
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
