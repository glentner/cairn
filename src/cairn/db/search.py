"""Search: the words of a query, the statements that find each kind, and the excerpt.

The index is five FTS5 tables (`009_search.sql`), one per kind, kept current by triggers on
the base tables. A trigger runs inside the write that fires it, so every door (a page,
`/api/v1`, the MCP, `cairn fixtures`, a value put back from history) keeps the index in step
in its own transaction, and no writer can forget to. Nothing here writes.

What may be shown is decided here, at query time, from the base tables: the visibility rule
(`cairn.db.visibility`'s fragments, spliced as written), the trash, deleted comments and
disabled people. Every filter sits in the statement that applies the limit, so a page, and the
one row past it that says more exist, count only what the searcher can see: a query whose
matches are all hidden answers exactly like one that matches nothing.

Each kind is searched in tiers (where the words are, then open before completed, live before
archived), each tier one statement that streams the index's rowids newest first and stops at
its limit, so a search never sorts every match. Ties within a tier are newest first.

A query is words, never syntax: each is quoted and handed to the index's own tokenizer as a
prefix, so case, accents and separators fold exactly as the stored text did, and FTS5's
operators (`AND`, `NOT`, `*`, `:`, quotes, brackets) are just characters. How many tokens a
word is, and which words are repeats, is decided by that same tokenizer (`reading`), never by
a fold of our own, so no word is dropped or cut that the index would have read differently.
"""

from __future__ import annotations

import bisect
import itertools
import json
import re
import sqlite3
import threading
import unicodedata
from collections.abc import Callable
from dataclasses import dataclass
from functools import cache, lru_cache

from cairn.db import connect
from cairn.db.visibility import TASK_VISIBLE, project_visible

# A query is read to its first 1,024 characters, and searched by its first eight tokens (as
# the index reads its words), each word cut to 64 characters first, so a long query, or a word
# of many tokens, can't cost more than a short one; what is past those isn't searched.
QUERY_MAX = 1024
TOKENS_MAX = 8
WORD_MAX = 64

# The index's tokenizer, as the search migration declares it for every table (a test holds the
# two together). Query words are read by it too.
TOKENIZER = "unicode61 remove_diacritics 2"

_SCRUB = re.compile("[\x00\ud800-\udfff]")  # NUL ends FTS5's string; a lone surrogate can't encode
_RUN = re.compile(r"[^\W_]+")  # letters and digits: a word as unicode61 splits it
_ASCII_TOKEN = re.compile("[0-9a-z]+")  # unicode61's tokens in ASCII, once A-Z are lowered


@lru_cache(maxsize=4096)
def _fold_char(ch: str) -> str:
    decomposed = unicodedata.normalize("NFKD", ch)
    return "".join(c for c in decomposed if not unicodedata.combining(c)).casefold()


def fold(text: str) -> str:
    """Text with case and accents folded (NFKD, combining marks dropped, casefolded): where an
    excerpt finds its word. It folds more than the index does (`ß` as `ss`, Greek accents), so
    what matches, and which words are repeats, is `reading`'s, never this."""
    return "".join(map(_fold_char, text))


@cache
def _tokenizer() -> tuple[sqlite3.Connection, threading.Lock]:
    """A private in-memory database with the index's tokenizer, and the lock that shares it:
    `probe` reads a word's tokens, `marked` a text's highlights."""
    conn = connect(":memory:")
    conn.execute(f"CREATE VIRTUAL TABLE probe USING fts5(word, tokenize = '{TOKENIZER}')")
    conn.execute("CREATE VIRTUAL TABLE probe_terms USING fts5vocab(probe, 'instance')")
    conn.execute(f"CREATE VIRTUAL TABLE marked USING fts5(text, tokenize = '{TOKENIZER}')")
    return conn, threading.Lock()


def tokenize(word: str) -> list[str]:
    """The tokens the index makes of `word`, in order: unicode61 itself, not a copy of it."""
    conn, lock = _tokenizer()
    with lock:
        conn.execute("INSERT INTO probe (rowid, word) VALUES (1, ?)", (word,))
        try:
            return [row[0] for row in conn.execute("SELECT term FROM probe_terms ORDER BY offset")]
        finally:
            conn.execute("DELETE FROM probe")


@lru_cache(maxsize=4096)
def reading(word: str) -> str:
    """A word as the index reads it: its tokens, folded by the index's tokenizer, joined by
    spaces. Two words are the same to the index when their readings are equal, and one implies
    another when its reading starts the other's. ASCII is read here, as unicode61 reads it
    (letters and digits, A-Z lowered), so a long query of plain words never waits on it."""
    if word.isascii():
        return " ".join(_ASCII_TOKEN.findall(word.lower()))
    return " ".join(tokenize(word))


