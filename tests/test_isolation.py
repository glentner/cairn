"""A test that starts the app or runs `cairn` leaves nothing behind for the tests after it.

Starting the app sets up logging, and `cairn` adds to cmdkit's error map, as a process does once
when it starts; the suite does both many times in one process. `tests/conftest.py` keeps them from
carrying over. These tests run in file order: each check after the test that would leak, and
each check refuses to pass if the test before it didn't run.
"""

from __future__ import annotations

import logging
import sys
from collections.abc import Iterator

import pytest
from cmdkit.app import Application
from litestar.testing import TestClient

from cairn.config import ConfigError
from tests.conftest import make_settings

ROOT = logging.getLogger()
LITESTAR = logging.getLogger("litestar")

# As the suite found them: collection runs before any test starts an app.
ROOT_LEVEL = ROOT.level
ROOT_HANDLERS = list(ROOT.handlers)
LITESTAR_HANDLERS = list(LITESTAR.handlers)
ERROR_MAP = dict(Application.exceptions)

# The tests that would leak, as they run; the checks after them need them to have run.
RAN: set[str] = set()


def pytests_own(handler: logging.Handler) -> bool:
    return type(handler).__module__.startswith("_pytest.")


def streams(handler: logging.Handler) -> list:
    """The streams a handler writes to, through a queue's listener where it has one."""
    listener = getattr(handler, "listener", None)
    handlers = listener.handlers if listener is not None else [handler]
    return [h.stream for h in handlers if getattr(h, "stream", None) is not None]


def assert_logging_as_the_suite_found_it() -> None:
    reached = [*ROOT.handlers, *LITESTAR.handlers]
    closed = [s for h in reached for s in streams(h) if getattr(s, "closed", False)]
    assert closed == [], f"logging writes to closed streams {closed}"
    assert LITESTAR.handlers == LITESTAR_HANDLERS, (
        f"the litestar logger carries {LITESTAR.handlers}"
    )
    assert LITESTAR.propagate, "the litestar logger keeps its records from pytest"
    added = [h for h in ROOT.handlers if h not in ROOT_HANDLERS and not pytests_own(h)]
    assert added == [], f"the root logger carries {added}"
    assert all(h in ROOT.handlers for h in ROOT_HANDLERS), "pytest's own handlers were dropped"
    assert ROOT.level == ROOT_LEVEL, logging.getLevelName(ROOT.level)


@pytest.fixture(scope="module")
def module_app(tmp_path_factory) -> Iterator[TestClient]:
    """An app that lives for the module, as `tests/test_search.py`'s and others' do."""
    from cairn.web import create_app

    settings = make_settings(tmp_path_factory.mktemp("isolation") / "data")
    with TestClient(app=create_app(settings), base_url="http://127.0.0.1:8000") as client:
        yield client


def test_an_app_that_lives_for_the_module_leaves_logging_as_found(module_app):
    assert module_app.get("/healthz").status_code == 200
    assert_logging_as_the_suite_found_it()


def test_an_app_started_under_capsys(tmp_path, capsys):
    from cairn.web import create_app

    with TestClient(
        app=create_app(make_settings(tmp_path / "data")), base_url="http://127.0.0.1:8000"
    ):
        logging.getLogger("cairn.isolation").warning("while capsys captures")
    RAN.add("capsys app")


def test_the_next_test_finds_logging_as_before(module_app, caplog):
    assert "capsys app" in RAN, "run with the test before it"
    assert_logging_as_the_suite_found_it()
    logging.getLogger("cairn.isolation").warning("after the app's test ended")
    assert "after the app's test ended" in caplog.text
    # Litestar logs a request it can't route through its own logger, in development mode.
    assert module_app.get("/no-such-page").status_code == 404
    assert any(r.name == "litestar" for r in caplog.records), "the litestar logger's records"


def test_caplog_sees_records_logged_after_an_app_starts_in_the_same_test(tmp_path, caplog):
    from cairn.web import create_app

    app = create_app(make_settings(tmp_path / "data"))
    logging.getLogger("cairn.isolation").warning("after create_app")
    assert "after create_app" in caplog.text
    # If Litestar stops building its default from the name the conftest patches, this says so
    # before the rest.
    assert app.logging_config is not None
    assert app.logging_config.configure_root_logger is False


def test_cairn_run_in_process(monkeypatch, capsys):
    from cairn import cli

    monkeypatch.setattr(sys, "argv", ["cairn", "--help"])
    assert cli.main() == 0
    assert ConfigError in Application.exceptions
    RAN.add("cairn")


def test_the_next_test_finds_cmdkits_error_map_as_before():
    assert "cairn" in RAN, "run with the test before it"
    assert Application.exceptions == ERROR_MAP
