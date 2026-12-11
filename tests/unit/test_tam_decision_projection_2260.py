"""TAM decision projection tests (Refs #2260)."""

from commander_lab.studio.tam_decision import (
    board_subtypes,
    decision_projection,
    guide_coverage,
    mana_purposes,
    planeswalker_subtypes,
    subtypes_are_alternative,
)
from commander_lab.studio.tam_discovery import _mana_modes

WUBRG = ["W", "U", "B", "R", "G"]


def _modes(name: str, kind: str, text: str):
    return _mana_modes([name], [kind], [text])


def test_unknown_is_unknown_never_zero() -> None:
    cast, activation = mana_purposes()
    assert cast == {"status": "unknown", "colors": []}
    assert activation == {"status": "unknown", "colors": []}


def test_guide_role_alone_never_proves_mana() -> None:
    # Regression (review P1): a guide "fixing" role is opinion, not proof.
    decision = decision_projection(
        type_line="Artifact", guide_roles=["fixing", "protection"], jobs=[]
    )
    assert decision["cast_planeswalkers"]["status"] == "unknown"
    assert decision["tam_activation"]["status"] == "unknown"


def test_basic_forest_proves_green_for_both_purposes() -> None:
    cast, activation = mana_purposes(modes=_modes("Forest", "Basic Land — Forest", ""))
    assert cast == {"status": "proven", "colors": ["G"]}
    assert activation == cast


def test_unrestricted_any_color_rock_proves_both() -> None:
    modes = _modes("Prism Rock", "Artifact", "Proliferate. {T}: Add one mana of any color.")
    cast, activation = mana_purposes(modes=modes)
    assert cast == {"status": "proven", "colors": WUBRG}
    assert activation == cast


def test_conditional_rock_is_not_proven() -> None:
    modes = _modes(
        "Conditional Rock",
        "Artifact",
        "{T}: Add one mana of any color. Activate only if you control a legendary permanent.",
    )
    cast, activation = mana_purposes(modes=modes)
    assert cast["status"] == activation["status"] == "conditional"


def test_creature_spell_only_rock_cannot_pay_activation() -> None:
    modes = _modes(
        "Creature Rock",
        "Artifact",
        "{T}: Add one mana of any color. Spend this mana only to cast a creature spell.",
    )
    cast, activation = mana_purposes(modes=modes)
    assert cast == {"status": "cast_only", "colors": WUBRG}
    assert activation == {"status": "not_for_activation", "colors": []}


def test_cascading_cataracts_paid_mode_is_paid_not_proven() -> None:
    modes = _modes(
        "Cascading Cataracts",
        "Land",
        "{T}: Add {C}.\n{5}, {T}: Add five mana in any combination of colors.",
    )
    cast, activation = mana_purposes(modes=modes)
    assert cast == {"status": "paid", "colors": WUBRG}
    assert activation == cast


def test_delighted_halfling_restricted_mode_stays_cast_only() -> None:
    modes = _modes(
        "Delighted Halfling",
        "Creature — Halfling Citizen",
        "{T}: Add {C}.\n{T}: Add one mana of any color. Spend this mana only to cast a "
        "legendary spell, and that spell can't be countered.",
    )
    cast, activation = mana_purposes(modes=modes)
    assert cast == {"status": "cast_only", "colors": WUBRG}
    assert activation["status"] == "not_for_activation"


def test_plaza_of_heroes_legendary_mode_stays_cast_only() -> None:
    modes = _modes(
        "Plaza of Heroes",
        "Legendary Land",
        "{T}: Add {C}.\n{T}: Add one mana of any color. Spend this mana only to cast a "
        "legendary spell.",
    )
    cast, activation = mana_purposes(modes=modes)
    assert cast["status"] == "cast_only"
    assert activation["status"] == "not_for_activation"


def test_interplanar_beacon_paid_walker_mode_stays_cast_only() -> None:
    modes = _modes(
        "Interplanar Beacon",
        "Land",
        "{T}: Add {C}.\n{1}, {T}: Add one mana of any color. Spend this mana only to "
        "cast a planeswalker spell.",
    )
    cast, activation = mana_purposes(modes=modes)
    assert cast == {"status": "cast_only", "colors": WUBRG}
    assert activation["status"] == "not_for_activation"


def test_mixed_free_and_restricted_modes_do_not_leak_colors() -> None:
    modes = _modes(
        "Mixed Land",
        "Land",
        "{T}: Add {U} or {R}.\n{T}: Add one mana of any color. Spend this mana only "
        "to cast a legendary spell.",
    )
    cast, activation = mana_purposes(modes=modes)
    # The free mode proves U/R for both; restricted WUBRG never widens it.
    assert cast == {"status": "proven", "colors": ["U", "R"]}
    assert activation == cast


