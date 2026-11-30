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
