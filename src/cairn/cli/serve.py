"""`cairn serve`: one uvicorn worker, because one process owns the database."""

from __future__ import annotations

from cmdkit.app import Application
from cmdkit.cli import Interface

from cairn.config import settings

USAGE = "usage: cairn serve [-h] [--host ADDR] [--port NUM]"
HELP = f"""\
{USAGE}

Run the web app. Defaults come from CAIRN_SERVER_HOST and CAIRN_SERVER_PORT
(127.0.0.1:8000). Forwarded headers are believed only from CAIRN_TRUSTED_PROXIES.

options:
  --host ADDR    Address to bind.
  --port NUM     Port to bind.
  -h, --help     Show this message and exit.\
"""


class Serve(Application):
    interface = Interface("cairn serve", USAGE, HELP)
    ALLOW_NOARGS = True

    host: str | None = None
    port: int | None = None
    interface.add_argument("--host", default=None)
    interface.add_argument("--port", type=int, default=None)

    def run(self) -> None:
        import uvicorn

        from cairn.web import create_app

        config = settings()
        uvicorn.run(
            create_app(config),
            host=self.host or config.host,
            port=self.port or config.port,
            workers=1,
            proxy_headers=False,  # the app reads forwarded headers itself (http.client_ip)
            server_header=False,
            log_level="info",
        )
