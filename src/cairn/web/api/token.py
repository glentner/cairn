"""`POST /api/v1/auth/token`: trade an API key's id and secret for a bearer token.

Every refusal (unknown key, wrong secret, revoked key, disabled person) is the same 401, so
an answer never says which part was wrong. Only wrong tries count, per client address, the
way `/mcp` counts wrong keys: a right exchange costs nothing, and there is no per-key-id
limit, so knowing a key's id can't hold up its owner.
"""

from __future__ import annotations

from litestar import Request, Response
from litestar.params import JSONBody

from cairn.auth import limits
from cairn.auth.sessions import api_token
from cairn.db import api_keys, users
from cairn.web.api import schemas
from cairn.web.http import DB, Config, client_ip, post

NO_MATCH = "That key id and secret didn't work."
SLOW_DOWN = "Too many tries. Wait a few minutes, then try again."


@post("/auth/token", status_code=200)
def token(
    request: Request, db: DB, config: Config, data: JSONBody[schemas.TokenRequest]
) -> schemas.Token | Response:
    address = client_ip(request)
    if not limits.TOKENS.allow(address):  # reserve a slot first, so a burst can't slip past
        return Response(schemas.Error(SLOW_DOWN), status_code=429)
    key = api_keys.verify(db.read, data.key_id, data.secret)
    if key is None:
        return Response(schemas.Error(NO_MATCH), status_code=401)  # the slot stays spent
    limits.TOKENS.forgive(address)  # the right key: hand the slot back
    with db.write() as conn:
        api_keys.touch(conn, key["key_id"])
    access, seconds = api_token(config, users.get(db.read, key["user_id"]), key["key_id"])
    return schemas.Token(access_token=access, expires_in=seconds)


ROUTES = [token]
