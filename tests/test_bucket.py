"""The bucket: the client against the fake (`tests/s3fake.py`), its settings, and what Cairn does
with it. Every test that uses the fake ends by checking nothing in it was overwritten or deleted,
since Cairn never does either."""

from __future__ import annotations

import contextlib
import hashlib
import io
import logging
import os
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest
from cmdkit.app import Application
from cmdkit.config import Configuration, Namespace
from litestar.testing import TestClient

from cairn import backup
from cairn.auth import doors
from cairn.bucket import BucketError
from cairn.config import DEFAULTS, ConfigError, Settings
from cairn.db import Database
from cairn.db.migrate import migrate
from cairn.files import Store
from tests.conftest import Browser, join, make_settings
from tests.s3fake import SECRET, FakeS3
from tests.test_editing import people, world  # noqa: F401  (fixtures, used by name)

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
    threading.Thread(target=server.serve_forever, args=(0.05,), daemon=True).start()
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


def test_settings_an_empty_region_is_the_default(tmp_path: Path, monkeypatch):
    for name in [n for n in os.environ if n.startswith("CAIRN_")]:
        monkeypatch.delenv(name)
    monkeypatch.setenv("CAIRN_MODE", "development")
    monkeypatch.setenv("CAIRN_DATA", str(tmp_path / "data"))
    monkeypatch.setenv("CAIRN_CONFIG", str(tmp_path / "cairn.toml"))
    for name, value in {**EVERY, "CAIRN_BUCKET_REGION": ""}.items():
        monkeypatch.setenv(name, value)
    assert Settings.load().bucket.region == DEFAULTS["bucket"]["region"]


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


# The copy ----------------------------------------------------------------------------------


def add_blob(db: Database, store: Store, content: bytes) -> str:
    """An attachment's bytes in `store` and its blob row, as an upload leaves them."""
    digest = sha(content)
    incoming = store.incoming(len(content) + 1)
    incoming.write(content)
    store.keep(incoming.finish())
    with db.write() as conn:
        conn.execute(
            "INSERT INTO blob (sha256, bytes, mime) VALUES (?, ?, 'text/plain')",
            (digest, len(content)),
        )
    return digest


def blob_key(digest: str) -> str:
    return f"files/{digest[:2]}/{digest}"


def last_run(db: Database) -> dict:
    return dict(backup.last_runs(db.read, 1)[0])


def take(db: Database, settings: Settings, bucket, keep: int = 5) -> Path:
    return backup.run(db, settings.backups, keep=keep, files=settings.files, bucket=bucket)


def test_copy_sends_the_files_then_the_backup(db, settings, fake):
    store = Store(settings.files)
    digests = [add_blob(db, store, f"file {n}".encode()) for n in range(4)]
    first = take(db, settings, fake.bucket())
    puts = fake.puts()
    assert puts[-1] == f"backups/{first.name}"
    assert sorted(puts[:-1]) == sorted(blob_key(d) for d in digests)
    assert fake.objects[f"backups/{first.name}"] == first.read_bytes()
    for digest in digests:
        assert fake.objects[blob_key(digest)] == store.path(digest).read_bytes()
    run = last_run(db)
    assert (run["ok"], run["copy_ok"], run["copy_error"]) == (1, 1, "")
    assert run["copy_finished_at"]


def test_copy_a_second_run_sends_only_what_is_new(db, settings, fake):
    store = Store(settings.files)
    add_blob(db, store, b"already there")
    take(db, settings, fake.bucket())
    before = len(fake.puts())
    digest = add_blob(db, store, b"one more")
    second = take(db, settings, fake.bucket())
    assert fake.puts()[before:] == [blob_key(digest), f"backups/{second.name}"]


