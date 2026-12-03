"""The limits on API keys, at the token exchange and at `/mcp`: only wrong tries count, per
client address.

The test client's peer is fixed, so these tests trust any proxy and send `X-Forwarded-For`:
the real `client_ip` path then picks the address, and two addresses are really two.

The limits' numbers are written out here as `docs/api.md` and `docs/mcp.md` state them, never
read back from the limiter's own settings: a test that asks the code what to expect agrees with
whatever the code does. The window is driven by a stand-in for the limits' clock, so its edges
are exact.
"""

from __future__ import annotations

import inspect
import sys
import time
from collections import deque
from collections.abc import Mapping, MutableSequence, Sized
from concurrent.futures import ThreadPoolExecutor
from types import MethodType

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


# /mcp's limit, by the same numbers ----------------------------------------------------------


def bearer(key_id: str, secret: str, address: dict[str, str]) -> dict[str, str]:
    return {**address, "Authorization": f"Bearer {key_id}.{secret}"}


def mcp_miss(client, key: api_keys.NewKey, address: dict[str, str]) -> None:
    answer = initialize(client, bearer(key.key_id, "wrong", address))
    assert answer.status_code == 401, answer.text
    assert answer.json() == NO_MATCH


def mcp_stopped(client, key: api_keys.NewKey, address: dict[str, str]) -> bool:
    """Whether `/mcp` refuses `address`, asked with the right key, which costs nothing."""
    answer = initialize(client, bearer(key.key_id, key.secret, address))
    if answer.status_code == 429:
        assert answer.json() == SLOW_DOWN
        return True
    assert answer.status_code == 200, answer.text
    return False


def test_twenty_wrong_keys_at_mcp_stop_that_address_only(client, key):
    for _ in range(WRONG_TRIES):
        mcp_miss(client, key, B)
    assert mcp_stopped(client, key, B)  # even the right key waits there
    assert not mcp_stopped(client, key, A)  # the same key from elsewhere is heard


def test_right_keys_at_mcp_cost_nothing(client, key):
    """A standing connection sends its key on every request, and a right exchange is no miss."""
    for n in range(WRONG_TRIES + 5):
        assert not mcp_stopped(client, key, A), n
        assert exchange(client, key.key_id, key.secret, A).status_code == 200, n
    for _ in range(WRONG_TRIES):  # all twenty wrong tries are still there
        mcp_miss(client, key, A)
    assert mcp_stopped(client, key, A)


def test_mcp_stop_holds_through_five_minutes_and_lifts_just_after(client, key, clock):
    for _ in range(WRONG_TRIES):  # all at t = 0
        mcp_miss(client, key, B)
    clock.at(WINDOW)  # five minutes old, not more
    assert mcp_stopped(client, key, B)
    clock.at(WINDOW + 0.001)
    assert not mcp_stopped(client, key, B)


def test_a_burst_of_wrong_keys_at_mcp_cant_slip_past_the_limit(client, key):
    """A slot is reserved before the key is checked, so concurrent wrong keys from one address
    get exactly the limit's worth of 401s."""
    from litestar import Request

    from cairn.web.mcp import authenticate

    def attempt(_):
        scope = {
            "type": "http",
            "app": client.app,
            "method": "POST",
            "path": "/mcp",
            "headers": [(b"authorization", f"Bearer {key.key_id}.wrong".encode())],
            "client": ("198.51.100.7", 1),
            "query_string": b"",
            "litestar_app": client.app,
        }
        return authenticate(Request(scope))[0]

    with ThreadPoolExecutor(max_workers=32) as pool:
        statuses = list(pool.map(attempt, range(100)))
    assert statuses.count(401) == WRONG_TRIES
    assert statuses.count(429) == 100 - WRONG_TRIES


# The exchange and /mcp keep separate counts -------------------------------------------------


