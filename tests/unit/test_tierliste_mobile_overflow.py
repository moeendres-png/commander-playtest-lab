"""Regression guards for mobile 390px overflow fixes on tierliste.html (Refs #2123)."""

from pathlib import Path

TIERLISTE_CSS = (
    Path(__file__).resolve().parents[2]
    / "src"
    / "commander_lab"
    / "studio"
    / "static"
    / "tierliste.css"
)


def test_tierliste_mobile_tier_pill_wraps_overriding_top_pill_nowrap() -> None:
    """#top #tier-pill must override #top .pill { white-space: nowrap } from app.css at <=600px."""
    css = TIERLISTE_CSS.read_text(encoding="utf-8")
    mobile_600 = css.split("@media (max-width:600px){", 1)[1].split("\n", 1)[0]
    assert "#top #tier-pill" in mobile_600
    assert "white-space:normal" in mobile_600
    assert "max-width:100%" in mobile_600


def test_tierliste_mobile_table_wrap_scrolls_horizontally_below_700px() -> None:
    """#pool-body .table-wrap must scroll horizontally instead of overflowing the document at <=700px."""
    css = TIERLISTE_CSS.read_text(encoding="utf-8")
    mobile_700 = css.split("@media (max-width:700px){", 1)[1].split("\n}", 1)[0]
    assert "#pool-body .table-wrap{overflow-x:auto;max-width:100%}" in mobile_700
