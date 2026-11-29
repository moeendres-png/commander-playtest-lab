"""Static guards for the Deckbau page redesign (#1963): one compact top bar with an overflow
menu, a collapsible filter sidebar with removable active-filter chips, one "Ansichten" dropdown
instead of the preset button wall, image-first card tiles with a tinted fallback and a calm deck
panel with grouped tab selects. Pure text checks on the shipped static files."""

from __future__ import annotations

import re

from commander_lab.studio.web import STATIC


def _read(name: str) -> str:
    return (STATIC / name).read_text(encoding="utf-8")


def _strip_comments(css: str) -> str:
    return re.sub(r"/\*.*?\*/", "", css, flags=re.DOTALL)


def _block(html: str, start: str, end: str) -> str:
    begin = html.index(start)
    return html[begin : html.index(end, begin)]


def test_top_bar_has_one_primary_action_and_an_overflow_menu() -> None:
    html = _read("index.html")
    top = _block(html, '<header id="top">', "</header>")
    assert 'id="overflow-open"' in top and 'aria-haspopup="menu"' in top
    assert 'aria-controls="overflow-menu"' in top
    menu = _block(top, 'id="overflow-menu"', "</div>")
    assert (
        'role="menu"'
        in top[top.index('id="overflow-menu"') - 60 : top.index('id="overflow-menu"') + 120]
    )
    for ident in (
        "new-deck", "import-text", "new-branch", "deck-labels", "history", "export",
        "wb-commands", "wb-help-open",
    ):  # fmt: skip
        assert f'id="{ident}"' in menu, f"{ident} belongs in the overflow menu"
    # the primary action and the quick search stay on the bar, outside the menu
    bar = top.replace(menu, "")
    assert 'id="save"' in bar and 'class="primary"' in bar
    assert 'id="quick-add-open"' in bar
    assert 'id="save"' not in menu and 'id="quick-add-open"' not in menu
    # ten or fewer controls on the bar itself: it is one calm row, not two toolbars
    assert len(re.findall(r"<button\b", bar)) <= 8


def test_overflow_menu_is_keyboard_operable_and_closes() -> None:
    app = _read("app.js")
    assert "function setupOverflowMenu(" in app
    body = app[app.index("function setupOverflowMenu(") :][:2400]
    assert '"Escape"' in body and "aria-expanded" in body and "mousedown" in body


def test_filters_are_a_collapsible_sidebar_with_sections() -> None:
    html = _read("index.html")
    assert re.search(r'<aside id="filters"[^>]*aria-label="Filter"', html)
    sidebar = _block(html, '<aside id="filters"', "</aside>")
    for ident in (
        "q",
        "color-filter",
        "type-filter",
        "role-filter",
        "filter-toggle",
        "filters-more",
    ):
        assert f'id="{ident}"' in sidebar, ident
    assert 'aria-controls="filters-more"' in sidebar and 'aria-expanded="true"' in sidebar
    # the search sits above every collapsible section
    assert sidebar.index('id="q"') < sidebar.index("<details")
    sections = re.findall(
        r'<details class="fs-section"[^>]*>\s*<summary>([^<]+)</summary>', sidebar
    )
    assert sections == [
        "Manawert", "Besitz und Zukauf", "Bracket und Vergleich", "Game-Changer",
        "Universum", "Sortierung und Anzeige",
    ]  # fmt: skip
    for ident in (
        "mv-min",
        "f-free",
        "f-unowned",
        "cohort",
        "bracket-bar",
        "gc-band-bar",
        "universe",
        "sort",
    ):
        assert f'id="{ident}"' in sidebar, ident
    app = _read("app.js")
    assert "filters-collapsed" in app and "studio.builder.filters-open" in app
    css = _strip_comments(_read("workbench.css"))
    assert "#pool.filters-collapsed" in css


def test_active_filters_are_removable_chips_with_reset_link() -> None:
    html = _read("index.html")
    assert 'id="active-filters"' in html and 'id="filters-reset"' in html
    assert ">Alle zurücksetzen<" in html
    app = _read("app.js")
    assert "function renderActiveChips(" in app and "filter-chip" in app
    assert "Filter entfernen" in app


def test_preset_buttons_became_one_ansichten_dropdown() -> None:
    html = _read("index.html")
    assert 'id="quick-filter-presets"' in html and 'class="views-menu"' in html
    app = _read("app.js")
    body = app[app.index("const renderQuickFilterPresets = () => {") :][:6500]
    assert (
        '"Ansichten"' in body and 'id: "views-open"' in body and '"aria-haspopup": "menu"' in body
    )
    # every old preset is still reachable, now as a menu item, and none is a stand-alone chip
    for label in (
        "Standardfilter",
        "Planeswalker",
        "Boardwipes",
        "Ansicht merken",
        "Gemerkte Ansicht",
    ):
        assert label in body, label
    assert 'class: "chip"' not in body
    assert body.count("menu-item") >= 3


def test_card_tiles_are_image_first_with_a_tinted_fallback() -> None:
    app = _read("app.js")
    tile = app[app.index("function tile(card) {") : app.index("const COLUMNS = [")]
    assert "tile-overlay" in tile and "tile-name" in tile and "tile-actions" in tile
    assert 'referrerpolicy: "no-referrer"' in app[app.index("function cardFace(") :][:900]
    face = app[app.index("function identityClass(") : app.index("function hoverPreview(")]
    assert "fallback ci-" in face or '"fallback " + identityClass' in face
    css = _strip_comments(_read("workbench.css"))
    for selector in (".tile .fallback.ci-", ".tile-overlay", ".tile-actions", ".tile:focus-within"):
        assert selector in css, selector
    # the ownership line is compact, not a full-width text row under the card
    assert "tile-own" in tile


def test_deck_panel_groups_the_analysis_tabs() -> None:
    app = _read("app.js")
    assert "tab-select" in app and '"aria-label": name' in app
    css = _strip_comments(_read("workbench.css"))
    assert ".tab-select" in css and ".tab-secondary" in css


def test_redesign_css_adds_no_colour_literals_and_no_static_motion() -> None:
    for name in ("workbench.css", "build.css", "app.css"):
        css = _strip_comments(_read(name))
        assert not re.findall(r"#[0-9a-fA-F]{3,8}\b", css), f"{name}: use the base.css tokens"
        assert "will-change" not in css, name
        if name != "app.css":  # app.css keeps its older, unrelated spinners
            assert "infinite" not in css, f"{name}: no ambient animation"
    css = _read("workbench.css")
    assert "prefers-reduced-motion" in css