@pytest.mark.parametrize("fault", ["refused", "cut short", "unreachable"])
def test_copy_a_failed_copy_is_superseded_by_the_next_good_run(db, settings, fake, caplog, fault):
    store = Store(settings.files)
    both = add_blob(db, store, b"named by both")
    older = take(db, settings, None)  # before the bucket: it stays on the disk only
    bucket = fake.bucket()
    if fault == "refused":
        fake.refuse = True
    elif fault == "cut short":
        fake.cut_after = 10
    else:
        with FakeS3() as stopped:
            closed = stopped.endpoint
        bucket = fake.bucket(endpoint=closed)
    with caplog.at_level(logging.INFO, logger="cairn.backup"):
        failed = take(db, settings, bucket, keep=2)
    run = last_run(db)
    assert failed.exists() and older.exists() and run["ok"] == 1
    assert run["copy_ok"] == 0 and run["copy_error"] and run["copy_finished_at"]
    assert f"copy to bucket {fake.bucket().name} failed" in caplog.text
    assert not any(key.startswith("backups/") for key in fake.objects)
    fake.refuse, fake.cut_after = False, None
    new = add_blob(db, store, b"added since")
    later = take(db, settings, fake.bucket(), keep=2)
    assert [f.name for f in backup.listing(settings.backups)] == [later.name, failed.name]
    assert {key for key in fake.objects if key.startswith("backups/")} == {f"backups/{later.name}"}
    assert {blob_key(both), blob_key(new)} <= set(fake.objects)
    assert last_run(db)["copy_ok"] == 1


def test_copy_a_file_swept_after_a_failed_copy_never_stops_later_copies(db, settings, fake):
    from datetime import UTC, datetime, timedelta

    from cairn.db import attachments

    store = Store(settings.files)
    gone = add_blob(db, store, b"its attachment was deleted 30 days ago")
    attachments.upkeep(db, store, at=datetime.now(UTC) - timedelta(days=30, hours=1))
    kept = add_blob(db, store, b"a file in its grace for days yet")
    fake.refuse = True
    take(db, settings, fake.bucket(), keep=30)
    assert last_run(db)["copy_ok"] == 0
    assert gone in attachments.upkeep(db, store)  # the sweep, right after: its 30 days are up
    fake.refuse = False
    later = take(db, settings, fake.bucket(), keep=30)
    assert last_run(db)["copy_ok"] == 1
    assert f"backups/{later.name}" in fake.objects and blob_key(kept) in fake.objects
    assert blob_key(gone) not in fake.objects


def test_copy_a_failed_runs_backup_never_blocks_later_copies(db, settings, fake):
    store = Store(settings.files)
    lost = add_blob(db, store, b"lost from the disk")
    store.path(lost).unlink()
    with pytest.raises(backup.BackupError):
        take(db, settings, fake.bucket())
    bad = backup.listing(settings.backups)[0].path
    assert bad.exists() and last_run(db)["ok"] == 0
    assert fake.requests == []  # a run that isn't good copies nothing
    with db.write() as conn:
        conn.execute("DELETE FROM blob WHERE sha256 = ?", (lost,))
    good = take(db, settings, fake.bucket())
    assert last_run(db)["copy_ok"] == 1
    assert f"backups/{good.name}" in fake.objects
    assert f"backups/{bad.name}" not in fake.objects


def at_once(db, settings, bucket, monkeypatch, keep: int | None = None) -> list[Path]:
    """Two runs started together on threads. Each waits for the other before it copies, up to
    two seconds: runs that take turns get no further than one waiting, but runs that overlap
    both have their backups made (and pruned) before either copies."""
    real = backup._copy_and_record
    both_made = threading.Barrier(2)

    def aligned(*args):
        with contextlib.suppress(threading.BrokenBarrierError):
            both_made.wait(timeout=2)
        return real(*args)

    monkeypatch.setattr(backup, "_copy_and_record", aligned)
    made: list[Path] = []

    def one(reason: str) -> None:
        # Told apart by reason: two runs in one second would otherwise share a name.
        made.append(
            backup.run(db, settings.backups, keep=keep, reason=reason, files=settings.files,
                       bucket=bucket)
        )  # fmt: skip

    runs = [threading.Thread(target=one, args=(reason,)) for reason in ("one", "two")]
    for thread in runs:
        thread.start()
    for thread in runs:
        thread.join()
    assert len(made) == 2
    return made


