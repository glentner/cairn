"""The token exchange's limit: only wrong tries count, per client address.

The test client's peer is fixed, so these tests trust any proxy and send `X-Forwarded-For`:
the real `client_ip` path then picks the address, and two addresses are really two.

The limit's numbers are written out here as the API docs state them, never read back from
`limits.TOKENS`: a test that asks the code what to expect agrees with whatever the code does.
The window is driven by a stand-in for the limits' clock, so its edges are exact.
"""

from __future__ import annotations

import inspect
import time
from concurrent.futures import ThreadPoolExecutor

import pytest

from cairn.auth import limits, passwords
from cairn.db import api_keys, users
from cairn.web.api import token
from tests.conftest import make_settings
from tests.test_mcp import initialize
from tests.test_projects import PASSWORD

A = {"x-forwarded-for": "192.0.2.10"}
B = {"x-forwarded-for": "198.51.100.20"}
SLOW_DOWN = {"error": "Too many tries. Wait a few minutes, then try again."}
NO_MATCH = {"error": "That key id and secret didn't work."}

WRONG_TRIES = 20  # from one address, within the window, before it is refused
WINDOW = 300  # seconds; a try leaves the window once it is more than this old


@pytest.fixture
def settings(tmp_path):
    """Believe `X-Forwarded-For` from the test client, so each test can pick its address."""
    return make_settings(tmp_path / "data", trusted_proxies="*")


@pytest.fixture
def db(client):
    return client.app.state.db


class Clock:
    """Stands in for the `time` module inside `cairn.auth.limits` only, so the app's event
    loop keeps the real clock. Starts on a whole second, so `at(300)` is exactly 300 s on."""

    def __init__(self) -> None:
        self.start = float(int(time.monotonic()))
        self.now = self.start

    def monotonic(self) -> float:
        return self.now

    def at(self, seconds: float) -> None:
        """Set the time to `seconds` after the test began."""
        self.now = self.start + seconds


@pytest.fixture
def clock(monkeypatch) -> Clock:
    fake = Clock()
    monkeypatch.setattr(limits, "time", fake)
    return fake


def person(db, name: str) -> int:
    with db.write() as conn:
        return users.create(
            conn,
            username=name,
            display_name=f"{name.capitalize()} Example",
            email=f"{name}@example.org",
            password_hash=passwords.hash_password(PASSWORD),
        )


@pytest.fixture
def bo(db) -> int:
    return person(db, "bo")


def new_key(db, user_id: int, label: str = "Laptop") -> api_keys.NewKey:
    with db.write() as conn:
        return api_keys.mint(conn, user_id, label)


@pytest.fixture
def key(db, bo) -> api_keys.NewKey:
    return new_key(db, bo)


def exchange(client, key_id: str, secret: str, address: dict[str, str]):
    return client.post(
        "/api/v1/auth/token", json={"key_id": key_id, "secret": secret}, headers=address
    )


def miss(client, key_id: str, address: dict[str, str]) -> None:
    answer = exchange(client, key_id, "wrong", address)
    assert answer.status_code == 401, answer.text
    assert answer.json() == NO_MATCH


def stopped(client, key: api_keys.NewKey, address: dict[str, str]) -> bool:
    """Whether `address` is refused, asked with the right key, which costs nothing if heard."""
    answer = exchange(client, key.key_id, key.secret, address)
    if answer.status_code == 429:
        assert answer.json() == SLOW_DOWN
        return True
    assert answer.status_code == 200, answer.text
    return False


def test_wrong_tries_from_elsewhere_dont_stop_the_right_key(client, key):
    for _ in range(10):
        miss(client, key.key_id, B)
    assert exchange(client, key.key_id, key.secret, A).status_code == 200


def test_twenty_wrong_secrets_for_one_key_stop_that_address(client, key):
    for _ in range(WRONG_TRIES):
        miss(client, key.key_id, B)
    for secret in ("wrong", key.secret):
        slowed = exchange(client, key.key_id, secret, B)
        assert slowed.status_code == 429 and slowed.json() == SLOW_DOWN


