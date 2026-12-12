"""Exact bounded mana-payment scenarios (Refs #2278, matrix 7628459821).

Synthetic build-analysis oracles; no rules authority, no probability.
"""

from __future__ import annotations

import time

from commander_lab.studio.tam_payability import (
    Resource,
    check_payment,
    check_scenario,
    parse_cost,
    scenario_payments,
)


def basic(name: str, color: str, **state: object) -> Resource:
    return {
        "id": f"{name}-{state.pop('n', 1)}",
        "name": name,
        "modes": [{"kind": "free", "colors": [color], "restriction": None}],
        **state,  # type: ignore[typeddict-item]
    }


def card(name: str, modes: list[dict[str, object]], **state: object) -> Resource:
    resource: Resource = {"id": name, "name": name, "modes": modes}  # type: ignore[typeddict-item]
    resource.update(state)  # type: ignore[typeddict-item]
    return resource


BASICS = [
    basic("Plains", "W"),
    basic("Island", "U"),
    basic("Swamp", "B"),
    basic("Mountain", "R"),
    basic("Forest", "G"),
]
SOL_RING = card("Sol Ring", [{"kind": "colorless", "colors": [], "restriction": None, "amount": 2}])


def test_five_basics_pay_activation_one_tower_does_not() -> None:
    result = check_scenario(resources=BASICS, goal="activation", tam_state="on_board")
    assert result["outcome"] == "payable"
    assert len(result["witness"]) == 5
    tower = card("Command Tower", [{"kind": "conditional", "colors": [], "restriction": None}])
    result = check_scenario(resources=[tower], goal="activation", tam_state="on_board")
    assert result["outcome"] == "not_payable"  # one mana, never five pips


def test_cast_tam_forest_island_sol_ring_one_colorless_remains() -> None:
    result = check_scenario(
        resources=[basic("Forest", "G"), basic("Island", "U"), SOL_RING], goal="cast_tam"
    )
    assert result["outcome"] == "payable"
    assert result["remaining"] == ["Sol Ring C"]
    same = check_scenario(
        resources=[basic("Forest", "G"), basic("Island", "U"), SOL_RING],
        goal="activation",
        tam_state="on_board",
    )
    assert same["outcome"] == "not_payable"


def test_halfling_legendary_mode_cannot_pay_activation() -> None:
    halfling = card(
        "Delighted Halfling",
        [
            {"kind": "colorless", "colors": [], "restriction": None, "amount": 1},
            {"kind": "cast_only", "colors": list("WUBRG"), "restriction": "legendary"},
        ],
    )
    resources = [halfling, basic("Island", "U"), SOL_RING]
    assert check_scenario(resources=resources, goal="cast_tam")["outcome"] == "payable"
    activation = [halfling, *[b for b in BASICS if b["name"] != "Forest"]]
    result = check_scenario(resources=activation, goal="activation", tam_state="on_board")
    assert result["outcome"] == "not_payable"  # no green for the activation


def test_beacon_paid_mode_distinct_colors_and_no_self_funding() -> None:
    beacon = card(
        "Interplanar Beacon",
        [{"kind": "paid", "colors": list("WUBRG"), "restriction": "planeswalker"}],
    )
    result = check_scenario(
        resources=[beacon, SOL_RING], goal="cast_walker", walker_cost="{W}{U}", tam_state="on_board"
    )
    assert result["outcome"] == "payable"
    alone = check_scenario(
        resources=[beacon], goal="cast_walker", walker_cost="{W}{U}", tam_state="on_board"
    )
    assert alone["outcome"] == "not_payable"  # cannot fund its own {1}
    same_color = check_scenario(
        resources=[beacon, SOL_RING], goal="cast_walker", walker_cost="{W}{W}", tam_state="on_board"
    )
    assert same_color["outcome"] == "not_payable"  # two different colours
    activation = check_scenario(
        resources=[beacon, SOL_RING], goal="activation", tam_state="on_board"
    )
    assert activation["outcome"] == "not_payable"  # restricted output


def test_cataracts_paid_five_needs_five_inputs() -> None:
    cataracts = card(
        "Cascading Cataracts",
        [{"kind": "paid", "colors": list("WUBRG"), "restriction": None}],
    )
    five = [basic("Forest", "G", n=i) for i in range(5)]
    result = check_scenario(resources=[cataracts, *five], goal="activation", tam_state="on_board")
    assert result["outcome"] == "payable"
    four = check_scenario(resources=[cataracts, *five[:4]], goal="activation", tam_state="on_board")
    assert four["outcome"] == "not_payable"


def test_oath_substitution_and_tam_discount() -> None:
    oath = card(
        "Oath of Nissa",
        [{"kind": "substitution", "colors": list("WUBRG"), "restriction": "planeswalker"}],
    )
    forests = [basic("Forest", "G", n=1), basic("Forest", "G", n=2)]
    # Teferi, Time Raveler {1}{W}{U}: Tam on board removes the generic,
    # Oath lets two Forests pay {W}{U}.
    result = check_scenario(
        resources=[oath, *forests],
        goal="cast_walker",
        walker_cost="{1}{W}{U}",
        tam_state="on_board",
    )
    assert result["outcome"] == "payable"
    # Narset, Parter of Veils {1}{U}{U} without Oath: not payable.
    result = check_scenario(
        resources=forests, goal="cast_walker", walker_cost="{1}{U}{U}", tam_state="on_board"
    )
    assert result["outcome"] == "not_payable"
    # Oath never pays Tam's activation.
    result = check_scenario(
        resources=[oath, *BASICS[:4], basic("Forest", "G", n=9)],
        goal="activation",
        tam_state="on_board",
    )
    assert result["outcome"] == "payable"  # basics alone pay it; Oath unused
    result = check_scenario(resources=[oath, *forests], goal="activation", tam_state="on_board")
    assert result["outcome"] == "not_payable"


