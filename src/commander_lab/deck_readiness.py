"""Deck readiness: which cards of a deck the simulator cannot play well yet (#834).

A deck variant often adds cards outside the current card data. A card missing
from the XMage card facts is unknown to the structural tools; a card missing
from the pilot card knowledge is played by the pilots without strategic roles.
Checking readiness *before* anyone spends hours of full games on a deck keeps
a variant comparison from silently measuring "unknown card" instead of the card.
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum
from functools import lru_cache
from pathlib import Path

from commander_lab.agents.card_knowledge import card_facts as pilot_card_facts
from commander_lab.engine.structural.card_facts import (
    CARD_FACTS_SCHEMA_VERSION,
    apply_retained_lookup,
    engine_lookup_key,
    fact_name_index,
)
from commander_lab.models import RulesDeckInput

_ROOT = Path(__file__).resolve().parents[2]
_CARD_FACTS_PATH = _ROOT / "data/cards/xmage_card_facts.json"
_PILOT_KNOWLEDGE_PATH = _ROOT / "data/cards/pilot_card_knowledge.json"


class CardReadinessStatus(StrEnum):
    """What the simulator knows about one card of a deck."""

    OK = "OK"
    NO_CARD_FACTS = "NO_CARD_FACTS"
    KNOWN_MISSING_IN_XMAGE = "KNOWN_MISSING_IN_XMAGE"
    NO_PILOT_KNOWLEDGE = "NO_PILOT_KNOWLEDGE"


@dataclass(frozen=True)
class CardReadiness:
    """The readiness of one unique card name of a deck."""

    name: str
    status: CardReadinessStatus


@dataclass(frozen=True)
class DeckReadiness:
    """The readiness of a whole deck: ready only when every card is OK."""

    deck_id: str
    cards: tuple[CardReadiness, ...]
    counts: dict[CardReadinessStatus, int]
    ready: bool


#: How to fix a card that is not ready, named for the human CLI output.
FIX_HINTS: dict[CardReadinessStatus, str] = {
    CardReadinessStatus.NO_CARD_FACTS: (
        "re-export the XMage card facts: python scripts/export_xmage_card_facts.py"
    ),
    CardReadinessStatus.KNOWN_MISSING_IN_XMAGE: (
        "the pinned XMage engine has no facts for this card; "
        "re-export with scripts/export_xmage_card_facts.py after an engine update"
    ),
    CardReadinessStatus.NO_PILOT_KNOWLEDGE: (
        "teach the pilots this card: python scripts/build_pilot_card_knowledge.py"
    ),
}


_LARGE_FACTS_CACHE_MIN_BYTES = 262_144


@dataclass(frozen=True)
class _FactsIndex:
    facts_keys: frozenset[str]
    missing_keys: frozenset[str]
    ambiguous_keys: frozenset[str]


def _parse_facts_index(facts_path: Path) -> _FactsIndex:
    facts_payload = json.loads(facts_path.read_text(encoding="utf-8"))
    if facts_payload.get("schema_version") != CARD_FACTS_SCHEMA_VERSION:
        raise ValueError(
            f"unsupported card facts schema in {facts_path}: {facts_payload.get('schema_version')}"
        )
    cards_map = facts_payload.get("cards", {})
    if not isinstance(cards_map, dict) or not all(isinstance(name, str) for name in cards_map):
        raise ValueError("card facts cards must be a mapping")
    index = fact_name_index(set(cards_map), facts_payload.get("aliases", {}))
    apply_retained_lookup(index, cards_map, facts_payload.get("retained_lookup", {}))
    missing_list = facts_payload.get("missing", [])
    ambiguous = facts_payload.get("ambiguous", [])
    if not isinstance(missing_list, list) or not all(
        isinstance(name, str) for name in missing_list
    ):
        raise ValueError("card facts missing names must be a list")
    if not isinstance(ambiguous, list) or not all(isinstance(name, str) for name in ambiguous):
        raise ValueError("card facts ambiguous names must be a list")
    return _FactsIndex(
        facts_keys=frozenset(index),
        missing_keys=frozenset(engine_lookup_key(name) for name in missing_list),
        ambiguous_keys=frozenset(engine_lookup_key(name) for name in ambiguous),
    )


@lru_cache(maxsize=8)
def _cached_facts_index(
    resolved_path: Path, dev: int, ino: int, mtime_ns: int, size: int
) -> _FactsIndex:
    return _parse_facts_index(resolved_path)


def _facts_index_for(facts_path: Path) -> _FactsIndex:
    resolved = facts_path.resolve()
    stat = resolved.stat()
    if stat.st_size < _LARGE_FACTS_CACHE_MIN_BYTES:
        return _parse_facts_index(resolved)
    return _cached_facts_index(resolved, stat.st_dev, stat.st_ino, stat.st_mtime_ns, stat.st_size)


class _CardData:
    """The two card-data files, indexed the way the exporters key them."""

    def __init__(self, facts_path: Path, pilot_knowledge_path: Path) -> None:
        index = _facts_index_for(facts_path)
        self._facts_keys = index.facts_keys
        self._missing_keys = index.missing_keys
        self._ambiguous_keys = index.ambiguous_keys
        if not pilot_knowledge_path.is_file():
            raise FileNotFoundError(f"pilot card knowledge not found: {pilot_knowledge_path}")
        self._pilot_knowledge_path = pilot_knowledge_path

    def status_of(self, name: str) -> CardReadinessStatus:
        key = engine_lookup_key(name)
        if key in self._ambiguous_keys:
            return CardReadinessStatus.NO_CARD_FACTS
        if key in self._facts_keys:
            if pilot_card_facts(name, self._pilot_knowledge_path) is None:
                return CardReadinessStatus.NO_PILOT_KNOWLEDGE
            return CardReadinessStatus.OK
        if key in self._missing_keys:
            return CardReadinessStatus.KNOWN_MISSING_IN_XMAGE
        return CardReadinessStatus.NO_CARD_FACTS


def check_deck(
    deck: RulesDeckInput,
    *,
    facts_path: Path | None = None,
    pilot_knowledge_path: Path | None = None,
) -> DeckReadiness:
    """Readiness of every card of *deck* against the card data files.

    Each unique card name (commanders, mainboard, sideboard) gets one of OK,
    NO_CARD_FACTS, KNOWN_MISSING_IN_XMAGE or NO_PILOT_KNOWLEDGE. The deck is
    ready only when every card is OK. Name lookup mirrors the exporters:
    ``engine_lookup_key``, with complete names resolved only by known cards or explicit aliases.
    """
    data = _CardData(facts_path or _CARD_FACTS_PATH, pilot_knowledge_path or _PILOT_KNOWLEDGE_PATH)
    cards = tuple(
        CardReadiness(name=name, status=data.status_of(name))
        for name in dict.fromkeys([*deck.commander_names, *deck.mainboard, *deck.sideboard])
    )
    counts = {status: 0 for status in CardReadinessStatus}
    for card in cards:
        counts[card.status] += 1
    return DeckReadiness(
        deck_id=deck.deck_id,
        cards=cards,
        counts=counts,
        ready=all(card.status is CardReadinessStatus.OK for card in cards),
    )


@dataclass(frozen=True)
class VariantReadiness:
    """The cards a variant adds or removes that the pilots cannot play well.

    A verdict about a variant measures the difference between the two decks. When a card
    that differs is not ready, the pilot plays it as a spell without cost or role, so the
    verdict compares "unknown card" with the card it replaces, not the two cards.
    """

    variant_id: str
    baseline_id: str
    added: tuple[CardReadiness, ...]
    removed: tuple[CardReadiness, ...]

    @property
    def comparable(self) -> bool:
        return not self.added and not self.removed


def compare_readiness(baseline: DeckReadiness, variant: DeckReadiness) -> VariantReadiness:
    """Which cards of *variant* that differ from *baseline* are not ready (and vice versa)."""
    in_baseline = {card.name for card in baseline.cards}
    in_variant = {card.name for card in variant.cards}
    return VariantReadiness(
        variant_id=variant.deck_id,
        baseline_id=baseline.deck_id,
        added=tuple(
            card
            for card in variant.cards
            if card.name not in in_baseline and card.status is not CardReadinessStatus.OK
        ),
        removed=tuple(
            card
            for card in baseline.cards
            if card.name not in in_variant and card.status is not CardReadinessStatus.OK
        ),
    )


def readiness_payload(
    contenders: Sequence[RulesDeckInput], opponents: Sequence[RulesDeckInput]
) -> dict[str, dict[str, dict[str, object]]]:
    """The readiness of every deck of a comparison and what it means for each variant verdict.

    The first contender is the baseline. ``variants`` lists, per other contender, the cards
    it adds or removes that are not ready; ``comparable`` is false when there is one.
    """
    reports = {deck.deck_id: check_deck(deck) for deck in (*contenders, *opponents)}

    def card_rows(cards: Sequence[CardReadiness]) -> list[dict[str, str]]:
        return [{"name": card.name, "status": card.status.value} for card in cards]

    decks: dict[str, dict[str, object]] = {
        deck.deck_id: {
            "role": "contender" if index < len(contenders) else "opponent",
            "ready": reports[deck.deck_id].ready,
            "counts": {s.value: n for s, n in reports[deck.deck_id].counts.items()},
            "not_ready": card_rows(
                [c for c in reports[deck.deck_id].cards if c.status is not CardReadinessStatus.OK]
            ),
        }
        for index, deck in enumerate((*contenders, *opponents))
    }
    variants: dict[str, dict[str, object]] = {}
    if contenders:
        baseline = reports[contenders[0].deck_id]
        for deck in contenders[1:]:
            compared = compare_readiness(baseline, reports[deck.deck_id])
            variants[deck.deck_id] = {
                "baseline": compared.baseline_id,
                "comparable": compared.comparable,
                "added_not_ready": card_rows(compared.added),
                "removed_not_ready": card_rows(compared.removed),
            }
    return {"decks": decks, "variants": variants}


def format_deck_report(label: str, report: DeckReadiness) -> str:
    """Human-readable readiness report for one deck, with fix hints."""
    state = "READY" if report.ready else "NOT READY"
    lines = [f"{label}: {report.deck_id} is {state}"]
    for status in CardReadinessStatus:
        if status is CardReadinessStatus.OK:
            continue
        names = [card.name for card in report.cards if card.status is status]
        if names:
            lines.append(f"  {status.value} ({len(names)}): {', '.join(names)}")
            lines.append(f"    fix: {FIX_HINTS[status]}")
    return "\n".join(lines)


__all__ = [
    "FIX_HINTS",
    "CardReadiness",
    "CardReadinessStatus",
    "DeckReadiness",
    "VariantReadiness",
    "check_deck",
    "compare_readiness",
    "format_deck_report",
    "readiness_payload",
]


def main(argv: list[str] | None = None) -> int:
    """Readiness entrypoint for a normalized Commander deck snapshot.

    Usage: python -m commander_lab.deck_readiness data/decks/deckbau/my_deck.json
    """
    import argparse
    import sys

    from commander_lab.engine.rules.project import load_rules_deck_snapshot

    parser = argparse.ArgumentParser(description="Validate deck card-facts and pilot readiness")
    parser.add_argument("decks", type=Path, nargs="+")
    parser.add_argument("--json", action="store_true", help="machine-readable readiness report")
    args = parser.parse_args(argv)
    entries: list[tuple[Path, DeckReadiness]] = []
    for path in args.decks:
        try:
            deck = load_rules_deck_snapshot(path)
            report = check_deck(deck)
        except (OSError, ValueError, KeyError) as exc:
            print(f"{path}: cannot validate deck: {exc}", file=sys.stderr)
            return 2
        entries.append((path, report))

    ready = all(report.ready for _, report in entries)
    if args.json:
        payload = {
            "ready": ready,
            "decks": [
                {
                    "path": str(path),
                    "deck_id": report.deck_id,
                    "ready": report.ready,
                    "counts": {
                        status.value: report.counts[status] for status in CardReadinessStatus
                    },
                    "cards": [
                        {"name": card.name, "status": card.status.value} for card in report.cards
                    ],
                }
                for path, report in entries
            ],
        }
        print(json.dumps(payload, indent=2, sort_keys=True))
    else:
        print("\n\n".join(format_deck_report(str(path), report) for path, report in entries))
    return 0 if ready else 1


if __name__ == "__main__":
    raise SystemExit(main())
