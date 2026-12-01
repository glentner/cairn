"""The token exchange's limit: only wrong tries count, per client address.

The test client's peer is fixed, so these tests trust any proxy and send `X-Forwarded-For`:
the real `client_ip` path then picks the address, and two addresses are really two.
"""

from __future__ import annotations

import inspect
from concurrent.futures import ThreadPoolExecutor

import pytest

from cairn.auth import limits, passwords
from cairn.db import api_keys, users
from cairn.web.api import token
from tests.conftest import make_settings
from tests.test_projects import PASSWORD

A = {"x-forwarded-for": "192.0.2.10"}
B = {"x-forwarded-for": "198.51.100.20"}
SLOW_DOWN = {"error": "Too many tries. Wait a few minutes, then try again."}
NO_MATCH = {"error": "That key id and secret didn't work."}


@pytest.fixture
def settings(tmp_path):
    """Believe `X-Forwarded-For` from the test client, so each test can pick its address."""
    return make_settings(tmp_path / "data", trusted_proxies="*")


@pytest.fixture
def db(client):
    return client.app.state.db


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


def test_wrong_tries_from_elsewhere_dont_stop_the_right_key(client, key):
    for _ in range(10):
        miss(client, key.key_id, B)
    assert exchange(client, key.key_id, key.secret, A).status_code == 200


def test_twenty_wrong_secrets_for_one_key_stop_that_address(client, key):
    for _ in range(limits.TOKENS.attempts):
        miss(client, key.key_id, B)
    for secret in ("wrong", key.secret):
        slowed = exchange(client, key.key_id, secret, B)
        assert slowed.status_code == 429 and slowed.json() == SLOW_DOWN


def test_twenty_unknown_key_ids_stop_that_address(client, key):
    for n in range(limits.TOKENS.attempts):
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
    assert statuses.count(401) == limits.TOKENS.attempts
    assert statuses.count(429) == 100 - limits.TOKENS.attempts


def test_a_stopped_address_doesnt_stop_the_key_elsewhere(client, key):
    for _ in range(limits.TOKENS.attempts):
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
    for n in range(limits.TOKENS.attempts - len(tries) - 1):
        miss(client, f"ck_spending{n:06d}", spent)
    for address in (fresh, spent):
        for key_id, secret in tries:
            answer = exchange(client, key_id, secret, address)
            assert answer.status_code == 401, (address, key_id)
            assert answer.json() == NO_MATCH


def test_right_exchanges_cost_nothing(client, key):
    for n in range(limits.TOKENS.attempts + 5):
        assert exchange(client, key.key_id, key.secret, A).status_code == 200, n


def test_right_exchanges_for_several_keys_cost_nothing(client, db, bo):
    keys = [new_key(db, bo, f"Machine {n}") for n in range(3)]
    for n in range(limits.TOKENS.attempts + 5):
        made = keys[n % len(keys)]
        assert exchange(client, made.key_id, made.secret, A).status_code == 200, n
