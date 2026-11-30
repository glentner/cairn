"""`/settings`: your own account: your password, and the API keys programs use.

A new key's secret is shown once, in the answer to minting it, and never again: only its hash
is stored (`cairn.db.api_keys`). Revoking a key ends every token minted from it.
"""

from __future__ import annotations

from litestar import Request
from litestar.exceptions import NotFoundException
from litestar.response import Template

from cairn.auth import passwords
from cairn.auth.sessions import session_cookie
from cairn.db import api_keys, users
from cairn.web.http import DB, Config, Form, FromPath, fragment, get, page, post

KEYS = "account/api_keys.html"


@get("/settings")
def settings_page(request: Request, db: DB) -> Template:
    return page(request, "account/settings.html", keys=api_keys.of_user(db.read, request.user.id))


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


@post("/settings/keys")
def mint_key(request: Request, db: DB, data: Form) -> Template:
    """A new key: the answer shows its secret, once, above the list."""
    try:
        with db.write() as conn:
            new_key = api_keys.mint(conn, request.user.id, data.get("label", ""))
    except api_keys.Invalid as error:
        return fragment(KEYS, keys=api_keys.of_user(db.read, request.user.id), error=str(error))
    return fragment(KEYS, keys=api_keys.of_user(db.read, request.user.id), new_key=new_key)


@post("/settings/keys/{key_id:int}/revoke")
def revoke_key(request: Request, db: DB, key_id: FromPath[int]) -> Template:
    with db.write() as conn:
        if not api_keys.revoke(conn, request.user.id, key_id):
            raise NotFoundException()
    return fragment(KEYS, keys=api_keys.of_user(db.read, request.user.id))


ROUTES = [settings_page, change_password, mint_key, revoke_key]
