"""Readers for the rules-visible state that the full-game pilot modules share."""

from __future__ import annotations

from collections.abc import Mapping


def dict_entries(value: object) -> list[dict[str, object]]:
    """The object entries of a state array; empty for anything that is not an array."""
    return [item for item in value if isinstance(item, dict)] if isinstance(value, list) else []


def actor_entry(state: Mapping[str, object]) -> Mapping[str, object] | None:
    """The acting seat's own player entry, ``None`` when the state does not show it."""
    actor_id = str(state.get("actor_id", ""))
    for player in dict_entries(state.get("players")):
        if player.get("is_actor") is True or str(player.get("player_id", "")) == actor_id:
            return player
    return None
