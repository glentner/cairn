"""Commands that work on the data directory: init, backup, backups, restore."""

from __future__ import annotations

from pathlib import Path

from cmdkit.app import Application
from cmdkit.cli import Interface

from cairn import backup
from cairn.config import settings
from cairn.db import Database, attachments
from cairn.db.migrate import migrate
from cairn.files import Store
from cairn.web.filters import filesize


class Init(Application):
    """Create the database, or bring an existing one up to date."""

    interface = Interface(
        "cairn init",
        "usage: cairn init [-h]",
        "usage: cairn init [-h]\n\nCreate the database in CAIRN_DATA, or migrate it.",
    )
    ALLOW_NOARGS = True

    def run(self) -> None:
        config = settings()
        with Database(config.database) as db:
            applied = migrate(db, config.backups)
            print(
                f"{config.database}: schema version {db.version}"
                + (f" ({len(applied)} migration(s) applied)" if applied else " (up to date)")
            )


class Backup(Application):
    """Take a backup now, exactly as the scheduler would."""

    interface = Interface(
        "cairn backup",
        "usage: cairn backup [-h]",
        "usage: cairn backup [-h]\n\nWrite a checked backup to CAIRN_DATA/backups and prune.",
    )
    ALLOW_NOARGS = True

    def run(self) -> None:
        config = settings()
        with Database(config.database) as db:
            dest = backup.run(
                db,
                config.backups,
                keep=config.backup_keep,
                files=config.files,
                bucket=config.bucket,
            )
        print(dest)


class Backups(Application):
    """List the backups, newest first."""

    interface = Interface(
        "cairn backups",
        "usage: cairn backups [-h]",
        "usage: cairn backups [-h]\n\nList backups in CAIRN_DATA/backups, newest first.",
    )
    ALLOW_NOARGS = True

    def run(self) -> None:
        for item in backup.listing(settings().backups):
            print(f"{item.name}  {filesize(item.bytes):>9}")


class Restore(Application):
    """Copy a backup into place as the live database. Stop the app first."""

    interface = Interface(
        "cairn restore",
        "usage: cairn restore [-h] <file>",
        "usage: cairn restore [-h] <file>\n\n"
        "Check <file> and copy it to CAIRN_DATA/cairn.db, setting any existing\n"
        "database aside. Run it with the app stopped. Attachments' files are not in\n"
        "the backup: they live in CAIRN_DATA/files and move with the data directory;\n"
        "the restore says whether every file the backup names is there.",
    )
    file: str
    interface.add_argument("file")

    def run(self) -> None:
        config = settings()
        source = Path(self.file)
        if not source.is_absolute() and not source.exists():
            source = config.backups / source
        set_aside = backup.restore(source, config.database)
        if set_aside:
            print(f"set aside the previous database as {set_aside}")
        with Database(config.database) as db:
            migrate(db, config.backups)
            counts = ", ".join(
                f"{db.read.execute(f'SELECT count(*) FROM {table}').fetchone()[0]} {label}"
                for table, label in (("user", "people"), ("project", "projects"), ("task", "tasks"))
            )
            print(f"restored {source.name} to {config.database}: schema {db.version}, {counts}")
            named = db.read.execute("SELECT count(*) FROM blob").fetchone()[0]
            problems = attachments.verify(db.read, Store(config.files))
        if problems:
            print(
                f"warning: {len(problems)} of {named} attachment file(s) are not in"
                f" {config.files} as the backup names them ({', '.join(problems[:3])}):"
                " copy the files/ directory from the old data directory"
            )
        elif named:
            print(f"all {named} attachment file(s) are in {config.files}")
