"""Slice 2: doors, sign-in, sessions, CSRF, rate limits and /admin → People."""

from __future__ import annotations

import pytest

from cairn.auth import doors
from cairn.db import users
from tests.conftest import Browser, join

ADMIN_PW = "correct horse battery"
SECOND_PW = "staple paper clip tree"


@pytest.fixture
def admin(client, settings, browser: Browser):
    """The first admin, joined through a door made as `cairn invite --admin` does."""
    db = client.app.state.db
    door = doors.make(db, settings, purpose="join", email="Ada@Example.org", is_admin=True)
    response = join(browser, door, username="ada", name="Ada Example", password=ADMIN_PW)
    assert response.status_code in (302, 303)
    return users.by_email(db.read, "ada@example.org")


def make_invite(browser: Browser, email: str) -> doors.NewDoor:
    """Make an invite through /admin and read the link and code off the page."""
    import re

    response = browser.post("/admin/doors", {"email": email, "note": "test"}, htmx=True)
    assert response.status_code == 200, response.text
    link = re.search(r"<code>(http[^<]+/door/[^<]+)</code>", response.text)[1]
    code = re.search(r'aria-label="Code">(\d{4} \d{4})<', response.text)[1].replace(" ", "")
    return doors.NewDoor(id=0, purpose="join", email=email, link=link, code=code, expires_at="")


def test_first_admin_joins_through_a_door(admin, browser):
    assert admin.is_admin and admin.username == "ada" and admin.email == "ada@example.org"
    home = browser.get("/")
    assert home.status_code == 200 and "Ada Example" in home.text and "Inbox" in home.text


def test_signed_out_pages_redirect_to_sign_in(browser):
    response = browser.get("/settings", follow_redirects=False)
    assert response.status_code in (302, 303)
    assert response.headers["location"].startswith("/login?next=/settings")


def test_invite_walkthrough_and_its_failures(admin, browser, client):
    door = make_invite(browser, "grace@example.org")
    token = door.link.rsplit("/", 1)[1]
    browser.post("/logout")
    client.cookies.clear()

    # The wrong code, then another email: each costs a try, with the same message.
    wrong_code = browser.post(f"/door/{token}", {"email": "grace@example.org", "code": "00000000"})
    other_email = browser.post(
        f"/door/{token}", {"email": "mallory@example.org", "code": door.code}
    )
    assert wrong_code.status_code == other_email.status_code == 400
    assert (
        "That didn&#39;t match" in wrong_code.text and "That didn&#39;t match" in other_email.text
    )
    row = client.app.state.db.read.execute(
        "SELECT tries_left FROM door WHERE email = 'grace@example.org'"
    ).fetchone()
    assert row["tries_left"] == 3

    # The right email (any case) and code, with spaces, lead to the password screen.
    response = join(
        browser,
        doors.NewDoor(
            0, "join", "Grace@Example.org", door.link, f"{door.code[:4]} {door.code[4:]}", ""
        ),
        username="grace",
        name="Grace Example",
        password=SECOND_PW,
    )
    assert response.status_code in (302, 303)
    assert "Grace Example" in browser.get("/").text

    # The spent link refuses a second use.
    again = browser.get(f"/door/{token}")
    assert again.status_code == 404 and "doesn" in again.text
    walked = browser.post(f"/door/{token}", {"email": "grace@example.org", "code": door.code})
    assert walked.status_code == 403


def test_a_door_locks_after_its_tries(client, settings, browser):
    door = doors.make(client.app.state.db, settings, purpose="join", email="x@example.org")
    token = door.link.rsplit("/", 1)[1]
    for _ in range(settings.door_tries):
        browser.post(f"/door/{token}", {"email": "x@example.org", "code": "12345678"})
    final = browser.post(f"/door/{token}", {"email": "x@example.org", "code": door.code})
    assert final.status_code == 403


def test_a_new_door_revokes_the_old_one(client, settings):
    db = client.app.state.db
    first = doors.make(db, settings, purpose="join", email="y@example.org")
    doors.make(db, settings, purpose="join", email="y@example.org")
    assert not doors.is_open(db, first.link.rsplit("/", 1)[1])


def test_reset_signs_out_old_sessions(admin, browser, client, settings):
    db = client.app.state.db
    old_cookie = client.cookies["cairn_session"]
    door = doors.make(db, settings, purpose="reset", email="ada@example.org")
    token = door.link.rsplit("/", 1)[1]
    browser.post(f"/door/{token}", {"email": "ada@example.org", "code": door.code})
    new_pw = "a brand new passphrase"
    done = browser.post(
        "/door/password", {"password": new_pw, "again": new_pw}, follow_redirects=False
    )
    assert done.status_code in (302, 303)
    # The pass can't be used twice.
    assert browser.get("/door/password").status_code == 403
    # The old session no longer works; the old password fails; the new one works.
    client.cookies.clear()
    client.cookies.set("cairn_session", old_cookie)
    assert browser.get("/", follow_redirects=False).status_code in (302, 303)
    client.cookies.clear()
    assert browser.sign_in("ada", ADMIN_PW).status_code == 400
    assert browser.sign_in("ada", new_pw).status_code in (302, 303)


def test_writes_need_the_csrf_token(admin, client):
    response = client.post("/admin/doors", data={"email": "z@example.org"})
    assert response.status_code == 403


def test_sign_in_is_rate_limited(browser, admin):
    for _ in range(10):
        browser.sign_in("ada", "wrong password")
    assert browser.sign_in("ada", ADMIN_PW).status_code == 429


def test_members_cannot_reach_admin(admin, browser, client):
    door = make_invite(browser, "grace@example.org")
    browser.post("/logout")
    client.cookies.clear()
    join(browser, door, username="grace", name="Grace Example", password=SECOND_PW)
    assert browser.get("/admin/people").status_code == 403


def test_the_last_admin_stays(admin, browser):
    response = browser.post(f"/admin/users/{admin.id}", {"admin": "0"}, htmx=True)
    assert "needs at least one admin" in response.text


def test_change_own_password(admin, browser):
    new_pw = "another long passphrase"
    response = browser.post(
        "/settings/password", {"current": ADMIN_PW, "password": new_pw, "again": new_pw}, htmx=True
    )
    assert "Saved" in response.text
    assert browser.get("/").status_code == 200  # this session got a fresh cookie


def test_admin_system_and_back_up_now(admin, browser, settings):
    page = browser.get("/admin/system")
    assert page.status_code == 200 and "Back up now" in page.text
    made = browser.post("/admin/system/backup", htmx=True)
    assert made.status_code == 200 and "Last backup" in made.text
    assert len(list(settings.backups.glob("*.db"))) == 1


def test_client_ip_header_is_used_when_configured(client, settings):
    from cairn.config import Settings
    from cairn.web.http import client_ip

    class Fake:
        headers = {"cf-connecting-ip": "203.0.113.9"}
        client = None
        app = type("App", (), {"state": type("S", (), {"config": settings})()})()

    assert client_ip(Fake()) == "unknown"
    behind = Settings(**{**settings.__dict__, "client_ip_header": "cf-connecting-ip"})
    Fake.app.state.config = behind
    assert client_ip(Fake()) == "203.0.113.9"