def test_copy_two_runs_at_once_both_copy_and_share_a_file_once(db, settings, fake, monkeypatch):
    digest = add_blob(db, Store(settings.files), b"wanted by both")
    made = at_once(db, settings, fake.bucket(), monkeypatch)
    assert fake.puts().count(blob_key(digest)) == 1
    assert {f"backups/{path.name}" for path in made} <= set(fake.objects)
    assert [row[0] for row in db.read.execute("SELECT copy_ok FROM backup_run")] == [1, 1]


def test_copy_two_runs_at_once_keeping_one_both_copy(db, settings, fake, monkeypatch):
    add_blob(db, Store(settings.files), b"named by both")
    at_once(db, settings, fake.bucket(), monkeypatch, keep=1)
    rows = db.read.execute(
        "SELECT file, copy_ok, copy_error FROM backup_run ORDER BY id"
    ).fetchall()
    assert [(row["copy_ok"], row["copy_error"]) for row in rows] == [(1, ""), (1, "")]
    (newest,) = backup.listing(settings.backups)
    assert newest.name == rows[-1]["file"] and f"backups/{newest.name}" in fake.objects


def test_copy_back_up_now_waits_for_the_scheduler(tmp_path: Path, fake, monkeypatch):
    site = make_settings(tmp_path / "data", bucket=fake.bucket())
    real = backup.copy
    copying, release = threading.Event(), threading.Event()

    def slow(bucket, dest, store):
        if not copying.is_set():  # the scheduler's run: hold its turn until released
            copying.set()
            release.wait(timeout=30)
        return real(bucket, dest, store)

    monkeypatch.setattr(backup, "copy", slow)
    with signed_in_admin(site) as browser:
        db = browser.client.app.state.db
        scheduler = backup.Scheduler(
            db, site.backups, interval=3600, keep=5, files=site.files, bucket=site.bucket
        )
        ticking = threading.Thread(target=scheduler.tick)
        ticking.start()
        assert copying.wait(timeout=30)
        runs_while_held: list[int] = []

        def let_go() -> None:
            runs_while_held.append(db.read.execute("SELECT count(*) FROM backup_run").fetchone()[0])
            release.set()

        threading.Timer(0.5, let_go).start()
        assert browser.post("/admin/system/backup", htmx=True).status_code == 200
        ticking.join(timeout=30)
        rows = db.read.execute("SELECT file, copy_ok FROM backup_run ORDER BY id").fetchall()
    assert runs_while_held == [1]  # Back up now waited its turn, before it began
    assert [row["copy_ok"] for row in rows] == [1, 1]
    assert {f"backups/{row['file']}" for row in rows} <= set(fake.objects)


def test_copy_a_file_gone_from_the_disk_mid_run_is_a_failed_copy(db, settings, fake, monkeypatch):
    store = Store(settings.files)
    digest = add_blob(db, store, b"swept between the check and the copy")
    real = backup.prune

    def prune_and_sweep(directory, keep):
        store.path(digest).unlink()  # after the blob check, before the copy
        return real(directory, keep)

    monkeypatch.setattr(backup, "prune", prune_and_sweep)
    dest = take(db, settings, fake.bucket())
    run = last_run(db)
    assert dest.exists() and run["ok"] == 1 and run["copy_ok"] == 0
    assert "No such file" in run["copy_error"]
    assert f"backups/{dest.name}" not in fake.objects


