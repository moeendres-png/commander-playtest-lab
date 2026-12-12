"""TAM decision projection tests (Refs #2260)."""

from commander_lab.studio.tam_decision import (
    board_subtypes,
    decision_projection,
    guide_coverage,
    mana_purposes,
    planeswalker_subtypes,
    subtypes_are_alternative,
)
from commander_lab.studio.tam_discovery import _basis, _mana_modes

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


def test_granted_mana_ability_is_not_own_production() -> None:
    # Regression (review 7629667228): a quoted ability granted to other
    # permanents is board-dependent, never proven free production.
    for name, kind, text in (
        (
            "Cryptolith Rite",
            "Enchantment",
            'Creatures you control have "{T}: Add one mana of any color."',
        ),
        (
            "Joiner Adept",
            "Creature — Elf Druid",
            'Lands you control have "{T}: Add one mana of any color."',
        ),
    ):
        modes = _modes(name, kind, text)
        assert modes == [{"kind": "granted", "colors": WUBRG, "restriction": None, "face": name}]
        cast, activation = mana_purposes(modes=modes)
        assert cast == {"status": "conditional", "colors": WUBRG}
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
    # Creature-only mana casts no planeswalker at all.
    assert cast == {"status": "unknown", "colors": []}
    assert activation == {"status": "not_for_activation", "colors": []}
    assert modes[-1]["restriction"] == "other_spell"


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
    # Legendary-only mana is conditional for casting: a nonlegendary
    # walker cannot use it.
    assert cast == {"status": "conditional", "colors": WUBRG}
    assert activation["status"] == "not_for_activation"


def test_plaza_of_heroes_actual_oracle_text() -> None:
    modes = _modes(
        "Plaza of Heroes",
        "Land",
        "{T}: Add {C}.\n"
        "{T}: Add one mana of any color. Spend this mana only to cast a legendary spell.\n"
        "{T}: Add one mana of any color among legendary permanents you control.\n"
        "{3}, {T}, Exile this land: Target legendary creature gains hexproof and "
        "indestructible until end of turn.",
    )
    cast, activation = mana_purposes(modes=modes)
    assert cast == {"status": "conditional", "colors": WUBRG}
    # The legendary-permanents mode is board-bound: conditional with
    # unknown colours, never proven WUBRG, and it keeps activation
    # from being declared impossible.
    assert {
        "kind": "conditional",
        "colors": [],
        "restriction": None,
        "face": "Plaza of Heroes",
    } in modes
    assert activation["status"] == "unknown"


def test_interplanar_beacon_actual_oracle_text() -> None:
    modes = _modes(
        "Interplanar Beacon",
        "Land",
        "Whenever you cast a planeswalker spell, you gain 1 life.\n"
        "{T}: Add {C}.\n"
        "{1}, {T}: Add two mana of different colors. Spend this mana only to "
        "cast planeswalker spells.",
    )
    cast, activation = mana_purposes(modes=modes)
    # Paid qualifier and planeswalker restriction both survive.
    assert cast == {"status": "paid", "colors": WUBRG}
    assert activation == {"status": "not_for_activation", "colors": []}
    assert modes[-1]["kind"] == "paid"
    assert modes[-1]["restriction"] == "planeswalker"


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
        {"kind": "recommended", "card": "A", "canonical": "A", "oracle_id": "id-a"},
        {"kind": "recommended", "card": "B", "canonical": "B", "oracle_id": "id-b"},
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
    assert decision["guide_coverage"]["recommended_cards"] == 106
    assert decision["guide_coverage"]["resolved_identities"] == 106
    assert decision["guide_coverage"]["unresolved_names"] == 0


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


