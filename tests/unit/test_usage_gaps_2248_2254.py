"""Unit tests for usage_gaps_2248_2254.py (Refs #2248, #2254)."""

from __future__ import annotations

from collections import Counter

from scripts.analysis.usage_gaps_2248_2254 import (
    CHULANE_NAME,
    _is_chulane_ramp_landfall_non_combo,
    compute_archidekt_cooccurrence,
)


def _mock_oracle() -> dict[str, dict]:
    cards = {
        "oid-chulane": {"name": CHULANE_NAME, "type_line": "Legendary Creature", "oracle_text": ""},
        "oid-aluren": {"name": "Aluren", "type_line": "Enchantment", "oracle_text": ""},
        "oid-drake": {
            "name": "Shrieking Drake",
            "type_line": "Creature — Drake",
            "oracle_text": "",
        },
        "oid-tatyova": {
            "name": "Tatyova, Benthic Druid",
            "type_line": "Legendary Creature",
            "oracle_text": "Landfall — Whenever a land you control enters, gain 1 life and draw.",
        },
        "oid-forest": {"name": "Forest", "type_line": "Basic Land — Forest", "oracle_text": ""},
        "oid-tower": {"name": "Command Tower", "type_line": "Land", "oracle_text": ""},
        "oid-sol": {"name": "Sol Ring", "type_line": "Artifact", "oracle_text": ""},
    }
    for i in range(25):
        cards[f"oid-c{i}"] = {
            "name": f"Elf {i}",
            "type_line": "Creature — Elf",
            "oracle_text": "Landfall — test." if i < 6 else "Tap: Add G.",
        }
    return cards


def test_chulane_excludes_infinite_combo_title_and_bounce_shell() -> None:
    oracle = _mock_oracle()
    base_oids = Counter({f"oid-c{i}": 1 for i in range(24)})
    base_oids["oid-chulane"] = 1
    base_names = {oracle[k]["name"] for k in base_oids}

    # Finite ramp/landfall deck is accepted
    ok, reason = _is_chulane_ramp_landfall_non_combo(
        {"name": "Chulane Landfall Value", "tags": ["Landfall"]}, base_oids, base_names, oracle
    )
    assert ok is True and reason == "verified_ramp_landfall_ca_non_combo"

    # Combo tag/title is excluded
    ok_t, reason_t = _is_chulane_ramp_landfall_non_combo(
        {"name": "Chulane Infinite Combo", "tags": ["Combo"]}, base_oids, base_names, oracle
    )
    assert ok_t is False and reason_t == "excluded_combo_title_or_tag"

    # Infinite bounce loop shell (Aluren + Shrieking Drake) is excluded even without combo title
    combo_oids = Counter(base_oids)
    combo_oids["oid-aluren"] = 1
    combo_oids["oid-drake"] = 1
    combo_names = base_names | {"Aluren", "Shrieking Drake"}
    ok_s, reason_s = _is_chulane_ramp_landfall_non_combo(
        {"name": "Chulane Value", "tags": []}, combo_oids, combo_names, oracle
    )
    assert ok_s is False and reason_s == "excluded_infinite_bounce_shell"


def test_archidekt_cooccurrence_exact_n_a_b_ab_and_excludes_basics_and_commander() -> None:
    oracle = _mock_oracle()
    decks = [
        {"oracle_ids": {"oid-chulane", "oid-tower", "oid-sol", "oid-tatyova", "oid-forest"}},
        {"oracle_ids": {"oid-chulane", "oid-tower", "oid-sol", "oid-forest"}},
        {"oracle_ids": {"oid-chulane", "oid-tower", "oid-forest"}},
    ]
    res = compute_archidekt_cooccurrence(decks, "oid-chulane", oracle, top_k=10)
    assert res["N"] == 3
    by_pair = {(p["card_a"], p["card_b"]): p for p in res["pairs"]}
    # Basic land Forest and commander Chulane must not appear
    assert all("Forest" not in k and CHULANE_NAME not in k for k in by_pair)
    pair = by_pair.get(("Command Tower", "Sol Ring")) or by_pair.get(("Sol Ring", "Command Tower"))
    assert pair is not None
    assert pair["N"] == 3 and pair["AB"] == 2
    assert {pair["A"], pair["B"]} == {3, 2}
