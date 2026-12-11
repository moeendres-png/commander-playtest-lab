"""TAM decision projection tests (Refs #2260)."""

from commander_lab.studio.tam_decision import (
    board_subtypes,
    decision_projection,
    guide_coverage,
    mana_purposes,
    planeswalker_subtypes,
)


def _purposes(**overrides):
    base = {
        "facts": [],
        "oracle_roles": [],
        "guide_roles": [],
        "jobs": [],
        "produced_colors": [],
    }
    base.update(overrides)
    return mana_purposes(**base)


def test_unknown_is_unknown_never_zero() -> None:
    cast, activation = _purposes()
    assert cast == {"status": "unknown", "colors": []}
    assert activation == {"status": "unknown", "colors": []}


def test_cast_only_mana_cannot_pay_activation() -> None:
    cast, activation = _purposes(jobs=["walker_cast_only"], produced_colors=["W", "U"])
    assert cast["status"] == "cast_only"
    assert activation["status"] == "not_for_activation"


def test_tam_symbol_and_conditional_symbol_split() -> None:
    _, activation = _purposes(jobs=["tam_symbol"], produced_colors=["R"])
    assert activation == {"status": "proven", "colors": ["R"]}
    _, conditional = _purposes(jobs=["conditional_symbol"])
    assert conditional["status"] == "conditional"


def test_paid_and_chosen_on_entry_stay_separate() -> None:
    cast, activation = _purposes(
        facts=["paid_color_fixing"], produced_colors=["W", "U", "B", "R", "G"]
    )
    assert cast["status"] == activation["status"] == "paid"
    cast, activation = _purposes(facts=["chosen_color_on_entry"])
    assert cast["status"] == activation["status"] == "chosen_on_entry"


def test_general_fixing_proves_both_purposes() -> None:
    cast, activation = _purposes(guide_roles=["fixing"], produced_colors=["G", "U"])
    assert cast == {"status": "proven", "colors": ["U", "G"]}
    assert activation == cast


def test_subtypes_dedupe_across_board() -> None:
    assert planeswalker_subtypes("Legendary Planeswalker — Chandra") == ["Chandra"]
    assert planeswalker_subtypes("Legendary Creature — Human Wizard") == []
    board = board_subtypes(
        [
            "Legendary Planeswalker — Chandra",
            "Legendary Planeswalker — Chandra",
            "Legendary Planeswalker — Tam",
        ]
    )
    assert board == ["Chandra", "Tam"]


def test_guide_coverage_is_descriptive() -> None:
    rows = [
        {"kind": "recommended", "canonical": "A"},
        {"kind": "recommended", "canonical": "B"},
        {"kind": "mention", "canonical": "C"},
    ]
    coverage = guide_coverage(rows, ["A"])
    assert coverage["recommended_rows"] == 2
    assert coverage["recommended_cards"] == 2
    assert coverage["in_finder_pack"] == 1
    assert coverage["missing_from_pack"] == ["B"]


def test_projection_labels_four_player_guide_evidence() -> None:
    decision = decision_projection(
        type_line="Legendary Planeswalker — Chandra",
        facts=[],
        oracle_roles=[],
        guide_roles=["protection"],
        jobs=["team_combat"],
        produced_colors=[],
    )
    assert decision["walker_functions"] == ["protection", "team_combat"]
    assert decision["planeswalker_subtypes"] == ["Chandra"]
    assert decision["guide_coverage"]["table_evidence"] == "four_player"
    assert decision["guide_coverage"]["recommended_cards"] == 105


def test_conditional_symbol_never_overwrites_proven() -> None:
    _, activation = _purposes(jobs=["tam_symbol", "conditional_symbol"], produced_colors=["R"])
    assert activation == {"status": "proven", "colors": ["R"]}


def test_non_land_fixing_proves_both_purposes() -> None:
    cast, activation = _purposes(facts=["fixing"], produced_colors=["W", "U", "B", "R", "G"])
    assert cast["status"] == activation["status"] == "proven"
    assert activation["colors"] == ["W", "U", "B", "R", "G"]


def test_guide_coverage_constant_matches_dataset() -> None:
    """Drift guard: GUIDE_COVERAGE must equal a recount of the merged data."""
    import json
    from pathlib import Path

    from commander_lab.studio.tam_decision import GUIDE_COVERAGE
    from commander_lab.studio.tam_guides import _pack

    root = Path(__file__).resolve().parents[2] / "data/research/tam_evidence_20261211"
    rows: list[dict[str, object]] = []
    retrieved = set()
    for part in (1, 2):
        payload = json.loads((root / f"tam_guide_evidence_{part}.json").read_text())
        rows.extend(payload["recommendations"])
        retrieved.add(payload["retrieved_at"])
    pack = _pack(None)
    pack_names = [str(card["oracle_name"]) for card in pack["cards"]]  # type: ignore[index]
    recount = guide_coverage(rows, pack_names)
    assert recount["recommended_rows"] == GUIDE_COVERAGE["recommended_rows"]
    assert recount["recommended_cards"] == GUIDE_COVERAGE["recommended_cards"]
    assert recount["in_finder_pack"] == GUIDE_COVERAGE["in_finder_pack"]
    assert retrieved == {GUIDE_COVERAGE["retrieved_at"]}
