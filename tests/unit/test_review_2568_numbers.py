"""Review 2026-12-24 (#2568): figures that were wrong or showed unknown as known."""

from __future__ import annotations

import itertools
import json
from pathlib import Path

import pytest

from commander_lab.mana_analysis import ManaAnalyzer
from commander_lab.studio import StudioStore, castability, catalog, packages, postgame, tokens
from commander_lab.studio.decks import RevisionCard, create_revision, export_deck_dossier
from tests.unit import test_studio_db_b_1404_1417 as pool
from tests.unit.test_mana_analysis import ROOT, _rogshai_deck
from tests.unit.test_studio_builder import _fill
from tests.unit.test_studio_castability import _row
from tests.unit.test_studio_db_d_overview_visual import _insert_card


def _dossier(tmp_path: Path) -> str:
    with_cards = StudioStore.open(tmp_path)
    try:
        _insert_card(
            with_cards,
            "cmd",
            "Test Chief",
            identity="G",
            mana_cost="{G}",
            mana_value=1.0,
            type_line="Legendary Creature — Elf",
        )
        _insert_card(
            with_cards,
            "bear",
            "Test Bear",
            identity="G",
            mana_cost="{2}{G}",
            mana_value=3.0,
            type_line="Creature — Bear",
        )
        _insert_card(
            with_cards,
            "land",
            "Test Land",
            identity="G",
            mana_cost="",
            mana_value=0.0,
            type_line="Land",
        )
        with with_cards.connection as db:
            db.execute("UPDATE card SET oracle_id = 'o-land' WHERE card_id = 'land'")
            db.execute(
                "INSERT INTO card_role(oracle_id, role, source_id) "
                "SELECT 'o-land', 'ramp', source_id FROM card WHERE card_id = 'land'"
            )
        revision = create_revision(
            with_cards,
            deck_id="d",
            name="D",
            cards=[
                RevisionCard("cmd", 1, "commander"),
                RevisionCard("bear", 1, "main"),
                RevisionCard("land", 3, "main"),
            ],
        )
        return export_deck_dossier(with_cards, revision)
    finally:
        with_cards.close()


def test_the_dossier_names_the_mana_value_and_counts_roles_over_all_cards(tmp_path: Path) -> None:
    md = _dossier(tmp_path)
    assert "Ø Manawert ohne Länder: 3,00" in md
    assert "**ramp:** 3 / 4 Karten" in md


def test_the_sample_hand_does_not_pay_two_colours_with_one_land() -> None:
    rows = [
        _row("Tundra", type_line="Land — Plains Island", produced_mana="WU"),
        _row("Forest", type_line="Basic Land — Forest", produced_mana="G"),
        _row("Azorius", mana_cost="{W}{U}", mana_value=2),
        _row("Hybrid", mana_cost="{B/R}{B/R}", mana_value=2),
    ]
    hand = castability.draw_sample_hand(rows)["hand"]
    castable = {card["name"]: card["castable_from_kept_lands"] for card in hand}  # type: ignore[attr-defined]
    assert castable["Azorius"] is False
    assert castable["Hybrid"] is None
    summary = castability.draw_sample_hand(rows)["summary"]
    assert summary["unknown_nonlands_in_kept"] == 1  # type: ignore[index]
    assert summary["lands_in_kept"] == 2  # type: ignore[index]


def _castable(*rows: dict[str, object]) -> dict[str, object]:
    hand = castability.draw_sample_hand(rows)["hand"]
    return {
        str(card["name"]): card["castable_from_kept_lands"]
        for card in hand  # type: ignore[attr-defined]
        if not card["is_land"]
    }


def _spell(cost: str, value: int) -> dict[str, object]:
    return _row(cost, mana_cost=cost, mana_value=value)


def test_life_or_generic_payment_is_unknown_and_not_unpayable() -> None:
    spells = [_spell("{U/P}", 1), _spell("{2/W}", 2), _spell("{G}{U/P}", 2), _spell("{3}{U/P}", 4)]
    assert _castable(*spells) == {
        "{U/P}": None,
        "{2/W}": False,
        "{G}{U/P}": False,
        "{3}{U/P}": False,
    }
    plains = _row("Plains", type_line="Basic Land — Plains", produced_mana="W")
    assert _castable(plains, *spells) == {
        "{U/P}": None,
        "{2/W}": None,
        "{G}{U/P}": False,
        "{3}{U/P}": False,
    }


@pytest.mark.parametrize(
    "land",
    [
        _row("Mystery Land", type_line="Land", produced_mana=None),
        _row(
            "Evolving Wilds",
            type_line="Land",
            oracle_text="{T}, Sacrifice this land: Search your library for a basic land card, "
            "put it onto the battlefield tapped, then shuffle.",
        ),
    ],
)
def test_a_land_of_unknown_colours_leaves_a_colour_failure_unknown(
    land: dict[str, object],
) -> None:
    assert _castable(land, _spell("{U}", 1), _spell("{1}{U}", 2)) == {"{U}": None, "{1}{U}": False}


def test_a_spell_without_a_known_cost_is_not_payable() -> None:
    plains = _row("Plains", type_line="Basic Land — Plains", produced_mana="W", quantity=2)
    assert _castable(plains, _row("No Cost", mana_value=2)) == {"No Cost": None}