def test_bloom_tender_board_colors_explicit() -> None:
    tender = card(
        "Bloom Tender",
        [{"kind": "conditional", "colors": [], "restriction": None}],
        board_colors=["G", "U"],
    )
    result = check_scenario(resources=[tender], goal="activation", tam_state="on_board")
    assert result["outcome"] == "not_payable"  # G and U only, not WUBRG
    missing = card("Bloom Tender", [{"kind": "conditional", "colors": [], "restriction": None}])
    result = check_scenario(resources=[missing], goal="activation", tam_state="on_board")
    assert result["outcome"] == "unknown"  # board fact missing
    # The Tender/Elder is itself green: stated board colours without
    # green still include its own colour, never a false negative.
    blue_board = card(
        "Bloom Tender",
        [{"kind": "conditional", "colors": [], "restriction": None}],
        board_colors=["U"],
    )
    result = check_scenario(
        resources=[blue_board], goal="cast_walker", walker_cost="{G}{U}", tam_state="on_board"
    )
    assert result["outcome"] == "payable"
    elder = card(
        "Faeburrow Elder",
        [{"kind": "conditional", "colors": [], "restriction": None}],
        board_colors=[],
    )
    result = check_scenario(
        resources=[elder], goal="cast_walker", walker_cost="{G}", tam_state="on_board"
    )
    assert result["outcome"] == "payable"


def test_tapped_sick_and_tam_state_negative_cases() -> None:
    tapped = [
        basic(b["name"], b["modes"][0]["colors"][0], tapped=True)  # type: ignore[index]
        for b in BASICS
    ]
    result = check_scenario(resources=tapped, goal="activation", tam_state="on_board")
    assert result["outcome"] == "not_payable"
    result = check_scenario(resources=BASICS, goal="activation", tam_state="on_board_unable")
    assert result["outcome"] == "not_payable"
    assert result["reason"] == "tam_unable_to_tap"
    result = check_scenario(resources=BASICS, goal="activation", tam_state="command_zone")
    assert result["outcome"] == "unknown"
    sick_tender = card(
        "Bloom Tender",
        [{"kind": "conditional", "colors": [], "restriction": None}],
        board_colors=list("WUBRG"),
        unable_to_tap=True,
    )
    result = check_scenario(resources=[sick_tender], goal="activation", tam_state="on_board")
    assert result["outcome"] == "not_payable"


def test_unknown_modes_and_effects_never_negative_or_positive() -> None:
    granted = card(
        "Cryptolith Rite",
        [{"kind": "granted", "colors": list("WUBRG"), "restriction": None}],
    )
    result = check_scenario(resources=[granted], goal="activation", tam_state="on_board")
    assert result["outcome"] == "unknown"
    result = check_scenario(
        resources=BASICS, goal="activation", tam_state="on_board", unknown_effects=True
    )
    assert result["outcome"] == "unknown"
    # A known witness independent of an unknown resource still proves it.
    result = check_scenario(resources=[*BASICS, granted], goal="activation", tam_state="on_board")
    assert result["outcome"] == "payable"


def test_joint_walker_and_activation_one_budget() -> None:
    # Narset {U}{U} after discount plus WUBRG: 7 mana, three of them U.
    result = check_scenario(
        resources=BASICS,
        goal="walker_and_activation",
        walker_cost="{1}{U}{U}",
        tam_state="on_board",
    )
    assert result["outcome"] == "not_payable"
    more = [*BASICS, basic("Island", "U", n=2), basic("Island", "U", n=3)]
    result = check_scenario(
        resources=more,
        goal="walker_and_activation",
        walker_cost="{1}{U}{U}",
        tam_state="on_board",
    )
    assert result["outcome"] == "payable"


def test_non_greedy_assignment_and_duplicate_ids() -> None:
    plains = basic("Plains", "W")
    dual = card("Command Tower", [{"kind": "conditional", "colors": [], "restriction": None}])
    result = check_scenario(
        resources=[dual, plains], goal="cast_walker", walker_cost="{W}{U}", tam_state="on_board"
    )
    assert result["outcome"] == "payable"
    duplicate = [basic("Forest", "G"), basic("Forest", "G")]
    result = check_scenario(resources=duplicate, goal="cast_tam")
    assert result["outcome"] == "unknown"
    assert result["reason"] == "duplicate_resource"