def test_forest_through_production_basis_path() -> None:
    # Regression: _basis must not strip the Forest subtype before mana
    # parsing; empty Oracle text still proves green for both purposes.
    row = (
        "00000000-0000-4000-8000-000000000001",
        "Forest",
        "Basic Land — Forest",
        "",
        "",
        "G",
        None,  # snapshot_date
        "normal",  # layout
        1,  # source-verified paper availability
    )
    basis = _basis(row, {})
    assert basis is not None
    decision = basis[0]["decision"]
    assert decision["cast_planeswalkers"] == {"status": "proven", "colors": ["G"]}
    assert decision["tam_activation"] == {"status": "proven", "colors": ["G"]}


def test_board_bound_colour_sources_are_conditional_unknown_colours() -> None:
    for name, kind, text in (
        (
            "Bloom Tender",
            "Creature — Elf Druid",
            "Vivid — {T}: For each color among permanents you control, add one mana of that color.",
        ),
        (
            "Faeburrow Elder",
            "Creature — Treefolk Druid",
            "Vigilance\n{T}: For each color among permanents you control, add one mana of that color.",
        ),
        (
            "Exotic Orchard",
            "Land",
            "{T}: Add one mana of any color that a land an opponent controls could produce.",
        ),
        (
            "Command Tower",
            "Land",
            "{T}: Add one mana of any color in your commander's color identity.",
        ),
    ):
        modes = _modes(name, kind, text)
        cast, activation = mana_purposes(modes=modes)
        assert cast["status"] == activation["status"] == "unknown", name
        assert all(mode["colors"] == [] for mode in modes), name


def test_tam_symbol_job_alone_never_proves_coloured_payment() -> None:
    _, activation = mana_purposes(jobs=["tam_symbol"])
    assert activation == {"status": "conditional", "colors": []}


def test_mixed_modes_all_preserved_in_projection() -> None:
    decision = decision_projection(
        type_line="Land",
        modes=_modes(
            "Mixed Land",
            "Land",
            "{T}: Add {U} or {R}.\n{T}: Add one mana of any color. Spend this mana only "
            "to cast a legendary spell.",
        ),
    )
    kinds = [(m["kind"], m["restriction"]) for m in decision["mana_modes"]]
    assert ("free", None) in kinds
    assert ("cast_only", "legendary") in kinds


def test_guide_coverage_canonical_name_without_oracle_id_is_unresolved() -> None:
    rows = [
        {"kind": "recommended", "card": "A", "canonical": "A"},
        {"kind": "recommended", "card": "Alias", "canonical": "B", "oracle_id": "id-b"},
        {"kind": "recommended", "card": "B", "canonical": "B", "oracle_id": "id-b"},
        {"kind": "recommended", "card": "C", "canonical": "C", "oracle_id": "id-c1"},
        {"kind": "recommended", "card": "C", "canonical": "C", "oracle_id": "id-c2"},
    ]
    coverage = guide_coverage(rows, ["B"])
    assert coverage["resolved_identities"] == 3
    assert coverage["unresolved_names"] == 1
    assert coverage["in_finder_pack"] == 1


def test_granted_abilities_wrenn_and_jiang_are_not_own_production() -> None:
    # Review 7630114582: granted abilities stay their own kind.
    for name, kind, text in (
        (
            "Wrenn and Realmbreaker",
            "Legendary Planeswalker — Wrenn",
            'Lands you control have "{T}: Add one mana of any color."\n'
            "+1: Up to one target land you control becomes a 3/3 Elemental "
            "creature with vigilance, hexproof, and haste until your next "
            "turn. It's still a land.",
        ),
        (
            "Jiang Yanggu, Wildcrafter",
            "Legendary Planeswalker — Yanggu",
            "Each creature you control with a +1/+1 counter on it has "
            '"{T}: Add one mana of any color."\n'
            "\u22121: Put a +1/+1 counter on target creature.",
        ),
    ):
        modes = _modes(name, kind, text)
        assert [mode["kind"] for mode in modes] == ["granted"]
        cast, activation = mana_purposes(modes=modes)
        assert cast == activation == {"status": "conditional", "colors": WUBRG}


