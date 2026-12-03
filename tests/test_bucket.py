"""The bucket: the client against the fake (`tests/s3fake.py`), its settings, and what Cairn does
with it. Every test that uses the fake ends by checking nothing in it was overwritten or deleted,
since Cairn never does either."""

from __future__ import annotations

import hashlib
import os
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest
from cmdkit.config import Configuration, Namespace

from cairn.bucket import BucketError
from cairn.config import DEFAULTS, ConfigError, Settings
from tests.s3fake import SECRET, FakeS3

ENDPOINT = "https://bucket.example.org"
EVERY = {
    "CAIRN_BUCKET_NAME": "site-backups",
    "CAIRN_BUCKET_ENDPOINT": ENDPOINT,
    "CAIRN_BUCKET_KEY_ID": "0012345",
    "CAIRN_BUCKET_KEY_SECRET": "12e4",
}


@pytest.fixture
def fake():
    with FakeS3() as server:
        yield server
    assert server.overwrites == []
    assert "DELETE" not in {method for method, _ in server.requests}


def sha(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def build(**group) -> Settings:
    """Settings with the bucket group from a TOML-like layer, and no environment."""
    layer = {"mode": "development", "data": "/nonexistent", "bucket": group}
    return Settings.build(Configuration(default=Namespace(DEFAULTS), test=Namespace(layer)))


# The client --------------------------------------------------------------------------------


def test_client_puts_gets_and_lists_across_pages(fake, tmp_path: Path):
    bucket = fake.bucket()
    for n in range(7):
        source = tmp_path / f"f{n}"
        source.write_bytes(b"x" * n)
        bucket.put(f"files/aa/{n}", source, sha(b"x" * n))
    assert bucket.keys("files/") == {f"files/aa/{n}": n for n in range(7)}
    assert sum(1 for method, key in fake.requests if key == "?list") == 3  # pages of three
    assert bucket.keys("backups/") == {}
    got = bytearray()
    assert bucket.get("files/aa/3", got.extend) is True
    assert bytes(got) == b"xxx"


def test_client_a_missing_key_is_false(fake):
    got = bytearray()
    assert fake.bucket().get("files/aa/nothing", got.extend) is False
    assert got == b""


def test_client_a_refusal_is_an_error_without_the_secret(fake, tmp_path: Path):
    fake.refuse = True
    with pytest.raises(BucketError) as refused:
        fake.bucket().keys("backups/")
    assert "403" in str(refused.value) and "AccessDenied" in str(refused.value)
    assert SECRET not in str(refused.value)
    fake.refuse = False
    with pytest.raises(BucketError) as wrong:
        fake.bucket(secret="not-the-secret").keys("backups/")
    assert "SignatureDoesNotMatch" in str(wrong.value)
    assert "not-the-secret" not in str(wrong.value)
    source = tmp_path / "f"
    source.write_bytes(b"refused")
    with pytest.raises(BucketError, match="403"):
        fake.bucket(secret="not-the-secret").put("files/aa/f", source, sha(b"refused"))
    assert fake.objects == {}


def test_client_a_cut_short_put_stores_nothing(fake, tmp_path: Path):
    fake.cut_after = 10
    source = tmp_path / "big"
    source.write_bytes(b"y" * 100_000)
    with pytest.raises(BucketError):
        fake.bucket().put("files/bb/big", source, sha(source.read_bytes()))
    assert "files/bb/big" not in fake.objects


def test_client_an_answer_that_is_not_a_listing_is_an_error():
    class Page(BaseHTTPRequestHandler):
        def log_message(self, *_) -> None:
            pass

        def do_GET(self) -> None:
            body = b"<html><body>Welcome</body"
            self.send_response(200)
            self.send_header("content-length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    server = ThreadingHTTPServer(("127.0.0.1", 0), Page)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        with FakeS3() as fake:
            bucket = fake.bucket(endpoint=f"http://127.0.0.1:{server.server_port}")
        with pytest.raises(BucketError, match="not an S3 listing"):
            bucket.keys("files/")
    finally:
        server.shutdown()
        server.server_close()


# The settings ------------------------------------------------------------------------------


def test_settings_no_bucket_is_none():
    assert build().bucket is None
    assert build(name="", endpoint="", key={"id": "", "secret": ""}).bucket is None


def test_settings_a_whole_bucket_from_the_file():
    bucket = build(
        name="site-backups", endpoint=ENDPOINT + "/", key={"id": "AKEXAMPLE", "secret": "s"}
    ).bucket
    assert bucket is not None
    assert (bucket.name, bucket.endpoint, bucket.region) == ("site-backups", ENDPOINT, "us-east-1")
    assert (bucket.key_id, bucket.secret) == ("AKEXAMPLE", "s")


@pytest.mark.parametrize(
    "missing",
    [
        *({name} for name in EVERY),
        set(EVERY) - {"CAIRN_BUCKET_NAME"},
        set(EVERY) - {"CAIRN_BUCKET_KEY_SECRET"},
    ],
)
def test_settings_a_partial_bucket_names_what_is_missing(missing):
    value = {name: "" if name in missing else given for name, given in EVERY.items()}
    with pytest.raises(ConfigError) as refused:
        build(
            name=value["CAIRN_BUCKET_NAME"],
            endpoint=value["CAIRN_BUCKET_ENDPOINT"],
            key={"id": value["CAIRN_BUCKET_KEY_ID"], "secret": value["CAIRN_BUCKET_KEY_SECRET"]},
        )
    for name in EVERY:
        assert (name in str(refused.value)) == (name in missing), name


def test_settings_an_endpoint_is_a_url():
    with pytest.raises(ConfigError, match="CAIRN_BUCKET_ENDPOINT"):
        build(name="site-backups", endpoint="bucket.example.org", key={"id": "a", "secret": "s"})


def test_settings_environment_values_reach_the_bucket_as_written(tmp_path: Path, monkeypatch):
    for name in [n for n in os.environ if n.startswith("CAIRN_")]:
        monkeypatch.delenv(name)
    monkeypatch.setenv("CAIRN_MODE", "development")
    monkeypatch.setenv("CAIRN_DATA", str(tmp_path / "data"))
    monkeypatch.setenv("CAIRN_CONFIG", str(tmp_path / "cairn.toml"))
    for name, value in {**EVERY, "CAIRN_BUCKET_REGION": "auto"}.items():
        monkeypatch.setenv(name, value)
    bucket = Settings.load().bucket
    assert bucket is not None
    assert (bucket.key_id, bucket.secret, bucket.region) == ("0012345", "12e4", "auto")
    assert (bucket.name, bucket.endpoint) == ("site-backups", ENDPOINT)


@pytest.mark.parametrize("command", [["serve", "--port", "8991"], ["backups"]])
def test_settings_a_partial_bucket_stops_every_command(tmp_path: Path, command):
    env = {name: value for name, value in os.environ.items() if not name.startswith("CAIRN_")}
    env |= {
        "CAIRN_MODE": "development",
        "CAIRN_DATA": str(tmp_path / "data"),
        "CAIRN_CONFIG": str(tmp_path / "cairn.toml"),
        "CAIRN_BUCKET_NAME": "site-backups",
        "CAIRN_BUCKET_KEY_ID": "0012345",
    }
    run = subprocess.run(
        [sys.executable, "-m", "cairn", *command],
        env=env,
        capture_output=True,
        text=True,
        timeout=30,
        start_new_session=True,
    )
    assert run.returncode == 2, run.stderr
    assert "CAIRN_BUCKET_ENDPOINT" in run.stderr and "CAIRN_BUCKET_KEY_SECRET" in run.stderr