def words(query: str | None) -> list[str]:
    """The words a query is searched by; none for a blank one.

    Only the first `QUERY_MAX` characters are read, split on whitespace; a word with no letter
    or digit is dropped. Words are taken in order, each cut to `WORD_MAX` and read as the index
    reads it (`reading`): a word of several tokens (`ada.pem`) is a phrase of them. One the
    index reads as an earlier one (in another case, or with Latin accents) is a repeat, and one
    it reads as nothing is no word: both are skipped. Taking stops at `TOKENS_MAX` tokens, and
    a word that would pass it is cut to the tokens that fit, still a phrase of those. A word
    that another starts (`b` in `b bud`) is kept: it changes nothing that matches, but it
    changes where a row ranks.
    """
    text = _SCRUB.sub(" ", (query or "")[:QUERY_MAX])
    found = [w for w in text.split() if any(c.isalnum() for c in w)]
    chosen, seen, room = [], set(), TOKENS_MAX
    for word in found:
        word = word[:WORD_MAX]
        key = reading(word)
        if key and key not in seen:
            seen.add(key)
            tokens = key.split()
            if len(tokens) > room:
                word = " ".join(tokens[:room])  # still a phrase: the first tokens, in order
                if word in seen:  # cut to an earlier word: nothing more to search
                    break
            chosen.append(word)
            room -= len(tokens)
            if room <= 0:
                break
    return chosen


# MATCH strings ------------------------------------------------------------------------------


def _phrase(word: str) -> str:
    return '"' + word.replace('"', '""') + '"*'


def _prefix(a: str, b: str) -> bool:
    """Whether word `a` is a prefix of word `b`, as the index reads them (`bud` of `budget`,
    `ada` of `ada.pem`): then any column `b` matches in, `a` matches in too, since a phrase
    lies within one column."""
    ka, kb = reading(a), reading(b)
    return ka != kb and kb.startswith(ka)


def every(found: list[str]) -> str:
    """Every word, anywhere in the row's columns. A word that is a prefix of another is implied
    by it, so only the words that are no other's prefix are written: the same rows, and a
    chain of prefixes (`b bu bud`) costs what its longest word does."""
    longest = [a for a in found if not any(_prefix(a, b) for b in found)]
    return "(" + " ".join(map(_phrase, longest)) + ")"


def some(found: list[str]) -> str:
    """At least one of the words. A word that has another as its prefix implies it, so only
    the words with no other as their prefix are written: the same rows, fewer terms."""
    shortest = [b for b in found if not any(_prefix(a, b) for a in found)]
    return "(" + " OR ".join(map(_phrase, shortest)) + ")"


def highlight(texts: list[str], found: list[str]) -> dict[int, str]:
    """The texts the search's `some(found)` matches, by their place in `texts`, each with every
    word one of `found` starts between `\x01` and `\x02`: FTS5's own `highlight()` with the
    index's tokenizer, so a word is marked exactly where the search would match it. A text it
    doesn't match is left out; the caller keeps the two sentinels out of the texts."""
    conn, lock = _tokenizer()
    with lock:
        try:
            conn.executemany("INSERT INTO marked (rowid, text) VALUES (?, ?)", enumerate(texts))
            return dict(
                conn.execute(
                    "SELECT rowid, highlight(marked, 0, char(1), char(2)) FROM marked"
                    " WHERE marked MATCH ?",
                    (some(found),),
                )
            )
        except sqlite3.Error:  # the search ran this MATCH already; unmarked, never refused
            return {}
        finally:
            conn.execute("DELETE FROM marked")


def within(columns: str, match: str) -> str:
    """A match limited to some columns: `within("title", every(w))`."""
    return "({" + columns + "} : " + match + ")"


Match = Callable[[list[str]], str]


def all_in(columns: str) -> Match:
    """Every word in these columns."""
    return lambda found: within(columns, every(found))


def some_in(columns: str) -> Match:
    """Every word in the row, some of them in these columns but not all."""
    return lambda found: (
        f"({every(found)} AND {within(columns, some(found))}) NOT {within(columns, every(found))}"
    )


def none_in(columns: str) -> Match:
    """Every word in the row, none of them in these columns."""
    return lambda found: f"{every(found)} NOT {within(columns, some(found))}"


# The statements -----------------------------------------------------------------------------
#
# Each takes :match, :after (the tier's rows start below this id), :n, and :me or :done where
# it needs them, and orders by the index's rowid (not the joined table's id), which keeps the
# plan a scan of the index in rowid order with no sort.