def test_tax_and_unmodelled_cost() -> None:
    resources = [basic("Forest", "G"), basic("Island", "U"), SOL_RING]
    result = check_scenario(resources=resources, goal="cast_tam", commander_tax=1)
    assert result["outcome"] == "payable"  # {1}+1 generic exactly from Sol Ring
    result = check_scenario(resources=resources, goal="cast_tam", commander_tax=2)
    assert result["outcome"] == "not_payable"
    result = check_scenario(
        resources=resources, goal="cast_walker", walker_cost="{X}{U}", tam_state="on_board"
    )
    assert result["outcome"] == "unknown"


def test_unverified_colour_hints_are_unknown_not_payment() -> None:
    # Gilded Lotus is exact in the registry: three of one colour.
    lotus = card("Gilded Lotus", [{"kind": "free", "colors": list("WUBRG"), "restriction": None}])
    result = check_scenario(
        resources=[lotus], goal="cast_walker", walker_cost="{G}{G}{G}", tam_state="on_board"
    )
    assert result["outcome"] == "payable"
    result = check_scenario(resources=[lotus], goal="activation", tam_state="on_board")
    assert result["outcome"] == "not_payable"  # never three wild mana
    # River of Tears without the land-play fact: neither {U} nor
    # the mandatory {B} replacement is proven.
    river = card(
        "River of Tears",
        [
            {"kind": "free", "colors": ["U"], "restriction": None},
            {"kind": "conditional", "colors": ["B"], "restriction": None},
        ],
    )
    result = check_scenario(
        resources=[river], goal="cast_walker", walker_cost="{B}", tam_state="on_board"
    )
    assert result["outcome"] == "unknown"
    # Glistening Sphere base mode is one mana of any colour; the
    # corrupted mode is unmodelled, so a negative stays unknown.
    sphere = card(
        "Glistening Sphere", [{"kind": "free", "colors": list("WUBRG"), "restriction": None}]
    )
    result = check_scenario(resources=[sphere], goal="activation", tam_state="on_board")
    assert result["outcome"] == "unknown"
    # Nykthos (board-bound amount) and Mycosynth Lattice stay unknown.
    nykthos = card(
        "Nykthos, Shrine to Nyx", [{"kind": "conditional", "colors": [], "restriction": None}]
    )
    result = check_scenario(resources=[nykthos], goal="activation", tam_state="on_board")
    assert result["outcome"] == "unknown"
    lattice = card(
        "Mycosynth Lattice",
        [{"kind": "substitution", "colors": list("WUBRG"), "restriction": None}],
    )
    result = check_scenario(
        resources=[lattice, *BASICS[:4]], goal="activation", tam_state="on_board"
    )
    assert result["outcome"] == "unknown"  # no proven conversion, missing G stays open
    # A generic any-colour free mode without an amount proves one
    # mana, but its quantity is unmodelled: the negative is unknown,
    # never exhaustive.
    hint = card("Unverified Rock", [{"kind": "free", "colors": list("WUBRG"), "restriction": None}])
    result = check_scenario(resources=[hint], goal="cast_tam")
    assert result["outcome"] == "unknown"


def test_two_paid_modes_cannot_bootstrap_without_seed() -> None:
    beacon_a = card(
        "Interplanar Beacon",
        [{"kind": "paid", "colors": list("WUBRG"), "restriction": "planeswalker"}],
        id="beacon-a",
    )
    beacon_b = card(
        "Interplanar Beacon",
        [{"kind": "paid", "colors": list("WUBRG"), "restriction": "planeswalker"}],
        id="beacon-b",
    )
    # No seed mana: each Beacon's restricted output cannot fund the
    # other's {1}, in either sequence.
    result = check_scenario(
        resources=[beacon_a, beacon_b],
        goal="cast_walker",
        walker_cost="{W}{U}{B}{R}",
        tam_state="on_board",
    )
    assert result["outcome"] == "not_payable"
    # One seed mana pays only the first; restricted output still
    # cannot fund the second input.
    result = check_scenario(
        resources=[beacon_a, beacon_b, basic("Forest", "G", n=1)],
        goal="cast_walker",
        walker_cost="{W}{U}{B}{R}",
        tam_state="on_board",
    )
    assert result["outcome"] == "not_payable"
    # Two unrestricted seeds sequence both activations.
    seeds = [basic("Forest", "G", n=1), basic("Forest", "G", n=2)]
    result = check_scenario(
        resources=[beacon_a, beacon_b, *seeds],
        goal="cast_walker",
        walker_cost="{W}{U}{B}{R}",
        tam_state="on_board",
    )
    assert result["outcome"] == "payable"


def test_restricted_mana_is_not_washed_through_paid_input() -> None:
    beacon = card(
        "Interplanar Beacon",
        [{"kind": "paid", "colors": list("WUBRG"), "restriction": "planeswalker"}],
    )
    drone = card(
        "Cultivator Drone",
        [{"kind": "colorless", "colors": [], "restriction": "other_spell", "amount": 1}],
    )
    result = check_scenario(
        resources=[beacon, drone],
        goal="cast_walker",
        walker_cost="{W}{U}",
        tam_state="on_board",
    )
    assert result["outcome"] == "not_payable"
    result = check_scenario(
        resources=[beacon, drone, SOL_RING],
        goal="cast_walker",
        walker_cost="{W}{U}",
        tam_state="on_board",
    )
    assert result["outcome"] == "payable"