def test_world_tree_own_green_proven_granted_fixing_conditional() -> None:
    modes = _modes(
        "The World Tree",
        "Land",
        "This land enters tapped.\n{T}: Add {G}.\n"
        "As long as you control six or more lands, lands you control have "
        '"{T}: Add one mana of any color."',
    )
    assert [(mode["kind"], mode["colors"]) for mode in modes] == [
        ("free", ["G"]),
        ("granted", WUBRG),
    ]
    cast, activation = mana_purposes(modes=modes)
    # Only the printed green is proven; the six-land fixing is granted
    # and board-dependent, never proven WUBRG.
    assert cast == activation == {"status": "proven", "colors": ["G"]}


def test_chromatic_lantern_own_production_plus_granted() -> None:
    modes = _modes(
        "Chromatic Lantern",
        "Artifact",
        'Lands you control have "{T}: Add one mana of any color."\n{T}: Add one mana of any color.',
    )
    assert [mode["kind"] for mode in modes] == ["granted", "free"]
    cast, activation = mana_purposes(modes=modes)
    assert cast == activation == {"status": "proven", "colors": WUBRG}


def test_type_and_color_change_are_separate_kinds() -> None:
    dryad = _modes(
        "Dryad of the Ilysian Grove",
        "Enchantment Creature — Nymph Dryad",
        "You may play an additional land on each of your turns.\n"
        "Lands you control are every basic land type in addition to "
        "their other types.",
    )
    assert [(mode["kind"], mode["colors"]) for mode in dryad] == [("type_change", WUBRG)]
    cast, activation = mana_purposes(modes=dryad)
    assert cast == activation == {"status": "conditional", "colors": WUBRG}
    leyline = _modes(
        "Leyline of the Guildpact",
        "Enchantment",
        "Each nonland permanent you control is all colors.\n"
        "Lands you control are every basic land type in addition to "
        "their other types.",
    )
    assert [mode["kind"] for mode in leyline] == ["type_change", "color_change"]
    assert leyline[1]["colors"] == []
    cast, activation = mana_purposes(modes=leyline)
    assert cast == activation == {"status": "conditional", "colors": WUBRG}


def test_chromatic_orrery_unrestricted_substitution_not_production() -> None:
    modes = _modes(
        "Chromatic Orrery",
        "Legendary Artifact",
        "You may spend mana as though it were mana of any color.\n{T}: Add {C}{C}{C}{C}{C}.",
    )
    assert [(mode["kind"], mode["restriction"]) for mode in modes] == [
        ("substitution", None),
        ("colorless", None),
    ]
    # Review 7630537973: the five colourless mana are visible with
    # their literal amount; they pay no coloured symbol.
    assert modes[1]["colors"] == [] and modes[1]["amount"] == 5
    cast, activation = mana_purposes(modes=modes)
    # Substitution converts existing mana only: conditional for both
    # purposes, never proven and never cast-only.
    assert cast == activation == {"status": "conditional", "colors": WUBRG}


def test_amplification_proves_no_colour_alone() -> None:
    modes = _modes(
        "Mana Reflection",
        "Enchantment",
        "If you tap a permanent for mana, it produces twice as much of that mana instead.",
    )
    assert [(mode["kind"], mode["colors"]) for mode in modes] == [("amplification", [])]
    cast, activation = mana_purposes(modes=modes)
    assert cast == activation == {"status": "unknown", "colors": []}


def test_opponent_grant_is_no_owner_evidence() -> None:
    # Fresh-Eye review: Alpine Moon grants the ability to opponents'
    # lands, so it proves no fixing for the owner.
    modes = _modes(
        "Alpine Moon",
        "Enchantment",
        "As this enchantment enters, choose a nonbasic land card name.\n"
        "Lands your opponents control with the chosen name lose all land "
        'types and abilities, and they gain "{T}: Add one mana of any color."',
    )
    assert modes == []
    cast, activation = mana_purposes(modes=modes)
    assert cast == activation == {"status": "unknown", "colors": []}


