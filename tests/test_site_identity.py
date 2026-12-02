"""A site's own name and colour, so several installed Cairns can be told apart: the settings,
and where each shows (the manifest, page titles, the sidebar, the icons). The unset site is
pinned where it was before, by `tests/test_pwa.py`, `tests/test_polish.py` and the goldens."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest
from cmdkit.config import Configuration, Namespace
from litestar.testing import TestClient

from cairn.auth import passwords
from cairn.config import DEFAULTS, Settings
from cairn.db import users
from tests.conftest import Browser, make_settings
from tests.test_projects import PASSWORD


def build(**site) -> Settings:
    layer = {"mode": "development", "data": "/nonexistent", "site": site}
    return Settings.build(Configuration(default=Namespace(DEFAULTS), test=Namespace(layer)))


# The settings ---------------------------------------------------------------------------


def test_a_site_is_named_cairn_unless_it_says_otherwise():
    assert build().site_name == "Cairn"
    assert build(name="").site_name == "Cairn"
    assert build(name="  ").site_name == "Cairn"
    assert build(name=" Cairn · Lab ").site_name == "Cairn · Lab"


# The name, where it shows ------------------------------------------------------------------


@pytest.fixture
def lab(tmp_path: Path):
    from cairn.web import create_app

    config = make_settings(tmp_path / "data", site_name="Lab")
    with TestClient(app=create_app(config), base_url="http://127.0.0.1:8000") as client:
        db = client.app.state.db
        with db.write() as conn:
            users.create(
                conn,
                username="ada",
                display_name="Ada Example",
                email="ada@example.org",
                password_hash=passwords.hash_password(PASSWORD),
            )
        browser = Browser(client)
        browser.sign_in("ada", PASSWORD)
        yield browser


def test_the_installed_app_takes_the_sites_name(lab):
    manifest = json.loads(lab.get("/manifest.webmanifest").text)
    assert manifest["name"] == manifest["short_name"] == "Lab"


def test_every_page_title_ends_with_the_sites_name(lab):
    page = lab.get("/").text
    head = page.split("</head>", 1)[0]
    assert "<title>My Tasks · Lab</title>" in head
    assert '<meta name="apple-mobile-web-app-title" content="Lab">' in head
    # The top bar names the view alone, as it did with "Cairn".
    assert '<span class="topbar__title" id="topbar-title">My Tasks</span>' in page
    swap = lab.get("/", headers={"hx-request": "true"}).text
    assert "<title>My Tasks · Lab</title>" in swap
    for url in ("/settings", "/offline"):
        assert re.search(r"<title>[^<]* · Lab</title>", lab.get(url).text), url
    assert "Cairn</title>" not in lab.get("/settings").text


def test_the_sidebar_shows_the_sites_name(lab):
    page = lab.get("/").text
    brand = re.search(r'<a class="sidebar__brand".*?</a>', page, re.S)[0]
    assert 'aria-label="Lab, My Tasks"' in brand
    assert '<span class="wordmark">Lab</span>' in brand


def test_a_name_is_text_never_markup(tmp_path: Path):
    from cairn.web import create_app

    config = make_settings(tmp_path / "data", site_name="<b>Lab</b>")
    with TestClient(app=create_app(config), base_url="http://127.0.0.1:8000") as client:
        head = client.get("/login").text.split("</head>", 1)[0]
        manifest = json.loads(client.get("/manifest.webmanifest").text)
    assert "<b>" not in head and "&lt;b&gt;Lab&lt;/b&gt;" in head
    assert manifest["name"] == "<b>Lab</b>"
