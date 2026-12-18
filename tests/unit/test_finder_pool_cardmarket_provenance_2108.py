"""Legacy Finder price provenance regressions (Refs #2108)."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from commander_lab.studio import finder_pool_filter, store
from commander_lab.studio.finder_pool_core import load_local_pool_overlay
from tests.unit.test_finder_pool_filter_2108 import OID_BANNED_OWNED, _seed_synthetic_studio


@pytest.mark.parametrize("deck", ["chulane", "tam"])
def test_scryfall_only_budget_is_unknown_but_legal_ownership_remains(
    tmp_path: Path, deck: str
) -> None:
    overlay = tmp_path / "finder_pool_2108"
    overlay.mkdir()
    rows = []
    _, cap = finder_pool_filter.budget_cap_cents(deck, "Instant")
    for i, bucket, source, owned, known in (
        (1, "relevant_unowned_in_budget", "scryfall_eur_trend_fallback", False, True),
        (2, "excluded_over_budget_rated", "scryfall_eur_foil_fallback", False, False),
        (3, "relevant_unowned_in_budget", "cardmarket_guide_trend_nonfoil", False, True),
        (4, "relevant_owned", "scryfall_eur_trend_fallback", True, None),
        (5, "relevant_owned", "unknown", True, None),
        (6, "relevant_unowned_in_budget", "unknown", False, True),
        (7, "relevant_unowned_in_budget", "other_market", False, True),
        (8, "relevant_unowned_in_budget", "", False, True),
        (9, "relevant_unowned_in_budget", None, False, True),
        (10, "relevant_unowned_in_budget", "cardmarket_guide_trend_foil_fallback", False, True),
        (11, "excluded_over_budget_rated", "cardmarket_guide_trend_nonfoil", False, False),
        (12, "relevant_unowned_in_budget", "cardmarket_guide_trend_nonfoil", False, False),
        (13, "relevant_unowned_in_budget", "cardmarket_guide_trend_nonfoil", False, True),
        (14, "relevant_unowned_in_budget", "cardmarket_guide_trend_nonfoil", False, True),
        (15, "relevant_unowned_in_budget", "cardmarket_guide_trend_nonfoil", False, True),
        (16, "excluded_over_budget_rated", "cardmarket_guide_trend_nonfoil", False, False),
        (17, "relevant_owned", "unknown", True, None),
        (18, "relevant_unowned_in_budget", "cardmarket_guide_trend_nonfoil", False, True),
        (19, "relevant_unowned_in_budget", "cardmarket_guide_trend_nonfoil", False, True),
    ):
        amount = {13: cap + 1, 14: 0, 15: -5, 16: cap, 18: True}.get(
            i, cap if known is True else cap + 1 if known is False else None
        )
        rows.append(
            {
                "oracle_id": f"de61d407-c71f-484d-b709-{i:012x}",
                "name": f"Synthetic {i}",
                "type_line": "Instant",
                **({"price_cents": amount} if i != 19 else {}),
                "owned_qty": 1 if owned and i != 17 else 0,
                "commander": deck,
                "ownership_status": "besitz_unbekannt"
                if i == 17
                else "besitz"
                if owned
                else "nicht_besitz",
                "filter_bucket": bucket,
                **({"price_source": source} if source is not None else {}),
                **({"problem_type": "preis_unbekannt"} if i == 5 else {}),
                "in_budget": known,
                "has_rating": True,
                "rating_status": "reviewed",
                "h_working": 75,
                "rating_source": "synthetic",
            }
        )
    payload = "".join(json.dumps(row) + "\n" for row in rows).encode("utf-8")
    name = f"relevante_karten_{deck}.jsonl"
    (overlay / name).write_bytes(payload)
    (overlay / "MANIFEST.sha256").write_text(
        f"{hashlib.sha256(payload).hexdigest()}  {name}\n", encoding="utf-8"
    )
    loaded, _ = load_local_pool_overlay(tmp_path, deck)
    statuses = [
        "budget_unknown",
        "budget_unknown",
        "relevant_within_budget",
        "relevant_owned",
        "relevant_owned",
        "budget_unknown",
        "budget_unknown",
        "budget_unknown",
        "budget_unknown",
        "relevant_within_budget",
        "over_budget_hidden",
        "budget_unknown",
        *["budget_unknown"] * 7,
    ]
    for row, status in zip(rows, statuses, strict=True):
        result = loaded[str(row["oracle_id"])]
        assert result["pool_status"] == status
        expected = {
            "relevant_within_budget": True,
            "over_budget_hidden": False,
        }
        assert result["in_budget"] is expected.get(status)
        assert result["h_working"] == 75
        assert result["rating_source"] == "synthetic"
        assert "price_cents" not in result


@pytest.mark.parametrize("deck", ["chulane", "tam"])
@pytest.mark.parametrize(
    "baseline",
    [
        "banned_stock",
        "banned_no_stock",
        "nonpaper",
        "nonpaper_no_stock",
        "non_deck_front",
        "outside_identity",
    ],
)
def test_known_ineligible_ownership_overlay_does_not_override_store(
    tmp_path: Path, deck: str, baseline: str
) -> None:
    data = _seed_synthetic_studio(tmp_path)
    native = store.StudioStore.open(data)
    try:
        conn = native.connection
        if baseline.endswith("no_stock") or baseline == "outside_identity":
            conn.execute("DELETE FROM inventory WHERE card_id = 'card:banned'")
        if baseline == "outside_identity":
            conn.execute(
                "UPDATE card SET commander_legal = 1, color_identity = 'B' WHERE card_id = 'card:banned'"
            )
        if baseline.startswith("non"):
            conn.execute("UPDATE card SET commander_legal = 1 WHERE card_id = 'card:banned'")
            source = conn.execute("SELECT source_id FROM source LIMIT 1").fetchone()[0]
            conn.execute(
                "INSERT INTO scryfall_card(oracle_id, scryfall_id, name, front_name, "
                "layout, mana_cost, mana_value, type_line, oracle_text, color_identity, "
                "commander_legality, keywords, produced_mana, image_front, source_id) "
                "VALUES (?, ?, 'Banned Owned Card', 'Banned Owned Card', ?, '', 0, ?, '', "
                "'W', 'legal', '[]', '', NULL, ?)",
                (
                    OID_BANNED_OWNED,
                    OID_BANNED_OWNED,
                    "token" if baseline == "non_deck_front" else "normal",
                    "Token Creature — Soldier" if baseline == "non_deck_front" else "Enchantment",
                    source,
                ),
            )
            conn.execute(
                "INSERT INTO scryfall_card_paper (oracle_id, source_id, in_paper) VALUES (?, ?, ?)",
                (OID_BANNED_OWNED, source, int(baseline == "non_deck_front")),
            )
        conn.commit()
    finally:
        native.close()
    overlay = data / "finder_pool_2108"
    relevant = overlay / f"relevante_karten_{deck}.jsonl"
    row = {
        "commander": deck,
        "oracle_id": OID_BANNED_OWNED,
        "name": "Banned Owned Card",
        "type_line": "Enchantment",
        "color_identity": "W",
        "ownership_status": "besitz",
        "owned_qty": 1,
        "filter_bucket": "relevant_owned",
        "price_source": "unknown",
        "has_rating": True,
        "rating_status": "reviewed",
        "h_working": 80,
    }
    relevant.write_text(relevant.read_text() + json.dumps(row) + "\n", encoding="utf-8")
    (overlay / "MANIFEST.sha256").write_text(
        "".join(
            f"{hashlib.sha256(path.read_bytes()).hexdigest()}  {path.name}\n"
            for path in sorted(overlay.glob("*.jsonl"))
        ),
        encoding="utf-8",
    )
    before = relevant.read_bytes()
    archived, _ = load_local_pool_overlay(data, deck)
    assert archived[OID_BANNED_OWNED]["h_working"] == 80
    board = finder_pool_filter.finder_pool_board(deck, 6, data, include_hidden=True)
    selected = {r["oracle_id"] for r in board["rows"]}  # type: ignore[attr-defined]
    # Five-color TAM accepts this color identity; Bant Chulane must not.
    assert (OID_BANNED_OWNED in selected) is (baseline == "outside_identity" and deck == "tam")
    assert relevant.read_bytes() == before