def test_oath_of_nissa_substitution_is_cast_only_not_production() -> None:
    modes = _modes(
        "Oath of Nissa",
        "Legendary Enchantment",
        "You may spend mana as though it were mana of any color to cast planeswalker spells.",
    )
    cast, activation = mana_purposes(modes=modes)
    assert cast["status"] == "cast_only"
    assert activation["status"] == "not_for_activation"


def test_chosen_color_on_entry_stays_separate() -> None:
    modes = _modes(
        "Chosen Land",
        "Land",
        "As this land enters, choose a color.\n{T}: Add one mana of the chosen color.",
    )
    cast, activation = mana_purposes(modes=modes)
    assert cast["status"] == activation["status"] == "chosen_on_entry"


def test_cast_only_job_does_not_overwrite_free_mode() -> None:
    modes = _modes("Open Land", "Land", "{T}: Add {G}.")
    cast, activation = mana_purposes(modes=modes, jobs=["legendary_cast_only"])
    assert cast == {"status": "proven", "colors": ["G"]}
    assert activation == cast


def test_tam_symbol_and_conditional_symbol_split() -> None:
    modes = _modes("Red Land", "Land", "{T}: Add {R}.")
    _, activation = mana_purposes(modes=modes, jobs=["tam_symbol"])
    assert activation == {"status": "proven", "colors": ["R"]}
    _, conditional = mana_purposes(jobs=["conditional_symbol"])
    assert conditional["status"] == "conditional"
    _, both = mana_purposes(modes=modes, jobs=["tam_symbol", "conditional_symbol"])
    assert both == {"status": "proven", "colors": ["R"]}


def test_subtypes_dedupe_and_face_dependence() -> None:
    assert planeswalker_subtypes("Legendary Planeswalker — Chandra") == ["Chandra"]
    assert planeswalker_subtypes("Legendary Creature — Human Wizard") == []
    assert planeswalker_subtypes("Legendary Creature — Planeswalker Horror") == []
    board = board_subtypes(
        [
            "Legendary Planeswalker — Chandra",
            "Legendary Planeswalker — Chandra",
            "Legendary Planeswalker — Tam",
        ]
    )
    assert board == ["Chandra", "Tam"]
    assert not subtypes_are_alternative("Legendary Planeswalker — Chandra")
    assert subtypes_are_alternative("Legendary Creature — Human // Legendary Planeswalker — Bolas")
    assert subtypes_are_alternative(
        "Legendary Planeswalker — Chandra // Legendary Planeswalker — Tam"
    )


def test_guide_coverage_counts_raw_resolved_unresolved_separately() -> None:
    rows = [
        {"kind": "recommended", "card": "A", "canonical": "A"},
        {"kind": "recommended", "card": "B", "canonical": "B"},
        {"kind": "recommended", "card": "Shalai, Silent Arbiter", "canonical": None},
        {"kind": "recommended", "canonical": "Nameless"},
        {"kind": "mention", "card": "C", "canonical": "C"},
        {"kind": "conditional", "card": "D", "canonical": "D"},
    ]
    coverage = guide_coverage(rows, ["A", "X"])
    assert coverage["recommended_rows"] == 3
    assert coverage["recommended_cards"] == 3
    assert coverage["resolved_identities"] == 2
    assert coverage["unresolved_names"] == 1
    assert coverage["in_finder_pack"] == 1
    assert coverage["pack_size"] == 2
    assert coverage["missing_from_pack"] == ["B"]


def test_projection_labels_guide_evidence_and_function_provenance() -> None:
    decision = decision_projection(
        type_line="Legendary Planeswalker — Chandra",
        guide_roles=["protection"],
        jobs=["team_combat"],
    )
    assert decision["walker_functions"] == [
        {"function": "protection", "evidence": "guide"},
        {"function": "team_combat", "evidence": "job"},
    ]
    assert decision["planeswalker_subtypes"] == ["Chandra"]
    assert decision["planeswalker_subtypes_alternative"] is False
    assert decision["guide_coverage"]["table_evidence"] == "four_player"
    assert decision["guide_coverage"]["recommended_cards"] == 105
    assert decision["guide_coverage"]["resolved_identities"] == 104
    assert decision["guide_coverage"]["unresolved_names"] == 1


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
    for key in (
        "recommended_rows",
        "recommended_cards",
        "resolved_identities",
        "unresolved_names",
        "in_finder_pack",
        "pack_size",
    ):
        assert recount[key] == GUIDE_COVERAGE[key], key
    assert retrieved == {GUIDE_COVERAGE["retrieved_at"]}
