"""`/settings`: your own account. API keys join it in a later slice."""

from __future__ import annotations

from litestar import Request
from litestar.response import Template

from cairn.auth import passwords
from cairn.auth.sessions import session_cookie
from cairn.db import users
from cairn.web.http import DB, Config, Form, fragment, get, page, post


@get("/settings")
def settings_page(request: Request) -> Template:
    return page(request, "account/settings.html")


@post("/settings/password")
def change_password(request: Request, db: DB, config: Config, data: Form) -> Template:
    me = request.user
    if not passwords.verify(users.password_hash(db.read, me.id), data.get("current", "")):
        return fragment("account/password_form.html", error="Your current password didn't match.")
    error = passwords.problem(data.get("password", ""), data.get("again", ""))
    if error:
        return fragment("account/password_form.html", error=error)
    hashed = passwords.hash_password(data["password"])
    with db.write() as conn:
        users.set_password(conn, me.id, hashed)
        me = users.get(conn, me.id)
    # Every other session is signed out by the new epoch; this one gets a fresh cookie.
    response = fragment("account/password_form.html", saved=True)
    response.set_cookie(session_cookie(config, me))
    return response


ROUTES = [settings_page, change_password]
