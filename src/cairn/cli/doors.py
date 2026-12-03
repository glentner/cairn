"""`cairn invite` and `cairn reset`: make a door from a shell and print its link and code."""

from __future__ import annotations

from contextlib import closing

from cmdkit.app import Application
from cmdkit.cli import Interface

from cairn.auth import doors
from cairn.config import settings
from cairn.db import Database
from cairn.db.migrate import open_and_migrate

INVITE_USAGE = "usage: cairn invite [-h] --email ADDR [--admin] [--note TEXT]"
INVITE_HELP = f"""\
{INVITE_USAGE}

Make a single-use invite bound to ADDR and print its link and 8-digit code.
Send both by hand. Making a new door for an email revokes any open one for it.

options:
  --email ADDR    Who the door is for.
  --admin         They join as an admin (use this for the first person).
  --note TEXT     A note for the admin list.
  -h, --help      Show this message and exit.\
"""


class Invite(Application):
    interface = Interface("cairn invite", INVITE_USAGE, INVITE_HELP)
    email: str
    admin: bool = False
    note: str = ""
    interface.add_argument("--email", required=True)
    interface.add_argument("--admin", action="store_true")
    interface.add_argument("--note", default="")

    def run(self) -> None:
        print_door(make_door("join", self.email, is_admin=self.admin, note=self.note))


RESET_USAGE = "usage: cairn reset [-h] --email ADDR"
RESET_HELP = f"""\
{RESET_USAGE}

Make a single-use password-reset door for the person with ADDR and print its
link and code. Walking through it sets a new password and signs them out
everywhere.

options:
  --email ADDR    Whose password to reset.
  -h, --help      Show this message and exit.\
"""


class Reset(Application):
    interface = Interface("cairn reset", RESET_USAGE, RESET_HELP)
    email: str
    interface.add_argument("--email", required=True)

    def run(self) -> None:
        print_door(make_door("reset", self.email))


def make_door(purpose: str, email: str, **options) -> doors.NewDoor:
    config = settings()
    with closing(Database(config.database)) as db:
        open_and_migrate(db, config.backups)
        return doors.make(db, config, purpose=purpose, email=email, **options)


def print_door(door: doors.NewDoor) -> None:
    print(f"link:    {door.link}")
    print(f"code:    {door.code_display}")
    print(f"email:   {door.email}")
    print(f"expires: {door.expires_at}")
    print()
    print(door.message)