def test_treasure_reminder_is_no_permanent_granted_fixing() -> None:
    # Fresh-Eye review: the quoted Treasure ability is reminder text
    # defining a one-shot token, not permanent granted fixing.
    for name, kind, text in (
        (
            "Big Score",
            "Instant",
            "As an additional cost to cast this spell, discard a card.\n"
            "Draw two cards and create two Treasure tokens. (They're "
            'artifacts with "{T}, Sacrifice this token: Add one mana of '
            'any color.")',
        ),
        (
            "Brass's Bounty",
            "Sorcery",
            "For each land you control, create a Treasure token. (It's an "
            'artifact with "{T}, Sacrifice this token: Add one mana of '
            'any color.")',
        ),
    ):
        modes = _modes(name, kind, text)
        assert modes == []
        cast, activation = mana_purposes(modes=modes)
        assert cast == activation == {"status": "unknown", "colors": []}


def test_reminder_text_is_no_amplification() -> None:
    # Fresh-Eye review: Trinisphere's reminder mentions "Additional
    # mana"; reminder text is stripped before amplification detection.
    modes = _modes(
        "Trinisphere",
        "Artifact",
        "As long as this artifact is untapped, each spell that would cost "
        "less than three mana to cast costs three mana to cast. "
        "(Additional mana in the cost may be paid with any color of mana "
        "or colorless mana. For example, a spell that would cost {1}{B} "
        "to cast costs {2}{B} to cast instead.)",
    )
    assert modes == []


def test_self_all_colors_is_no_color_change() -> None:
    # Fresh-Eye review: a card that merely is all colours itself
    # changes no other permanent; only a permanent/plural subject
    # (Leyline of the Guildpact) is a colour change.
    for name, kind, text in (
        ("Transguild Courier", "Artifact Creature — Golem", "Transguild Courier is all colors."),
        (
            "Sphinx of the Guildpact",
            "Artifact Creature — Sphinx",
            "Sphinx of the Guildpact is all colors.\nFlying\n"
            "Hexproof from monocolored (This creature can't be the target "
            "of monocolored spells or abilities your opponents control.)",
        ),
        (
            "Fallaji Wayfarer",
            "Creature — Human Scout",
            "Fallaji Wayfarer is all colors. This ability doesn't affect "
            "its color identity. (It can be in any deck whose commander's "
            "color identity includes green.)\n"
            "Multicolored spells you cast have convoke. (Your creatures "
            "can help cast those spells. Each creature you tap while "
            "casting a multicolored spell pays for {1} or one mana of a "
            "color that creature is.)",
        ),
    ):
        assert _modes(name, kind, text) == []


def test_singular_type_change_is_recognised() -> None:
    # Fresh-Eye review: "is every basic land type" (singular) counts
    # like the plural "are ..." of Dryad/Leyline.
    for name, kind, text in (
        (
            "Nylea's Presence",
            "Enchantment — Aura",
            "Enchant land\nWhen this Aura enters, draw a card.\n"
            "Enchanted land is every basic land type in addition to its "
            "other types.",
        ),
        (
            "Overlord of the Hauntwoods",
            "Enchantment Creature — Avatar Horror",
            "Impending 4—{1}{G}{G} (If you cast this spell for its "
            "impending cost, it enters with four time counters and isn't "
            "a creature until the last is removed. At the beginning of "
            "your end step, remove a time counter from it.)\n"
            "Whenever this permanent enters or attacks, create a tapped "
            "colorless land token named Everywhere that is every basic "
            "land type.",
        ),
    ):
        modes = _modes(name, kind, text)
        assert [(mode["kind"], mode["colors"]) for mode in modes] == [("type_change", WUBRG)]
        cast, activation = mana_purposes(modes=modes)
        assert cast == activation == {"status": "conditional", "colors": WUBRG}