def test_twenty_unknown_key_ids_stop_that_address(client, key):
    for n in range(WRONG_TRIES):
        miss(client, f"ck_unknown{n:06d}", B)
    for secret in ("wrong", key.secret):
        slowed = exchange(client, key.key_id, secret, B)
        assert slowed.status_code == 429 and slowed.json() == SLOW_DOWN


def test_a_burst_of_wrong_tries_cant_slip_past_the_limit(client, key):
    """A slot is reserved before the key is checked, so concurrent misses from one address
    get exactly the limit's worth of 401s."""
    from litestar import Request

    app = client.app
    handler = inspect.unwrap(token.token.fn)  # the plain function, run here in each thread

    def attempt(n):
        scope = {
            "type": "http",
            "app": app,
            "method": "POST",
            "path": "/api/v1/auth/token",
            "headers": [],
            "client": ("198.51.100.7", 1),
            "query_string": b"",
            "litestar_app": app,
        }
        data = token.schemas.TokenRequest(key_id=f"ck_burst{n:08d}", secret="wrong")
        answer = handler(Request(scope), app.state.db, app.state.config, data)
        return answer.status_code

    with ThreadPoolExecutor(max_workers=32) as pool:
        statuses = list(pool.map(attempt, range(100)))
    assert statuses.count(401) == WRONG_TRIES
    assert statuses.count(429) == 100 - WRONG_TRIES


def test_a_stopped_address_doesnt_stop_the_key_elsewhere(client, key):
    for _ in range(WRONG_TRIES):
        miss(client, key.key_id, B)
    assert exchange(client, key.key_id, key.secret, B).status_code == 429
    assert exchange(client, key.key_id, key.secret, A).status_code == 200


def test_every_refusal_is_the_same_with_tries_spent_or_not(client, db, bo, key):
    revoked = new_key(db, bo, "Old laptop")
    with db.write() as conn:
        api_keys.revoke(conn, bo, revoked.id)
    cy = person(db, "cy")
    cys = new_key(db, cy)
    with db.write() as conn:
        users.set_disabled(conn, cy, True)
    tries = [
        (key.key_id, "wrong"),
        ("ck_nothinghere000", key.secret),
        (revoked.key_id, revoked.secret),
        (cys.key_id, cys.secret),
    ]
    fresh = {"x-forwarded-for": "203.0.113.30"}
    spent = {"x-forwarded-for": "203.0.113.40"}
    for n in range(WRONG_TRIES - len(tries) - 1):
        miss(client, f"ck_spending{n:06d}", spent)
    for address in (fresh, spent):
        for key_id, secret in tries:
            answer = exchange(client, key_id, secret, address)
            assert answer.status_code == 401, (address, key_id)
            assert answer.json() == NO_MATCH


def test_right_exchanges_cost_nothing(client, key):
    for n in range(WRONG_TRIES + 5):
        assert exchange(client, key.key_id, key.secret, A).status_code == 200, n


def test_right_exchanges_for_several_keys_cost_nothing(client, db, bo):
    keys = [new_key(db, bo, f"Machine {n}") for n in range(3)]
    for n in range(WRONG_TRIES + 5):
        made = keys[n % len(keys)]
        assert exchange(client, made.key_id, made.secret, A).status_code == 200, n


# The window, on the stand-in clock ----------------------------------------------------------


def test_the_stop_holds_through_five_minutes_and_lifts_just_after(client, key, clock):
    for _ in range(WRONG_TRIES):  # all at t = 0
        miss(client, key.key_id, B)
    for t in (60, WINDOW - 1, WINDOW):  # at 300 s the tries are five minutes old, not more
        clock.at(t)
        assert stopped(client, key, B), t
    assert not stopped(client, key, A)  # only B is held
    clock.at(WINDOW + 0.001)
    assert not stopped(client, key, B)
    for _ in range(WRONG_TRIES):  # all twenty aged out together: twenty more are heard
        miss(client, key.key_id, B)
    assert stopped(client, key, B)