def test_registry_does_not_suppress_unmodelled_modes() -> None:
    lantern = card(
        "Chromatic Lantern",
        [
            {"kind": "free", "colors": list("WUBRG"), "restriction": None},
            {"kind": "granted", "colors": list("WUBRG"), "restriction": None},
        ],
    )
    result = check_scenario(resources=[lantern], goal="activation", tam_state="on_board")
    assert result["outcome"] == "unknown"  # granted land ability unmodelled
    sphere = card(
        "Glistening Sphere", [{"kind": "free", "colors": list("WUBRG"), "restriction": None}]
    )
    result = check_scenario(resources=[sphere], goal="activation", tam_state="on_board")
    assert result["outcome"] == "unknown"  # corrupted mode unmodelled
    # Cascading Cataracts' plain {C} mode is modelled.
    cataracts = card(
        "Cascading Cataracts",
        [{"kind": "paid", "colors": list("WUBRG"), "restriction": None}],
    )
    result = check_scenario(
        resources=[cataracts], goal="cast_walker", walker_cost="{C}", tam_state="on_board"
    )
    assert result["outcome"] == "payable"
    # Plaza of Heroes: {C} or any colour for legendary spells prove
    # a positive even while the legendary-colours mode is unstated.
    plaza = card("Plaza of Heroes", [{"kind": "conditional", "colors": [], "restriction": None}])
    result = check_scenario(
        resources=[plaza, basic("Forest", "G"), basic("Island", "U")], goal="cast_tam"
    )
    assert result["outcome"] == "payable"
    result = check_scenario(
        resources=[plaza],
        goal="cast_walker",
        walker_cost="{W}",
        walker_legendary=True,
        tam_state="on_board",
    )
    assert result["outcome"] == "payable"


def test_search_is_bounded_and_exhaustion_is_unknown() -> None:
    many = [
        basic(name, color, n=i)
        for name, color in [
            ("Plains", "W"),
            ("Island", "U"),
            ("Swamp", "B"),
            ("Mountain", "R"),
            ("Forest", "G"),
        ]
        for i in range(9)
    ]
    result = check_scenario(resources=many, goal="activation", tam_state="on_board")
    assert result["outcome"] == "unknown"
    assert result["reason"] == "search_limit"
    huge = card(
        "Huge Rock",
        [{"kind": "colorless", "colors": [], "restriction": None, "amount": 999}],
    )
    result = check_scenario(resources=[huge], goal="cast_tam")
    assert result["outcome"] == "unknown"
    # Paid-mode orderings are charged against the budget lazily:
    # 11 Beacons must hit the bound, not materialise 11! orders.
    beacons = [
        card(
            "Interplanar Beacon",
            [{"kind": "paid", "colors": list("WUBRG"), "restriction": "planeswalker"}],
            id=f"beacon-{i}",
        )
        for i in range(11)
    ]
    started = time.monotonic()
    result = check_scenario(
        resources=beacons, goal="cast_walker", walker_cost="{W}{U}", tam_state="on_board"
    )
    assert time.monotonic() - started < 5
    assert result["outcome"] == "unknown"
    assert result["reason"] == "search_limit"


def test_substitution_survives_tapped_state() -> None:
    oath = card(
        "Oath of Nissa",
        [{"kind": "substitution", "colors": list("WUBRG"), "restriction": "planeswalker"}],
        tapped=True,
    )
    forests = [basic("Forest", "G", n=1), basic("Forest", "G", n=2)]
    result = check_scenario(
        resources=[oath, *forests],
        goal="cast_walker",
        walker_cost="{1}{W}{U}",
        tam_state="on_board",
    )
    assert result["outcome"] == "payable"
    orrery = card(
        "Chromatic Orrery",
        [
            {"kind": "substitution", "colors": list("WUBRG"), "restriction": None},
            {"kind": "colorless", "colors": [], "restriction": None, "amount": 5},
        ],
        tapped=True,
    )
    result = check_scenario(
        resources=[orrery, *[basic("Forest", "G", n=i) for i in range(5)]],
        goal="activation",
        tam_state="on_board",
    )
    assert result["outcome"] == "payable"


def test_parser_modes_without_amount_prove_one_mana() -> None:
    # Real parser shape: amount is set only for colourless modes.
    dual = card("Hallowed Fountain", [{"kind": "free", "colors": ["W", "U"], "restriction": None}])
    result = check_scenario(
        resources=[
            dual,
            basic("Island", "U"),
            basic("Swamp", "B"),
            basic("Mountain", "R"),
            basic("Forest", "G"),
        ],
        goal="activation",
        tam_state="on_board",
    )
    assert result["outcome"] == "payable"
    restricted = card(
        "Pillar of the Paruns",
        [{"kind": "cast_only", "colors": list("WUBRG"), "restriction": "other_spell"}],
    )
    # Cast-only without an amount: quantity unmodelled, so even a
    # restriction that pays no goal keeps the negative unknown.
    result = check_scenario(resources=[restricted], goal="activation", tam_state="on_board")
    assert result["outcome"] == "unknown"
    exact = card(
        "Pillar of the Paruns",
        [{"kind": "cast_only", "colors": list("WUBRG"), "restriction": "other_spell", "amount": 1}],
    )
    result = check_scenario(resources=[exact], goal="activation", tam_state="on_board")
    assert result["outcome"] == "not_payable"


