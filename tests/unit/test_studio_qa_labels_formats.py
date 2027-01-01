"""Simulator readiness codes are shown as plain labels, never raw NO_CARD_FACTS & co. (#1464)."""

from __future__ import annotations

from pathlib import Path

STATIC = Path(__file__).resolve().parents[2] / "src" / "commander_lab" / "studio" / "static"


def _read(name: str) -> str:
    return (STATIC / name).read_text(encoding="utf-8")


def test_sim_status_label_map_lives_in_ui_js() -> None:
    ui = _read("ui.js")
    assert "simStatusLabel" in ui
    for code, label in (
        ("OK", "bereit"),
        ("NO_CARD_FACTS", "keine Simulator-Kartendaten"),
        ("KNOWN_MISSING_IN_XMAGE", "Engine kennt die Karte nicht"),
        ("NO_PILOT_KNOWLEDGE", "Piloten kennen die Karte nicht"),
    ):
        assert f'{code}: "{label}"' in ui, code
    assert "numFlex" in ui  # flexible de-DE format for spans/weights


def test_no_raw_sim_status_rendering_left() -> None:
    paired = _read("paired.js")
    assert 'item.sim_status || "UNKNOWN"' not in paired
    assert "simStatusLabel" in paired