TASKS = f"""
SELECT t.id, t.title, t.notes, t.completed_at, t.parent_id
  FROM task_fts f JOIN task t ON t.id = f.rowid
 WHERE task_fts MATCH :match AND f.rowid < :after
   AND t.deleted_at IS NULL AND (t.completed_at IS NOT NULL) = :done
   AND {TASK_VISIBLE}
 ORDER BY f.rowid DESC LIMIT :n
"""

PROJECTS = f"""
SELECT p.id, p.name, p.visibility, p.archived_at
  FROM project_fts f JOIN project p ON p.id = f.rowid
 WHERE project_fts MATCH :match AND f.rowid < :after
   AND (p.archived_at IS NOT NULL) = :done AND {project_visible("p")}
 ORDER BY f.rowid DESC LIMIT :n
"""

PEOPLE = """
SELECT u.id, u.display_name, u.username, u.email
  FROM user_fts f JOIN user u ON u.id = f.rowid
 WHERE user_fts MATCH :match AND f.rowid < :after AND u.disabled = 0
 ORDER BY f.rowid DESC LIMIT :n
"""

TEAMS = """
SELECT tm.id, tm.name, tm.description
  FROM team_fts f JOIN team tm ON tm.id = f.rowid
 WHERE team_fts MATCH :match AND f.rowid < :after
 ORDER BY f.rowid DESC LIMIT :n
"""

COMMENTS = f"""
SELECT c.id, c.body, c.task_id, t.title AS task_title, c.author_id,
       a.display_name AS author_name
  FROM comment_fts f
  JOIN comment c ON c.id = f.rowid
  JOIN task t ON t.id = c.task_id
  JOIN user a ON a.id = c.author_id
 WHERE comment_fts MATCH :match AND f.rowid < :after
   AND c.deleted_at IS NULL AND t.deleted_at IS NULL AND {TASK_VISIBLE}
 ORDER BY f.rowid DESC LIMIT :n
"""

STATEMENTS = {
    "task": TASKS,
    "project": PROJECTS,
    "person": PEOPLE,
    "team": TEAMS,
    "comment": COMMENTS,
}
KINDS = tuple(STATEMENTS)

NAMES = "display_name username"  # a person's columns anyone may match on; email is an admin's


@dataclass(frozen=True)
class Tier:
    match: Match
    done: bool = False  # completed tasks, archived projects


_ANYWHERE: Match = every

_TIERS = {
    "task": (
        Tier(all_in("title")),
        Tier(all_in("title"), done=True),
        Tier(some_in("title")),
        Tier(some_in("title"), done=True),
        Tier(none_in("title")),
        Tier(none_in("title"), done=True),
    ),
    "project": (Tier(_ANYWHERE), Tier(_ANYWHERE, done=True)),
    "team": (Tier(all_in("name")), Tier(some_in("name")), Tier(none_in("name"))),
    "comment": (Tier(_ANYWHERE),),
}
# An admin finds people by their email too, after those found by their names; anyone else
# matches on names alone, so an email never decides what they find.
_PEOPLE_ADMIN = (Tier(all_in(NAMES)), Tier(some_in(NAMES)), Tier(none_in(NAMES)))
_PEOPLE = (Tier(all_in(NAMES)),)


def tiers(kind: str, *, admin: bool) -> tuple[Tier, ...]:
    """A kind's tiers, in the order they rank, for this searcher."""
    if kind == "person":
        return _PEOPLE_ADMIN if admin else _PEOPLE
    return _TIERS[kind]


BEYOND = 2**63 - 1  # past every rowid: a tier read from its top


@dataclass(frozen=True)
class Hit:
    tier: int
    row: sqlite3.Row


def find(
    conn: sqlite3.Connection,
    kind: str,
    found: list[str],
    *,
    me: int,
    admin: bool,
    limit: int,
    start: tuple[int, int] | None = None,
) -> list[Hit]:
    """Up to `limit + 1` rows of a kind the searcher can see, in rank order: the extra row says
    more exist. `start` is `(tier, id)`: resume that tier below that id, then the later ones."""
    hits: list[Hit] = []
    first, after = start or (0, BEYOND)
    for number, tier in enumerate(tiers(kind, admin=admin)):
        if number < first:
            continue
        rows = conn.execute(
            STATEMENTS[kind],
            {
                "match": tier.match(found),
                "after": after if number == first else BEYOND,
                "done": int(tier.done),
                "me": me,
                "n": limit + 1 - len(hits),
            },
        ).fetchall()
        hits += [Hit(number, row) for row in rows]
        if len(hits) > limit:
            break
    return hits


