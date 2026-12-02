"""The forms' limits: sign-in per address, sign-in per account, and doors per address.

This file pins those three. As in `test_token_limits.py`, these tests trust any proxy and send
`X-Forwarded-For`, so two addresses are really two, and the numbers are written out, never read
back from `limits`. They are the limiter's documented values, as the comment in `limits.py`
gives them and, for the per-account ten, as `docs/deploy.md` states it. The window is driven by
a stand-in for the limits' clock. The token exchange's limit is pinned in
`test_token_limits.py`; `/mcp`'s numbers are not yet pinned
(`issues/mcp-limit-literal-coverage.md`).
"""

from __future__ import annotations

import time

import pytest

from cairn.auth import limits, passwords
from cairn.auth.limits import RateLimit
from cairn.db import users
from tests.conftest import make_settings
from tests.test_projects import PASSWORD

A = {"x-forwarded-for": "192.0.2.10"}
B = {"x-forwarded-for": "198.51.100.20"}
SLOW_DOWN = "Too many tries from here. Wait a few minutes, then try again."

TRIES = 10  # per address (sign-in, doors) or per account, within the window, before a refusal
WINDOW = 300  # seconds; a try leaves the window once it is more than this old


@pytest.fixture
def settings(tmp_path):
    """Believe `X-Forwarded-For` from the test client, so each test can pick its address."""
    return make_settings(tmp_path / "data", trusted_proxies="*")


class Clock:
    """Stands in for the `time` module inside `cairn.auth.limits` only."""

    def __init__(self) -> None:
        self.start = float(int(time.monotonic()))
        self.now = self.start

    def monotonic(self) -> float:
        return self.now

    def at(self, seconds: float) -> None:
        self.now = self.start + seconds


@pytest.fixture
def clock(monkeypatch) -> Clock:
    fake = Clock()
    monkeypatch.setattr(limits, "time", fake)
    return fake


@pytest.fixture
def ada(client):
    with client.app.state.db.write() as conn:
        users.create(
            conn,
            username="ada",
            display_name="Ada Example",
            email="ada@example.org",
            password_hash=passwords.hash_password(PASSWORD),
        )
    return "ada"


def sign_in(browser, login: str, password: str, address: dict):
    data = {"login": login, "password": password}
    return browser.post("/login", data, headers=address, follow_redirects=False)


def door(browser, n: int, address: dict):
    """A try at a door that doesn't exist: it counts, and the door limit is all it meets."""
    data = {"email": "x@example.org", "code": "12345678"}
    return browser.post(f"/door/no-such-door-{n}", data, headers=address)


def refused(response) -> bool:
    return response.status_code == 429 and SLOW_DOWN in response.text


# The limiter's surface --------------------------------------------------------------------


def test_the_limiter_offers_one_way_to_count_tries():
    """Record a try with `allow()`, hand a right one back with `forgive()`; nothing else to
    pick up by mistake. `reset()` and `len()` are there for the tests."""
    public = {name for name in vars(RateLimit) if not name.startswith("_")}
    assert public == {"allow", "forgive", "reset"}


# Sign-in, per address -----------------------------------------------------------------------


def test_ten_sign_ins_from_one_address_then_it_waits(browser):
    for n in range(TRIES):  # a different name each time, so no account reaches its limit
        assert sign_in(browser, f"nobody{n}", "x", A).status_code == 400
    assert refused(sign_in(browser, "nobody-else", "x", A))
    assert sign_in(browser, "nobody-else", "x", B).status_code == 400


def test_the_sign_in_stop_holds_five_minutes_and_lifts_just_after(browser, clock):
    for n in range(TRIES):
        sign_in(browser, f"nobody{n}", "x", A)
    clock.at(WINDOW)
    assert refused(sign_in(browser, "nobody-else", "x", A))
    clock.at(WINDOW + 0.5)
    assert sign_in(browser, "nobody-else", "x", A).status_code == 400


# Sign-in, per account -----------------------------------------------------------------------


def test_ten_wrong_passwords_stop_an_account_from_every_address(browser, ada):
    for n in range(TRIES):
        address = {"x-forwarded-for": f"203.0.113.{n + 1}"}
        assert sign_in(browser, ada, "not the password", address).status_code == 400
    assert refused(sign_in(browser, ada, PASSWORD, B))


def test_the_account_stop_holds_five_minutes_and_lifts_just_after(browser, ada, clock):
    for n in range(TRIES):
        sign_in(browser, ada, "not the password", {"x-forwarded-for": f"203.0.113.{n + 1}"})
    clock.at(WINDOW)
    assert refused(sign_in(browser, ada, PASSWORD, B))
    clock.at(WINDOW + 0.5)
    assert sign_in(browser, ada, PASSWORD, B).status_code in (302, 303)


# Doors, per address -------------------------------------------------------------------------


def test_ten_door_tries_from_one_address_then_it_waits(browser):
    for n in range(TRIES):
        assert door(browser, n, A).status_code == 403
    assert refused(door(browser, TRIES, A))
    assert door(browser, TRIES, B).status_code == 403


def test_the_door_stop_holds_five_minutes_and_lifts_just_after(browser, clock):
    for n in range(TRIES):
        door(browser, n, A)
    clock.at(WINDOW)
    assert refused(door(browser, TRIES, A))
    clock.at(WINDOW + 0.5)
    assert door(browser, TRIES, A).status_code == 403
