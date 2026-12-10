"""Review fixes of the Deckbau redesign (#1963): tooltips inside the tile overlay stay hoverable, the
colour-identity tint covers three and five colours, the low-sample hint reaches screen readers, the
labelled chip rows have a role and focus lands somewhere sensible after a menu item or a chip."""

from __future__ import annotations

import json
import re
import shutil
import subprocess

import pytest

from commander_lab.studio.web import STATIC


def _read(name: str) -> str:
    return (STATIC / name).read_text(encoding="utf-8")


def _css() -> str:
    return re.sub(r"/\*.*?\*/", "", _read("workbench.css"), flags=re.DOTALL)


def _rule_has(css: str, class_name: str, declaration: str) -> bool:
    for selectors, body in re.findall(r"([^{}]+)\{([^{}]*)\}", css):
        if re.search(rf"\.{re.escape(class_name)}\b", selectors) and declaration in body:
            return True
    return False


def test_titled_elements_in_the_tile_overlay_receive_pointer_events() -> None:
    app = _read("app.js")
    tile = app[app.index("function tile(card) {") : app.index("const COLUMNS = [")]
    overlay = tile[tile.index('h("div", { class: "tile-overlay" }') : tile.index("unownedBadge\n")]
    outside_actions = overlay[
        : overlay.index('h("span", { class: "tile-actions" }')
    ]  # its children inherit auto
    titled = set()
    for match in re.finditer(r'class: "([a-z-]+)[^"]*"[^{}]*?title:', outside_actions):
        titled.add(match.group(1))
    assert {"tile-name", "star", "freq"} <= titled, titled
    css = _css()
    assert "pointer-events: none" in css  # the overlay itself lets clicks reach the picture
    for name in sorted(titled | {"tile-actions"}):
        assert _rule_has(css, name, "pointer-events: auto"), f".{name} must be hoverable"


def _node_identity(colors: object) -> dict[str, str]:
    node = shutil.which("node")
    if node is None:
        pytest.skip("node is not installed")
    app = _read("app.js")
    start = app.index("function identityLetters(")
    end = app.index("// The card picture, or its colour-identity tint")
    copy_start = app.index("function buildCopy(")
    copy_end = app.index("\n}", copy_start) + 2
    script = (
        app[copy_start:copy_end]
        + "\n"
        + app[start:end]
        + f"\nconst card = {{ colors: {json.dumps(colors)} }};"
        + "\nconsole.log(JSON.stringify({ cls: identityClass(card), label: identityLabel(card) }));"
    )
    done = subprocess.run([node, "-e", script], capture_output=True, text=True, check=False)
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)  # type: ignore[no-any-return]


@pytest.mark.parametrize(
    ("colors", "cls", "label"),
    [
        ("WUG", "ci-M ci-to-M", "Color identity WUG"),
        ("WUBRG", "ci-M ci-to-M", "Color identity WUBRG"),
        (None, "ci-C ci-to-C", "Color identity colorless"),
        ("", "ci-C ci-to-C", "Color identity colorless"),
        ("G", "ci-G ci-to-G", "Color identity G"),
        ("WU", "ci-W ci-to-U", "Color identity WU"),
    ],
)
def test_identity_tint_covers_every_colour_count(colors: object, cls: str, label: str) -> None:
    assert _node_identity(colors) == {"cls": cls, "label": label}


def test_multicolour_tint_uses_a_token_and_the_fallback_names_the_identity() -> None:
    css = _css()
    assert re.search(r"\.fallback\.ci-M\s*\{[^}]*var\(--brand\)", css)
    assert re.search(r"\.fallback\.ci-to-M\s*\{[^}]*var\(--brand\)", css)
    app = _read("app.js")
    face = app[app.index("function cardFace(") :][:700]
    assert "identityLabel(card)" in face


def test_low_sample_reaches_screen_readers() -> None:
    app = _read("app.js")
    tile = app[app.index("function tile(card) {") : app.index("const COLUMNS = [")]
    assert tile.count("small sample") >= 2  # tooltip and a visually hidden text


def test_labelled_chip_rows_have_a_role() -> None:
    html = _read("index.html")
    for ident in ("active-chips", "color-filter", "bracket-bar", "gc-band-bar"):
        tag = re.search(rf'<span id="{ident}"[^>]*>', html)
        assert tag is not None, ident
        assert re.search(r'role="(list|group)"', tag.group(0)), ident
    assert 'id="active-chips" class="chips" role="list"' in html


def test_focus_returns_to_the_trigger_and_chip_focus_has_no_fixed_timer() -> None:
    app = _read("app.js")
    menu = app[app.index("function setupOverflowMenu(") :][:2800]
    assert "trigger.focus()" in menu.split('panel.addEventListener("click"')[1][:400]
    chips = app[
        app.index("function renderActiveChips(") : app.index(
            "// Wires what the redesigned page adds"
        )
    ]
    assert "setTimeout" not in chips
    assert "chipFocus" in chips


def test_clicking_the_tile_name_still_opens_the_card() -> None:
    """The name is hoverable (title), so it intercepts clicks that used to reach the picture."""
    app = (STATIC / "app.js").read_text(encoding="utf-8")
    tile = app[app.index("function tile(card) {") : app.index("const COLUMNS = [")]
    name = tile[tile.index('class: "tile-name"') :][:200]
    assert "onclick: () => openCard(card)" in name, name
