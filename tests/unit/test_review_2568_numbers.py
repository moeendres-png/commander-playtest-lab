"""Review 2026-12-24 (#2568): figures that were wrong or showed unknown as known."""

from __future__ import annotations

from commander_lab.mana_analysis import ManaAnalyzer
from commander_lab.studio import postgame
from tests.unit.test_mana_analysis import ROOT, _rogshai_deck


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


def test_a_land_without_card_text_is_reported_as_tapped_unknown() -> None:
    analyzer = ManaAnalyzer(ROOT)
    deck = _rogshai_deck()
    index = next(i for i, c in enumerate(deck.cards) if c.is_land and len(c.produces_colors) > 1)
    cards = list(deck.cards)
    cards[index] = cards[index].model_copy(update={"oracle_name": "Unowned Test Land"})
    changed = deck.model_copy(update={"cards": type(deck.cards)(cards)})
    assert analyzer.unknown_tapped_lands(changed) == ("Unowned Test Land",)
    assert analyzer.unknown_tapped_lands(deck) == ()
