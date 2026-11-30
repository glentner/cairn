"""Passwords, hashed with argon2id. Hashing is slow on purpose: never inside a transaction."""

from __future__ import annotations

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

MIN_LENGTH = 10

_hasher = PasswordHasher()  # argon2id with the library's current recommended parameters

# A real hash to verify against when no account matches, so a miss takes as long as a hit.
_DUMMY = _hasher.hash("not a real password, only for timing")


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify(stored: str | None, password: str) -> bool:
    try:
        return _hasher.verify(stored or _DUMMY, password) and stored is not None
    except (VerificationError, InvalidHashError):
        return False


def problem(password: str, again: str) -> str | None:
    """What's wrong with a new password, in a friendly sentence, or None."""
    if password != again:
        return "Those two passwords don't match."
    if len(password) < MIN_LENGTH:
        return f"Use at least {MIN_LENGTH} characters."
    return None
