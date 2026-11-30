"""API keys: a public key id and a secret, traded for a short-lived bearer token.

A person mints keys in settings. The key id (`ck_…`) is public and names the key; the secret
is 32 random bytes, shown once and stored only as its SHA-256. The secret has full entropy,
so a plain hash is right (no salt or slow hash to buy back guessing), and checking compares
digests in constant time. Revoking a key ends the tokens minted from it, because every API
request checks its key (`cairn.auth.sessions`); a new password ends them too, by the epoch.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
import sqlite3
from dataclasses import dataclass

from cairn.db import now

KEY_PREFIX = "ck_"
LABEL_MAX = 60

_COLUMNS = "id, user_id, key_id, label, created_at, last_used_at, revoked_at"
_NO_HASH = "0" * 64  # compared against when the key id is unknown, so a miss costs the same


@dataclass(frozen=True)
class NewKey:
    """What the person sees once: the key id and its secret."""

    id: int
    key_id: str
    secret: str
    label: str


class Invalid(ValueError):
    """A key that can't be made; the message is for the person who asked."""


def hash_secret(secret: str) -> str:
    return hashlib.sha256(secret.encode()).hexdigest()


def clean_label(label: str | None) -> str:
    label = " ".join((label or "").split())
    if not label:
        raise Invalid("Give the key a label, so you know it later.")
    if len(label) > LABEL_MAX:
        raise Invalid(f"Labels stop at {LABEL_MAX} characters.")
    return label


def mint(conn: sqlite3.Connection, user_id: int, label: str) -> NewKey:
    """A new key for a person: its id and secret, the secret never stored."""
    label = clean_label(label)
    key_id = KEY_PREFIX + secrets.token_urlsafe(12)  # 16 url-safe characters
    secret = secrets.token_urlsafe(32)
    row_id = conn.execute(
        "INSERT INTO api_key (user_id, key_id, secret_hash, label) VALUES (?, ?, ?, ?)"
        " RETURNING id",
        (user_id, key_id, hash_secret(secret), label),
    ).fetchone()[0]
    return NewKey(id=row_id, key_id=key_id, secret=secret, label=label)


def of_user(conn: sqlite3.Connection, user_id: int) -> list[sqlite3.Row]:
    """A person's live keys, newest first."""
    return conn.execute(
        f"SELECT {_COLUMNS} FROM api_key WHERE user_id = ? AND revoked_at IS NULL"
        " ORDER BY created_at DESC, id DESC",
        (user_id,),
    ).fetchall()


def revoke(conn: sqlite3.Connection, user_id: int, row_id: int) -> bool:
    """Revoke one of a person's own keys; False if they have no such live key."""
    return bool(
        conn.execute(
            "UPDATE api_key SET revoked_at = ? WHERE id = ? AND user_id = ? AND revoked_at IS NULL",
            (now(), row_id, user_id),
        ).rowcount
    )


def revoke_all(conn: sqlite3.Connection, user_id: int) -> int:
    """Revoke every live key a person has (walking a reset door does: whoever had the old
    password may have made one). Returns how many."""
    return conn.execute(
        "UPDATE api_key SET revoked_at = ? WHERE user_id = ? AND revoked_at IS NULL",
        (now(), user_id),
    ).rowcount


def verify(conn: sqlite3.Connection, key_id: str, secret: str) -> sqlite3.Row | None:
    """The live key of an active person matching this id and secret, or None.

    Every miss (unknown id, wrong secret, revoked key, disabled person) answers the same.
    """
    row = conn.execute(
        "SELECT k.id, k.user_id, k.key_id, k.secret_hash FROM api_key k"
        " JOIN user u ON u.id = k.user_id"
        " WHERE k.key_id = ? AND k.revoked_at IS NULL AND u.disabled = 0",
        (key_id,),
    ).fetchone()
    stored = row["secret_hash"] if row else _NO_HASH
    matched = hmac.compare_digest(hash_secret(secret), stored)
    return row if matched and row is not None else None


def touch(conn: sqlite3.Connection, key_id: str) -> None:
    conn.execute("UPDATE api_key SET last_used_at = ? WHERE key_id = ?", (now(), key_id))
