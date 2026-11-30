"""Doors, the one way in: an invite for a new person, a reset for an existing one.

An admin makes a door for an email. Cairn shows a link and an 8-digit code once; the admin
sends both by hand. Whoever opens the link must type that email and that code. Any mismatch
costs a try and gets the same answer, never saying which part was wrong. A match spends
the door at once and grants a 15-minute pass to the set-password screen.

The token is 32 random bytes and the code is 8 random digits. Only hashes are stored: the
token's SHA-256, and the code's SHA-256 salted with the token, so the database alone can't
be used to guess a code. Making a new door for an email revokes any open one for it.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from cairn.config import Settings
from cairn.db import Database, users
from cairn.db import doors as door_rows

PASS_MINUTES = 15


class DoorError(Exception):
    """A door that can't be made (a reset for nobody, an invite for an existing person)."""


@dataclass(frozen=True)
class NewDoor:
    """What the admin sees once: the link, the code, and a message to paste into an email."""

    id: int
    purpose: str
    email: str
    link: str
    code: str
    expires_at: str

    @property
    def code_display(self) -> str:
        return f"{self.code[:4]} {self.code[4:]}"

    @property
    def message(self) -> str:
        what = "join Cairn" if self.purpose == "join" else "choose a new Cairn password"
        expires = datetime.strptime(self.expires_at, "%Y-%m-%dT%H:%M:%SZ")
        return (
            f"Here is your link to {what}:\n\n"
            f"{self.link}\n\n"
            f"When it asks, enter this email address ({self.email}) and the code "
            f"{self.code_display}.\n"
            f"The link works once and expires on {expires:%B} {expires.day}."
        )


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def hash_code(token: str, code: str) -> str:
    return hashlib.sha256(f"{token}:{code}".encode()).hexdigest()


def normalise_code(text: str) -> str:
    """People type codes with spaces and dashes; keep only the digits."""
    return "".join(ch for ch in text if ch.isdigit())


def make(
    db: Database,
    config: Settings,
    *,
    purpose: str,
    email: str,
    is_admin: bool = False,
    note: str = "",
    created_by: int | None = None,
) -> NewDoor:
    """Make a door and return its secrets; they are never retrievable again."""
    email = email.strip().lower()
    if "@" not in email:
        raise DoorError("that doesn't look like an email address")
    token = secrets.token_urlsafe(32)
    code = f"{secrets.randbelow(10**8):08d}"
    expires_at = (datetime.now(UTC) + timedelta(days=config.door_days)).strftime(
        "%Y-%m-%dT%H:%M:%SZ"
    )
    with db.write() as conn:
        person = users.by_email(conn, email)
        if purpose == "join" and person is not None:
            raise DoorError(f"{email} already has an account; make a reset door instead")
        if purpose == "reset" and person is None:
            raise DoorError(f"no one has the email {email}")
        door_id = door_rows.create(
            conn,
            purpose=purpose,
            email=email,
            user_id=person.id if purpose == "reset" else None,
            token_hash=hash_token(token),
            code_hash=hash_code(token, code),
            tries=config.door_tries,
            expires_at=expires_at,
            is_admin=is_admin and purpose == "join",
            note=note,
            created_by=created_by,
        )
    return NewDoor(
        id=door_id,
        purpose=purpose,
        email=email,
        link=f"{config.base_url}/door/{token}",
        code=code,
        expires_at=expires_at,
    )


def is_open(db: Database, token: str) -> bool:
    door = door_rows.by_token_hash(db.read, hash_token(token))
    return door is not None and door["state"] == "open"


def walk(db: Database, token: str, email: str, code: str) -> int | None:
    """Try the door. Returns its id when the email and code match (and spends it), else None.

    Every failure looks the same from outside. A mismatch costs a try; a door that is
    used, revoked, expired or out of tries simply doesn't open.
    """
    token_hash = hash_token(token)
    with db.write() as conn:
        door = door_rows.by_token_hash(conn, token_hash)
        if door is None or door["state"] != "open":
            return None
        email_ok = hmac.compare_digest(door["email"], email.strip().lower())
        code_ok = hmac.compare_digest(door["code_hash"], hash_code(token, normalise_code(code)))
        if not (email_ok and code_ok):
            door_rows.cost_a_try(conn, door["id"])
            return None
        return door["id"] if door_rows.spend(conn, door["id"]) else None
