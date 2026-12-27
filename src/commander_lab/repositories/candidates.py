from __future__ import annotations

import json
from pathlib import Path

from commander_lab.deck_registry import DeckPolicyRegistry, load_deck_policy_registry


def inventory_rows(
    root: Path,
    *,
    registry: DeckPolicyRegistry | None = None,
) -> list[dict[str, object]]:
    deck_registry = registry or load_deck_policy_registry(root)
    path = deck_registry.source_path("inventory_snapshot", required=False)
    if not path.is_file():
        return []
    payload = json.loads(path.read_text(encoding="utf-8"))
    cards = payload.get("cards", [])
    return [dict(row) for row in cards if isinstance(row, dict)]


def load_current_optimization_availability(
    root: str | Path,
    *,
    registry: DeckPolicyRegistry | None = None,
) -> dict[str, int]:
    """Load current free availability through the deck decision registry.

    Historical release deltas remain separate from the sealed J-P5 source and may add copies back
    to the free pool only when their declared active scope exactly matches the live registry.
    """

    root_path = Path(root).resolve()
    deck_registry = registry or load_deck_policy_registry(root_path)
    path = deck_registry.source_path("optimization_availability", required=False)
    if not path.is_file():
        return {}
    payload = json.loads(path.read_text(encoding="utf-8"))
    raw_cards = payload.get("cards", {})
    if not isinstance(raw_cards, dict):
        raise ValueError("current optimization availability has no cards mapping")
    cards = {str(name): max(0, int(quantity)) for name, quantity in raw_cards.items()}

    release_path = deck_registry.source_path("inactive_release_delta", required=False)
    if not release_path.is_file():
        return cards
    release = json.loads(release_path.read_text(encoding="utf-8"))
    release_active = release.get("active_own_decks")
    if not isinstance(release_active, list):
        raise ValueError("inactive release delta has no active_own_decks list")
    if tuple(str(value) for value in release_active) != deck_registry.active_deck_ids:
        raise ValueError("inactive release delta active scope disagrees with live deck registry")

    inactive_raw = release.get("inactive_former_own_decks", ())
    if not isinstance(inactive_raw, list):
        raise ValueError("inactive release delta has invalid inactive_former_own_decks")
    inactive = {str(value) for value in inactive_raw}
    if inactive.intersection(deck_registry.active_deck_ids):
        raise ValueError("inactive release delta overlaps the live active own-deck scope")

    released = release.get("released_allocations", {})
    if not isinstance(released, dict):
        raise ValueError("released_allocations must be a mapping")
    for name, quantity in released.items():
        amount = int(quantity)
        if amount < 0:
            raise ValueError(f"negative released allocation for {name}")
        cards[str(name)] = cards.get(str(name), 0) + amount
    return cards