def test_a_package_step_is_in_span_only_if_every_role_is(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(packages, "_format_span", lambda _raw: {"p25": 0, "p75": 0})
    store = pool._build_fixture_store(tmp_path)
    try:
        plan = packages.build_plan(
            store, [pool.COMMANDER], pool._sample_deck_entries(), cohort="tuned"
        )
        mixed = 0
        for step in plan["steps"]:  # type: ignore[attr-defined]
            known = [m for m in step["metrics"] if m.get("role") and m["span"] is not None]
            if not known:
                continue
            inside = [m["span"]["p25"] <= m["deck"] <= m["span"]["p75"] for m in known]
            mixed += any(inside) and not all(inside)
            assert (step["status"] == "IN_SPAN") == all(inside), step
        assert mixed
    finally:
        store.close()


def test_an_unknown_mana_value_gives_no_delta(tmp_path: Path) -> None:
    store = pool._build_fixture_store(tmp_path)
    try:
        args = (store, [pool.COMMANDER], pool._sample_deck_entries())
        before = packages.upgrade_path(*args, cohort="tuned")
        assert before["swap_suggestions"]
        with store.connection as db:
            db.execute("UPDATE card SET mana_value = NULL")
            db.execute("UPDATE scryfall_card SET mana_value = NULL")
        after = packages.upgrade_path(*args, cohort="tuned")
        for swap in after["swap_suggestions"]:  # type: ignore[attr-defined]
            for alt in swap["alternatives"]:
                assert alt["mana_value"] is None and alt["mv_delta"] is None
    finally:
        store.close()


def test_cards_on_the_battlefield_are_not_drawn_cards() -> None:
    def frame(hand: list[str], battlefield: list[object]) -> dict[str, object]:
        return {"players": [{"seat": 0, "hand": hand, "battlefield": battlefield}]}

    frames = [
        frame(["Forest"], []),
        frame([], ["Forest", {"name": "Treasure Token", "is_token": True}, "Plains"]),
    ]
    drawn, cast, _ = postgame._extract_card_activity(frames, None, 0)
    assert drawn == ["Forest"]
    assert cast == ["Forest"]


def test_a_token_of_the_same_name_but_another_type_is_not_shown_as_this_one(
    tmp_path: Path,
) -> None:
    store = StudioStore.open(tmp_path / "studio")
    try:
        _fill(store, tmp_path)
        base = {"object": "card", "color_identity": ["G"], "games": ["paper"]}
        records = [
            {
                **base,
                "id": "scry-card-0100",
                "oracle_id": "oracle-0100",
                "name": "Filler 00",
                "layout": "normal",
                "type_line": "Sorcery",
                "legalities": {"commander": "legal"},
                "all_parts": [
                    {
                        "id": "not-stored",
                        "component": "token",
                        "name": "Beast",
                        "type_line": "Token Creature — Beast",
                    }
                ],
            },
            {
                **base,
                "id": "other-beast",
                "oracle_id": "oracle-beast",
                "name": "Beast",
                "layout": "token",
                "type_line": "Token Artifact Creature — Beast",
                "power": "4",
                "toughness": "4",
            },
        ]
        bulk = tmp_path / "bulk.jsonl"
        bulk.write_text("".join(json.dumps(r) + "\n" for r in records), encoding="utf-8")
        catalog.import_scryfall_oracle(store, bulk)
        card_id = store.connection.execute(
            "SELECT card_id FROM card WHERE oracle_name = 'Filler 00'"
        ).fetchone()[0]
        result = tokens.deck_tokens(store, [RevisionCard(card_id, 1, "main")])
        text = json.dumps(result)
        assert "PARTIAL_ALL_PARTS" in text
        assert '"power": "4"' not in text
    finally:
        store.close()


def test_a_land_without_card_text_is_reported_as_tapped_unknown() -> None:
    analyzer = ManaAnalyzer(ROOT)
    deck = _rogshai_deck()
    index = next(i for i, c in enumerate(deck.cards) if c.is_land and len(c.produces_colors) > 1)
    cards = list(deck.cards)
    cards[index] = cards[index].model_copy(update={"oracle_name": "Unowned Test Land"})
    changed = deck.model_copy(update={"cards": type(deck.cards)(cards)})
    assert analyzer.unknown_tapped_lands(changed) == ("Unowned Test Land",)
    assert analyzer.unknown_tapped_lands(deck) == ()


def test_a_package_step_with_a_role_without_span_is_not_in_span(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    spans = itertools.cycle([{"p25": 0, "p75": 999}, None])
    monkeypatch.setattr(packages, "_format_span", lambda _raw: next(spans))
    store = pool._build_fixture_store(tmp_path)
    try:
        plan = packages.build_plan(
            store, [pool.COMMANDER], pool._sample_deck_entries(), cohort="tuned"
        )
        partly_known = 0
        for step in plan["steps"]:  # type: ignore[attr-defined]
            roles = [m for m in step["metrics"] if m.get("role")]
            if len({m["span"] is None for m in roles}) == 2:
                partly_known += 1
                assert step["status"] == "CHECK", step
        assert partly_known
    finally:
        store.close()
