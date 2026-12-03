"""Slice 8b: responsive and installable (B18): the manifest, the service worker, the offline
page, and the 30-day session that renews as it is used.

The phone itself (the drawer, the sheet, quick-add, no sideways scroll) is driven in a real
browser by `tests/browser/step10.py`, which pytest doesn't collect."""

from __future__ import annotations

import json
import re
from datetime import UTC, datetime, timedelta

import jwt
import pytest
from litestar.security.jwt import Token

from cairn.auth import passwords, sessions
from cairn.db import users
from cairn.web import assets
from tests.test_polish import png_size
from tests.test_projects import PASSWORD

MONTH = 30 * 86400


@pytest.fixture
def db(client):
    return client.app.state.db


@pytest.fixture
def ada(db):
    with db.write() as conn:
        made = users.create(
            conn,
            username="ada",
            display_name="Ada Example",
            email="ada@example.org",
            password_hash=passwords.hash_password(PASSWORD),
        )
    return users.get(db.read, made)


# The manifest ---------------------------------------------------------------------------


def test_the_manifest_is_public_and_names_an_installable_cairn(client):
    response = client.get("/manifest.webmanifest")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("application/manifest+json")
    manifest = json.loads(response.text)
    assert manifest["name"] == manifest["short_name"] == "Cairn"
    assert manifest["start_url"] == "/" and manifest["scope"] == "/"
    assert manifest["display"] == "standalone"
    assert manifest["theme_color"] == manifest["background_color"] == assets.THEME_LIGHT
    dark = manifest["user_preferences"]["color_scheme_dark"]
    assert dark["theme_color"] == assets.THEME_DARK

    purposes = {icon.get("purpose", "any") for icon in manifest["icons"]}
    assert purposes == {"any", "maskable"}
    for icon in manifest["icons"]:
        got = client.get(icon["src"])
        assert got.status_code == 200 and got.headers["content-type"] == icon["type"]
        width, height = (int(n) for n in icon["sizes"].split("x"))
        assert png_size(got.content) == (width, height)


def test_every_page_links_the_manifest_and_the_apple_tags(client, browser, ada):
    for url in ("/login", "/offline"):
        head = client.get(url).text.split("</head>", 1)[0]
        assert '<link rel="manifest" href="/manifest.webmanifest">' in head
        assert "viewport-fit=cover" in head and "interactive-widget=resizes-content" in head
        for meta in (
            '<meta name="mobile-web-app-capable" content="yes">',
            '<meta name="apple-mobile-web-app-capable" content="yes">',
            '<meta name="apple-mobile-web-app-title" content="Cairn">',
            '<meta name="apple-mobile-web-app-status-bar-style" content="default">',
            f'<meta name="theme-color" content="{assets.THEME_LIGHT}"'
            ' media="(prefers-color-scheme: light)">',
            f'<meta name="theme-color" content="{assets.THEME_DARK}"'
            ' media="(prefers-color-scheme: dark)">',
            '<link rel="apple-touch-icon" href="/static/icons/apple-touch-icon.png">',
        ):
            assert meta in head, (url, meta)


# The service worker ---------------------------------------------------------------------


def shell_of(script: str) -> list[str]:
    return json.loads(re.search(r"const SHELL = (\[.*?\]);", script, re.S)[1])


def test_the_service_worker_is_public_uncached_and_scoped_to_the_site(client):
    response = client.get("/sw.js")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/javascript")
    assert "no-cache" in response.headers["cache-control"]
    assert response.headers["service-worker-allowed"] == "/"
    assert f'const CACHE = "cairn-shell-{assets.VERSION}";' in response.text
    # Old versions' caches go when a new worker takes over.
    assert "caches.delete" in response.text and "key !== CACHE" in response.text


def test_the_worker_precaches_only_the_versioned_static_shell(client):
    shell = shell_of(client.get("/sw.js").text)
    assert shell == assets.shell("")
    assert "/offline" in shell
    for url in shell:
        path = url.split("?", 1)[0]
        assert path.startswith("/static/") or path == "/offline", url
        assert not path.startswith(("/api/", "/t/", "/p/", "/teams/", "/admin", "/settings"))
        assert path != "/"
        assert client.get(url).status_code == 200, url
    # The stylesheet and Cairn's script carry this deploy's version.
    assert f"/static/css/cairn.css?v={assets.VERSION}" in shell
    assert f"/static/js/cairn.js?v={assets.VERSION}" in shell


def test_a_page_loads_exactly_the_shell_the_worker_keeps(client, browser, ada):
    browser.sign_in("ada", PASSWORD)
    for url in ("/", "/login", "/offline"):
        page = client.get(url).text
        head = page.split("</head>", 1)[0]
        loaded = re.findall(r'<(?:script src|link rel="stylesheet" href)="([^"]+)"', head)
        assert loaded and set(loaded) <= set(assets.shell("")), (url, loaded)


def test_the_worker_never_caches_pages_fragments_or_answers(client):
    script = client.get("/sw.js").text
    # Navigations go to the network and fall back to the offline page only when it fails;
    # anything else not in the shell is never answered from, or put in, a cache.
    assert 'request.mode === "navigate"' in script
    assert "fetch(request).catch(" in script
    assert script.count("cache.put") == 0 and script.count("cache.add(") == 0


def test_the_offline_page_is_public_static_and_draws_the_mark(client):
    response = client.get("/offline")
    assert response.status_code == 200
    assert "You're offline" in response.text
    assert '<path class="cap"' in response.text
    assert "csrf" not in response.text.lower()
    assert "cairn_session" not in response.headers.get("set-cookie", "")
    assert f'href="{assets.CSS}"' in response.text


