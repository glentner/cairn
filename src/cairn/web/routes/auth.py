"""Signing in and out, and walking through a door to choose a password."""

from __future__ import annotations

from litestar import Request
from litestar.response import Redirect, Template

from cairn.auth import doors as door_service
from cairn.auth import limits, passwords
from cairn.auth.sessions import (
    DOOR_PASS_COOKIE,
    SESSION_COOKIE,
    cleared,
    door_pass_cookie,
    read_door_pass,
    session_cookie,
)
from cairn.db import api_keys, doors, users
from cairn.web.http import BARE_LAYOUT, DB, Config, Form, FromPath, client_ip, get, page, post

NO_MATCH = "That didn't match. Check the email address and the code, and try again."
SLOW_DOWN = "Too many tries from here. Wait a few minutes, then try again."


# Signing in ----------------------------------------------------------------------------


@get("/login")
def login_form(request: Request) -> Template:
    return page(request, "auth/login.html", layout=BARE_LAYOUT, next=_safe_next(request))


@post("/login")
def login(request: Request, db: DB, config: Config, data: Form) -> Template | Redirect:
    name, password = data.get("login", ""), data.get("password", "")
    target = _safe_next(request, data.get("next"))
    person = users.by_login(db.read, name)
    # Per account: the person the login names, however it was typed; else the name, tidied.
    account = f"user:{person.id}" if person else f"name:{name.strip().lower()}"
    if not (limits.SIGN_IN.allow(client_ip(request)) and limits.ACCOUNT.allow(account)):
        return _login_error(request, name, target, SLOW_DOWN, status=429)
    stored = users.password_hash(db.read, person.id) if person else None
    if not passwords.verify(stored, password) or person is None or person.disabled:
        return _login_error(request, name, target, "That username and password didn't work.")
    response = Redirect(target)
    response.set_cookie(session_cookie(config, person))
    return response


@post("/logout")
def logout() -> Redirect:
    response = Redirect("/login")
    response.set_cookie(cleared(SESSION_COOKIE))
    return response


def _login_error(request: Request, name: str, target: str, error: str, status: int = 400):
    return page(
        request,
        "auth/login.html",
        layout=BARE_LAYOUT,
        status=status,
        login=name,
        next=target,
        error=error,
    )


def _safe_next(request: Request, value: str | None = None) -> str:
    """Only ever redirect to a path on this site."""
    target = value or request.query_params.get("next") or "/"
    return target if target.startswith("/") and not target.startswith("//") else "/"


# Doors ---------------------------------------------------------------------------------


@get("/door/password")
def password_form(request: Request, db: DB, config: Config) -> Template:
    door = _passed_door(request, db, config)
    if door is None:
        return page(request, "door/closed.html", layout=BARE_LAYOUT, status=403)
    return page(request, "door/password.html", layout=BARE_LAYOUT, door=door)


@post("/door/password")
def choose_password(request: Request, db: DB, config: Config, data: Form) -> Template | Redirect:
    door = _passed_door(request, db, config)
    if door is None:
        return page(request, "door/closed.html", layout=BARE_LAYOUT, status=403)
    joining = door["purpose"] == "join"
    username = data.get("username", "").strip()
    display_name = data.get("display_name", "").strip()
    password = data.get("password", "")

    error = passwords.problem(password, data.get("again", ""))
    if joining and not error:
        if not username or not username.replace("-", "").replace("_", "").isalnum():
            error = "Pick a username of letters, numbers, dashes or underscores."
        elif not display_name:
            error = "Tell us what to call you."
        elif users.username_taken(db.read, username):
            error = f"The username {username} is taken."
    if error:
        return page(
            request,
            "door/password.html",
            layout=BARE_LAYOUT,
            status=400,
            door=door,
            error=error,
            username=username,
            display_name=display_name,
        )

    hashed = passwords.hash_password(password)  # slow: outside the transaction
    with db.write() as conn:
        if joining:
            user_id = users.create(
                conn,
                username=username,
                display_name=display_name,
                email=door["email"],
                password_hash=hashed,
                is_admin=bool(door["is_admin"]),
            )
        else:
            # Account recovery: whoever had the old password may also have made API keys.
            user_id = door["user_id"]
            users.set_password(conn, user_id, hashed)
            api_keys.revoke_all(conn, user_id)
        person = users.get(conn, user_id)

    response = Redirect("/")
    response.set_cookie(session_cookie(config, person))
    response.set_cookie(cleared(DOOR_PASS_COOKIE, path="/door"))
    return response


@get("/door/{token:str}")
def door_form(request: Request, db: DB, token: FromPath[str]) -> Template:
    if not door_service.is_open(db, token):
        return page(request, "door/closed.html", layout=BARE_LAYOUT, status=404)
    return page(request, "door/enter.html", layout=BARE_LAYOUT, token=token)


@post("/door/{token:str}")
def walk_door(
    request: Request, db: DB, config: Config, token: FromPath[str], data: Form
) -> Template | Redirect:
    email, code = data.get("email", ""), data.get("code", "")
    if not limits.DOORS.allow(client_ip(request)):
        return page(
            request,
            "door/enter.html",
            layout=BARE_LAYOUT,
            status=429,
            token=token,
            email=email,
            error=SLOW_DOWN,
        )
    door_id = door_service.walk(db, token, email, code)
    if door_id is None:
        if not door_service.is_open(db, token):
            return page(request, "door/closed.html", layout=BARE_LAYOUT, status=403)
        return page(
            request,
            "door/enter.html",
            layout=BARE_LAYOUT,
            status=400,
            token=token,
            email=email,
            error=NO_MATCH,
        )
    door = doors.get(db.read, door_id)
    epoch = None
    if door["purpose"] == "reset":
        epoch = users.get(db.read, door["user_id"]).session_epoch
    response = Redirect("/door/password")
    response.set_cookie(door_pass_cookie(config, door_id, epoch=epoch))
    return response


def _passed_door(request: Request, db: DB, config: Config):
    """The door this browser just walked through, if its pass is still good."""
    token = read_door_pass(config, request.cookies.get(DOOR_PASS_COOKIE))
    if token is None:
        return None
    door = doors.get(db.read, int(token.sub))
    if door is None or door["state"] != "used":
        return None
    if door["purpose"] == "join":
        return None if users.by_email(db.read, door["email"]) else door
    person = users.get(db.read, door["user_id"])
    if person is None or person.session_epoch != token.extras.get("epoch"):
        return None  # the password was already set with this pass
    return door


ROUTES = [login_form, login, logout, password_form, choose_password, door_form, walk_door]