def test_copy_sends_only_the_files_its_backup_names(db, settings, fake):
    store = Store(settings.files)
    named = add_blob(db, store, b"named by the backup")
    stray = sha(b"on the disk, named by nothing")
    incoming = store.incoming(64)
    incoming.write(b"on the disk, named by nothing")
    store.keep(incoming.finish())
    take(db, settings, fake.bucket())
    assert blob_key(named) in fake.objects and blob_key(stray) not in fake.objects


def test_copy_a_backup_already_in_the_bucket_is_skipped_not_resent(db, settings, fake):
    store = Store(settings.files)
    digest = add_blob(db, store, b"a file")
    dest = take(db, settings, None)
    dest.unlink()  # its name comes round again, as on a new disk after a restore
    other = b"taken on another disk"
    fake.objects[f"backups/{dest.name}"] = other
    again = backup.run(db, settings.backups, files=settings.files, bucket=fake.bucket())
    if again.name != dest.name:
        pytest.skip("the clock moved on a second between the two runs")
    run = last_run(db)
    assert run["ok"] == 1 and run["copy_ok"] == 1 and run["copy_error"] == ""
    assert fake.objects[f"backups/{dest.name}"] == other
    assert fake.puts() == [blob_key(digest)]


def test_copy_runs_after_retention(db, settings, fake, monkeypatch):
    real = backup.copy
    on_disk: list[list[str]] = []

    def watched(bucket, dest, store):
        on_disk.append([f.name for f in backup.listing(settings.backups)])
        return real(bucket, dest, store)

    monkeypatch.setattr(backup, "copy", watched)
    take(db, settings, None, keep=1)
    later = take(db, settings, fake.bucket(), keep=1)
    # A slow or stalled copy never holds back retention: the disk is pruned before it starts.
    assert on_disk == [[later.name]]
    assert last_run(db)["copy_ok"] == 1


def test_copy_a_refused_file_keeps_the_backup_out_of_the_bucket(db, settings, fake):
    store = Store(settings.files)
    digest = add_blob(db, store, b"refused by the bucket")
    fake.fail = (f"files/{digest[:2]}/",)
    dest = take(db, settings, fake.bucket())
    run = last_run(db)
    assert run["ok"] == 1 and run["copy_ok"] == 0 and "500" in run["copy_error"]
    assert f"backups/{dest.name}" not in fake.objects
    assert f"backups/{dest.name}" not in fake.puts()


def test_copy_the_scheduler_cairn_backup_and_back_up_now_each_copy(
    tmp_path: Path, fake, monkeypatch
):
    from cairn.cli.data import Backup
    from cairn.config import settings as cached
    from cairn.web import create_app

    site = make_settings(tmp_path / "data", bucket=fake.bucket())
    with Database(site.database) as database:
        migrate(database, site.backups)
        scheduled = backup.Scheduler(
            database, site.backups, interval=3600, keep=5, files=site.files, bucket=site.bucket
        )
        scheduled.tick()
        assert last_run(database)["copy_ok"] == 1
    for name, value in {
        "CAIRN_MODE": "development",
        "CAIRN_DATA": str(site.data),
        "CAIRN_CONFIG": str(tmp_path / "cairn.toml"),
        "CAIRN_BUCKET_NAME": fake.bucket().name,
        "CAIRN_BUCKET_ENDPOINT": fake.endpoint,
        "CAIRN_BUCKET_REGION": fake.bucket().region,
        "CAIRN_BUCKET_KEY_ID": fake.bucket().key_id,
        "CAIRN_BUCKET_KEY_SECRET": SECRET,
    }.items():
        monkeypatch.setenv(name, value)
    cached.cache_clear()
    try:
        Backup.main([])
    finally:
        cached.cache_clear()
    assert {f"backups/{f.name}" for f in backup.listing(site.backups)} <= set(fake.objects)
    with TestClient(app=create_app(site), base_url="http://127.0.0.1:8000") as client:
        browser = Browser(client)
        db = client.app.state.db
        door = doors.make(db, site, purpose="join", email="ada@example.org", is_admin=True)
        join(browser, door, username="ada", name="Ada Example", password="a long passphrase")
        assert browser.post("/admin/system/backup", htmx=True).status_code == 200
        assert last_run(db)["copy_ok"] == 1
    assert len([key for key in fake.objects if key.startswith("backups/")]) == 3