def test_the_asset_version_follows_the_files():
    from cairn import __version__

    assert assets.VERSION.startswith(f"{__version__}-") and len(assets.VERSION) > len(__version__)


# The session: 30 days, renewed as it is used -------------------------------------------


def session_from(response) -> str | None:
    for header in response.headers.get_list("set-cookie"):
        if header.startswith(f"{sessions.SESSION_COOKIE}="):
            return header
    return None


def cookie_value(header: str) -> str:
    return header.split(";", 1)[0].split("=", 1)[1].strip('"')


def old_session(settings, user, *, age: timedelta, epoch: int | None = None) -> str:
    """A session cookie issued `age` ago, as the browser would still hold it."""
    issued = datetime.now(UTC) - age
    extras = {"kind": "session", "epoch": user.session_epoch if epoch is None else epoch}
    token = Token(
        sub=str(user.id),
        exp=issued + timedelta(days=sessions.SESSION_DAYS),
        iat=issued,
        extras=extras,
    )
    return token.encode(settings.secret, sessions.ALGORITHM)


def with_cookie(client, value: str):
    client.cookies.clear()
    client.cookies.set(sessions.SESSION_COOKIE, value)


def test_a_session_lasts_thirty_days(browser, ada):
    response = browser.sign_in("ada", PASSWORD)
    header = session_from(response)
    assert f"Max-Age={MONTH}" in header
    token = Token.decode(cookie_value(header), browser.client.app.state.config.secret, "HS256")
    assert timedelta(days=29) < token.exp - datetime.now(UTC) <= timedelta(days=30)


def test_a_day_old_session_is_renewed_on_use(client, settings, ada):
    with_cookie(client, old_session(settings, ada, age=timedelta(days=3)))
    response = client.get("/", follow_redirects=False)
    assert response.status_code == 200
    header = session_from(response)
    assert header is not None and f"Max-Age={MONTH}" in header and "HttpOnly" in header
    renewed = Token.decode(cookie_value(header), settings.secret, "HS256")
    assert renewed.sub == str(ada.id)
    assert renewed.extras == {"kind": "session", "epoch": ada.session_epoch}
    assert datetime.now(UTC) - renewed.iat < timedelta(minutes=1)
    assert renewed.exp - datetime.now(UTC) > timedelta(days=29)
    # htmx fragments renew too; one renewal a day is enough, so a fresh one isn't renewed.
    with_cookie(client, old_session(settings, ada, age=timedelta(days=2)))
    assert session_from(client.get("/", headers={"hx-request": "true"})) is not None
    with_cookie(client, cookie_value(header))
    assert session_from(client.get("/")) is None


def test_a_fresh_session_is_left_alone(browser, ada):
    browser.sign_in("ada", PASSWORD)
    assert browser.get("/").status_code == 200
    assert session_from(browser.get("/")) is None


def test_renewal_keeps_the_epoch_check(client, settings, db, ada):
    with_cookie(client, old_session(settings, ada, age=timedelta(days=3)))
    renewed = cookie_value(session_from(client.get("/")))
    # A new password (or being disabled) bumps the epoch: the renewed cookie ends with it.
    with db.write() as conn:
        users.set_password(conn, ada.id, passwords.hash_password("another long passphrase"))
    with_cookie(client, renewed)
    response = client.get("/", follow_redirects=False)
    assert response.status_code in (302, 303)
    assert session_from(response) is None


def test_an_old_epoch_or_an_expired_session_is_never_renewed(client, settings, db, ada):
    # A session from before a password change: refused, not renewed.
    stale = old_session(settings, ada, age=timedelta(days=3), epoch=ada.session_epoch - 1)
    with_cookie(client, stale)
    response = client.get("/", follow_redirects=False)
    assert response.status_code in (302, 303) and session_from(response) is None

    # A session past its 30 days.
    issued = datetime.now(UTC) - timedelta(days=31)
    expired = jwt.encode(
        {
            "sub": str(ada.id),
            "iat": int(issued.timestamp()),
            "exp": int((issued + timedelta(days=30)).timestamp()),
            "extras": {"kind": "session", "epoch": ada.session_epoch},
        },
        settings.secret,
        algorithm="HS256",
    )
    with_cookie(client, expired)
    response = client.get("/", follow_redirects=False)
    assert response.status_code in (302, 303) and session_from(response) is None

    # A disabled person's session.
    with db.write() as conn:
        users.set_disabled(conn, ada.id, True)
    with_cookie(client, old_session(settings, users.get(db.read, ada.id), age=timedelta(days=3)))
    response = client.get("/", follow_redirects=False)
    assert response.status_code in (302, 303) and session_from(response) is None


def test_signing_out_is_not_undone_by_renewal(client, browser, settings, ada):
    with_cookie(client, old_session(settings, ada, age=timedelta(days=3)))
    response = browser.post("/logout", follow_redirects=False)
    headers = [h for h in response.headers.get_list("set-cookie") if h.startswith("cairn_session")]
    assert len(headers) == 1 and "Max-Age=0" in headers[0]


def test_public_pages_and_the_api_set_no_session(client, settings, ada):
    with_cookie(client, old_session(settings, ada, age=timedelta(days=3)))
    for url in ("/manifest.webmanifest", "/sw.js", "/offline", "/healthz", "/login"):
        assert session_from(client.get(url)) is None, url
    # A browser session doesn't work on the API, so there is nothing there to renew.
    response = client.get("/api/v1/projects")
    assert response.status_code == 401 and session_from(response) is None