def parents(conn: sqlite3.Connection, me: int, task_ids: list[int]) -> dict[int, str]:
    """Of these tasks, those the searcher can see and that aren't in the trash: {id: title}.
    A parent left out reads as no parent at all."""
    rows = conn.execute(
        "SELECT t.id, t.title FROM task t"
        " WHERE t.id IN (SELECT value FROM json_each(:ids)) AND t.deleted_at IS NULL"
        f" AND {TASK_VISIBLE}",
        {"ids": json.dumps(task_ids), "me": me},
    )
    return {row["id"]: row["title"] for row in rows}


# Excerpts -----------------------------------------------------------------------------------

WINDOW = 160  # characters of excerpt, about
_LEAD = 60  # of them before the match


def _needles(found: list[str]) -> re.Pattern[str] | None:
    """A word's first run of letters and digits, folded, at the start of a word."""
    runs = [m[0] for m in map(_RUN.search, map(fold, found)) if m]
    if not runs:
        return None
    return re.compile(r"(?<![^\W_])(?:" + "|".join(map(re.escape, runs)) + ")")


def _locate(text: str, needles: re.Pattern[str] | None) -> int | None:
    """Where in `text` the first word starting with a query word begins, compared folded, in
    one pass; None when there is none."""
    if not text or needles is None:
        return None
    if text.isascii():
        found = needles.search(text.lower())
        return found.start() if found else None
    pieces = list(map(_fold_char, text))
    found = needles.search("".join(pieces))
    if not found:
        return None
    offsets = list(itertools.accumulate(map(len, pieces), initial=0))
    return bisect.bisect_right(offsets, found.start()) - 1


def holds(text: str, found: list[str]) -> bool:
    """Whether a query word starts a word of `text`."""
    return _locate(text, _needles(found)) is not None


def excerpt(text: str, found: list[str], *, markdown: bool = False) -> str:
    """Plain text of about `WINDOW` characters around the first word that starts with a query
    word (or from the text's start), cut at word boundaries, `…` at a cut end. Markdown
    (headings, list and quote marks, emphasis, code, a link's address) is dropped from the
    window only, so a note of any length costs one pass."""
    needles = _needles(found)
    at = _locate(text, needles) or 0
    lo, hi = max(0, at - 2 * WINDOW), min(len(text), at + 3 * WINDOW)
    raw = text[lo:hi]
    clean = " ".join((plain(raw) if markdown else raw).split())
    found_at = _locate(clean, needles) if at else 0
    m = found_at or 0
    start = max(0, m - _LEAD)
    end = min(len(clean), start + WINDOW)
    start = max(0, min(start, end - WINDOW))
    if start > 0 or lo > 0:
        space = clean.find(" ", start, m)
        start = space + 1 if space != -1 else start
    if end < len(clean) or hi < len(text):
        space = clean.rfind(" ", max(m, start), end)
        end = space if space != -1 else end
    head = "…" if start > 0 or lo > 0 else ""
    tail = "…" if end < len(clean) or hi < len(text) else ""
    return head + clean[start:end].strip() + tail


def plain(markdown: str) -> str:
    """Markdown's words without its marks, by plain string passes (no regular expression that
    could backtrack): a link keeps its words and loses its address."""
    lines = []
    for line in markdown.splitlines():
        text = line.strip()
        if text.startswith(("```", "~~~")):
            continue
        while text and text[0] in "#>":  # heading and quote marks, nested or not
            text = text[1:].lstrip()
        if text[:2] in ("- ", "* ", "+ "):
            text = text[2:]
        else:
            digits = len(text) - len(text.lstrip("0123456789"))
            if digits and text[digits : digits + 2] in (". ", ") "):
                text = text[digits + 2 :]
        if text.startswith(("[ ] ", "[x] ", "[X] ")):
            text = text[4:]
        lines.append(_inline(_links(text)))
    return "\n".join(lines)


def _links(text: str) -> str:
    """`[words](address)` and `![words](address)` as their words."""
    out, i = [], 0
    while (mid := text.find("](", i)) != -1:
        close = text.find(")", mid + 2)
        opened = text.rfind("[", i, mid)
        if opened == -1:  # the window began inside the link's words
            out.append(text[i:mid])
        else:
            out.append(text[i:opened].removesuffix("!"))
            out.append(text[opened + 1 : mid])
        if close == -1:  # the window ends inside the address
            return "".join(out)
        i = close + 1
    out.append(text[i:])
    return "".join(out)


def _inline(text: str) -> str:
    """Emphasis and code marks dropped; an underscore inside a word (`snake_case`) kept."""
    text = text.replace("**", "").replace("~~", "").replace("`", "").replace("*", "")
    if "_" not in text:
        return text
    kept = []
    for i, ch in enumerate(text):
        if ch == "_":
            before = text[i - 1] if i else " "
            after = text[i + 1] if i + 1 < len(text) else " "
            if not (before.isalnum() and after.isalnum()):
                continue
        kept.append(ch)
    return "".join(kept)
