"""Commands that work on the data directory: init, backup, backups, restore."""

from __future__ import annotations

from contextlib import closing
from pathlib import Path

from cmdkit.app import Application
from cmdkit.cli import Interface

from cairn import backup
from cairn.bucket import BucketError
from cairn.config import settings
from cairn.db import Database, attachments
from cairn.db.migrate import open_and_migrate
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
        with closing(Database(config.database)) as db:
            applied = open_and_migrate(db, config.backups)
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
        "usage: cairn backups [-h]\n\nList backups in CAIRN_DATA/backups, newest first; with a\n"
        "bucket set, its backups too, and where each one is (disk, bucket or both).\n"
        "A backup taken before a migration is marked: retention keeps it until it is\n"
        "deleted by hand.",
    )
    ALLOW_NOARGS = True

    def run(self) -> None:
        config = settings()
        here = {item.name: item.bytes for item in backup.listing(config.backups)}
        if config.bucket is None:
            for name, size in here.items():
                print(f"{name}  {filesize(size):>9}{_kept(name)}")
            return
        try:
            listed = config.bucket.keys("backups/")
        except BucketError:
            # The disk's backups first: they are what an operator needs while the bucket is down.
            for name, size in here.items():
                print(f"{name}  {filesize(size):>9}  disk{_kept(name)}")
            raise
        there = {key.removeprefix("backups/"): size for key, size in listed.items()}
        # Newest first: by the UTC stamp each name starts with, then by what follows it.
        names = sorted(here.keys() | there.keys(), key=lambda n: n.removesuffix(".db"))
        for name in reversed(names):
            where = " + ".join(w for w, held in (("disk", here), ("bucket", there)) if name in held)
            print(
                f"{name}  {filesize(here.get(name, there.get(name, 0))):>9}  {where}{_kept(name)}"
            )


def _kept(name: str) -> str:
    """The mark on a backup taken before a migration, which retention never deletes."""
    version = backup.before(name)
    return "" if version is None else f"  kept: taken before migrating to v{version}"


class Restore(Application):
    """Copy a backup into place as the live database. Stop the app first."""

    interface = Interface(
        "cairn restore",
        "usage: cairn restore [-h] [--bucket] <file>",
        "usage: cairn restore [-h] [--bucket] <file>\n\n"
        "Check <file> and copy it to CAIRN_DATA/cairn.db, setting any existing\n"
        "database aside. Run it with the app stopped. Attachments' files are not in\n"
        "the backup: they live in CAIRN_DATA/files and move with the data directory;\n"
        "the restore says whether every file the backup names is there.\n\n"
        "options:\n"
        "  --bucket    Fetch backup <file> (a name, as `cairn backups` lists it) from\n"
        "              the bucket first, with every file it names that CAIRN_DATA/files\n"
        "              lacks; then restore it as above.",
    )
    file: str
    interface.add_argument("file")
    from_bucket: bool = False
    interface.add_argument("--bucket", action="store_true", dest="from_bucket")

    def run(self) -> None:
        config = settings()
        source = Path(self.file)
        if self.from_bucket:
            if config.bucket is None:
                raise BucketError("--bucket: no bucket is set (CAIRN_BUCKET_NAME)")
            source, problems = backup.fetch(
                config.bucket, self.file, config.backups, Store(config.files)
            )
            if problems:
                print(
                    f"warning: {len(problems)} file(s) not in the bucket as the backup names"
                    f" them: {', '.join(problems[:3])}"
                )
        elif not source.is_absolute() and not source.exists():
            source = config.backups / source
        set_aside = backup.restore(source, config.database)
        if set_aside:
            print(f"set aside the previous database as {set_aside}")
        with closing(Database(config.database)) as db:
            open_and_migrate(db, config.backups)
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
