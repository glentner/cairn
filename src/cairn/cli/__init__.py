"""The `cairn` command: one small application per subcommand, on CmdKit."""

from __future__ import annotations

import logging
import sys

from cmdkit.app import Application, ApplicationGroup
from cmdkit.cli import Interface

from cairn import __version__
from cairn.auth.doors import DoorError
from cairn.bucket import BucketError
from cairn.cli import data, doors, fixtures, serve
from cairn.config import ConfigError

USAGE = """\
usage: cairn <command> [<args>...]
       cairn [-h] [-v]

A soft, self-hosted task tracker.\
"""

HELP = f"""\
{USAGE}

commands:
  init                   Create or migrate the database.
  serve                  Run the web app.
  invite                 Make a door for a new person (prints a link and a code).
  reset                  Make a password-reset door for an existing person.
  backup                 Take a backup now.
  backups                List backups, newest first.
  restore                Restore a backup as the live database (app stopped).
  fixtures               Fill a development database with a made-up committee.

options:
  -h, --help             Show this message and exit.
  -v, --version          Show the version and exit.

Settings come from CAIRN_* environment variables over cairn.toml; see README.md.\
"""


def _door_error(error: Exception) -> int:
    """A refusal worth one line (a door, the fixtures, the bucket), not a traceback."""
    print(f"cairn: {error}", file=sys.stderr)
    return 1


class Cairn(ApplicationGroup):
    interface = Interface("cairn", USAGE, HELP)
    interface.add_argument("command")
    interface.add_argument("-v", "--version", action="version", version=__version__)
    commands: dict[str, type[Application]] = {
        "init": data.Init,
        "serve": serve.Serve,
        "invite": doors.Invite,
        "reset": doors.Reset,
        "backup": data.Backup,
        "backups": data.Backups,
        "restore": data.Restore,
        "fixtures": fixtures.Fixtures,
    }


def report_config_error(error: Exception) -> int:
    print(f"cairn: {error}", file=sys.stderr)
    return 2


def main() -> int:
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s"
    )
    Application.exceptions = {
        **Application.exceptions,
        ConfigError: report_config_error,
        DoorError: _door_error,
        fixtures.FixtureError: _door_error,
        BucketError: _door_error,
    }
    return Cairn.main(sys.argv[1:])