def test_copy_the_backup_before_a_migration_copies_nothing(tmp_path: Path, fake):
    from cairn.db import migrate as migrations

    with Database(tmp_path / "cairn.db") as database:
        for older in [m for m in migrations.available() if m.name < "010"]:
            with database.write() as conn:
                for statement in migrations._statements(older.sql):
                    conn.execute(statement)
                conn.execute(f"PRAGMA user_version = {older.version}")
        applied = migrations.migrate(database, tmp_path / "backups")
        assert "010_backup_copy.sql" in [m.name for m in applied]
        assert len(backup.listing(tmp_path / "backups")) == 1
        assert last_run(database)["copy_ok"] is None
    assert fake.requests == []


# No bucket ---------------------------------------------------------------------------------


def test_no_bucket_no_connection(tmp_path: Path, monkeypatch):
    import socket

    from cairn.cli.data import Backup
    from cairn.config import settings as cached
    from cairn.web import create_app

    def refuse(*_args, **_kwargs):
        raise AssertionError("a connection with no bucket set")

    site = make_settings(tmp_path / "data")
    assert site.bucket is None
    with TestClient(app=create_app(site), base_url="http://127.0.0.1:8000") as client:
        browser = Browser(client)
        db = client.app.state.db
        door = doors.make(db, site, purpose="join", email="ada@example.org", is_admin=True)
        join(browser, door, username="ada", name="Ada Example", password="a long passphrase")
        monkeypatch.setattr(socket.socket, "connect", refuse)
        monkeypatch.setattr(socket, "create_connection", refuse)
        assert browser.post("/admin/system/backup", htmx=True).status_code == 200
        backup.run(db, site.backups, keep=5, files=site.files, bucket=site.bucket)
        assert [run["copy_ok"] for run in backup.last_runs(db.read)] == [None, None]
    for name, value in {
        "CAIRN_MODE": "development",
        "CAIRN_DATA": str(site.data),
        "CAIRN_CONFIG": str(tmp_path / "cairn.toml"),
    }.items():
        monkeypatch.setenv(name, value)
    cached.cache_clear()
    try:
        Backup.main([])
    finally:
        cached.cache_clear()
    assert len(backup.listing(site.backups)) == 3
    assert not (site.backups / ".copy.lock").exists()  # no bucket, no lock


# Listing and restore -----------------------------------------------------------------------


def cairn(monkeypatch, *args: str) -> int:
    """`cairn <args>` in this process, as the installed command runs it."""
    from cairn import cli
    from cairn.config import settings as cached

    monkeypatch.setattr(sys, "argv", ["cairn", *args])
    # Its root handler would outlive the test, writing to a stream pytest has closed; and the
    # errors it maps to one line stay mapped only for this test.
    monkeypatch.setattr(logging, "basicConfig", lambda **_: None)
    monkeypatch.setattr(Application, "exceptions", dict(Application.exceptions))
    cached.cache_clear()
    try:
        return cli.main()
    finally:
        cached.cache_clear()


def environment(monkeypatch, data: Path, bucket=None) -> None:
    """The settings a site runs with: its data directory and, if given, the bucket."""
    for name in [n for n in os.environ if n.startswith("CAIRN_")]:
        monkeypatch.delenv(name)
    monkeypatch.setenv("CAIRN_MODE", "development")
    monkeypatch.setenv("CAIRN_DATA", str(data))
    monkeypatch.setenv("CAIRN_CONFIG", str(data.parent / "cairn.toml"))
    if bucket is not None:
        for name, value in {
            "CAIRN_BUCKET_NAME": bucket.name,
            "CAIRN_BUCKET_ENDPOINT": bucket.endpoint,
            "CAIRN_BUCKET_REGION": bucket.region,
            "CAIRN_BUCKET_KEY_ID": bucket.key_id,
            "CAIRN_BUCKET_KEY_SECRET": bucket.secret,
        }.items():
            monkeypatch.setenv(name, value)


