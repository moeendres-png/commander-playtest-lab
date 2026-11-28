"""Studio UI foundation (#1167, look-and-feel step 1): one token system, one shell, one button set.

Static guards over the shared base: every page loads ``base.css`` first and mounts the one app
shell (``shell.js``), the surface stylesheets carry no raw colour literals outside the token
definitions, and the shared components are defined exactly once.
"""

from __future__ import annotations

import re
from pathlib import Path

STATIC = Path(__file__).resolve().parents[2] / "src" / "commander_lab" / "studio" / "static"
PAGES = ("index.html", "decks.html", "daten.html", "tierliste.html", "partie.html")
NAV = (
    ("index.html", "Deckbau"),
    ("tierliste.html", "Tierliste"),
    ("decks.html", "Deck-Browser"),
    ("partie.html", "Partien"),
    ("daten.html", "Daten"),
)
HEX = re.compile(r"#[0-9a-fA-F]{3,8}\b")


def _text(name: str) -> str:
    return (STATIC / name).read_text(encoding="utf-8")


def _strip_comments(css: str) -> str:
    return re.sub(r"/\*.*?\*/", "", css, flags=re.S)


def test_every_page_loads_base_css_first_and_mounts_the_one_shell() -> None:
    for page in PAGES:
        html = _text(page)
        sheets = re.findall(r'<link rel="stylesheet" href="([^"]+)"', html)
        assert sheets and sheets[0] == "base.css", (page, sheets)
        # the shell is one placeholder element filled by shell.js; the page never hand-writes the nav
        assert html.count('id="brand"') == 1, page
        assert 'class="app-shell"' in html, page
        assert '<script src="shell.js"></script>' in html, page
        assert html.index('id="brand"') < html.index('src="shell.js"'), page
        assert 'id="areas"' not in html and 'id="theme-toggle"' not in html, page
        assert "Partie ansehen" not in html, "PLAY has no second brand header"
        assert html.count("<header") == html.count("</header>")
    shell = _text("shell.js")
    for href, label in NAV:
        assert f'"{href}"' in shell and f'"{label}"' in shell, (href, label)
    for needle in (
        "theme-toggle",
        "commander-select",
        "shell-status",
        "BRIDGE_AHEAD_OF_QUALIFICATION",
    ):
        assert needle in shell + _text("ui.js"), needle


def test_surface_stylesheets_use_tokens_not_raw_colour_literals() -> None:
    for name in ("partie.css", "tierliste.css"):
        css = _strip_comments(_text(name))
        assert not HEX.findall(css), (name, sorted(set(HEX.findall(css))))
        assert "rgba(" not in css, name
    base = _strip_comments(_text("base.css"))
    for token in ("--ink-0", "--ink-3", "--brand", "--accent", "--fs-xs", "--fs-3xl", "--sp-7"):
        assert token in base, token
    for breakpoint_note in ("480", "900", "1180", "1500"):
        assert breakpoint_note in _text("base.css").split("*/")[0], breakpoint_note


def test_light_palette_is_defined_once_per_selector() -> None:
    base = _text("base.css")
    assert base.count('@media (prefers-color-scheme: light){:root:not([data-theme="dark"])') == 1
    assert base.count(':root[data-theme="light"]{') == 1
    for name in ("app.css", "build.css", "workbench.css", "partie.css", "tierliste.css"):
        assert "--t-s:" not in _text(name), f"{name} redefines the tier colours"
        assert "prefers-color-scheme" not in _text(name), name


def test_one_definition_of_each_shared_component() -> None:
    sheets = {name: _text(name) for name in STATIC.glob("*.css")}
    sheets = {path.name: text for path, text in sheets.items()}
    for selector in (
        "button.danger{",
        "button.primary{",
        ".pill{",
        ".chip{",
        "#modal-box{",
        "#toast{",
    ):
        owners = [
            name
            for name, css in sheets.items()
            if re.search(
                rf"(^|\}}|\n){re.escape(selector)}[^}}]*(background|border|animation)", css
            )
        ]
        assert owners == ["base.css"], (selector, owners)
    assert "@media (prefers-reduced-motion: reduce)" in sheets["base.css"]
    assert ".skeleton{" in sheets["base.css"]


def test_shell_collects_bridge_and_data_gap_into_one_visible_chip() -> None:
    ui = _text("ui.js") + _text("shell.js")
    assert "shell-status" in ui and "SIMULATED_RESULT" in ui
    assert "Engine-Stand noch nicht qualifiziert" in ui  # the truthful text stays reachable
    css = _text("base.css")
    assert ".shell-status" in css and ".shell-pop" in css
