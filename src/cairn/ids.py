"""Ids read from request text: the one place Cairn turns text into a row's id.

A form, a query, a lane key or a tool's argument carries an id as text, and `str.isdigit` was
the test for one. It takes text no row id can be: "²" and "٣", which `int()` refuses; more than
4300 digits, which `int()` refuses too; and ASCII digits past SQLite's largest integer, which
read fine and fail when bound. None of those errors is one a route answers, so each was a
server error. `read` keeps what `isdigit` refuses as no id, as before, and reads the digits it
takes either as the id they name or as `NOWHERE`, an id no row has, so every caller answers
them exactly as it answers a well-formed id that names nothing, without a case of its own.
"""

from __future__ import annotations

ID_MAX = 2**63 - 1  # SQLite's largest integer
NOWHERE = -1  # an id no row has: SQLite numbers rows from 1


def read(text: str | None) -> int | None:
    """The row id `text` names: None when it is no id at all (missing, blank, or anything
    `str.isdigit` refuses); the id for ASCII digits up to SQLite's largest integer, leading
    zeros allowed; `NOWHERE` for digits no row id can be. Nothing is stripped; a caller that
    takes spaces strips them first. The length is checked before `int()`, which raises past
    4300 digits."""
    if text is None or not text.isdigit():
        return None
    if not text.isascii():
        return NOWHERE
    digits = text.lstrip("0") or "0"
    if len(digits) > len(str(ID_MAX)):
        return NOWHERE
    number = int(digits)
    return number if number <= ID_MAX else NOWHERE