def test_misses_at_the_exchange_dont_spend_mcp_tries(client, key):
    for _ in range(WRONG_TRIES):
        miss(client, key.key_id, B)
    assert stopped(client, key, B)
    assert initialize(client, bearer(key.key_id, key.secret, B)).status_code == 200
    for _ in range(WRONG_TRIES):  # /mcp's own allowance is all still there
        assert initialize(client, bearer(key.key_id, "wrong", B)).status_code == 401
    assert initialize(client, bearer(key.key_id, key.secret, B)).status_code == 429


def test_misses_at_mcp_dont_spend_the_exchanges_tries(client, key):
    for _ in range(WRONG_TRIES):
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


# No limit keyed on the key id, at any size ---------------------------------------------------
#
# Wrong tries are limited per address, and there is no limit per key id, so knowing a key's id
# can't hold up its owner. An example only reaches as far as the tries it sends, so a limit on
# one key id sized above them would pass every test above, and so would one that counts only the
# tries an address is refused. Each test below sends wrong tries and refused ones. The first
# sends them from many addresses; the other two look at what the exchange keeps and asks, which
# holds at any size.

ELSEWHERE = 53  # addresses, each sending one wrong try short of its own limit
SPENT = {"x-forwarded-for": "198.51.100.30"}  # an address that has used up its tries


def spend(client, address: dict[str, str]) -> None:
    """Use up `address`'s wrong tries, on key ids nobody has, one each."""
    for n in range(WRONG_TRIES):
        miss(client, f"ck_spent{n:08d}", address)


def refused(client, key_id: str, address: dict[str, str]) -> None:
    answer = exchange(client, key_id, "wrong", address)
    assert answer.status_code == 429, answer.text
    assert answer.json() == SLOW_DOWN


def test_wrong_tries_from_many_addresses_dont_stop_the_right_key(client, key, clock):
    """Wrong tries for one key id from many addresses, each under its own limit and over a
    thousand in all, then twice the limit's worth refused at an address that has spent its own,
    inside one window: the owner still gets a token from a fresh address."""
    for n in range(ELSEWHERE):
        address = {"x-forwarded-for": f"203.0.113.{n + 1}"}
        for _ in range(WRONG_TRIES - 1):
            miss(client, key.key_id, address)
    spend(client, SPENT)
    for _ in range(2 * WRONG_TRIES):
        refused(client, key.key_id, SPENT)
    assert exchange(client, key.key_id, key.secret, A).status_code == 200


def asked_of_limits(monkeypatch) -> list[tuple[int, str, str]]:
    """Every (limit, method, key) a `RateLimit` is asked about from here on, in order."""
    asked: list[tuple[int, str, str]] = []
    for method in ("allow", "forgive"):
        real = getattr(limits.RateLimit, method)

        def spy(self, key, *rest, _real=real, _method=method):
            asked.append((id(self), _method, key))
            return _real(self, key, *rest)

        monkeypatch.setattr(limits.RateLimit, method, spy)
    return asked


def test_the_limits_asked_dont_depend_on_the_key_id(client, db, monkeypatch):
    """For two keys of two people, a wrong try and a right one from one address, and a try
    refused at an address that has spent its own: the limits are asked the same questions both
    times, so none of them counts per key or per owner, on wrong, refused or right tries."""
    spend(client, SPENT)
    asked = asked_of_limits(monkeypatch)
    rounds = []
    for name in ("cy", "di"):
        made = new_key(db, person(db, name))
        asked.clear()
        miss(client, made.key_id, A)
        refused(client, made.key_id, SPENT)
        assert exchange(client, made.key_id, made.secret, A).status_code == 200
        rounds.append(list(asked))
    assert any(key == A["x-forwarded-for"] for _, _, key in rounds[0])  # the spy sees the limit
    assert rounds[0] == rounds[1]


SCALARS = (str, bytes, int, float, bool, type(None))