def test_listing_without_a_bucket_is_as_before(db, settings, monkeypatch, capsys):
    from cairn.web.filters import filesize

    made = [take(db, settings, None) for _ in range(2)]
    environment(monkeypatch, settings.data)
    assert cairn(monkeypatch, "backups") in (0, None)
    expected = "".join(
        f"{item.name}  {filesize(item.bytes):>9}\n" for item in backup.listing(settings.backups)
    )
    assert capsys.readouterr().out == expected
    assert {path.name for path in made} == {item.name for item in backup.listing(settings.backups)}


def test_listing_says_where_each_backup_is(db, settings, fake, monkeypatch, capsys):
    def one(reason: str, bucket) -> Path:
        return backup.run(db, settings.backups, reason=reason, files=settings.files, bucket=bucket)

    both = one("a", fake.bucket())
    gone = one("b", fake.bucket())
    gone.unlink()  # pruned from the disk; its copy remains
    here = one("c", None)
    fake.objects["backups/20990101T000000Z.db"] = b"from the future"  # bucket only, newest
    environment(monkeypatch, settings.data, fake.bucket())
    assert cairn(monkeypatch, "backups") in (0, None)
    lines = capsys.readouterr().out.splitlines()
    assert [(line.split()[0], line.split("  ")[-1].strip()) for line in lines] == [
        ("20990101T000000Z.db", "bucket"),
        (here.name, "disk"),
        (gone.name, "bucket"),
        (both.name, "disk + bucket"),
    ]


def test_listing_shows_the_disk_when_the_bucket_fails(db, settings, fake, monkeypatch, capsys):
    made = take(db, settings, None)
    kept = settings.backups / "20261101T000000Z-pre-v12.db"
    kept.write_bytes(made.read_bytes())  # one a migration took, older than the run
    fake.refuse = True
    environment(monkeypatch, settings.data, fake.bucket())
    assert cairn(monkeypatch, "backups") == 1
    said = capsys.readouterr()
    lines = said.out.splitlines()
    assert lines[0].split()[0] == made.name and lines[0].rstrip().endswith("disk")
    assert lines[1].split()[0] == kept.name
    assert lines[1].rstrip().endswith("disk  kept: taken before migrating to v12")
    assert len(said.err.splitlines()) == 1 and "403" in said.err


def test_restore_the_drill_brings_a_site_back_whole(
    client,
    people,  # noqa: F811
    world,  # noqa: F811
    browser,
    fake,
    tmp_path: Path,
    monkeypatch,
):
    # No capsys here: the app sets up logging on the streams it finds, and capsys's close with
    # the test, which would leave later tests logging into a closed stream.
    from cairn.web import create_app
    from tests import samples
    from tests.test_attachments import upload
    from tests.test_projects import sign_in

    sign_in(browser, "ada")
    contents = [samples.pdf(), samples.CSV]
    for n, content in enumerate(contents):
        made = upload(browser, f"/t/{world.owned}/attachments", f"f{n}.bin", content, "text/plain")
        assert made.status_code == 200, made.text
    db, config = client.app.state.db, client.app.state.config
    ids = [row[0] for row in db.read.execute("SELECT id FROM attachment ORDER BY id")]
    assert len(ids) == len(contents)
    dest = take(db, config, fake.bucket())
    assert last_run(db)["copy_ok"] == 1

    fresh = tmp_path / "fresh"  # a new machine: an empty data directory, the same settings
    environment(monkeypatch, fresh, fake.bucket())
    with contextlib.redirect_stdout(io.StringIO()) as out:
        assert cairn(monkeypatch, "restore", "--bucket", dest.name) in (0, None)
    said = out.getvalue()
    assert f"restored {dest.name}" in said and f"all {len(contents)} attachment file(s)" in said
    with TestClient(
        app=create_app(make_settings(fresh)), base_url="http://127.0.0.1:8000"
    ) as again:
        browser = Browser(again)
        sign_in(browser, "ada")
        for attachment, content in zip(ids, contents, strict=True):
            got = browser.get(f"/a/{attachment}/file")
            assert got.status_code == 200 and got.content == content


