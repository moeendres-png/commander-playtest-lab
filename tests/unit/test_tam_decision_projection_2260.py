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
    cast, activation = _purposes(facts=["paid_color_fixing"], produced_colors=["W", "U", "B", "R", "G"])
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