def state_entries(app) -> dict[str, str]:
    """Every keyed entry in the state Cairn holds, as path -> a fingerprint of its value.

    The walk starts from the globals of Cairn's modules and from the app's `state`, and goes into
    mappings, sets, lists, tuples and deques, the attributes of objects of Cairn's own classes,
    the object behind a bound method, and the size of a `functools.cache`. Objects of other
    libraries are not entered. A scalar is fingerprinted by its value and a container by its size,
    so an entry "changes" when it is added or its value or size moves. A mapping's entries are
    its keys, and a list's (or a tuple's, a `bytearray`'s, an `array`'s, a fixed-length deque's)
    are its places, so a count held in either is seen, whether the container grows or only its
    values move."""
    entries: dict[str, str] = {}
    seen: set[int] = set()
    stack: list[tuple[str, object]] = [
        (name, vars(module))
        for name, module in list(sys.modules.items())
        if name == "cairn" or name.startswith("cairn.")
    ]
    stack.append(("app.state", app.state))

    def mark(value: object) -> str:
        if isinstance(value, SCALARS):
            return repr(value)
        size = len(value) if isinstance(value, Sized) else ""
        return f"{type(value).__qualname__}:{size}"

    while stack:
        where, obj = stack.pop()
        if isinstance(obj, SCALARS) or id(obj) in seen:
            continue
        seen.add(id(obj))
        if isinstance(obj, Mapping):
            for key, value in list(obj.items()):
                entries[f"{where}[{key!r}]"] = mark(value)
                stack.append((f"{where}[{key!r}]", value))
        elif isinstance(obj, (MutableSequence, tuple)) and getattr(obj, "maxlen", 0) is not None:
            # A list keeps its places, so each place is an entry, as a mapping's key is: a table
            # of counts that never grows changes only in its values. So does a deque of a fixed
            # length. A deque that grows is a queue, whose places shift as it is used (a limit's
            # times), so it is walked as a collection, below.
            entries[where] = mark(obj)
            for at, member in enumerate(list(obj)):
                entries[f"{where}[{at}]"] = mark(member)
                stack.append((f"{where}[{at}]", member))
        elif isinstance(obj, (set, frozenset, deque)):
            members = list(obj)
            entries[where] = mark(obj)
            for member in members:
                if isinstance(member, (str, int, tuple)) and not isinstance(member, bool):
                    entries[f"{where} has {member!r}"] = ""
            stack += [(f"{where}[]", member) for member in members]
        elif isinstance(obj, MethodType):
            stack.append((f"{where}.__self__", obj.__self__))
        elif callable(getattr(obj, "cache_info", None)):
            entries[f"{where}()"] = repr(obj.cache_info().currsize)
        elif type(obj).__module__.startswith("cairn") and hasattr(obj, "__dict__"):
            stack.append((f"{where}.", vars(obj)))
    return entries


def changed(before: dict[str, str], after: dict[str, str]) -> set[str]:
    return {path for path, mark in after.items() if before.get(path) != mark}


def test_wrong_tries_for_another_key_change_nothing_new_in_memory(client, db, clock):
    """The same tries from the same addresses, first for one person's key, then for another's:
    wrong ones from two addresses, and ones refused at an address that has spent its own. The
    second round changes nothing in the app's memory that the first left alone. So nothing is
    kept per key id or per owner, whatever size a limit on it would have. (A count per address
    and key id together would trip this too; the exchange keeps none.) The limits' clock stands
    still, so a sweep due runs on the first try, before the first look, and never again."""
    keys = [new_key(db, person(db, name)) for name in ("cy", "di")]
    spend(client, SPENT)
    snapshots = [state_entries(client.app)]
    for made in keys:
        for address in (A, B):
            for _ in range(2):
                miss(client, made.key_id, address)
        for _ in range(2):
            refused(client, made.key_id, SPENT)
        snapshots.append(state_entries(client.app))
    first, second = changed(*snapshots[:2]), changed(*snapshots[1:])
    assert any(repr(A["x-forwarded-for"]) in path for path in first)  # the walk reaches the limit
    assert second - first == set()
