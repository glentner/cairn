"""Sessions and tokens: signed JWTs, checked against the database on every request.

* A browser session is a JWT in an `HttpOnly`, `SameSite=Lax` cookie (`Secure` except in
  plain-http development). It carries the user's `session_epoch`; bumping the epoch (a new
  password, being disabled) signs that person out everywhere. It lasts 30 days and renews as
  it is used (B18: an installed app on a phone keeps its own cookies, so signing in again
  there should be rare): `renew_session` re-issues one more than a day old.
* An API token is a short-lived JWT sent as `Authorization: Bearer …`, minted from an API key
  at `POST /api/v1/auth/token`. It also names its key, so revoking the key ends it.
* A door pass is a 15-minute JWT in its own cookie, scoped to `/door`: proof that someone
  just walked through a door and may now choose a password.

Browser sessions work only on the web pages and API tokens only under `/api/v1`.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

from litestar.connection import ASGIConnection
from litestar.datastructures import Cookie, MutableScopeHeaders
from litestar.security.jwt import JWTCookieAuth, Token
from litestar.types import Message, Scope

from cairn.config import Settings
from cairn.db import users
from cairn.db.users import User

SESSION_COOKIE = "cairn_session"
SESSION_DAYS = 30
SESSION_RENEW_AFTER = timedelta(days=1)
API_TOKEN_MINUTES = 60
DOOR_PASS_COOKIE = "cairn_door"
ALGORITHM = "HS256"

PUBLIC_PATHS = [
    "^/healthz$",
    "^/static/",
    "^/login$",
    "^/door/",
    "^/api/v1/auth/token$",
    "^/manifest\\.webmanifest$",
    "^/sw\\.js$",
    "^/offline$",
    "^/mcp/?$",  # the MCP checks the API key itself on every request (cairn.web.mcp)
]


def _retrieve_user(token: Token, connection: ASGIConnection[Any, Any, Any, Any]) -> User | None:
    db = connection.app.state.db
    kind = token.extras.get("kind")
    on_api = connection.scope["path"].startswith("/api/")
    if kind != ("api" if on_api else "session"):
        return None
    try:
        user = users.get(db.read, int(token.sub))
    except ValueError:
        return None
    if user is None or user.disabled or token.extras.get("epoch") != user.session_epoch:
        return None
    if kind == "api":
        key_ok = db.read.execute(
            "SELECT 1 FROM api_key WHERE key_id = ? AND user_id = ? AND revoked_at IS NULL",
            (token.extras.get("key"), user.id),
        ).fetchone()
        if key_ok is None:
            return None
    return user


def build_auth(config: Settings) -> JWTCookieAuth[User, Token]:
    return JWTCookieAuth[User, Token](
        retrieve_user_handler=_retrieve_user,
        token_secret=config.secret,
        algorithm=ALGORITHM,
        key=SESSION_COOKIE,
        secure=config.secure_cookies,
        samesite="lax",
        default_token_expiration=timedelta(days=SESSION_DAYS),
        exclude=PUBLIC_PATHS,
    )


def session_token(config: Settings, user: User) -> str:
    return _encode(
        config, str(user.id), timedelta(days=SESSION_DAYS), kind="session", epoch=user.session_epoch
    )


def api_token(config: Settings, user: User, key_id: str) -> tuple[str, int]:
    """A bearer token for the API, and its lifetime in seconds."""
    life = timedelta(minutes=API_TOKEN_MINUTES)
    token = _encode(config, str(user.id), life, kind="api", epoch=user.session_epoch, key=key_id)
    return token, int(life.total_seconds())


def door_pass(config: Settings, door_id: int, *, epoch: int | None) -> str:
    return _encode(config, str(door_id), timedelta(minutes=15), kind="door", epoch=epoch)


def read_door_pass(config: Settings, encoded: str | None) -> Token | None:
    if not encoded:
        return None
    try:
        token = Token.decode(encoded, config.secret, ALGORITHM)
    except Exception:
        return None
    return token if token.extras.get("kind") == "door" else None


def _encode(config: Settings, subject: str, life: timedelta, **extras: Any) -> str:
    token = Token(sub=subject, exp=datetime.now(UTC) + life, extras=extras)
    return token.encode(config.secret, ALGORITHM)


def session_cookie(config: Settings, user: User) -> Cookie:
    return Cookie(
        key=SESSION_COOKIE,
        value=session_token(config, user),
        max_age=SESSION_DAYS * 86400,
        httponly=True,
        secure=config.secure_cookies,
        samesite="lax",
        path="/",
    )


async def renew_session(message: Message, scope: Scope) -> None:
    """A hook on every response: re-issue a browser session more than a day old, so someone
    who keeps using Cairn stays signed in, and one left alone for 30 days is signed out.

    Only the session this request was let in with is renewed, and only while it still names
    the person's current `session_epoch`, read again here: a new password or being disabled
    ends it everywhere, renewal or not. A response that sets the cookie itself (signing in or
    out, a new password) is left as it is.
    """
    if message["type"] != "http.response.start":
        return
    token, user = scope.get("auth"), scope.get("user")
    if not isinstance(token, Token) or not isinstance(user, User):
        return
    if token.extras.get("kind") != "session":
        return
    issued = token.iat if token.iat.tzinfo else token.iat.replace(tzinfo=UTC)
    if datetime.now(UTC) - issued < SESSION_RENEW_AFTER:
        return
    headers = MutableScopeHeaders.from_message(message)
    if any(c.startswith(f"{SESSION_COOKIE}=") for c in headers.getall("set-cookie", [])):
        return
    app = scope["app"]
    person = users.get(app.state.db.read, user.id)
    if person is None or person.disabled or person.session_epoch != token.extras.get("epoch"):
        return
    headers.add("set-cookie", session_cookie(app.state.config, person).to_header(header=""))


def door_pass_cookie(config: Settings, door_id: int, *, epoch: int | None) -> Cookie:
    return Cookie(
        key=DOOR_PASS_COOKIE,
        value=door_pass(config, door_id, epoch=epoch),
        max_age=15 * 60,
        httponly=True,
        secure=config.secure_cookies,
        samesite="lax",
        path="/door",
    )


def cleared(key: str, path: str = "/") -> Cookie:
    """A cookie that tells the browser to forget `key`."""
    return Cookie(key=key, value="", max_age=0, path=path, httponly=True)
