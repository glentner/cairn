"""The SQLite layer: one file, one writer, many readers.

Every connection gets the same per-connection pragmas. Writes go through one connection
behind a lock, each in `BEGIN IMMEDIATE`, so a transaction takes the write lock up front
and never meets `SQLITE_BUSY` halfway. Reads use one `query_only` connection per thread.

Plain SQL lives next door, one module per aggregate (`cairn.db.tasks`, …). Each function
takes the connection it runs on as its first argument and returns `sqlite3.Row`s.
"""

from __future__ import annotations

import sqlite3
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

# sqlite.org/pragma.html. `journal_mode=WAL` persists in the file and is set at open by
# the writer; the rest are per connection.
PRAGMAS = (
    "PRAGMA busy_timeout = 5000",
    "PRAGMA foreign_keys = ON",
    "PRAGMA synchronous = NORMAL",  # durable across app crashes in WAL mode
    "PRAGMA temp_store = MEMORY",
    "PRAGMA cache_size = -32000",  # KiB, so ~32 MB of page cache
    "PRAGMA mmap_size = 268435456",  # 256 MiB, well above this app's expected size
    "PRAGMA journal_size_limit = 67108864",  # trim the -wal file to 64 MiB after checkpoints
)


def now() -> str:
    """The current instant in the schema's one format: UTC, 'YYYY-MM-DDTHH:MM:SSZ'."""
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def connect(path: Path | str, *, readonly: bool = False) -> sqlite3.Connection:
    """A connection with Cairn's pragmas, in autocommit mode (we write BEGIN ourselves)."""
    conn = sqlite3.connect(path, autocommit=True, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    for pragma in PRAGMAS:
        conn.execute(pragma)
    if readonly:
        conn.execute("PRAGMA query_only = ON")
    else:
        conn.execute("PRAGMA optimize = 0x10002")  # recommended at open for long-lived connections
    return conn


class Database:
    """The app's handle on its one database file."""

    def __init__(self, path: Path | str) -> None:
        self.path = Path(path)
        self._writer: sqlite3.Connection | None = None
        self._write_lock = threading.Lock()
        self._local = threading.local()
        self._readers: list[sqlite3.Connection] = []
        self._readers_lock = threading.Lock()

    def open(self) -> Database:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._writer = connect(self.path)
        self._writer.execute("PRAGMA journal_mode = WAL")
        return self

    def close(self) -> None:
        with self._readers_lock:
            for conn in self._readers:
                conn.close()
            self._readers.clear()
        self._local = threading.local()
        if self._writer is not None:
            with self._write_lock:
                self._writer.execute("PRAGMA optimize")
                self._writer.close()
                self._writer = None

    @property
    def is_open(self) -> bool:
        return self._writer is not None

    def __enter__(self) -> Database:
        return self.open()

    def __exit__(self, *exc) -> None:
        self.close()

    @property
    def read(self) -> sqlite3.Connection:
        """This thread's read-only connection."""
        conn = getattr(self._local, "conn", None)
        if conn is None:
            conn = connect(self.path, readonly=True)
            self._local.conn = conn
            with self._readers_lock:
                self._readers.append(conn)
        return conn

    @contextmanager
    def write(self) -> Iterator[sqlite3.Connection]:
        """One write transaction: `with db.write() as conn: ...` commits, or rolls back."""
        if self._writer is None:
            raise RuntimeError("database is not open")
        with self._write_lock:
            conn = self._writer
            conn.execute("BEGIN IMMEDIATE")
            try:
                yield conn
            except BaseException:
                conn.execute("ROLLBACK")
                raise
            else:
                conn.execute("COMMIT")

    @property
    def version(self) -> int:
        return self.read.execute("PRAGMA user_version").fetchone()[0]
