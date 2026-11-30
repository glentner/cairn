"""Attachments' contents on disk (B22), and what a file or a link is.

**The store.** A file lives once, however many attachments name it, at
`CAIRN_DATA/files/<aa>/<sha256>`, where `<aa>` is the hash's first two characters. Nothing on
disk is ever named from user input. An upload streams into `files/.partial/` while it is
hashed and counted, is fsync'd, then renamed into place (or dropped, when that content is
already stored), so a file under its hash is always whole. Blobs are written once and never
changed; the scheduler removes one only after 30 days with no attachment naming it
(`cairn.db.attachments.sweep`).

**What a file is** comes from its bytes (`detect`), never from the type a browser sent: magic
numbers for PDF, the raster images, archives and Office containers; otherwise text when the
start decodes as UTF-8 without NULs, with HTML and SVG told apart. The attachment's name
refines text (`.csv`, `.md`, `.py`) for its icon and viewer, but the bytes decide what is
served inline: only `application/pdf` and the raster images, ever. HTML and SVG never are.

**What a link is**: a provider read from the URL's host and path (Google Docs, Sheets,
Slides, Drive, GitHub, Box, Dropbox, OneDrive, SharePoint, Zoom, Overleaf), else the type its
path's extension names, else a globe. Cairn never fetches a link.
"""

from __future__ import annotations

import hashlib
import os
import secrets
from collections.abc import AsyncIterator
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from urllib.parse import quote, urlsplit

SNIFF = 8192  # bytes of a file's start that `detect` looks at

# Served inline (in a frame or an <img>): only these, and only when detected from the bytes.
INLINE = frozenset(("application/pdf", "image/png", "image/jpeg", "image/gif", "image/webp"))
RASTER = INLINE - {"application/pdf"}

