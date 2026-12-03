"""The one place Cairn talks to object storage: a bucket that speaks the S3 API.

A good backup is copied here and `cairn restore --bucket` fetches from here (`cairn.backup`
does both); nothing else in Cairn knows a bucket exists. Cairn needs three calls (put a file,
get one, list keys), signed with AWS Signature Version 4 over the standard library's HTTP client,
so the copy adds no dependency. Keys are addressed path-style, `<endpoint>/<bucket>/<key>`, which
S3-compatible services accept without a case per provider. There is no delete: callers list first
and put only what is missing, so nothing in the bucket is ever removed or overwritten.

Every body is signed with its SHA-256, so the bucket itself refuses an upload cut short or
changed on the way. The secret key signs requests and is never sent, logged or shown.
"""

from __future__ import annotations

import hashlib
import hmac
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from http.client import HTTPConnection, HTTPException, HTTPResponse, HTTPSConnection
from pathlib import Path
from typing import BinaryIO
from urllib.parse import quote, urlsplit
from xml.etree import ElementTree

EMPTY = hashlib.sha256(b"").hexdigest()  # the payload hash of a request without a body
CHUNK = 1 << 20


class BucketError(Exception):
    """A call the bucket refused or never answered. The message never holds the secret."""


@dataclass(frozen=True)
class Bucket:
    endpoint: str  # https://bucket.example.org
    name: str
    region: str
    key_id: str
    secret: str = field(repr=False)
    timeout: float = 60.0  # seconds without progress before a call gives up

    def put(self, key: str, path: Path, sha256: str) -> None:
        """Upload the file at `path` as `key`, streamed from disk; `sha256` is its hash."""
        with path.open("rb") as body:
            self._call("PUT", key, body=body, size=path.stat().st_size, sha256=sha256)

    def get(self, key: str, write: Callable[[bytes], object]) -> bool:
        """Stream the object at `key` into `write`, a chunk at a time; False when it isn't there."""
        return self._call("GET", key, write=write) is not None

    def keys(self, prefix: str) -> dict[str, int]:
        """Every key under `prefix`, with its size in bytes."""
        found: dict[str, int] = {}
        token = ""
        while True:
            query = {"list-type": "2", "prefix": prefix}
            if token:
                query["continuation-token"] = token
            try:
                page = ElementTree.fromstring(self._call("GET", query=query) or b"")
            except ElementTree.ParseError as error:
                raise BucketError(f"GET {self.name}: not an S3 listing ({error})") from error
            for item in page.iterfind("{*}Contents"):
                found[item.findtext("{*}Key", "")] = int(item.findtext("{*}Size", "0"))
            token = page.findtext("{*}NextContinuationToken", "")
            if page.findtext("{*}IsTruncated") != "true" or not token:
                return found

    def _call(
        self,
        method: str,
        key: str = "",
        *,
        query: dict[str, str] | None = None,
        body: BinaryIO | None = None,
        size: int = 0,
        sha256: str = EMPTY,
        write: Callable[[bytes], object] | None = None,
    ) -> bytes | None:
        """One signed request, sent exactly as signed. Returns the body (or, with `write`,
        streams it there and returns b""); None for a 404 on a GET of a key; raises
        `BucketError` for anything else that isn't 2xx, and when the bucket can't be reached."""
        url = urlsplit(self.endpoint)
        path = quote(f"{url.path.rstrip('/')}/{self.name}" + (f"/{key}" if key else ""))
        query_string = "&".join(
            f"{quote(k, safe='')}={quote(v, safe='')}" for k, v in sorted((query or {}).items())
        )
        headers = {
            "host": url.netloc,
            "x-amz-content-sha256": sha256,
            "x-amz-date": datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ"),
        }
        headers["authorization"] = sign(
            method, path, query_string, headers, self.region, self.key_id, self.secret
        )
        if body is not None:
            # Without a length, http.client would send a file chunked, which S3 refuses.
            headers["content-length"] = str(size)
        connection = (HTTPSConnection if url.scheme == "https" else HTTPConnection)(
            url.netloc, timeout=self.timeout, blocksize=CHUNK
        )
        target = path + (f"?{query_string}" if query_string else "")
        try:
            connection.request(method, target, body=body, headers=headers)
            response = connection.getresponse()
            if response.status == 404 and method == "GET" and key:
                return None
            if response.status >= 300:
                raise BucketError(f"{method} {key or self.name}: {_refusal(response)}")
            if write is None:
                return response.read()
            while chunk := response.read(CHUNK):
                write(chunk)
            return b""
        except (OSError, HTTPException) as error:
            raise BucketError(f"{method} {key or self.name}: {error!r}") from error
        finally:
            connection.close()


def sign(
    method: str,
    path: str,
    query: str,
    headers: dict[str, str],
    region: str,
    key_id: str,
    secret: str,
    service: str = "s3",
) -> str:
    """The `Authorization` header for a request (AWS Signature Version 4). `path` and `query`
    come URI-encoded; every header in `headers` is signed, and `x-amz-date` and
    `x-amz-content-sha256` must be among them."""
    stamp = headers["x-amz-date"]
    values = {name.lower(): " ".join(str(value).split()) for name, value in headers.items()}
    names = sorted(values)
    signed = ";".join(names)
    lines = [f"{name}:{values[name]}" for name in names]
    canonical = "\n".join([method, path, query, *lines, "", signed, values["x-amz-content-sha256"]])
    scope = f"{stamp[:8]}/{region}/{service}/aws4_request"
    text = "\n".join(
        ["AWS4-HMAC-SHA256", stamp, scope, hashlib.sha256(canonical.encode()).hexdigest()]
    )
    key = f"AWS4{secret}".encode()
    for part in (stamp[:8], region, service, "aws4_request"):
        key = hmac.new(key, part.encode(), hashlib.sha256).digest()
    signature = hmac.new(key, text.encode(), hashlib.sha256).hexdigest()
    return (
        f"AWS4-HMAC-SHA256 Credential={key_id}/{scope}, "
        f"SignedHeaders={signed}, Signature={signature}"
    )


def _refusal(response: HTTPResponse) -> str:
    """`403 Forbidden AccessDenied: Access Denied`: the status and the error's own code and
    message. The rest of an S3 error body (the string to sign, the request's id) is left out."""
    try:
        error = ElementTree.fromstring(response.read(64 * 1024))
        detail = f" {error.findtext('{*}Code', '')}: {error.findtext('{*}Message', '')}"
    except ElementTree.ParseError:
        detail = ""
    return f"{response.status} {response.reason}{detail}".rstrip(": ")


def file_sha256(path: Path) -> str:
    """The SHA-256 of the file at `path`, read a block at a time."""
    digest = hashlib.sha256()
    with path.open("rb") as file:
        while chunk := file.read(CHUNK):
            digest.update(chunk)
    return digest.hexdigest()
