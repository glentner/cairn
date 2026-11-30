"""Jinja filters: dates in relative words, initials, Markdown, file sizes."""

from __future__ import annotations

from datetime import UTC, date, datetime

from markdown_it import MarkdownIt
from markupsafe import Markup

# CommonMark with raw HTML off: notes and comments can't inject markup.
_markdown = MarkdownIt("commonmark", {"html": False, "linkify": False}).enable("strikethrough")

COLOURS = (
    "sky", "lilac", "rose", "peach", "butter", "mint",
    "sage", "teal", "lavender", "coral", "sand", "slate",
)  # fmt: skip


def today() -> date:
    return datetime.now(UTC).date()


def relative_date(value: str | None, *, on: date | None = None) -> str:
    """'2026-12-01' → 'Tomorrow', 'Friday', 'Dec 12', 'Mar 3, 2027', 'Yesterday', …"""
    if not value:
        return ""
    day = date.fromisoformat(value[:10])
    on = on or today()
    delta = (day - on).days
    if delta == 0:
        return "Today"
    if delta == 1:
        return "Tomorrow"
    if delta == -1:
        return "Yesterday"
    if 1 < delta < 7:
        return day.strftime("%A")
    if day.year == on.year:
        return f"{day:%b} {day.day}"
    return f"{day:%b} {day.day}, {day.year}"


def is_overdue(value: str | None, *, on: date | None = None) -> bool:
    return bool(value) and date.fromisoformat(value[:10]) < (on or today())


def relative_time(value: str | None) -> str:
    """An instant as '3 min ago', '2 h ago', 'Yesterday', 'Nov 12'."""
    if not value:
        return ""
    then = datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC)
    seconds = (datetime.now(UTC) - then).total_seconds()
    if seconds < 60:
        return "just now"
    if seconds < 3600:
        return f"{int(seconds // 60)} min ago"
    if seconds < 86400:
        return f"{int(seconds // 3600)} h ago"
    return relative_date(value[:10])


def initials(name: str | None) -> str:
    parts = (name or "?").split()
    return "".join(p[0] for p in parts[:2]).upper() or "?"


def markdown(text: str | None) -> Markup:
    return Markup(_markdown.render(text or ""))


def colour(name: str | None) -> str:
    """A CSS class for one of the twelve pastels; unknown names fall back to slate."""
    return f"c-{name}" if name in COLOURS else "c-slate"


def filesize(n: int | None) -> str:
    if n is None:
        return ""
    size = float(n)
    for unit in ("B", "KB", "MB", "GB"):
        if size < 1024 or unit == "GB":
            return f"{size:.0f} {unit}" if unit == "B" else f"{size:.1f} {unit}"
        size /= 1024
    return f"{n} B"


FILTERS = {
    "relative_date": relative_date,
    "overdue": is_overdue,
    "relative_time": relative_time,
    "initials": initials,
    "markdown": markdown,
    "colour": colour,
    "filesize": filesize,
}