def test_river_of_tears_land_play_fact_is_tri_state() -> None:
    river = card(
        "River of Tears",
        [
            {"kind": "free", "colors": ["U"], "restriction": None},
            {"kind": "conditional", "colors": ["B"], "restriction": None},
        ],
    )
    resources = [river, basic("Forest", "G"), SOL_RING]
    # Land-play status unknown: the mandatory {B} replacement means
    # {U} is not proven, so cast Tam {1}{G}{U} stays unknown.
    result = check_scenario(resources=resources, goal="cast_tam")
    assert result["outcome"] == "unknown"
    result = check_scenario(resources=resources, goal="cast_tam", land_played=False)
    assert result["outcome"] == "payable"
    result = check_scenario(resources=resources, goal="cast_tam", land_played=True)
    assert result["outcome"] == "not_payable"  # River makes {B}, no {U}
    # Walker {B} is the mirror image.
    result = check_scenario(
        resources=[river], goal="cast_walker", walker_cost="{B}", tam_state="on_board"
    )
    assert result["outcome"] == "unknown"
    result = check_scenario(
        resources=[river],
        goal="cast_walker",
        walker_cost="{B}",
        tam_state="on_board",
        land_played=True,
    )
    assert result["outcome"] == "payable"
    result = check_scenario(
        resources=[river],
        goal="cast_walker",
        walker_cost="{B}",
        tam_state="on_board",
        land_played=False,
    )
    assert result["outcome"] == "not_payable"


def test_plaza_legendary_colours_mode_and_elder_own_colours() -> None:
    # Plaza's third mode is unrestricted mana of a colour among
    # legendary permanents you control (Tam herself is G/U): it can
    # pay the activation's {U}, the legendary-spell mode cannot.
    basics = [
        basic("Plains", "W"),
        basic("Swamp", "B"),
        basic("Mountain", "R"),
        basic("Forest", "G"),
    ]
    plaza = card(
        "Plaza of Heroes",
        [{"kind": "conditional", "colors": [], "restriction": None}],
        legendary_colors=["G", "U"],
    )
    result = check_scenario(resources=[plaza, *basics], goal="activation", tam_state="on_board")
    assert result["outcome"] == "payable"
    # Without the legendary colours stated, Tam herself (G/U,
    # legendary, on the board) is a proven subset: Plaza pays {U}.
    unstated = card("Plaza of Heroes", [{"kind": "conditional", "colors": [], "restriction": None}])
    result = check_scenario(resources=[unstated, *basics], goal="activation", tam_state="on_board")
    assert result["outcome"] == "payable"
    # A stated empty set omits Tam's colours and is unioned, never an
    # exhaustive negative while she is on the board.
    empty = card(
        "Plaza of Heroes",
        [{"kind": "conditional", "colors": [], "restriction": None}],
        legendary_colors=[],
    )
    result = check_scenario(resources=[empty, *basics], goal="activation", tam_state="on_board")
    assert result["outcome"] == "payable"
    # In the command zone there is no Tam subset: unstated stays
    # unknown and stated-empty is the exact negative.
    result = check_scenario(resources=[unstated, *basics], goal="cast_walker", walker_cost="{U}")
    assert result["outcome"] == "unknown"
    result = check_scenario(resources=[empty, *basics], goal="cast_walker", walker_cost="{U}")
    assert result["outcome"] == "not_payable"
    # Faeburrow Elder is green and white: an empty stated board still
    # yields {G} and {W}; Bloom Tender yields only {G}.
    elder = card(
        "Faeburrow Elder",
        [{"kind": "conditional", "colors": [], "restriction": None}],
        board_colors=[],
    )
    result = check_scenario(
        resources=[elder], goal="cast_walker", walker_cost="{G}{W}", tam_state="on_board"
    )
    assert result["outcome"] == "payable"
    tender = card(
        "Bloom Tender",
        [{"kind": "conditional", "colors": [], "restriction": None}],
        board_colors=[],
    )
    result = check_scenario(
        resources=[tender], goal="cast_walker", walker_cost="{W}", tam_state="on_board"
    )
    assert result["outcome"] == "not_payable"