def test_triggered_any_one_color_does_not_crash() -> None:
    # Branch of Vitu-Ghazi: "add two mana of any one color" has no
    # literal "any color" substring; the trigger tail must not crash.
    modes = _modes(
        "Branch of Vitu-Ghazi",
        "Land",
        "{T}: Add {C}.\n"
        "Disguise {3} (You may cast this card face down for {3} as a 2/2 "
        "creature with ward {2}. Turn it face up any time for its "
        "disguise cost.)\n"
        "When this land is turned face up, add two mana of any one "
        "color. Until end of turn, you don't lose this mana as steps "
        "and phases end.",
    )
    assert [(mode["kind"], mode["colors"]) for mode in modes] == [
        ("colorless", []),
        ("conditional", WUBRG),
    ]
    assert modes[0]["amount"] == 1


def test_single_basic_land_type_change_urborg_yavimaya() -> None:
    # Review 7630537973: "Each land is a Swamp/Forest ..." is a
    # single-colour type change, conditional on having a land.
    for name, text, color in (
        (
            "Urborg, Tomb of Yawgmoth",
            "Each land is a Swamp in addition to its other land types.",
            "B",
        ),
        (
            "Yavimaya, Cradle of Growth",
            "Each land is a Forest in addition to its other land types.",
            "G",
        ),
    ):
        modes = _modes(name, "Legendary Land", text)
        assert [(mode["kind"], mode["colors"]) for mode in modes] == [("type_change", [color])]
        cast, activation = mana_purposes(modes=modes)
        assert cast == activation == {"status": "conditional", "colors": [color]}


def test_conditional_land_type_check_is_no_type_change() -> None:
    # "If that land is a Mountain, ..." checks a type, changes none.
    modes = _modes(
        "Akoum Hellkite",
        "Creature — Dragon",
        "Flying\nLandfall — Whenever a land you control enters, this "
        "creature deals 1 damage to any target. If that land is a "
        "Mountain, this creature deals 2 damage instead.",
    )
    assert modes == []


def test_nyxbloom_tripling_is_amplification() -> None:
    # Review 7630537973: "three times as much" amplifies like "twice".
    modes = _modes(
        "Nyxbloom Ancient",
        "Enchantment Creature — Elemental",
        "Trample\nIf you tap a permanent for mana, it produces three "
        "times as much of that mana instead.",
    )
    assert [(mode["kind"], mode["colors"]) for mode in modes] == [("amplification", [])]
    cast, activation = mana_purposes(modes=modes)
    assert cast == activation == {"status": "unknown", "colors": []}


def test_relic_of_legends_second_mode_is_conditional() -> None:
    # Review 7630537973: the textual cost (tap a legendary creature)
    # is a second, board-dependent mode next to the free {T} mode.
    modes = _modes(
        "Relic of Legends",
        "Artifact",
        "{T}: Add one mana of any color.\n"
        "Tap an untapped legendary creature you control: Add one mana "
        "of any color.",
    )
    assert [(mode["kind"], mode["colors"]) for mode in modes] == [
        ("free", WUBRG),
        ("conditional", WUBRG),
    ]
    cast, activation = mana_purposes(modes=modes)
    assert cast == activation == {"status": "proven", "colors": WUBRG}


