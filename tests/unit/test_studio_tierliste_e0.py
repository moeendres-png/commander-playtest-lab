"""Guard tests for Tierliste E0 (#1481 UI completion + 17Lands cast-turn context)."""

from __future__ import annotations

from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
STATIC_DIR = REPO_ROOT / "src" / "commander_lab" / "studio" / "static"


def test_tierliste_e0_stability_and_cast_turn_ui_wiring() -> None:
    html = (STATIC_DIR / "tierliste.html").read_text(encoding="utf-8")
    js = (STATIC_DIR / "tierliste.js").read_text(encoding="utf-8")

    # No tier/role-rank comparison, stability or weight-family surface remains:
    # active surfaces show counted usage n/N only.
    assert 'id="rank-group-toggle"' not in html and "data-rank-group" not in html
    for token in (
        "unsharpMark",
        "item.tier_stability",
        "item.tier_alternatives",
        "result.stability",
        "weight-families-line",
        "result.weight_families",
    ):
        assert token not in js, token

    # 17Lands survival-bias cast-turn context in gameCell
    assert "atlas.median_cast_turn" in js
    assert "survival bias" in js