def test_tam_colors_union_into_plaza_tender_elder() -> None:
    # Tam on the board is a G/U legendary permanent you control: her
    # colours union into stated board/legendary colours, and are a
    # proven subset when the colours are unstated.
    tender = card(
        "Bloom Tender",
        [{"kind": "conditional", "colors": [], "restriction": None}],
        board_colors=["R"],
    )
    result = check_scenario(
        resources=[tender], goal="cast_walker", walker_cost="{R}{G}{U}", tam_state="on_board"
    )
    assert result["outcome"] == "payable"  # R stated, G own, U from Tam
    result = check_scenario(resources=[tender], goal="cast_walker", walker_cost="{R}{G}{U}")
    assert result["outcome"] == "not_payable"  # command zone: R+G exact, no U
    elder = card(
        "Faeburrow Elder",
        [{"kind": "conditional", "colors": [], "restriction": None}],
        board_colors=[],
    )
    result = check_scenario(
        resources=[elder], goal="cast_walker", walker_cost="{G}{W}{U}", tam_state="on_board"
    )
    assert result["outcome"] == "payable"
    result = check_scenario(resources=[elder], goal="cast_walker", walker_cost="{G}{W}{U}")
    assert result["outcome"] == "not_payable"
    # Unstated board: known own/Tam colours prove a positive, the
    # rest stays unknown -- never a negative.
    unstated = card("Bloom Tender", [{"kind": "conditional", "colors": [], "restriction": None}])
    result = check_scenario(
        resources=[unstated], goal="cast_walker", walker_cost="{G}{U}", tam_state="on_board"
    )
    assert result["outcome"] == "payable"
    result = check_scenario(
        resources=[unstated], goal="cast_walker", walker_cost="{W}", tam_state="on_board"
    )
    assert result["outcome"] == "unknown"
    result = check_scenario(resources=[unstated], goal="cast_walker", walker_cost="{G}")
    assert result["outcome"] == "payable"  # own colour alone
    result = check_scenario(resources=[unstated], goal="cast_walker", walker_cost="{U}")
    assert result["outcome"] == "unknown"  # no Tam subset in command zone
    plaza = card(
        "Plaza of Heroes",
        [{"kind": "conditional", "colors": [], "restriction": None}],
        legendary_colors=["R"],
    )
    basics = [basic("Plains", "W"), basic("Swamp", "B"), basic("Forest", "G")]
    result = check_scenario(
        resources=[plaza, *basics],
        goal="cast_walker",
        walker_cost="{W}{B}{G}{U}",
        tam_state="on_board",
    )
    assert result["outcome"] == "payable"  # Plaza unrestricted U from Tam


def test_gemstone_caverns_luck_counter_tri_state() -> None:
    modes = [
        {"kind": "conditional", "colors": list("WUBRG"), "restriction": None},
        {"kind": "colorless", "colors": [], "restriction": None, "amount": 1},
    ]

    def gemstone(**state: object) -> Resource:
        return card("Gemstone Caverns", modes, **state)

    # With a luck counter: any colour instead of {C}, exact both ways.
    result = check_scenario(
        resources=[gemstone(luck_counter=True)],
        goal="cast_walker",
        walker_cost="{W}",
        tam_state="on_board",
    )
    assert result["outcome"] == "payable"
    result = check_scenario(
        resources=[gemstone(luck_counter=True)],
        goal="cast_walker",
        walker_cost="{C}",
        tam_state="on_board",
    )
    assert result["outcome"] == "not_payable"
    # Without: exactly {C}.
    result = check_scenario(
        resources=[gemstone(luck_counter=False)],
        goal="cast_walker",
        walker_cost="{C}",
        tam_state="on_board",
    )
    assert result["outcome"] == "payable"
    result = check_scenario(
        resources=[gemstone(luck_counter=False)],
        goal="cast_walker",
        walker_cost="{W}",
        tam_state="on_board",
    )
    assert result["outcome"] == "not_payable"
    # Unstated/invalid fact: proves neither {C} nor a colour.
    for state in ({}, {"luck_counter": None}, {"luck_counter": "yes"}):
        for cost in ("{C}", "{W}"):
            result = check_scenario(
                resources=[gemstone(**state)],
                goal="cast_walker",
                walker_cost=cost,
                tam_state="on_board",
            )
            assert result["outcome"] == "unknown", (state, cost)


def test_free_mode_without_amount_never_exhaustive_negative() -> None:
    def rock(**mode: object) -> Resource:
        return card("Rock", [{"kind": "free", "colors": ["G"], "restriction": None, **mode}])

    # No amount: one {G} proven, two stay unknown (quantity open).
    assert (
        check_scenario(
            resources=[rock()], goal="cast_walker", walker_cost="{G}", tam_state="on_board"
        )["outcome"]
        == "payable"
    )
    assert (
        check_scenario(
            resources=[rock()], goal="cast_walker", walker_cost="{G}{G}", tam_state="on_board"
        )["outcome"]
        == "unknown"
    )
    # Amount exactly one is exact.
    assert (
        check_scenario(
            resources=[rock(amount=1)],
            goal="cast_walker",
            walker_cost="{G}{G}",
            tam_state="on_board",
        )["outcome"]
        == "not_payable"
    )
    # A larger amount keeps its constraint unmodelled: no {G}{G}{G}
    # proof, no exhaustive negative either.
    assert (
        check_scenario(
            resources=[rock(amount=3)],
            goal="cast_walker",
            walker_cost="{G}{G}{G}",
            tam_state="on_board",
        )["outcome"]
        == "unknown"
    )
    # Invalid amounts prove nothing.
    for amount in (0, -1, "1", True, 1.5):
        assert (
            check_scenario(
                resources=[rock(amount=amount)],
                goal="cast_walker",
                walker_cost="{G}",
                tam_state="on_board",
            )["outcome"]
            == "unknown"
        ), amount
    # Chosen-on-entry shares the quantity gap; an empty chosen colour
    # is not colourless mana.
    chosen = card(
        "Chosen Land",
        [{"kind": "chosen_on_entry", "colors": list("WUBRG"), "restriction": None}],
        chosen_color="G",
    )
    assert (
        check_scenario(
            resources=[chosen], goal="cast_walker", walker_cost="{G}{G}", tam_state="on_board"
        )["outcome"]
        == "unknown"
    )
    empty_chosen = card(
        "Chosen Land",
        [{"kind": "chosen_on_entry", "colors": list("WUBRG"), "restriction": None}],
        chosen_color="",
    )
    assert (
        check_scenario(
            resources=[empty_chosen], goal="cast_walker", walker_cost="{C}", tam_state="on_board"
        )["outcome"]
        == "unknown"
    )


