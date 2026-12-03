"""Settings, layered: `CAIRN_*` environment over a TOML file over the defaults below.

A container needs only environment variables. Nested keys come from underscores, so
`CAIRN_BACKUP_KEEP=10` sets `backup.keep` and `CAIRN_BASE_URL` sets `base.url`.
"""

from __future__ import annotations

import os
import re
from collections.abc import Mapping
from dataclasses import dataclass
from functools import cache
from pathlib import Path

from cmdkit.config import Configuration

from cairn.bucket import Bucket

DEFAULTS = {
    "mode": "production",  # or "development"
    "data": "/var/lib/cairn",
    "secret": "",
    "base": {"url": "http://127.0.0.1:8000"},
    "server": {"host": "127.0.0.1", "port": 8000},
    "backup": {"interval": "6h", "keep": 30},
    "trusted": {"proxies": "127.0.0.1"},
    "client": {"ip": {"header": ""}},  # e.g. CF-Connecting-IP behind Cloudflare
    "door": {"days": 7, "tries": 5},
    "max": {"upload": "25MB"},  # CAIRN_MAX_UPLOAD: the largest attachment Cairn stores
    "site": {"name": "", "colour": ""},  # CAIRN_SITE_NAME, CAIRN_SITE_COLOUR: telling sites apart
    # Where good backups are copied off the server; off while none is set (cairn.bucket).
    "bucket": {"name": "", "endpoint": "", "region": "us-east-1", "key": {"id": "", "secret": ""}},
}

DEV_SECRET = "development-only-secret-do-not-deploy"


class ConfigError(Exception):
    """Settings that would leave the server unsafe or broken."""


@dataclass(frozen=True)
class Settings:
    mode: str
    data: Path
    secret: str
    base_url: str
    host: str
    port: int
    backup_interval: int  # seconds; 0 turns the scheduler off
    backup_keep: int
    trusted_proxies: str
    client_ip_header: str
    door_days: int
    door_tries: int
    max_upload: int = 25 * 2**20  # bytes
    site_name: str = "Cairn"  # what the installed app, page titles and the sidebar call it
    site_colour: str = ""  # one of the twelve colours, for the icons' capstone; "" is today's
    bucket: Bucket | None = None  # where good backups are copied; None: no bucket set

    @property
    def development(self) -> bool:
        return self.mode == "development"

    @property
    def database(self) -> Path:
        return self.data / "cairn.db"

    @property
    def backups(self) -> Path:
        return self.data / "backups"

    @property
    def files(self) -> Path:
        """Attachments' contents (B22), beside the database: `files/<aa>/<sha256>`."""
        return self.data / "files"

    @property
    def secure_cookies(self) -> bool:
        """`Secure` cookies everywhere except plain-http development on loopback."""
        return not (self.development and self.base_url.startswith("http://"))

    @classmethod
    def load(cls) -> Settings:
        config = Configuration.from_local(
            default=DEFAULTS,
            env=True,
            prefix="CAIRN",
            system="/etc/cairn.toml",
            local=os.getenv("CAIRN_CONFIG", "cairn.toml"),
        )
        return cls.build(config, os.environ)

    @classmethod
    def build(cls, config, environ: Mapping[str, str] | None = None) -> Settings:
        """`environ` gives the bucket's settings as written (see `bucket`); only `load` passes
        it, so settings built in tests never see the caller's environment."""
        mode = str(config.mode)
        if mode not in ("production", "development"):
            raise ConfigError(f"CAIRN_MODE must be production or development, not {mode!r}")
        secret = str(config.secret or "")
        if not secret:
            if mode != "development":
                raise ConfigError("CAIRN_SECRET is required outside development")
            secret = DEV_SECRET
        return cls(
            mode=mode,
            data=Path(str(config.data)).expanduser(),
            secret=secret,
            base_url=str(config.base.url).rstrip("/"),
            host=str(config.server.host),
            port=int(config.server.port),
            backup_interval=parse_interval(str(config.backup.interval)),
            backup_keep=int(config.backup.keep),
            trusted_proxies=str(config.trusted.proxies),
            client_ip_header=str(config.client.ip.header or "").strip().lower(),
            door_days=int(config.door.days),
            door_tries=int(config.door.tries),
            max_upload=parse_size(str(config.max.upload)),
            site_name=str(config.site.name or "").strip() or "Cairn",
            site_colour=site_colour(str(config.site.colour or "").strip()),
            bucket=bucket(config.bucket, environ or {}),
        )


