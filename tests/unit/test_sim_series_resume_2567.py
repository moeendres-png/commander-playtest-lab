"""SIMULATE series: card counts, persistence and resume (Refs #2567, review R2-simulate)."""

from __future__ import annotations

from commander_lab.studio.simulations import GameSummary, aggregate_batch_results


def _game(seed: int, *, offered: bool, cast: bool) -> GameSummary:
    return GameSummary(
        game_id=f"batch-x-s{seed}",
        seed=seed,
        status="finished",
        observed_cards={
            "Craterhoof Behemoth": {"offered": offered, "cast": cast, "cast_count": int(cast)}
        },
    )


def test_offered_and_cast_are_counted_per_game_never_as_a_difference_of_totals() -> None:
    """R2-09: one game offered but not cast plus one cast without ever seen in hand is one
    rotted game and no cast after an offer, not 0 and 1."""
    games = [_game(1, offered=True, cast=False), _game(2, offered=False, cast=True)]
    cards = aggregate_batch_results(games)["cards"]
    assert isinstance(cards, list)
    card = cards[0]
    assert card["games_offered"] == 1
    assert card["games_cast_after_offer"] == 0
    assert card["games_rotted"] == 1
    assert card["cast_count"] == 1


def test_cast_after_offer_never_exceeds_the_offered_games() -> None:
    games = [_game(seed, offered=False, cast=True) for seed in (1, 2, 3)]
    games.append(_game(4, offered=True, cast=True))
    cards = aggregate_batch_results(games)["cards"]
    assert isinstance(cards, list)
    card = cards[0]
    assert (card["games_cast_after_offer"], card["games_offered"]) == (1, 1)
    assert card["games_rotted"] == 0
