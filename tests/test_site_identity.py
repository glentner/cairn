"""A site's own name and colour, so several installed Cairns can be told apart: the settings,
and where each shows (the manifest, page titles, the sidebar, the icons). The unset site is
pinned where it was before, by `tests/test_pwa.py`, `tests/test_polish.py` and the goldens."""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest
from cmdkit.config import Configuration, Namespace
from litestar.testing import TestClient

from cairn.auth import passwords
from cairn.config import DEFAULTS, ConfigError, Settings
from cairn.db import users
from cairn.web.assets import CSS
from cairn.web.filters import COLOURS
from tests.conftest import Browser, make_settings
from tests.test_polish import png_size
from tests.test_projects import PASSWORD
from tests.test_pwa import shell_of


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
def lab(request, tmp_path: Path):
    from cairn.web import create_app

    name = getattr(request, "param", "Lab")
    config = make_settings(tmp_path / "data", site_name=name)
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


@pytest.mark.parametrize("lab", ["R&D Lab's"], indirect=True)
def test_the_top_bar_drops_a_name_that_needs_escaping(lab):
    page = lab.get("/").text
    assert "<title>My Tasks · R&amp;D Lab&#39;s</title>" in page
    assert '<span class="topbar__title" id="topbar-title">My Tasks</span>' in page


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


# The colour ------------------------------------------------------------------------------

ICONS = Path(__file__).parents[1] / "src" / "cairn" / "web" / "static" / "icons"
FILES = {
    "favicon.ico",
    "favicon.svg",
    "apple-touch-icon.png",
    "icon-192.png",
    "icon-512.png",
    "icon-maskable-512.png",
}


def test_a_site_has_no_colour_unless_it_names_one():
    assert build().site_colour == ""
    assert build(colour="").site_colour == ""
    assert build(colour="teal").site_colour == "teal"


def test_an_unknown_colour_is_refused_naming_the_choices():
    with pytest.raises(ConfigError) as refused:
        build(colour="plum")
    assert "CAIRN_SITE_COLOUR" in str(refused.value) and "plum" in str(refused.value)
    for colour in COLOURS:
        assert colour in str(refused.value)


def test_cairn_serve_will_not_start_with_an_unknown_colour(tmp_path: Path):
    env = {
        **os.environ,
        "CAIRN_MODE": "development",
        "CAIRN_DATA": str(tmp_path / "data"),
        "CAIRN_CONFIG": str(tmp_path / "cairn.toml"),
        "CAIRN_SITE_COLOUR": "plum",
    }
    run = subprocess.run(
        [sys.executable, "-m", "cairn", "serve", "--host", "127.0.0.1", "--port", "8961"],
        env=env,
        capture_output=True,
        text=True,
        timeout=30,
        start_new_session=True,
    )
    assert run.returncode == 2
    assert "CAIRN_SITE_COLOUR" in run.stderr
    for colour in COLOURS:
        assert colour in run.stderr


def test_every_colour_has_its_own_icons():
    drawn = {path.name for path in ICONS.iterdir() if path.is_dir()}
    assert drawn == set(COLOURS)
    for colour in COLOURS:
        assert {path.name for path in (ICONS / colour).iterdir()} == FILES, colour


@pytest.fixture
def teal(tmp_path: Path):
    from cairn.web import create_app

    config = make_settings(tmp_path / "data", site_colour="teal")
    with TestClient(app=create_app(config), base_url="http://127.0.0.1:8000") as client:
        yield client


def test_the_icons_are_the_colours_wherever_they_are_named(teal):
    head = teal.get("/login").text.split("</head>", 1)[0]
    linked = re.findall(r'<link rel="(?:icon|apple-touch-icon)" href="([^"]+)"', head)
    manifest = json.loads(teal.get("/manifest.webmanifest").text)
    shell = shell_of(teal.get("/sw.js").text)
    icons = [url for url in shell if "/icons/" in url]
    assert len(linked) == 3 and len(manifest["icons"]) == 3 and len(icons) == len(FILES)
    for url in (*linked, *(icon["src"] for icon in manifest["icons"]), *icons):
        assert url.startswith("/static/icons/teal/"), url
        assert teal.get(url).status_code == 200, url
    for icon in manifest["icons"]:
        width, height = (int(n) for n in icon["sizes"].split("x"))
        assert png_size(teal.get(icon["src"]).content) == (width, height)
    assert png_size(teal.get("/static/icons/teal/apple-touch-icon.png").content) == (180, 180)
    assert teal.get("/static/icons/teal/favicon.ico").content[:4] == b"\x00\x00\x01\x00"
    svg = teal.get("/static/icons/teal/favicon.svg").text
    teal_dot = re.search(r"--teal-dot:\s*(#[0-9a-f]{6})", teal.get(CSS).text)[1]
    assert re.findall(r"\.cap\{fill:([^}]+)\}", svg) == [teal_dot, teal_dot]