def test_colourless_amount_counts_only_the_gain_sentence() -> None:
    # Fresh-Eye review: the literal {C} amount must not count reminder
    # text or follow-up sentences, a "for each" amount is variable,
    # and "Activate only ..." production is conditional.
    crossroads = _modes(
        "Corrupted Crossroads",
        "Land",
        "{T}: Add {C}. ({C} represents colorless mana.)\n"
        "{T}, Pay 1 life: Add one mana of any color. Spend this mana "
        "only to cast a spell with devoid.",
    )
    assert crossroads[0]["kind"] == "colorless"
    assert crossroads[0]["amount"] == 1
    drone = _modes(
        "Cultivator Drone",
        "Creature — Eldrazi Drone",
        "Devoid (This card has no color.)\n"
        "{T}: Add {C}. Spend this mana only to cast a colorless spell, "
        "activate an ability of a colorless permanent, or pay a cost "
        "that contains {C}. ({C} represents colorless mana.)",
    )
    assert [(mode["kind"], mode["restriction"]) for mode in drone] == [("colorless", "other_spell")]
    assert drone[0]["amount"] == 1
    cloudpost = _modes(
        "Cloudpost",
        "Land — Locus",
        "This land enters tapped.\n{T}: Add {C} for each Locus on the battlefield.",
    )
    assert [(mode["kind"], mode["colors"]) for mode in cloudpost] == [("colorless", [])]
    assert "amount" not in cloudpost[0]
    temple = _modes(
        "Temple of the False God",
        "Land",
        "{T}: Add {C}{C}. Activate only if you control five or more lands.",
    )
    assert [(mode["kind"], mode["colors"]) for mode in temple] == [("conditional", [])]
    assert temple[0]["amount"] == 2
    cast, activation = mana_purposes(modes=temple)
    assert cast == activation == {"status": "unknown", "colors": []}
    orrery = _modes(
        "Chromatic Orrery",
        "Legendary Artifact",
        "You may spend mana as though it were mana of any color.\n{T}: Add {C}{C}{C}{C}{C}.",
    )
    assert orrery[1]["kind"] == "colorless" and orrery[1]["amount"] == 5


def test_gemstone_caverns_colour_mode_needs_the_luck_counter() -> None:
    # Delta review 7631098232: base production is colourless; the
    # any-colour replacement needs the luck counter, so WUBRG is
    # conditional, never proven.
    modes = _modes(
        "Gemstone Caverns",
        "Legendary Land",
        "If this card is in your opening hand and you're not the "
        "starting player, you may begin the game with Gemstone Caverns "
        "on the battlefield with a luck counter on it. If you do, exile "
        "a card from your hand.\n"
        "{T}: Add {C}. If Gemstone Caverns has a luck counter on it, "
        "instead add one mana of any color.",
    )
    assert [(mode["kind"], mode["colors"]) for mode in modes] == [
        ("conditional", WUBRG),
        ("colorless", []),
    ]
    assert modes[1]["amount"] == 1
    cast, activation = mana_purposes(modes=modes)
    assert cast == activation == {"status": "conditional", "colors": WUBRG}


def test_amplification_recipient_is_no_owner_fixing() -> None:
    # Delta review 7631098232: Heartbeat of Spring pays whichever
    # player tapped the land (symmetric), Glittering Frost pays the
    # enchanted land's controller. Both amplify; neither proves a
    # colour for the owner.
    for name, kind, text in (
        (
            "Heartbeat of Spring",
            "Enchantment",
            "Whenever a player taps a land for mana, that player adds "
            "one mana of any type that land produced.",
        ),
        (
            "Glittering Frost",
            "Snow Enchantment — Aura",
            "Enchant land\nEnchanted land is snow.\n"
            "Whenever enchanted land is tapped for mana, its controller "
            "adds an additional one mana of any color.",
        ),
    ):
        modes = _modes(name, kind, text)
        assert [(mode["kind"], mode["colors"]) for mode in modes] == [("amplification", [])]
        cast, activation = mana_purposes(modes=modes)
        assert cast == activation == {"status": "unknown", "colors": []}


def test_springleaf_parade_grants_to_own_tokens() -> None:
    # Delta review 7631098232: the quoted ability is granted to the
    # owner's creature tokens, so it is board-dependent granted
    # fixing, never the enchantment's own proven production.
    modes = _modes(
        "Springleaf Parade",
        "Enchantment",
        "When this enchantment enters, create X 1/1 colorless "
        "Shapeshifter creature tokens with changeling. (They're every "
        "creature type.)\n"
        'Creature tokens you control have "{T}: Add one mana of any color."',
    )
    assert [(mode["kind"], mode["colors"]) for mode in modes] == [("granted", WUBRG)]
    cast, activation = mana_purposes(modes=modes)
    assert cast == activation == {"status": "conditional", "colors": WUBRG}
