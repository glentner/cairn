"""`/settings`: your own account: your theme, your password, and the API keys programs use.

The theme (Light, Dark or System) is saved as it is picked; the answer tells the page
(`HX-Trigger: cairn:theme`) so it switches at once, and every page after carries it on <html>
from the server (`base.html`).

A new key's secret is shown once, in the answer to minting it, and never again: only its hash
is stored (`cairn.db.api_keys`). Revoking a key ends every token minted from it.
"""

from __future__ import annotations

import json

from litestar import Request
from litestar.exceptions import NotFoundException
from litestar.response import Template

from cairn.auth import passwords
from cairn.auth.sessions import session_cookie
from cairn.db import api_keys, users
from cairn.web.http import DB, Config, Form, FromPath, fragment, get, page, post

KEYS = "account/api_keys.html"
THEME = "account/theme_form.html"


@get("/settings")
def settings_page(request: Request, db: DB) -> Template:
    return page(
        request,
        "account/settings.html",
        keys=api_keys.of_user(db.read, request.user.id),
        themes=users.THEMES,
    )


@post("/settings/theme")
def change_theme(request: Request, db: DB, data: Form) -> Template:
    """Light, Dark or System, saved as it is picked; answered as the control."""
    theme = data.get("theme", "")
    if theme not in users.THEMES:
        return fragment(THEME, me=request.user, themes=users.THEMES, status=400)
    with db.write() as conn:
        users.set_theme(conn, request.user.id, theme)
    me = users.get(db.read, request.user.id)
    answer = fragment(THEME, me=me, themes=users.THEMES, saved=True)
    answer.headers["HX-Trigger"] = json.dumps({"cairn:theme": theme})
    return answer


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
    # Keys survive a change made while signed in; the answer lists them, to revoke any the
    # person doesn't recognise (a reset door revokes them all instead).
    response = fragment(
        "account/password_form.html", saved=True, keys=api_keys.of_user(db.read, me.id)
    )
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
    """Revoke one of your keys; answered as the list (and the key's line in the nudge after a
    password change goes, out of band)."""
    with db.write() as conn:
        if not api_keys.revoke(conn, request.user.id, key_id):
            raise NotFoundException()
    return fragment(KEYS, keys=api_keys.of_user(db.read, request.user.id), revoked=key_id)


ROUTES = [settings_page, change_theme, change_password, mint_key, revoke_key]