def test_restore_names_missing_and_corrupted_files(db, settings, fake, tmp_path: Path):
    store = Store(settings.files)
    good = add_blob(db, store, b"kept")
    lost = add_blob(db, store, b"lost from the bucket")
    bad = add_blob(db, store, b"changed in the bucket")
    long = add_blob(db, store, b"longer in the bucket")
    dest = take(db, settings, fake.bucket())
    fake.objects.pop(blob_key(lost))
    fake.objects[blob_key(bad)] = b"Changed in the bucket"  # same length, other bytes
    fake.objects[blob_key(long)] = b"longer in the bucket, by far"
    new = Store(tmp_path / "new" / "files")
    source, problems = backup.fetch(fake.bucket(), dest.name, tmp_path / "new" / "backups", new)
    assert source == tmp_path / "new" / "backups" / dest.name and source.exists()
    assert sorted(problems) == sorted(
        [f"missing {lost[:12]}", f"corrupted {bad[:12]}", f"corrupted {long[:12]}"]
    )
    assert new.has(good) and not new.has(lost) and not new.has(bad) and not new.has(long)
    assert list(new.partials.iterdir()) == []  # nothing kept under another hash, or half
    assert sorted(p.name for p in new.root.glob("*/*")) == [good]


def test_restore_fetches_only_the_files_the_disk_lacks(db, settings, fake, tmp_path: Path):
    store = Store(settings.files)
    held = add_blob(db, store, b"already on the new disk")
    lacking = add_blob(db, store, b"only in the bucket")
    dest = take(db, settings, fake.bucket())
    new = Store(tmp_path / "new" / "files")
    incoming = new.incoming(64)
    incoming.write(b"already on the new disk")
    new.keep(incoming.finish())
    before = len(fake.requests)
    _, problems = backup.fetch(fake.bucket(), dest.name, tmp_path / "new" / "backups", new)
    assert problems == [] and new.has(lacking)
    fetched = [key for method, key in fake.requests[before:] if method == "GET"]
    assert blob_key(lacking) in fetched and blob_key(held) not in fetched


@pytest.mark.parametrize("name", ["../cairn.db", "sub/20261130T170000Z.db", "..", "cairn"])
def test_restore_refuses_a_name_that_is_not_a_backups(fake, tmp_path: Path, name):
    with pytest.raises(BucketError, match="not a backup's name"):
        backup.fetch(fake.bucket(), name, tmp_path / "backups", Store(tmp_path / "files"))
    assert fake.requests == [] and not (tmp_path / "backups").exists()


def test_restore_from_the_bucket_says_when_there_is_none(tmp_path: Path, monkeypatch, capsys):
    environment(monkeypatch, tmp_path / "data")
    assert cairn(monkeypatch, "restore", "--bucket", "20261130T170000Z.db") == 1
    assert "no bucket is set" in capsys.readouterr().err
    assert not (tmp_path / "data" / "cairn.db").exists()


def test_restore_a_name_not_in_the_bucket_says_so(fake, tmp_path: Path, monkeypatch, capsys):
    environment(monkeypatch, tmp_path / "data", fake.bucket())
    assert cairn(monkeypatch, "restore", "--bucket", "20261130T170000Z.db") == 1
    assert "20261130T170000Z.db is not in bucket site-backups" in capsys.readouterr().err
    assert not (tmp_path / "data" / "cairn.db").exists()
    assert list((tmp_path / "data" / "backups").iterdir()) == []  # no partial left behind


