"""Card duel: two cards side by side, observed only (#1404 option 3, "A oder B?").

For each of the two cards: roles, mana value, type, how many source decks of the commander in
the chosen group play it (``decks`` of ``of``), and how well it fits the rest of the deck as
observed in those decks:

    fit(X) = average, over the source decks that play X, of the share of the deck's other cards
             (without the two duel cards, the commander and basic lands) they also play
    baseline = the same average over all source decks of the group

``fit`` above ``baseline`` means: decks that play X share more of your other cards than the
group does on average. It is an observation of co-occurrence, never "better". A card no source
deck of the group plays has ``fit`` unknown (``None``), not 0. Groups under 30 decks are
flagged. Counting reuses the cached source-deck index of ``similar_decks`` (non-duplicate
decks, counted sections, every spelling merged into the card it names through the casefolded
``universe.spelling_owners``, without basics and commander). "Unknown" follows the builder's
convention (``builder.pool_cards`` ``decks_known``): no source deck of the commander names the
card under any spelling.
"""

from __future__ import annotations

from collections.abc import Sequence

from . import builder, universe
from .similar_decks import _basic_oracle_names, _canonical_or_raw, _commander_source_index
from .store import StudioStore

SCHEMA = "studio-card-duel-1"


def card_duel(
    store: StudioStore,
    commander_names: Sequence[str],
    *,
    deck_card_ids: Sequence[str],
    card_a: str,
    card_b: str,
    cohort: str = builder.ALL_DECKS,
) -> dict[str, object]:
    """The duel of ``card_a`` and ``card_b`` against the deck ``deck_card_ids``."""
    if not commander_names:
        raise ValueError("commander is required")
    db = store.connection
    requested = {*deck_card_ids, card_a, card_b}
    facts = {
        str(row["card_id"]): row
        for row in db.execute(
            "SELECT card_id, oracle_name, oracle_id, mana_value, type_line, mana_cost "
            f"FROM card_fact WHERE card_id IN ({','.join('?' * len(requested))})",
            tuple(requested),
        )
    }
    # Purchase-pool keys exist before adding to a draft materializes them.
    # Read the same catalog without writing inventory, including context cards
    # so the fit denominator does not depend on which cards were saved before.
    prefix = "scryfall:"
    public = {key.removeprefix(prefix) for key in requested if key.startswith(prefix)}
    if public:
        for key in requested & facts.keys():
            if key.startswith(prefix) and key.removeprefix(prefix) != facts[key]["oracle_id"]:
                raise KeyError(key)
        for row in db.execute(
            "SELECT oracle_id, name AS oracle_name, mana_value, type_line, mana_cost "
            f"FROM scryfall_card WHERE oracle_id IN ({','.join('?' * len(public))})",
            tuple(public),
        ):
            facts.setdefault(prefix + str(row["oracle_id"]), row)
    for card_id in (card_a, card_b):
        if card_id not in facts:
            raise KeyError(card_id)
    owners = universe.spelling_owners(store)
    basics = _basic_oracle_names(store)
    commanders_cf = {name.casefold() for name in commander_names}

    def canonical(card_id: str) -> str:
        return _canonical_or_raw(owners, str(facts[card_id]["oracle_name"]))

    duel_names = {canonical(card_a), canonical(card_b)}
    others = {
        name
        for name in (canonical(cid) for cid in deck_card_ids if cid in facts)
        if name not in duel_names
        and name.casefold() not in basics
        and name.casefold() not in commanders_cf
    }

    index = _commander_source_index(store, commander_names)
    decks = index["decks"]
    cohorts = index["cohorts_by_deck"]
    postings = index["postings"]
    members = {i for i, deck in enumerate(decks) if cohort in cohorts.get(deck["deck_id"], set())}
    of = len(members)

    def average_share(deck_indices: set[int]) -> float | None:
        if not deck_indices or not others:
            return None
        hits = sum(len(deck_indices.intersection(postings.get(name, ()))) for name in others)
        return round(hits / (len(deck_indices) * len(others)), 4)

    baseline = average_share(members)
    roles: dict[str, list[str]] = {}
    for row in db.execute(
        "SELECT oracle_id, role FROM card_role WHERE oracle_id IN (?, ?) ORDER BY role",
        (facts[card_a]["oracle_id"], facts[card_b]["oracle_id"]),
    ):
        roles.setdefault(str(row["oracle_id"]), []).append(str(row["role"]))

    def roles_for(card_id: str) -> list[str]:
        oracle = facts[card_id]["oracle_id"]
        return roles.get(str(oracle), []) if oracle else []

    def side(card_id: str) -> dict[str, object]:
        name = canonical(card_id)
        playing = members.intersection(postings.get(name, ()))
        # A card absent from the index is named by no source deck of the commander: unknown.
        known = of > 0 and name in postings
        decks_count = len(playing) if known else None
        return {
            "card_id": card_id,
            "name": str(facts[card_id]["oracle_name"]),
            "mana_cost": facts[card_id]["mana_cost"],
            "mana_value": facts[card_id]["mana_value"],
            "group": builder.main_type(facts[card_id]["type_line"]),
            "roles": roles_for(card_id),
            "in_deck": card_id in set(deck_card_ids),
            "decks": decks_count,
            "of": of,
            "share": None if decks_count is None or not of else round(decks_count / of, 4),
            "fit": average_share(playing) if known else None,
            "fit_decks": len(playing) if known else None,
            "small": known and len(playing) < builder.SMALL_DENOMINATOR,
        }

    a_side = side(card_a)
    b_side = side(card_b)
    return {
        "schema": SCHEMA,
        "cohort": {"key": cohort, "decks": of, "small": of < builder.SMALL_DENOMINATOR},
        "other_cards": len(others),
        "baseline": baseline,
        "a": a_side,
        "b": b_side,
        "shared_roles": sorted(set(roles_for(card_a)) & set(roles_for(card_b))),
        "meaning": (
            "Beobachtet, nicht „besser“: Passung = durchschnittlicher Anteil deiner übrigen "
            "Karten (ohne die beiden, Commander und Standardländer) in den Quelldecks, die die "
            "Karte spielen; Grundwert = derselbe Anteil über alle Quelldecks der Gruppe."
        ),
    }
