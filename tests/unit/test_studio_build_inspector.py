"""BUILD entry-point contracts for the docked card view and existing TAM panels."""

from pathlib import Path

STATIC = Path(__file__).resolve().parents[2] / "src/commander_lab/studio/static"


def test_build_mounts_the_inspector_after_the_existing_deck_editor() -> None:
    html = (STATIC / "index.html").read_text(encoding="utf-8")
    main = html[html.index("<main>") : html.index("</main>")]
    assert main.index('id="pool"') < main.index('id="deck"') < main.index('id="build-inspector"')
    assert '<dialog id="build-inspector-dialog" aria-labelledby="inspector-heading">' in html
    assert html.index('src="app.js"') < html.index('src="build_inspector.js"')


def test_mana_payment_appears_once_before_tam_comparison_and_protection() -> None:
    source = (STATIC / "tam_abilities.js").read_text(encoding="utf-8")
    assert source.count("StudioTamPayability.mountSection(") == 1
    assert "tabs, draftStatus, decision?.payment, decisionSlot" in source
    assert 'h("section", {}, protection?.tray, roles.panel, reference?.details)' in source
    assert source.count("StudioTamProtection.mount(") == 1
