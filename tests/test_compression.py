"""Answers go out gzipped to a client that accepts it; an attachment's bytes and the MCP's don't."""

# The fixtures imported from test_editing are asked for by name.
# ruff: noqa: F811

from __future__ import annotations

from tests.test_attachments import api_for, only_id, upload
from tests.test_editing import people, world  # noqa: F401
from tests.test_mcp import initialize, key_for
from tests.test_projects import HTMX, sign_in

PACKED, PLAIN = {"accept-encoding": "gzip"}, {"accept-encoding": "identity"}


def test_a_list_is_gzipped_and_reads_the_same(client, people, world, browser):
    sign_in(browser, "ada")
    packed = browser.get(f"/p/{world.conference}", headers={**HTMX, **PACKED})
    plain = browser.get(f"/p/{world.conference}", headers={**HTMX, **PLAIN})
    assert packed.headers["content-encoding"] == "gzip"
    assert "accept-encoding" in packed.headers["vary"].lower()
    assert "content-encoding" not in plain.headers
    assert packed.text == plain.text and len(plain.content) > 500


def test_attachments_and_the_mcp_go_as_they_are(client, db, people, world, browser):
    sign_in(browser, "ada")
    words = b"A programme for the conference, read aloud.\n" * 200
    upload(browser, f"/t/{world.owned}/attachments", "programme.txt", words, "text/plain")
    shown = browser.get(f"/a/{only_id(db)}/file", headers=PACKED)
    assert shown.status_code == 200 and shown.content == words
    assert "content-encoding" not in shown.headers
    api = api_for(client, browser, "ada")
    through = client.get(
        f"/api/v1/attachments/{only_id(db)}/file", headers={**api.headers, **PACKED}
    )
    assert through.status_code == 200 and through.content == words
    assert "content-encoding" not in through.headers
    key_id, secret = key_for(client, browser, "bo")
    answer = initialize(client, {"Authorization": f"Bearer {key_id}.{secret}", **PACKED})
    assert answer.status_code == 200 and "content-encoding" not in answer.headers