def test_tapped_static_modifiers_keep_negative_unknown() -> None:
    basics = [
        basic("Plains", "W"),
        basic("Island", "U"),
        basic("Swamp", "B"),
        basic("Mountain", "R"),
    ]  # no green: activation short one pip
    statics = [
        card(
            "Chromatic Lantern",
            [
                {"kind": "free", "colors": list("WUBRG"), "restriction": None},
                {"kind": "granted", "colors": list("WUBRG"), "restriction": None},
            ],
            tapped=True,
        ),
        card(
            "Mycosynth Lattice",
            [{"kind": "substitution", "colors": list("WUBRG"), "restriction": None}],
            tapped=True,
        ),
        card(
            "Heartbeat of Spring",
            [{"kind": "amplification", "colors": [], "restriction": None}],
            tapped=True,
        ),
        card(
            "Cryptolith Rite",
            [{"kind": "granted", "colors": list("WUBRG"), "restriction": None}],
            unable_to_tap=True,
        ),
        card(
            "Dryad of the Ilysian Grove",
            [{"kind": "type_change", "colors": list("WUBRG"), "restriction": None}],
            tapped=True,
        ),
    ]
    for modifier in statics:
        result = check_scenario(
            resources=[*basics, modifier], goal="activation", tam_state="on_board"
        )
        assert result["outcome"] == "unknown", modifier["name"]
    # A witness independent of the tapped modifier still proves it.
    result = check_scenario(
        resources=[*BASICS, statics[0]], goal="activation", tam_state="on_board"
    )
    assert result["outcome"] == "payable"
    # Exact substitution tapped stays modelled: exhaustive negative.
    oath = card(
        "Oath of Nissa",
        [{"kind": "substitution", "colors": list("WUBRG"), "restriction": "planeswalker"}],
        tapped=True,
    )
    forests = [basic("Forest", "G", n=1), basic("Forest", "G", n=2)]
    result = check_scenario(resources=[oath, *forests], goal="activation", tam_state="on_board")
    assert result["outcome"] == "not_payable"
    # Tapped plain production is simply unavailable: exact negative.
    result = check_scenario(
        resources=[*basics, basic("Forest", "G", tapped=True)],
        goal="activation",
        tam_state="on_board",
    )
    assert result["outcome"] == "not_payable"


def test_goal_tax_and_state_validation_like_js() -> None:
    resources = [basic("Forest", "G"), basic("Island", "U"), SOL_RING]
    for kwargs in (
        {"goal": "bogus"},
        {"goal": "cast_tam", "commander_tax": 1.5},
        {"goal": "cast_tam", "commander_tax": True},
        {"goal": "cast_tam", "commander_tax": "2"},
        {"goal": "cast_tam", "commander_tax": -1},
        {"goal": "cast_tam", "commander_tax": 21},
        {"goal": "activation", "tam_state": "bogus"},
        {"goal": "cast_walker", "walker_cost": 123},
    ):
        result = check_scenario(resources=resources, **kwargs)  # type: ignore[arg-type]
        assert result["outcome"] == "unknown", kwargs
    # Valid tax still exact.
    assert (
        check_scenario(resources=resources, goal="cast_tam", commander_tax=2)["outcome"]
        == "not_payable"
    )


def test_string_and_invalid_colour_inputs_are_unstated() -> None:
    river = card(
        "River of Tears",
        [
            {"kind": "free", "colors": ["U"], "restriction": None},
            {"kind": "conditional", "colors": ["B"], "restriction": None},
        ],
    )
    # A land_played string/int is a missing fact, never truthy {B}.
    for fact in ("yes", "no", 1, 0):
        result = check_scenario(
            resources=[river],
            goal="cast_walker",
            walker_cost="{B}",
            tam_state="on_board",
            land_played=fact,  # type: ignore[arg-type]
        )
        assert result["outcome"] == "unknown", fact
    # board_colors as a string is not a colour list (JS parity): in
    # the command zone {U} is not proven by "GU".
    tender = card(
        "Bloom Tender",
        [{"kind": "conditional", "colors": [], "restriction": None}],
        board_colors="GU",
    )
    result = check_scenario(resources=[tender], goal="cast_walker", walker_cost="{U}")
    assert result["outcome"] == "unknown"
    result = check_scenario(resources=[tender], goal="cast_walker", walker_cost="{G}")
    assert result["outcome"] == "payable"  # own colour subset
    # A list with a non-colour entry is not exhaustive either.
    dirty = card(
        "Bloom Tender",
        [{"kind": "conditional", "colors": [], "restriction": None}],
        board_colors=["G", "X"],
    )
    result = check_scenario(
        resources=[dirty], goal="cast_walker", walker_cost="{W}", tam_state="on_board"
    )
    assert result["outcome"] == "unknown"
    # legendary_colors as a string likewise.
    plaza = card(
        "Plaza of Heroes",
        [{"kind": "conditional", "colors": [], "restriction": None}],
        legendary_colors="GU",
    )
    basics = [basic("Plains", "W"), basic("Swamp", "B"), basic("Forest", "G")]
    result = check_scenario(
        resources=[plaza, *basics], goal="cast_walker", walker_cost="{W}{B}{G}{U}"
    )
    assert result["outcome"] == "unknown"


