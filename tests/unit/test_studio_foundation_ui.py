"""Studio UI foundation (#1167, look-and-feel step 1): one token system, one shell, one button set.

Static guards over the shared base: every page loads ``base.css`` first and mounts the one app
shell (``shell.js``), the surface stylesheets carry no raw colour literals outside the token
definitions, and the shared components are defined exactly once.
"""

from __future__ import annotations

import re
from pathlib import Path

STATIC = Path(__file__).resolve().parents[2] / "src" / "commander_lab" / "studio" / "static"
PAGES = ("partie.html", "spielen.html", "simulieren.html", "freunde.html", "vergleich.html")
NAV = (
    ("spielen.html", "Spielen"),
    ("freunde.html", "Freunde"),
    ("simulieren.html", "Simulieren"),
    ("vergleich.html", "Vergleichen"),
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
        "shell-status",
        "BRIDGE_AHEAD_OF_QUALIFICATION",
    ):
        assert needle in shell + _text("ui.js"), needle


def test_surface_stylesheets_use_tokens_not_raw_colour_literals() -> None:
    for name in ("partie.css", "vergleich.css"):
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
    for name in ("app.css", "partie.css", "runde.css", "vergleich.css"):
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


def _rule(css: str, selector: str) -> str:
    found = re.search(r"(?:^|\n)" + re.escape(selector) + r"\{([^}]*)\}", css)
    assert found is not None, selector
    return found.group(1)


def test_reserved_single_meaning_colours_and_neutral_brand() -> None:
    """#1965 LOOK-32/33, #1977: gold is the active turn only, lethal red is separate from errors,
    seat-1 sky blue is "you", six seat colours, dark tooltips in both themes, no brass brand."""
    base = _text("base.css")
    dark = base.split(":root{color-scheme:dark;", 1)[1].split("@media (prefers-color-scheme", 1)[0]
    for token, value in (
        ("--ink-1", "#131a17"),
        ("--ink-2", "#1b2420"),
        ("--pill-bg", "#0b0f0d"),
        ("--gold", "#f5b82e"),
        ("--lethal", "#f24c4c"),
        ("--seat-1", "#38bdf8"),
        ("--boost", "#34d399"),
        ("--tip-bg", "#0f131a"),
        ("--tip-fg", "#f8fafc"),
    ):
        assert f"{token}:{value}" in dark, token
    for number in range(1, 7):
        assert f"--seat-{number}:" in dark
    # gold is not the brand, not the primary button, not a favourite star
    assert "var(--gold)" not in _rule(base, "button.primary")
    assert "#f5b82e" not in dark.split("--brand:", 1)[1].split("--accent:", 1)[0]
    users = [
        f"{name}:{line}"
        for name in sorted(path.name for path in STATIC.glob("*.css"))
        if name != "base.css"
        for line in re.findall(r"[^{}]*\{[^{}]*var\(--gold\)[^{}]*\}", _text(name))
    ]
    assert len(users) == 1 and ".seat.human-turn" in users[0], users
    # tooltips are dark in both themes: the tooltip tokens are not redefined for the light palette
    light = base.split(':root[data-theme="light"]{', 1)[1].split("}", 1)[0]
    assert "--tip-bg:#0f131a" in light and "--tip-fg:#f8fafc" in light
    assert "letter-spacing:var(--track-micro)" in base
    for path in STATIC.glob("*.css"):
        assert "will-change" not in _strip_comments(path.read_text(encoding="utf-8")), path.name


def _luminance(colour: str) -> float:
    parts = [int(colour[i : i + 2], 16) / 255 for i in (1, 3, 5)]
    red, green, blue = (p / 12.92 if p <= 0.03928 else ((p + 0.055) / 1.055) ** 2.4 for p in parts)
    return 0.2126 * red + 0.7152 * green + 0.0722 * blue


def test_text_stays_readable_on_felt_room_and_main_button_by_day_and_by_night() -> None:
    base = _text("base.css")
    dark = base.split(":root{color-scheme:dark;", 1)[1].split("@media (prefers-color-scheme", 1)[0]
    light = base.split(':root[data-theme="light"]{', 1)[1].split("}", 1)[0]
    for name, block in (("dark", dark), ("light", light)):
        tokens = dict(re.findall(r"(--[\w-]+):(#[0-9a-f]{6})\b", block))
        for text, ground in (
            ("--on-felt", "--felt-hi"),
            ("--on-felt", "--felt-lo"),
            ("--text", "--room"),
            ("--muted", "--room"),
            ("--accent", "--ink-2"),
            ("--brand-fg", "--brand"),
        ):
            pair = sorted((_luminance(tokens[text]), _luminance(tokens[ground])))
            ratio = (pair[1] + 0.05) / (pair[0] + 0.05)
            assert ratio >= 4.5, (name, text, ground, round(ratio, 2))
    # the game page has its own blue for what is picked, one per theme
    game = re.findall(
        r"body:has\(>#game\)\{--accent:(#[0-9a-f]{6});[^}]*--focus:(#[0-9a-f]{6})",
        _text("partie_tisch.css"),
    )
    assert len(game) == 3 and game[1] == game[2], game
    for block, colours in ((dark, game[0]), (light, game[2])):
        panel = dict(re.findall(r"(--[\w-]+):(#[0-9a-f]{6})\b", block))["--ink-2"]
        for colour in colours:
            pair = sorted((_luminance(colour), _luminance(panel)))
            assert (pair[1] + 0.05) / (pair[0] + 0.05) >= 4.5, (colour, panel)
