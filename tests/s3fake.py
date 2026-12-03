"""A bucket for tests: a small S3 stand-in on 127.0.0.1, in a thread of the test process.

It answers the three calls Cairn makes (PUT, GET and ListObjectsV2) the way S3 does, and
checks each request as S3 would: the signature, recomputed with the key's secret from the
request it received, canonicalized here rather than trusted as sent (decoded, re-encoded,
sorted), and the body against its signed SHA-256. Every request is kept in `requests`, and a
completed PUT over a key already held is kept in `overwrites`; a DELETE is answered 405. Faults
are attributes: `refuse` answers every request 403, `cut_after` closes the connection after that
many bytes of a body, and `fail` answers 500 to a PUT whose key starts with any of its prefixes.
"""

from __future__ import annotations

import hashlib
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import quote, unquote, urlsplit
from xml.sax.saxutils import escape

from cairn.bucket import Bucket, sign

NAME, KEY_ID, SECRET, REGION = "site-backups", "0012345", "secret-for-tests-only", "auto"
PAGE = 3  # keys per list page, so paging is exercised with a handful of objects


class FakeS3:
    def __init__(self) -> None:
        self.objects: dict[str, bytes] = {}
        self.requests: list[tuple[str, str]] = []  # (method, key, or "?list" for a listing)
        self.overwrites: list[str] = []
        self.refuse = False
        self.cut_after: int | None = None
        self.fail: tuple[str, ...] = ()
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), _handler(self))
        self.endpoint = f"http://127.0.0.1:{self.server.server_port}"
        # A short poll, so `shutdown` at each test's end returns at once rather than in 0.5 s.
        self._thread = threading.Thread(target=self.server.serve_forever, args=(0.05,), daemon=True)

    def bucket(self, **changes) -> Bucket:
        """A client for this fake, as settings would build it."""
        return Bucket(**{
            "endpoint": self.endpoint, "name": NAME, "region": REGION,
            "key_id": KEY_ID, "secret": SECRET, "timeout": 5.0, **changes,
        })  # fmt: skip

    def puts(self) -> list[str]:
        return [key for method, key in self.requests if method == "PUT"]

    def __enter__(self) -> FakeS3:
        self._thread.start()
        return self

    def __exit__(self, *_) -> None:
        self.server.shutdown()
        self.server.server_close()


def _handler(fake: FakeS3) -> type[BaseHTTPRequestHandler]:
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_) -> None:
            pass

        def do_PUT(self) -> None:
            key = self._key()
            fake.requests.append(("PUT", key))
            size = int(self.headers["content-length"])
            if fake.cut_after is not None:
                self.rfile.read(min(size, fake.cut_after))
                self.close_connection = True
                self.connection.close()
                return
            body = self.rfile.read(size)
            if not self._signed():
                return
            if fake.fail and key.startswith(fake.fail):
                return self._error(500, "InternalError")
            if hashlib.sha256(body).hexdigest() != self.headers["x-amz-content-sha256"]:
                return self._error(400, "XAmzContentSHA256Mismatch")
            if key in fake.objects:
                fake.overwrites.append(key)
            fake.objects[key] = body
            self._answer(200, b"")

        def do_DELETE(self) -> None:
            fake.requests.append(("DELETE", self._key()))
            self._error(405, "MethodNotAllowed")

        def do_GET(self) -> None:
            key = self._key()
            fake.requests.append(("GET", key or "?list"))
            if not self._signed():
                return
            if key:
                if key not in fake.objects:
                    return self._error(404, "NoSuchKey")
                return self._answer(200, fake.objects[key])
            query = dict(_pairs(urlsplit(self.path).query))
            if query.get("list-type") != "2":
                return self._error(400, "InvalidArgument")
            keys = sorted(k for k in fake.objects if k.startswith(query.get("prefix", "")))
            token = query.get("continuation-token", _token(0))
            start = int(token.removeprefix("t").partition("+")[0])
            page, more = keys[start : start + PAGE], start + PAGE < len(keys)
            items = "".join(
                f"<Contents><Key>{escape(k)}</Key><Size>{len(fake.objects[k])}</Size></Contents>"
                for k in page
            )
            follow = escape(_token(start + PAGE))
            token = f"<NextContinuationToken>{follow}</NextContinuationToken>" if more else ""
            body = (
                '<?xml version="1.0" encoding="UTF-8"?>'
                '<ListBucketResult xmlns="http://s3.amazonaws.com/doc/2006-03-01/">'
                f"<IsTruncated>{'true' if more else 'false'}</IsTruncated>{items}{token}"
                "</ListBucketResult>"
            )
            self._answer(200, body.encode())

        def _key(self) -> str:
            path = unquote(urlsplit(self.path).path)
            assert path == f"/{NAME}" or path.startswith(f"/{NAME}/"), path
            return path.removeprefix(f"/{NAME}").removeprefix("/")

        def _signed(self) -> bool:
            """The request as S3 checks it: the signature over what arrived, recomputed."""
            if fake.refuse:
                self._error(403, "AccessDenied")
                return False
            headers = {n: self.headers[n] for n in ("host", "x-amz-content-sha256", "x-amz-date")}
            target = urlsplit(self.path)
            path = quote(unquote(target.path))
            query = "&".join(
                f"{quote(k, safe='')}={quote(v, safe='')}" for k, v in sorted(_pairs(target.query))
            )
            expected = sign(self.command, path, query, headers, REGION, KEY_ID, SECRET)
            if self.headers["authorization"] != expected:
                self._error(403, "SignatureDoesNotMatch")
                return False
            return True

        def _error(self, status: int, code: str) -> None:
            body = f"<Error><Code>{code}</Code><Message>{code} (fake)</Message></Error>"
            self._answer(status, body.encode())

        def _answer(self, status: int, body: bytes) -> None:
            self.send_response(status)
            self.send_header("content-length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    return Handler


def _token(offset: int) -> str:
    """A continuation token shaped like S3's: opaque, with characters a query must encode."""
    return f"t{offset}+a/b="


def _pairs(query: str) -> list[tuple[str, str]]:
    """A query's names and values, decoded (no `+` as space, as S3 reads them)."""
    pairs = []
    for part in filter(None, query.split("&")):
        name, _, value = part.partition("=")
        pairs.append((unquote(name), unquote(value)))
    return pairs