def test_cast_tam_while_tam_on_board_is_invalid_input() -> None:
    resources = [basic("Forest", "G"), basic("Island", "U"), SOL_RING]
    # Control: from the command zone the same resources pay Tam.
    assert check_scenario(resources=resources, goal="cast_tam")["outcome"] == "payable"
    for tam_state in ("on_board", "on_board_unable"):
        result = check_scenario(resources=resources, goal="cast_tam", tam_state=tam_state)  # type: ignore[arg-type]
        assert result["outcome"] == "unknown", tam_state
        assert result["reason"] == "invalid_input", tam_state
        assert result["witness"] == []
    # On-board goals stay valid: walker discount and activation.
    assert (
        check_scenario(
            resources=BASICS, goal="cast_walker", walker_cost="{W}", tam_state="on_board"
        )["outcome"]
        == "payable"
    )
    assert (
        check_scenario(resources=BASICS, goal="activation", tam_state="on_board")["outcome"]
        == "payable"
    )
    # The payment-level API rejects the contradiction too.
    assert scenario_payments(goal="cast_tam", tam_state="on_board") is None
    payments = scenario_payments(goal="cast_tam")
    assert payments is not None
    result = check_payment(resources=resources, payments=payments, tam_state="on_board")
    assert result["outcome"] == "unknown"
    assert result["reason"] == "invalid_input"


def test_replacing_type_change_downgrades_positive_witness() -> None:
    blood_moon = card("Blood Moon", [{"kind": "type_change", "colors": ["R"], "restriction": None}])
    # Five basics alone pay the activation; with Blood Moon selected
    # the witness is no longer proven (nonbasic production may be
    # replaced by Mountains), tapped or not.
    for modifier in (blood_moon, {**blood_moon, "tapped": True}):
        result = check_scenario(
            resources=[*BASICS, modifier],  # type: ignore[list-item]
            goal="activation",
            tam_state="on_board",
        )
        assert result["outcome"] == "unknown", modifier
        assert result["reason"] == "replacing_static"
        assert result["witness"] == []
    # Cast Tam and the negative direction downgrade the same way.
    resources = [basic("Forest", "G"), basic("Island", "U"), SOL_RING, blood_moon]
    assert check_scenario(resources=resources, goal="cast_tam")["outcome"] == "unknown"
    result = check_scenario(
        resources=[*BASICS[:4], blood_moon], goal="activation", tam_state="on_board"
    )
    assert result["outcome"] == "unknown"
    # A subset or unproven colour list is not proven additive either:
    # Urborg parses exactly like Blood Moon (single colour, no
    # "in addition" flag in the mode), so it downgrades too.
    for name, colors in (
        ("Urborg, Tomb of Yawgmoth", ["B"]),
        ("Lush Growth", ["R", "G", "W"]),
        ("Unproven Type Change", []),
        ("Unproven Type Change", "R"),
    ):
        modifier = card(name, [{"kind": "type_change", "colors": colors, "restriction": None}])
        result = check_scenario(
            resources=[*BASICS, modifier], goal="activation", tam_state="on_board"
        )
        assert result["outcome"] == "unknown", (name, colors)
        assert result["reason"] == "replacing_static"
    # Additive statics only keep negatives unknown; an independent
    # witness still proves the positive.
    additive = [
        card(
            "Dryad of the Ilysian Grove",
            [{"kind": "type_change", "colors": list("WUBRG"), "restriction": None}],
        ),
        card(
            "Cryptolith Rite",
            [{"kind": "granted", "colors": list("WUBRG"), "restriction": None}],
        ),
        card(
            "Heartbeat of Spring",
            [{"kind": "amplification", "colors": [], "restriction": None}],
        ),
        card(
            "Leyline of the Guildpact",
            [{"kind": "color_change", "colors": [], "restriction": None}],
        ),
    ]
    for modifier in additive:
        result = check_scenario(
            resources=[*BASICS, modifier], goal="activation", tam_state="on_board"
        )
        assert result["outcome"] == "payable", modifier["name"]
        result = check_scenario(
            resources=[*BASICS[:4], modifier], goal="activation", tam_state="on_board"
        )
        assert result["outcome"] == "unknown", modifier["name"]


def test_unmodelled_mana_costs_fail_closed() -> None:
    for cost in (
        "{WU}",
        "{UB}",
        "{WUBRG}",
        "{W/U}",
        "{U/P}",
        "{X}",
        "{²}",
        "{٢}",
        "{" + "9" * 5000 + "}",
    ):
        assert parse_cost(cost) is None
        outcome = check_scenario(resources=BASICS, goal="cast_walker", walker_cost=cost)
        assert outcome["outcome"] == "unknown"
    assert parse_cost("{002}{W}{U}{B}{R}{G}{C}") == {
        "purpose": "cast_walker",
        "generic": 2,
        "pips": {c: 1 for c in "WUBRGC"},
    }