def test_spread_tries_come_back_one_at_a_time_as_each_ages_out(client, key, clock):
    for n in range(WRONG_TRIES):  # t = 0, 15, ..., 285: twenty inside one window
        clock.at(15 * n)
        miss(client, f"ck_spread{n:08d}", B)
    assert stopped(client, key, B)
    clock.at(WINDOW)  # the first is exactly five minutes old: still in
    assert stopped(client, key, B)
    clock.at(WINDOW + 0.001)  # now it is out, and only it
    miss(client, key.key_id, B)
    assert stopped(client, key, B)
    clock.at(WINDOW + 15.001)  # the second is out too
    assert not stopped(client, key, B)  # a right key is heard and spends nothing
    miss(client, key.key_id, B)
    assert stopped(client, key, B)


def test_a_right_exchange_gives_back_only_the_slot_it_took(client, key, clock):
    """A right exchange holds a slot while its key is checked and returns that same slot, so it
    never takes a wrong try out of the window early, nor keeps a place in it."""
    for _ in range(WRONG_TRIES - 1):  # nineteen at t = 0
        miss(client, key.key_id, B)
    clock.at(200)
    for n in range(5):
        assert exchange(client, key.key_id, key.secret, B).status_code == 200, n
    miss(client, key.key_id, B)  # the twentieth wrong try, at t = 200
    assert stopped(client, key, B)
    clock.at(WINDOW + 0.001)  # the nineteen from t = 0 are out; the one from t = 200 is not
    for _ in range(WRONG_TRIES - 1):
        miss(client, key.key_id, B)
    assert stopped(client, key, B)
    clock.at(200 + WINDOW + 0.001)  # and it leaves on time
    miss(client, key.key_id, B)
    assert stopped(client, key, B)


# The exchange and /mcp keep separate counts -------------------------------------------------


def bearer(key_id: str, secret: str, address: dict[str, str]) -> dict[str, str]:
    return {**address, "Authorization": f"Bearer {key_id}.{secret}"}


def test_misses_at_the_exchange_dont_spend_mcp_tries(client, key):
    for _ in range(WRONG_TRIES):
        miss(client, key.key_id, B)
    assert stopped(client, key, B)
    assert initialize(client, bearer(key.key_id, key.secret, B)).status_code == 200
    for _ in range(limits.MCP.attempts):  # /mcp's own allowance is all still there
        assert initialize(client, bearer(key.key_id, "wrong", B)).status_code == 401
    assert initialize(client, bearer(key.key_id, key.secret, B)).status_code == 429


def test_misses_at_mcp_dont_spend_the_exchanges_tries(client, key):
    for _ in range(limits.MCP.attempts):
        assert initialize(client, bearer(key.key_id, "wrong", B)).status_code == 401
    assert initialize(client, bearer(key.key_id, key.secret, B)).status_code == 429
    assert not stopped(client, key, B)
    for _ in range(WRONG_TRIES):  # the exchange's own twenty are all still there
        miss(client, key.key_id, B)
    assert stopped(client, key, B)


# The limiter under the exchange: which keys a sweep forgets ----------------------------------


def test_a_sweep_keeps_a_key_with_a_try_still_in_the_window(clock):
    limit = limits.RateLimit(attempts=2, seconds=300)  # made on the stand-in clock
    clock.at(1)
    assert limit.allow("a")
    clock.at(200)
    assert limit.allow("a")
    clock.at(302)  # a sweep runs; a's first try is out of the window, its second is not
    assert limit.allow("a")
    assert not limit.allow("a")


def test_a_sweep_keeps_a_key_whose_newest_try_is_exactly_one_window_old(clock):
    limit = limits.RateLimit(attempts=2, seconds=300)
    clock.at(1)
    assert limit.allow("a") and limit.allow("a")
    clock.at(301)  # a sweep runs; a's tries are 300 s old, not more
    assert not limit.allow("a")
    clock.at(301.001)
    assert limit.allow("a")


def test_a_key_whose_slot_was_handed_back_is_swept_cleanly(clock):
    limit = limits.RateLimit(attempts=2, seconds=300)
    clock.at(1)
    assert limit.allow("a")
    limit.forgive("a")  # a remembered key with no tries left in it
    clock.at(302)
    assert limit.allow("b")  # the sweep runs over it
    assert len(limit) == 1