# Admin → System, and the secret --------------------------------------------------------------


@contextlib.contextmanager
def signed_in_admin(site: Settings):
    """A browser signed in as the site's first admin, on an app over `site`."""
    from cairn.web import create_app

    with TestClient(app=create_app(site), base_url="http://127.0.0.1:8000") as client:
        browser = Browser(client)
        door = doors.make(
            client.app.state.db, site, purpose="join", email="ada@example.org", is_admin=True
        )
        join(browser, door, username="ada", name="Ada Example", password="a long passphrase")
        yield browser


def bucket_line(html: str) -> str:
    start = html.index('id="bucket"')
    return " ".join(html[start : html.index("</p>", start)].split())


def test_admin_says_when_there_is_no_bucket(tmp_path: Path):
    with signed_in_admin(make_settings(tmp_path / "data")) as browser:
        page = browser.get("/admin/system")
        assert page.status_code == 200
        assert "No bucket: backups stay on this disk." in bucket_line(page.text)


def test_admin_shows_the_bucket_and_how_the_last_copy_went(tmp_path: Path, fake):
    site = make_settings(tmp_path / "data", bucket=fake.bucket())
    with signed_in_admin(site) as browser:
        line = bucket_line(browser.get("/admin/system").text)
        assert "site-backups" in line and fake.endpoint in line
        assert "no copy has finished yet" in line
        made = browser.post("/admin/system/backup", htmx=True)
        assert "the last copy went through" in bucket_line(made.text)
        assert "the last copy went through" in bucket_line(browser.get("/admin/system").text)
        fake.refuse = True
        failed = bucket_line(browser.post("/admin/system/backup", htmx=True).text)
        assert "the last copy failed" in failed and "403" in failed
        fake.refuse = False


def test_admin_a_backup_that_copies_nothing_keeps_the_last_copy_in_view(tmp_path: Path, fake):
    site = make_settings(tmp_path / "data", bucket=fake.bucket())
    with signed_in_admin(site) as browser:
        assert browser.post("/admin/system/backup", htmx=True).status_code == 200
        db = browser.client.app.state.db
        # Good, and copied nowhere: the backup a migration takes before it runs.
        backup.run(db, site.backups, reason="pre-v99", check_blobs=False)
        assert last_run(db)["ok"] == 1 and last_run(db)["copy_ok"] is None
        assert "the last copy went through" in bucket_line(browser.get("/admin/system").text)


def test_secret_appears_nowhere_after_failed_copies(tmp_path: Path, fake, caplog):
    site = make_settings(tmp_path / "data", bucket=fake.bucket())
    seen: list[str] = [repr(site), repr(site.bucket)]
    with signed_in_admin(site) as browser:
        # The app sets up logging as it starts, which drops caplog's handler from the root.
        logging.getLogger("cairn").addHandler(caplog.handler)
        caplog.set_level(logging.DEBUG)
        for fault in ("refuse", "cut_after"):
            setattr(fake, fault, True if fault == "refuse" else 10)
            seen.append(browser.post("/admin/system/backup", htmx=True).text)
            seen.append(browser.get("/admin/system").text)
            with pytest.raises(BucketError) as raised:
                site.bucket.put("files/aa/x", Path(__file__), "0" * 64)
            seen.append(str(raised.value))
            setattr(fake, fault, False if fault == "refuse" else None)
        db = browser.client.app.state.db
        errors = [row[0] for row in db.read.execute("SELECT copy_error FROM backup_run")]
        logging.getLogger("cairn").removeHandler(caplog.handler)
    assert len(errors) == 2 and all(errors)
    seen += [*errors, caplog.text]
    assert all(SECRET not in text for text in seen)
    assert "copy to bucket site-backups failed" in caplog.text
