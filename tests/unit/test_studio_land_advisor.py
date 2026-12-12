"""Land advisor: an observation of the mana base against the coloured symbols, with the
figures of the comparison groups. No recommendation. All data here is synthetic."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from commander_lab.studio import StudioStore, land_advisor
from commander_lab.studio.web import create_app


def _row(
    name: str,
    *,
    zone: str = "main",
    quantity: int = 1,
    type_line: str = "Creature",
    cost: str = "",
    produced: str | None = "",
    layout: str = "normal",
    identity: str = "",
) -> dict[str, object]:
    return {
        "oracle_name": name,
        "zone": zone,
        "quantity": quantity,
        "type_line": type_line,
        "mana_cost": cost,
        "produced_mana": produced,
        "layout": layout,
        "color_identity": identity,
    }


def _by_colour(profile: dict[str, object]) -> dict[str, dict[str, object]]:
    colours = profile["colours"]
    assert isinstance(colours, list)
    return {str(entry["colour"]): entry for entry in colours}


def test_pips_sources_and_shares_against_a_hand_count() -> None:
    rows = [
        _row("Cmdr", zone="commander", type_line="Legendary Creature", cost="{1}{G}{W}{U}",
             identity="GWU"),
        _row("Forest", quantity=10, type_line="Basic Land — Forest", produced="G"),
        _row("Island", quantity=6, type_line="Basic Land — Island", produced="U"),
        _row("Tri Land", quantity=2, type_line="Land", produced="GWU"),
        _row("Green Spell", quantity=3, cost="{2}{G}{G}"),
        _row("Blue Spell", quantity=2, cost="{U}"),
        _row("Gold Spell", quantity=1, cost="{G}{U}"),
        _row("Rock", type_line="Artifact", cost="{2}", produced="C"),
        _row("Green Rock", type_line="Artifact", cost="{3}", produced="G"),
    ]  # fmt: skip
    profile = land_advisor.deck_profile(rows)
    assert profile["lands"] == 18
    assert profile["nonland"] == 3 * 1 + 2 + 1 + 1 + 1
    colours = _by_colour(profile)
    # pips: G = 3*2 + 1 = 7, U = 2 + 1 = 3, W = 0; the commander's cost is not in the deck pips
    assert colours["G"]["pips"] == 7
    assert colours["U"]["pips"] == 3
    assert colours["W"]["pips"] == 0
    assert profile["total_pips"] == 10
    assert colours["G"]["pip_share"] == 0.7
    assert colours["U"]["pip_share"] == 0.3
    # land sources: G = 10 + 2, U = 6 + 2, W = 2 (the three-colour land counts for each colour)
    assert colours["G"]["land_sources"] == 12
    assert colours["U"]["land_sources"] == 8
    assert colours["W"]["land_sources"] == 2
    # a non-land producer is reported apart, never added to the land sources
    assert colours["G"]["other_sources"] == 1
    assert profile["commander_pips"] == {"G": 1, "W": 1, "U": 1}
    assert profile["identity"] == ["W", "U", "G"]


def test_hybrid_phyrexian_colourless_and_x_costs() -> None:
    rows = [
        _row("Cmdr", zone="commander", identity="GWU"),
        _row("Hybrid", cost="{W/U}{W/U}"),
        _row("Phyrexian", cost="{1}{G/P}"),
        _row("Generic Hybrid", cost="{2/W}"),
        _row("Colourless", cost="{C}{C}"),
        _row("Xspell", cost="{X}{X}{G}"),
    ]
    profile = land_advisor.deck_profile(rows)
    colours = _by_colour(profile)
    assert colours["W"]["pips"] == 2 + 1  # a hybrid symbol counts for both of its colours
    assert colours["U"]["pips"] == 2
    assert colours["G"]["pips"] == 2  # Phyrexian green and the X spell's green
    assert profile["colourless_pips"] == 2
    assert profile["total_pips"] == 3 + 2 + 2


def test_split_cards_count_both_halves_and_other_two_faced_cards_the_front() -> None:
    rows = [
        _row("Cmdr", zone="commander", identity="RU"),
        _row("Fire // Ice", type_line="Instant // Instant", cost="{1}{R} // {1}{U}",
             layout="split"),
        _row("Adventure", cost="{2}{R}{R} // {1}{U}", layout="adventure"),
    ]  # fmt: skip
    colours = _by_colour(land_advisor.deck_profile(rows))
    assert colours["R"]["pips"] == 1 + 2
    assert colours["U"]["pips"] == 1  # only the split card's second half


def test_a_modal_two_faced_spell_land_is_a_spell_with_its_land_side_named_apart() -> None:
    rows = [
        _row("Cmdr", zone="commander", identity="G"),
        _row("Spell Land", type_line="Sorcery // Land", cost="{2}{G} // ",
             produced="G", layout="modal_dfc"),
        _row("Forest", quantity=3, type_line="Basic Land — Forest", produced="G"),
    ]  # fmt: skip
    profile = land_advisor.deck_profile(rows)
    assert profile["lands"] == 3
    assert profile["nonland"] == 1
    assert profile["modal_land_backs"] == 1
    colours = _by_colour(profile)
    assert colours["G"]["land_sources"] == 3
    assert colours["G"]["modal_sources"] == 1
    assert colours["G"]["pips"] == 1


def test_a_land_without_a_known_colour_is_unknown_not_zero() -> None:
    rows = [
        _row("Cmdr", zone="commander", identity="G"),
        _row("Mystery Land", type_line="Land", produced=None),
        _row("Forest", type_line="Basic Land — Forest", produced=None),
    ]
    profile = land_advisor.deck_profile(rows)
    assert profile["lands_unknown_colours"] == 1  # the basic type tells its colour, the other not
    assert _by_colour(profile)["G"]["land_sources"] == 1


def test_a_colour_outside_the_commander_identity_is_marked() -> None:
    rows = [
        _row("Cmdr", zone="commander", identity="G"),
        _row("Stray", cost="{R}"),
    ]
    colours = _by_colour(land_advisor.deck_profile(rows))
    assert colours["G"]["in_identity"] is True
    assert colours["R"]["in_identity"] is False


def test_no_coloured_symbols_gives_no_share() -> None:
    profile = land_advisor.deck_profile([_row("Cmdr", zone="commander", identity="G")])
    assert profile["total_pips"] == 0
    assert _by_colour(profile)["G"]["pip_share"] is None


def test_the_profile_holds_no_advice_text() -> None:
    profile = land_advisor.deck_profile([_row("Cmdr", zone="commander", identity="G")])
    text = str(profile).casefold()
    for word in ("add ", "füge", "solltest", "empfehl", "mehr länder"):
        assert word not in text


def test_group_figures_have_median_middle_half_and_the_small_flag() -> None:
    decks = [
        {
            "lands": 36 + i % 3,
            "colours": {"G": {"land_sources": 10 + i, "pips": 20, "pip_share": 0.5}},
        }
        for i in range(5)
    ]
    group = land_advisor.group_figures("all", decks, decks_total=7)
    assert group["decks"] == 7 and group["decks_counted"] == 5
    assert group["small"] is True  # fewer than 30 decks
    assert group["colours"]["G"]["land_sources"] == {"median": 12.0, "p25": 11.0, "p75": 13.0}
    big = land_advisor.group_figures("all", decks * 7, decks_total=35)
    assert big["small"] is False


def test_an_empty_group_gives_no_figures_not_zeros() -> None:
    group = land_advisor.group_figures("all", [], decks_total=4)
    assert group["decks_counted"] == 0
    assert group["lands"] is None and group["colours"] == {}


def test_the_route_compares_with_the_source_decks_of_the_commander(tmp_path: Path) -> None:
    from tests.unit.test_studio_builder import _deck, _fill

    store = StudioStore.open(tmp_path / "studio")
    _fill(store, tmp_path)
    store.close()
    client = TestClient(create_app(tmp_path / "studio"), headers={"X-Studio": "1"})
    body = client.post("/api/land-advisor", json={"cards": [c.__dict__ for c in _deck()]})
    assert body.status_code == 200
    payload = body.json()
    assert payload["deck"]["lands"] >= 0
    assert isinstance(payload["groups"], list)
    for group in payload["groups"]:
        assert group["small"] is (group["decks_counted"] < 30)


def test_source_deck_groups_match_a_hand_count(tmp_path: Path) -> None:
    from tests.unit.test_studio_builder import _fill

    store = StudioStore.open(tmp_path / "studio")
    _fill(store, tmp_path)
    groups = {g["cohort"]: g for g in land_advisor.source_deck_groups(store, ["Test Commander"])}
    everyone = groups["all"]
    # d1: 30 Forests and one {1}{G} creature, d2: 36 Forests; d3 holds an unknown card (left out)
    assert (everyone["decks"], everyone["decks_counted"]) == (3, 2)
    assert everyone["lands"] == {"median": 33.0, "p25": 31.5, "p75": 34.5}
    green = everyone["colours"]["G"]
    assert green["land_sources"]["median"] == 33.0
    assert green["pips"] == {"median": 0.5, "p25": 0.25, "p75": 0.75}
    assert green["pip_share"]["median"] == 1.0  # d2 has no coloured symbols: no share, not 0
    assert groups["turnier_cedh"]["lands"] is None
    nobody = land_advisor.source_deck_groups(store, ["Nobody"])
    assert [(g["decks"], g["decks_counted"], g["lands"]) for g in nobody] == [(0, 0, None)]
    assert land_advisor.source_deck_groups(store, []) == []


def test_the_source_query_touches_only_the_wanted_decks(tmp_path: Path) -> None:
    from tests.unit.test_studio_builder import _fill

    store = StudioStore.open(tmp_path / "studio")
    _fill(store, tmp_path)
    source_id = str(store.connection.execute("SELECT source_id FROM source LIMIT 1").fetchone()[0])
    with store.connection as db:  # many decks of nobody this commander is bound to
        for index in range(300):
            deck = f"foreign-{index}"
            db.execute(
                "INSERT INTO corpus_deck VALUES (?, 'c', 'u', 'p', 'community', NULL, '', ?, "
                "NULL, 'legal', ?)",
                (deck, f"fp-{deck}", source_id),
            )
            db.execute(
                "INSERT INTO corpus_deck_card VALUES (?, 'Forest', 'oracle-forest', 30, "
                "'mainboard', 'exact')",
                (deck,),
            )
    statements: list[str] = []
    store.connection.set_trace_callback(statements.append)
    groups = land_advisor.source_deck_groups(store, ["Test Commander"])
    store.connection.set_trace_callback(None)
    assert {g["cohort"]: g["decks"] for g in groups}["all"] == 3  # foreign decks are no members
    card_reads = [
        s for s in statements if "corpus_deck_card" in s and s.lstrip().startswith("SELECT")
    ]
    assert card_reads, "the card rows are read"
    for text in card_reads:
        assert "deck_id IN (" in text
        assert "foreign-" not in text
        assert "'d1'" in text or "'d2'" in text
    # the answer is the same as before
    everyone = next(g for g in groups if g["cohort"] == "all")
    assert everyone["lands"] == {"median": 33.0, "p25": 31.5, "p75": 34.5}


def test_the_commanders_own_cost_is_its_own_line_and_not_in_the_deck_symbols() -> None:
    rows = [
        _row("Cmdr", zone="commander", cost="{1}{G}{W}", identity="GW"),
        _row("Spell", cost="{G}"),
    ]
    profile = land_advisor.deck_profile(rows)
    assert profile["commander_pips"] == {"G": 1, "W": 1}
    assert _by_colour(profile)["W"]["pips"] == 0 and profile["total_pips"] == 1
    from commander_lab.studio.web import STATIC

    script = (STATIC / "app.js").read_text(encoding="utf-8")
    assert "commander_pips" in script
    assert "excluded from the deck figures" in script


def test_a_fetch_land_is_not_a_land_without_data() -> None:
    rows = [
        _row("Cmdr", zone="commander", identity="G"),
        _row("Fetch", type_line="Land", produced=""),  # the card data lists no mana: known
        _row("Mystery", type_line="Land", produced=None),  # no card data at all: unknown
    ]
    profile = land_advisor.deck_profile(rows)
    assert profile["lands_no_mana"] == 1
    assert profile["lands_unknown_colours"] == 1
    from commander_lab.studio.web import STATIC

    script = (STATIC / "app.js").read_text(encoding="utf-8")
    assert "Lands that do not produce mana themselves" in script
    assert "Lands without data" in script


def test_source_deck_groups_accept_both_main_and_mainboard_sections(tmp_path: Path) -> None:
    from tests.unit.test_studio_builder import _fill

    store = StudioStore.open(tmp_path / "studio")
    _fill(store, tmp_path)
    with store.connection as db:
        db.execute("UPDATE corpus_deck_card SET section = 'main' WHERE deck_id = 'd1'")
        db.execute("UPDATE corpus_deck_card SET section = 'mainboard' WHERE deck_id = 'd2'")
    groups = {g["cohort"]: g for g in land_advisor.source_deck_groups(store, ["Test Commander"])}
    everyone = groups["all"]
    assert everyone["decks_counted"] == 2
    assert everyone["lands"]["median"] == 33.0
    assert everyone["colours"]["G"]["land_sources"]["median"] == 33.0


def test_land_candidates_filters_and_sorts_by_frequency_with_unknown_last(tmp_path: Path) -> None:
    from tests.unit.test_studio_builder import _fill

    store = StudioStore.open(tmp_path / "studio")
    _fill(store, tmp_path)
    source_id = str(store.connection.execute("SELECT source_id FROM source LIMIT 1").fetchone()[0])
    with store.connection as db:
        for cid, name, oid, produced, avail in [
            ("land-tower", "Command Tower", "oid-tower", "G,U,W", 1),
            ("land-pool", "Breeding Pool", "oid-pool", "G,U", 1),
            ("land-mystery", "Mystery Cavern", "oid-mystery", None, 1),
            ("land-indeck", "Already Played Land", "oid-indeck", "G", 1),
            ("land-unowned", "Unowned Dual", "oid-unowned", "G,U", 0),
        ]:
            db.execute(
                "INSERT INTO card (card_id, oracle_id, oracle_name, color_identity, mana_cost, "
                "mana_value, type_line, oracle_text, is_basic_land, commander_legal, "
                "legality_verified_at, identity_evidence, source_id) "
                "VALUES (?, ?, ?, 'G', '', 0, 'Land', '', 0, 1, '2026-11-15', 'scryfall', ?)",
                (cid, oid, name, source_id),
            )
            db.execute(
                "INSERT INTO inventory VALUES (?, ?, ?, 0, ?, 1, 1, '2026-11-15', ?)",
                (cid, avail, avail, avail, source_id),
            )
            if produced is not None:
                db.execute(
                    "INSERT INTO scryfall_card VALUES (?, ?, ?, ?, 'normal', '', 0, 'Land', '', "
                    "'G', 'legal', 10, '', ?, NULL, NULL, 0, '2020-01-01', '', '', ?, 'SET', '1', 'exact')",
                    (oid, f"sf-{cid}", name, name, produced, source_id),
                )
        for did in ("d1", "d2"):
            db.execute(
                "INSERT INTO corpus_deck_card VALUES (?, 'Command Tower', 'oid-tower', 1, 'main', 'exact')",
                (did,),
            )
        db.execute(
            "INSERT INTO corpus_deck_card VALUES ('d1', 'Breeding Pool', 'oid-pool', 1, 'main', 'exact')"
        )
        for did in ("d1", "d2", "d3"):
            db.execute(
                "INSERT INTO corpus_deck_card VALUES (?, 'Already Played Land', 'oid-indeck', 1, 'main', 'exact')",
                (did,),
            )

    cands = land_advisor.land_candidates(
        store,
        ["Test Commander"],
        deck_cards=["Already Played Land", "Forest"],
        cohort="all",
        min_share=0.20,
    )
    names = [c["name"] for c in cands]
    # Basic land (Forest), in-deck land (Already Played Land), 0-available land (Unowned Dual),
    # and 0-hit Mystery Cavern (0 / 3 < 0.20) are excluded at min_share=0.20.
    assert "Forest" not in names
    assert "Already Played Land" not in names
    assert "Unowned Dual" not in names
    assert "Mystery Cavern" not in names
    assert names == ["Command Tower", "Breeding Pool"]

    # With min_share=0.0, Mystery Cavern is included with decks=0, share=0.0 (populated cohort),
    # and its unknown produced_mana (no scryfall_card row) stays None, never [].
    cands_all = land_advisor.land_candidates(
        store,
        ["Test Commander"],
        deck_cards=["Already Played Land", "Forest"],
        cohort="all",
        min_share=0.0,
    )
    assert [c["name"] for c in cands_all] == ["Command Tower", "Breeding Pool", "Mystery Cavern"]
    by_name = {c["name"]: c for c in cands_all}
    assert by_name["Command Tower"]["colours"] == ["W", "U", "G"]
    assert by_name["Command Tower"]["decks"] == 2 and by_name["Command Tower"]["of"] == 3
    assert by_name["Mystery Cavern"]["colours"] is None
    assert by_name["Mystery Cavern"]["decks"] == 0 and by_name["Mystery Cavern"]["share"] == 0.0

    # Empty cohort (of == 0) yields unknown frequency (None) for every candidate.
    cands_empty = land_advisor.land_candidates(
        store,
        ["Test Commander"],
        deck_cards=["Already Played Land", "Forest"],
        cohort="empty_cohort",
        min_share=0.20,
    )
    assert [c["name"] for c in cands_empty] == ["Breeding Pool", "Command Tower", "Mystery Cavern"]
    assert all(c["decks"] is None and c["share"] is None and c["of"] == 0 for c in cands_empty)

    # User marks (favorite, excluded, note) never alter the order
    from commander_lab.studio import builder

    builder.set_mark(store, "land-mystery", favorite=True, excluded=False, note="top")
    builder.set_mark(store, "land-tower", favorite=False, excluded=True, note="hide")
    cands_after_marks = land_advisor.land_candidates(
        store,
        ["Test Commander"],
        deck_cards=["Already Played Land", "Forest"],
        cohort="all",
        min_share=0.20,
    )
    assert [c["name"] for c in cands_after_marks] == names


def test_five_color_producers_are_filtered_to_commander_identity() -> None:
    from commander_lab.studio import builder

    rows = [
        _row("Cmdr", zone="commander", cost="{1}{G}{W}{U}", identity="GWU"),
        _row("Command Tower", type_line="Land", produced="WUBRG"),
        _row("Arcane Signet", type_line="Artifact", produced="WUBRG"),
        _row("Plains Spell", cost="{W}"),
    ]
    profile = land_advisor.deck_profile(rows)
    by_c = _by_colour(profile)
    assert set(by_c) == {"W", "U", "G"}
    assert by_c["W"]["land_sources"] == 1
    assert by_c["U"]["other_sources"] == 1

    shape = builder.deck_shape(
        [
            {
                "zone": "commander",
                "quantity": 1,
                "color_identity": "WUG",
                "type_line": "Legendary Creature",
                "produced_mana": "",
                "mana_value": 5,
                "mana_cost": "{2}{G}{W}{U}",
            },
            {
                "zone": "main",
                "quantity": 1,
                "color_identity": "",
                "type_line": "Land",
                "produced_mana": "WUBRG",
                "mana_value": 0,
                "mana_cost": "",
            },
        ]
    )
    assert set(shape["mana_sources"]) == {"W", "U", "G"}


def test_missing_type_line_is_unknown_type_not_nonland() -> None:
    # #2310 unknown semantics: a card without a type line is neither a land
    # nor a nonland; its cost symbols and produced mana are not counted as
    # deck pips/sources either. It is reported separately as unknown_type.
    unknown = _row("Unknown Card", quantity=2, cost="{G}{G}", produced="G")
    unknown["type_line"] = None
    rows = [
        _row("Cmdr", zone="commander", identity="G"),
        _row("Forest", type_line="Basic Land — Forest", produced="G"),
        _row("Green Spell", cost="{G}"),
        unknown,
        _row("Blank Type", quantity=1, type_line="  ", cost="{G}"),
    ]
    profile = land_advisor.deck_profile(rows)
    assert profile["unknown_type"] == 3
    assert profile["lands"] == 1
    assert profile["nonland"] == 1
    colours = _by_colour(profile)
    assert colours["G"]["pips"] == 1
    assert profile["total_pips"] == 1
    assert colours["G"]["land_sources"] == 1
    assert colours["G"]["other_sources"] == 0
    assert profile["modal_land_backs"] == 0