_MAGIC = (
    (b"%PDF-", "application/pdf"),
    (b"\x89PNG\r\n\x1a\n", "image/png"),
    (b"\xff\xd8\xff", "image/jpeg"),
    (b"GIF87a", "image/gif"),
    (b"GIF89a", "image/gif"),
    (b"PK\x03\x04", "application/zip"),
    (b"\x1f\x8b", "application/gzip"),
    (b"7z\xbc\xaf\x27\x1c", "application/x-7z-compressed"),
    (b"Rar!\x1a\x07", "application/vnd.rar"),
    (b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1", "application/x-ole-storage"),  # old Office files
)
_HTML_STARTS = (
    b"<!doctype html", b"<html", b"<head", b"<body", b"<script", b"<iframe", b"<meta",
    b"<style", b"<title", b"<div", b"<a ", b"<img", b"<table", b"<p>", b"<br", b"<h1",
)  # fmt: skip


def detect(head: bytes) -> str:
    """The type of a file from its first bytes (`SNIFF` of them, or all of a shorter file)."""
    for magic, mime in _MAGIC:
        if head.startswith(magic):
            return mime
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return "image/webp"
    if not _is_text(head):
        return "application/octet-stream"
    start = head.lstrip(b"\xef\xbb\xbf \t\r\n").lower()
    if start.startswith((b"<?xml", b"<!--", b"<svg")) and b"<svg" in start[:2048]:
        return "image/svg+xml"
    if start.startswith(_HTML_STARTS) or b"<html" in start[:1024]:
        return "text/html"
    if start.startswith(b"<?xml"):
        return "application/xml"
    return "text/plain"


def _is_text(head: bytes) -> bool:
    if b"\x00" in head:
        return False
    for cut in range(4):  # a multi-byte character may be split at the end of the sample
        try:
            head[: len(head) - cut].decode("utf-8")
        except UnicodeDecodeError:
            continue
        return True
    return False


# Kinds: what an attachment is, for its icon and its viewer.
PDF, TABLE, MARKDOWN, TEXT, IMAGE, SLIDES, ARCHIVE, GENERIC, WEB = (
    "pdf", "table", "markdown", "text", "image", "slides", "archive", "generic", "web",
)  # fmt: skip
LABELS = {
    PDF: "PDF",
    TABLE: "Table",
    MARKDOWN: "Markdown",
    TEXT: "Text or code",
    IMAGE: "Image",
    SLIDES: "Slides",
    ARCHIVE: "Archive",
    GENERIC: "File",
    WEB: "Web page",
}

_BY_EXTENSION = {
    **dict.fromkeys(("pdf",), PDF),
    **dict.fromkeys(("csv", "tsv", "xlsx", "xls", "ods", "numbers"), TABLE),
    **dict.fromkeys(("md", "markdown"), MARKDOWN),
    **dict.fromkeys(("png", "jpg", "jpeg", "gif", "webp", "svg", "heic", "tif", "tiff"), IMAGE),
    **dict.fromkeys(("ppt", "pptx", "odp", "key"), SLIDES),
    **dict.fromkeys(("zip", "gz", "tgz", "tar", "7z", "rar", "bz2", "xz"), ARCHIVE),
    **dict.fromkeys(
        (
            "txt", "text", "log", "json", "yaml", "yml", "toml", "ini", "cfg", "conf", "py", "sh",
            "bash", "zsh", "js", "ts", "css", "html", "htm", "xml", "sql", "r", "c", "h", "cpp",
            "rs", "go", "java", "rb", "tex", "bib", "rst", "jl", "m", "csl", "env",
        ),
        TEXT,
    ),
}  # fmt: skip
_TEXT_TYPES = ("text/plain", "text/html", "image/svg+xml", "application/xml")


def extension(name: str) -> str:
    suffix = PurePosixPath(name or "").suffix.lower().lstrip(".")
    return suffix if suffix.isalnum() and len(suffix) <= 10 else ""


def kind_of_file(mime: str, name: str) -> str:
    """A stored file's kind: its detected type first, then its name for text and archives."""
    ext = extension(name)
    if mime == "application/pdf":
        return PDF
    if mime in RASTER:
        return IMAGE
    if mime == "image/svg+xml":
        return IMAGE if ext == "svg" else TEXT
    if mime in ("application/zip", "application/x-ole-storage"):
        return _BY_EXTENSION.get(ext, ARCHIVE if mime == "application/zip" else GENERIC)
    if mime.startswith("application/") and mime != "application/xml":
        return ARCHIVE if mime != "application/octet-stream" else GENERIC
    found = _BY_EXTENSION.get(ext, TEXT)
    return found if found in (TABLE, MARKDOWN, TEXT) else TEXT


def viewer_of(mime: str, name: str) -> str | None:
    """Which viewer shows a stored file: `pdf`, `csv`, `markdown`, `text`, `image`, or None
    (its icon, name, size and Download)."""
    if mime == "application/pdf":
        return "pdf"
    if mime in RASTER:
        return "image"
    if mime not in _TEXT_TYPES:
        return None
    ext = extension(name)
    if ext in ("csv", "tsv"):
        return "csv"
    if ext in ("md", "markdown"):
        return "markdown"
    return "text"


def served_type(mime: str, name: str) -> str:
    """The Content-Type a stored file is served with: what Cairn detected, never HTML, SVG or
    XML (those, and anything unrecognised, go out as bytes to save)."""
    if mime in INLINE:
        return mime
    if mime == "text/plain":
        ext = extension(name)
        sub = {"csv": "text/csv", "tsv": "text/tab-separated-values", "md": "text/markdown"}
        return sub.get(ext, "text/plain")  # the response adds `; charset=utf-8`
    if mime in ("application/zip", "application/gzip", "application/x-7z-compressed"):
        return mime
    return "application/octet-stream"


def disposition(kind: str, name: str) -> str:
    """A Content-Disposition header (`inline` or `attachment`) with the name made safe: an
    ASCII fallback with nothing that could end the quoted string or the header, and the real
    name percent-encoded as UTF-8 (RFC 6266, RFC 8187)."""
    clean = "".join(c for c in (name or "") if c.isprintable()).strip() or "download"
    ascii_name = "".join(
        c if c.isascii() and c not in '"\\;' and c.isprintable() else "_" for c in clean
    )
    encoded = quote(clean, safe="")
    return f"{kind}; filename=\"{ascii_name}\"; filename*=UTF-8''{encoded}"


# Links ---------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Provider:
    slug: str  # the mark's name in components/marks.html
    label: str


_PROVIDERS = (
    # (host, path prefix or "", slug, label); the first match wins, so more specific first.
    ("docs.google.com", "/document", "googledocs", "Google Docs"),
    ("docs.google.com", "/spreadsheets", "googlesheets", "Google Sheets"),
    ("docs.google.com", "/presentation", "googleslides", "Google Slides"),
    ("docs.google.com", "/forms", "google", "Google Forms"),
    ("docs.google.com", "", "google", "Google"),
    ("sheets.google.com", "", "googlesheets", "Google Sheets"),
    ("slides.google.com", "", "googleslides", "Google Slides"),
    ("drive.google.com", "/drive/folders", "googledrive", "Google Drive folder"),
    ("drive.google.com", "/drive/u/", "googledrive", "Google Drive folder"),
    ("drive.google.com", "", "googledrive", "Google Drive file"),
    ("github.com", "", "github", "GitHub"),
    ("gist.github.com", "", "github", "GitHub Gist"),
    ("box.com", "", "box", "Box"),
    ("dropbox.com", "", "dropbox", "Dropbox"),
    ("db.tt", "", "dropbox", "Dropbox"),
    ("onedrive.live.com", "", "onedrive", "OneDrive"),
    ("1drv.ms", "", "onedrive", "OneDrive"),
    ("-my.sharepoint.com", "", "onedrive", "OneDrive"),  # OneDrive for work or school
    ("sharepoint.com", "", "sharepoint", "SharePoint"),
    ("zoom.us", "", "zoom", "Zoom"),
    ("zoom.com", "", "zoom", "Zoom"),
    ("overleaf.com", "", "overleaf", "Overleaf"),
)


def _host_matches(host: str, pattern: str) -> bool:
    if pattern.startswith("-"):  # a suffix of the first label, like contoso-my.sharepoint.com
        return host.endswith(pattern)
    return host == pattern or host.endswith("." + pattern)


def provider_of(url: str) -> Provider | None:
    """The provider a link points at, read from its host and path alone."""
    parts = urlsplit(url)
    host = (parts.hostname or "").lower().removeprefix("www.")
    for pattern, prefix, slug, label in _PROVIDERS:
        if _host_matches(host, pattern) and parts.path.startswith(prefix):
            if slug == "googledrive" and "/folders/" in parts.path:
                label = "Google Drive folder"
            return Provider(slug, label)
    return None


def kind_of_link(url: str) -> str:
    """A link's kind from the extension its path ends in; anything else is a web page."""
    found = _BY_EXTENSION.get(extension(urlsplit(url).path), WEB)
    return found


URL_MAX = 2000


class BadLink(ValueError):
    """A link that can't be attached; the message is for the person adding it."""


def clean_url(text: str) -> str:
    """An http(s) URL as given, trimmed; anything else (javascript:, data:, file:, a bare
    word) is refused. Nothing is fetched."""
    url = (text or "").strip()
    if not url:
        raise BadLink("Paste a link to attach.")
    if len(url) > URL_MAX:
        raise BadLink(f"Links stop at {URL_MAX} characters.")
    if any(c.isspace() or not c.isprintable() for c in url):
        raise BadLink("That link has spaces in it.")
    parts = urlsplit(url)
    if parts.scheme.lower() not in ("http", "https") or not parts.hostname:
        raise BadLink("Links start with https:// (or http://).")
    return url


def link_name(url: str) -> str:
    """A link's default name: its host and the end of its path."""
    parts = urlsplit(url)
    host = (parts.hostname or "").removeprefix("www.")
    tail = parts.path.rstrip("/").rsplit("/", 1)[-1]
    return f"{host}/…/{tail}" if tail and parts.path.count("/") > 1 else f"{host}{parts.path}"


# The store --------------------------------------------------------------------------------


class TooLarge(Exception):
    """An upload past the size cap; nothing of it is kept."""


@dataclass(frozen=True)
class Received:
    """A file streamed in, hashed and counted, waiting under a temporary name."""

    sha256: str
    bytes: int
    mime: str
    partial: Path


class Incoming:
    """One upload being written: `write` each chunk, then `finish` (fsync'd, hashed) or
    `abort` (removed). A chunk that takes it past the cap raises `TooLarge` and removes it."""

    def __init__(self, path: Path, fd: int, cap: int) -> None:
        self.path = path
        self.cap = cap
        self.size = 0
        self._fd: int | None = fd
        self._digest = hashlib.sha256()
        self._head = bytearray()

    def write(self, chunk: bytes) -> None:
        self.size += len(chunk)
        if self.size > self.cap:
            self.abort()
            raise TooLarge(self.cap)
        if len(self._head) < SNIFF:
            self._head += chunk[: SNIFF - len(self._head)]
        self._digest.update(chunk)
        view = memoryview(chunk)
        while view:
            view = view[os.write(self._fd, view) :]

    def finish(self) -> Received:
        os.fsync(self._fd)
        os.close(self._fd)
        self._fd = None
        return Received(self._digest.hexdigest(), self.size, detect(bytes(self._head)), self.path)

    def abort(self) -> None:
        if self._fd is not None:
            os.close(self._fd)
            self._fd = None
        self.path.unlink(missing_ok=True)


class Store:
    """The files directory: blobs by hash, and the partial uploads on their way in."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self.partials = root / ".partial"

    def path(self, sha256: str) -> Path:
        if len(sha256) != 64 or any(c not in "0123456789abcdef" for c in sha256):
            raise ValueError(f"not a sha256: {sha256!r}")
        return self.root / sha256[:2] / sha256

    def has(self, sha256: str) -> bool:
        return self.path(sha256).is_file()

    def incoming(self, cap: int) -> Incoming:
        """A file on its way in: written to `files/.partial/`, hashed and counted as it
        comes, refused past `cap` bytes."""
        self.partials.mkdir(parents=True, exist_ok=True)
        path = self.partials / f"{secrets.token_hex(12)}.partial"
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o640)
        return Incoming(path, fd, cap)

    async def receive(self, chunks: AsyncIterator[bytes], cap: int) -> Received:
        """Stream `chunks` in (`incoming`): past `cap` bytes it stops reading at once,
        removes the partial and raises `TooLarge`."""
        incoming = self.incoming(cap)
        try:
            async for chunk in chunks:
                incoming.write(chunk)
        except BaseException:
            incoming.abort()
            raise
        return incoming.finish()

    def keep(self, received: Received) -> Path:
        """Move a received file into place under its hash, durably. If that content is already
        stored, the received copy stays where it is: the caller `drop`s it once the row naming
        the blob has committed, so a sweep removing the stored file in between loses nothing
        (keep it again). Run it outside the write lock; a file kept before its row commits is
        only an unreferenced blob, which upkeep removes after 30 days."""
        dest = self.path(received.sha256)
        if dest.is_file():
            return dest
        dest.parent.mkdir(parents=True, exist_ok=True)
        os.chmod(received.partial, 0o440)
        os.replace(received.partial, dest)
        _fsync_dir(dest.parent)
        return dest

    def drop(self, received: Received) -> None:
        received.partial.unlink(missing_ok=True)

    def hash_of(self, sha256: str) -> str | None:
        """The stored file's actual hash, or None when it is missing."""
        path = self.path(sha256)
        if not path.is_file():
            return None
        digest = hashlib.sha256()
        with path.open("rb") as file:
            while chunk := file.read(1 << 20):
                digest.update(chunk)
        return digest.hexdigest()

    def stored(self) -> list[str]:
        """Every blob on disk, by hash (partials aside)."""
        if not self.root.is_dir():
            return []
        found = []
        for folder in self.root.iterdir():
            if folder.is_dir() and len(folder.name) == 2:
                found.extend(
                    p.name
                    for p in folder.iterdir()
                    if p.is_file() and len(p.name) == 64 and p.name[:2] == folder.name
                )
        return found

    def clear_partials(self, *, older_than: float) -> None:
        """Remove uploads a crash left half-written, last touched before `older_than`."""
        if not self.partials.is_dir():
            return
        for path in self.partials.glob("*.partial"):
            try:
                if path.stat().st_mtime < older_than:
                    path.unlink()
            except FileNotFoundError:
                pass

    def remove(self, sha256: str) -> None:
        path = self.path(sha256)
        path.unlink(missing_ok=True)

    def read_head(self, sha256: str, limit: int) -> bytes:
        with self.path(sha256).open("rb") as file:
            return file.read(limit)


def _fsync_dir(path: Path) -> None:
    """Make a rename into `path` durable (POSIX; a no-op where directories can't be opened)."""
    try:
        fd = os.open(path, os.O_RDONLY)
    except OSError:
        return
    try:
        os.fsync(fd)
    except OSError:
        pass
    finally:
        os.close(fd)