_INTERVAL = re.compile(r"^\s*(\d+)\s*([smhd]?)\s*$")
_UNIT = {"": 1, "s": 1, "m": 60, "h": 3600, "d": 86400}


def parse_interval(text: str) -> int:
    """`"6h"` → 21600. A bare number is seconds; `"0"` turns a schedule off."""
    match = _INTERVAL.match(text.lower())
    if not match:
        raise ConfigError(f"not an interval: {text!r} (try 30m, 6h, 1d)")
    return int(match[1]) * _UNIT[match[2]]


_SIZE = re.compile(r"^\s*(\d+)\s*([kmg]?)i?b?\s*$")
_BYTES = {"": 1, "k": 2**10, "m": 2**20, "g": 2**30}


def parse_size(text: str) -> int:
    """`"25MB"` → 26214400 (binary units: K, M, G, with or without `B`); a bare number is
    bytes."""
    match = _SIZE.match(text.lower())
    if not match or int(match[1]) <= 0:
        raise ConfigError(f"not a size: {text!r} (try 25MB, 500KB, 1GB)")
    return int(match[1]) * _BYTES[match[2]]


def site_colour(name: str) -> str:
    """`""` (today's icons) or one of the twelve colours projects and teams use."""
    # Imported here: cairn.web imports this module as it loads.
    from cairn.web.filters import COLOURS

    if name and name not in COLOURS:
        raise ConfigError(f"CAIRN_SITE_COLOUR must be one of {', '.join(COLOURS)}, not {name!r}")
    return name


def bucket(group, environ: Mapping[str, str]) -> Bucket | None:
    """The bucket from its settings, or None when none of them is set. Any one set needs the
    rest (the region has a default), so a half-set bucket stops every command, as a missing
    secret does."""

    def value(name: str, setting: object) -> str:
        # The environment's own text first: cmdkit types it ("0012345" becomes 12345).
        return environ.get(name, str(setting or "")).strip()

    given = {
        "CAIRN_BUCKET_NAME": value("CAIRN_BUCKET_NAME", group.name),
        "CAIRN_BUCKET_ENDPOINT": value("CAIRN_BUCKET_ENDPOINT", group.endpoint),
        "CAIRN_BUCKET_KEY_ID": value("CAIRN_BUCKET_KEY_ID", group.key.id),
        "CAIRN_BUCKET_KEY_SECRET": value("CAIRN_BUCKET_KEY_SECRET", group.key.secret),
    }
    missing = [name for name, text in given.items() if not text]
    if len(missing) == len(given):
        return None
    if missing:
        raise ConfigError(f"the bucket is only partly set: {', '.join(missing)} missing")
    endpoint = given["CAIRN_BUCKET_ENDPOINT"].rstrip("/")
    if not endpoint.startswith(("https://", "http://")):
        raise ConfigError(f"CAIRN_BUCKET_ENDPOINT must be an http(s) URL, not {endpoint!r}")
    return Bucket(
        endpoint=endpoint,
        name=given["CAIRN_BUCKET_NAME"],
        region=value("CAIRN_BUCKET_REGION", group.region) or DEFAULTS["bucket"]["region"],
        key_id=given["CAIRN_BUCKET_KEY_ID"],
        secret=given["CAIRN_BUCKET_KEY_SECRET"],
    )


@cache
def settings() -> Settings:
    """The process's settings, loaded once."""
    return Settings.load()
