"""BUILD unknown cards are never simulator-ready (unknown != ready, != 0)."""

from pathlib import Path

APP = Path(__file__).resolve().parents[2] / "src/commander_lab/studio/static/app.js"


def test_missing_sim_status_counts_as_not_ready() -> None:
    source = APP.read_text(encoding="utf-8")
    assert 'currentCards.filter((card) => card.sim_status !== "OK")' in source
    assert 'card.sim_status && card.sim_status !== "OK"' not in source
    assert 'card.sim_status || "UNKNOWN"' in source


def test_empty_deck_and_empty_pool_prove_no_readiness() -> None:
    source = APP.read_text(encoding="utf-8")
    assert "if (currentCards.length && !notReady.length)" in source
    assert "simulation readiness is unknown" in source
    assert "info.total > 0 && info.ready === info.total" in source
    assert "extra.available && extra.ready === extra.total" in source
