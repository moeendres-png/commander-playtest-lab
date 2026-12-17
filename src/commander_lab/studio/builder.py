"""Read models and working state of the deck builder.

Everything here is counted from stored rows. A figure about source decks always comes with
its denominator; nothing here rates a card.
"""

from __future__ import annotations

import functools
import json
import math
import re
import sqlite3
import threading
from collections import Counter
from collections.abc import Iterable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from statistics import median
from typing import TYPE_CHECKING

from commander_lab.deck_readiness import (
    _CARD_FACTS_PATH,
    _PILOT_KNOWLEDGE_PATH,
    _CardData,
)

from . import cache, tam_shortlist_store
from .answer_cache import ContentStamp, content_stamp
from .decks import RevisionCard, color_set, list_rows
from .german_names import load_german_names
from .store import BINDING_KINDS, StudioStore, ensure_scryfall_cards, now_utc
from .tam_shortlist import ShortlistRefused, VariantView

if TYPE_CHECKING:
    from .strength import StrengthSettings


@functools.lru_cache(maxsize=1)
def _sim_card_data() -> _CardData:
    return _CardData(_CARD_FACTS_PATH, _PILOT_KNOWLEDGE_PATH)


@functools.lru_cache(maxsize=4096)
def sim_readiness_status(card_name: str) -> str:
    """Simulator readiness of ``card_name`` against the repo XMage card facts and pilot catalog."""
    try:
        return _sim_card_data().status_of(card_name).value
    except (OSError, ValueError):
        return "UNKNOWN"


def warm_up() -> None:
    """Load the simulator card data once (about a second), so the first pool request of a
    running Studio does not pay for it. Safe to call from a background thread."""
    sim_readiness_status("Sol Ring")


def sim_readiness_available() -> bool:
    """Whether the repo card-fact files behind the readiness status can be read at all."""
    try:
        _sim_card_data()
    except (OSError, ValueError):
        return False
    return True


def _sim_readiness_summary(cards: list[dict[str, object]]) -> dict[str, object]:
    by_status = Counter(str(card["sim_status"]) for card in cards)
    return {
        "available": sim_readiness_available(),
        "ready": by_status.get("OK", 0),
        "total": len(cards),
        "by_status": dict(sorted(by_status.items())),
    }


ALL_DECKS = "all"
SMALL_DENOMINATOR = 30
# Zukauf pool (#1648, Co-Lead decision 2026-11-20). A card outside the collection joins the
# pool when it stands in at least this share (percent) of the counted source decks bound to the
# commander (n/N, N = ``cohort_sizes`` "all"). One deck is noise, not relevance: for Chulane
# 2,556 cards stand in exactly one of 10,128 decks; 2 % are about 200 of them. Adjustable
# within 1-5 % with measured figures only.
UNOWNED_MIN_CORPUS_PCT = 2
# ... or when an EDHREC inclusion figure of this commander rests on at least this many decks
# (the same limit under which the Studio calls a denominator small).
UNOWNED_MIN_EDHREC_DENOMINATOR = SMALL_DENOMINATOR
# Shown for a Zukauf card inside a counted universe: the spread counts collection cards only.
UNOWNED_NOT_COUNTED = (
    "nicht gezählt: Karte außerhalb der Sammlung (das Zählergebnis umfasst nur Sammlungskarten)"
)
_TYPE_ORDER = (
    "Land", "Creature", "Planeswalker", "Battle", "Artifact", "Enchantment", "Instant", "Sorcery",
)  # fmt: skip
_SYMBOL = re.compile(r"\{([^}]+)\}")


def main_type(type_line: str | None) -> str:
    """The group a card is listed under: the first fitting type of its front face."""
    front = (type_line or "").split(" // ")[0]
    for name in _TYPE_ORDER:
        if name in front:
            return name
    return "Other"


def _parse_keywords(raw: object) -> list[str]:
    """Parse stored Scryfall keywords (JSON list or comma text) into clean strings."""
    if isinstance(raw, list):
        return [str(item).strip() for item in raw if str(item).strip()]
    if not raw:
        return []
    text = str(raw).strip()
    if not text:
        return []
    if text.startswith("["):
        try:
            loaded = json.loads(text)
            if isinstance(loaded, list):
                return [str(item).strip() for item in loaded if str(item).strip()]
        except ValueError:
            pass
    return [part.strip() for part in text.split(",") if part.strip()]


def bound_to(kind: str, column: str, commander_names: Sequence[str]) -> tuple[str, list[str]]:
    """SQL condition (starting with ``AND``) and its parameters: the row whose key is
    ``column`` is bound to every named commander. Source data is never read without it, so
    the figures of two commanders cannot be mixed. No commander means no row."""
    if kind not in BINDING_KINDS:
        raise ValueError(kind)
    if not commander_names:
        return " AND 0", []
    one = (
        " AND EXISTS (SELECT 1 FROM commander_binding cb WHERE "
        f"cb.kind = '{kind}' AND cb.key = {column} AND cb.commander_name = ?)"
    )
    # Exactly the named commanders: a row bound to a pair is not a row of one of them.
    exact = (
        " AND (SELECT COUNT(*) FROM commander_binding cb WHERE "
        f"cb.kind = '{kind}' AND cb.key = {column}) = {len(set(commander_names))}"
    )
    return one * len(commander_names) + exact, [str(name) for name in commander_names]


def corpus_binding(store: StudioStore, commander_names: Sequence[str]) -> dict[str, object]:
    """How many distinct source decks are bound to the commander, to another one, or to none."""
    db = store.connection
    bound, bound_args = bound_to("corpus_deck", "d.deck_id", commander_names)
    total = int(
        db.execute("SELECT COUNT(*) FROM corpus_deck WHERE duplicate_of IS NULL").fetchone()[0]
    )
    mine = int(
        db.execute(
            f"SELECT COUNT(*) FROM corpus_deck d WHERE d.duplicate_of IS NULL{bound}", bound_args
        ).fetchone()[0]
    )
    unbound = int(
        db.execute(
            "SELECT COUNT(*) FROM corpus_deck d WHERE d.duplicate_of IS NULL AND NOT EXISTS "
            "(SELECT 1 FROM commander_binding cb WHERE cb.kind = 'corpus_deck' "
            "AND cb.key = d.deck_id)"
        ).fetchone()[0]
    )
    return {
        "commander": list(commander_names),
        "bound_decks": mine,
        "other_commander_decks": total - mine - unbound,
        "unbound_decks": unbound,
    }


def list_commanders(
    store: StudioStore, *, include_collection: bool = False
) -> list[dict[str, object]]:
    """Commanders the Studio knows: those of saved decks and those source data is bound to.

    ``in_collection`` says whether the card is in the collection (the pool needs it there).
    With ``include_collection`` the Commander-legal legendary creatures of the collection are
    listed too (``has_data`` False), so a commander without any data yet can be chosen."""
    db = store.connection
    found: dict[str, dict[str, object]] = {}

    def entry(name: str) -> dict[str, object]:
        return found.setdefault(
            name, {"name": name, "saved_decks": 0, "source_decks": 0, "observation_cohorts": 0}
        )

    for row in db.execute(
        "SELECT f.oracle_name AS name, COUNT(DISTINCT b.deck_id) AS n FROM deck_branch b "
        "JOIN deck_revision_card rc ON rc.revision_id = b.revision_id AND rc.zone = 'commander' "
        "JOIN card_fact f ON f.card_id = rc.card_id GROUP BY f.oracle_name"
    ):
        entry(str(row["name"]))["saved_decks"] = int(row["n"])
    for row in db.execute(
        "SELECT cb.commander_name AS name, COUNT(*) AS n FROM commander_binding cb "
        "JOIN corpus_deck d ON d.deck_id = cb.key AND d.duplicate_of IS NULL "
        "WHERE cb.kind = 'corpus_deck' GROUP BY cb.commander_name"
    ):
        entry(str(row["name"]))["source_decks"] = int(row["n"])
    for row in db.execute(
        "SELECT commander_name AS name, COUNT(*) AS n FROM commander_binding "
        "WHERE kind = 'observation_cohort' GROUP BY commander_name"
    ):
        entry(str(row["name"]))["observation_cohorts"] = int(row["n"])
    for name, item in found.items():
        fact = db.execute(
            "SELECT card_id, color_identity FROM card_fact WHERE oracle_name = ?", (name,)
        ).fetchone()
        if fact is not None:
            owned = (
                db.execute(
                    "SELECT 1 FROM inventory WHERE card_id = ?", (str(fact["card_id"]),)
                ).fetchone()
                is not None
            )
            item["in_collection"] = owned
            item["card_id"] = str(fact["card_id"])
            item["identity"] = fact["color_identity"]
        else:
            scry = db.execute(
                "SELECT oracle_id, color_identity FROM scryfall_card "
                "WHERE name = ? OR front_name = ? LIMIT 1",
                (name, name),
            ).fetchone()
            item["in_collection"] = False
            item["card_id"] = None if scry is None else f"scryfall:{scry['oracle_id']}"
            item["identity"] = None if scry is None else scry["color_identity"]
        item["has_data"] = True
    if include_collection:
        for row in db.execute(
            "SELECT c.card_id, c.oracle_name, c.color_identity, c.type_line, c.oracle_text "
            "FROM card_fact c JOIN inventory i USING (card_id) WHERE c.commander_legal = 1"
        ):
            front = str(row["type_line"] or "").split(" // ")[0]
            legendary_creature = "Legendary" in front and "Creature" in front
            named = "can be your commander" in str(row["oracle_text"] or "").casefold()
            if (legendary_creature or named) and str(row["oracle_name"]) not in found:
                found[str(row["oracle_name"])] = {
                    "name": str(row["oracle_name"]),
                    "saved_decks": 0,
                    "source_decks": 0,
                    "observation_cohorts": 0,
                    "in_collection": True,
                    "card_id": str(row["card_id"]),
                    "identity": row["color_identity"],
                    "has_data": False,
                }
    return sorted(found.values(), key=lambda item: str(item["name"]))


def cohort_sizes(store: StudioStore, commander_names: Sequence[str]) -> dict[str, int]:
    """Distinct source decks of the commander per group: all, each play group, each named
    cohort. ``all`` means all decks bound to this commander, never all decks of the store.
    Remembered per store state and commanders (#1563); the caller gets its own dict."""
    if not commander_names:
        return {}
    return dict(
        cache.cached(
            store,
            ("cohort_sizes", tuple(commander_names)),
            lambda: _cohort_sizes_uncached(store, commander_names),
        )
    )


def _cohort_sizes_uncached(store: StudioStore, commander_names: Sequence[str]) -> dict[str, int]:
    db = store.connection
    bound, bound_args = bound_to("corpus_deck", "d.deck_id", commander_names)
    sizes = {
        ALL_DECKS: int(
            db.execute(
                f"SELECT COUNT(*) FROM corpus_deck d WHERE d.duplicate_of IS NULL{bound}",
                bound_args,
            ).fetchone()[0]
        )
    }
    for row in db.execute(
        "SELECT d.play_group, COUNT(*) AS n FROM corpus_deck d WHERE d.duplicate_of IS NULL"
        f"{bound} GROUP BY d.play_group ORDER BY n DESC",
        bound_args,
    ):
        sizes[str(row["play_group"])] = int(row["n"])
    for row in db.execute(
        "SELECT c.cohort, COUNT(*) AS n FROM corpus_cohort c JOIN corpus_deck d USING (deck_id) "
        f"WHERE d.duplicate_of IS NULL{bound} GROUP BY c.cohort ORDER BY c.cohort",
        bound_args,
    ):
        sizes[str(row["cohort"])] = int(row["n"])
    if "bracket:4" in sizes or "bracket:5" in sizes:
        tuned_n = int(
            db.execute(
                "SELECT COUNT(DISTINCT d.deck_id) FROM corpus_deck d "
                f"WHERE d.duplicate_of IS NULL{bound} AND EXISTS ("
                "SELECT 1 FROM corpus_cohort cc WHERE cc.deck_id = d.deck_id "
                "AND cc.cohort IN ('bracket:4', 'bracket:5'))",
                bound_args,
            ).fetchone()[0]
        )
        if tuned_n > 0:
            sizes["tuned"] = tuned_n
    return sizes


def _corpus_deck_ids(store: StudioStore, commander_names: Sequence[str]) -> frozenset[str]:
    """The non-duplicate source decks bound to the commander (remembered per store state)."""

    def compute() -> frozenset[str]:
        bound, bound_args = bound_to("corpus_deck", "d.deck_id", commander_names)
        return frozenset(
            str(row[0])
            for row in store.connection.execute(
                f"SELECT d.deck_id FROM corpus_deck d WHERE d.duplicate_of IS NULL{bound}",
                bound_args,
            )
        )

    return cache.cached(store, ("corpus_deck_ids", tuple(commander_names)), compute)


def corpus_deck_sets(store: StudioStore, commander_names: Sequence[str]) -> dict[str, set[str]]:
    """The decks listing each card over all non-duplicate source decks bound to the commander
    (``universe.deck_sets`` with every spelling merged into the card it names).

    The one expensive pass over the corpus behind the pool counts and the package figures,
    remembered per store state and commander so that the two share it (read-only result)."""
    from .universe import deck_sets, spelling_owners

    def compute() -> dict[str, set[str]]:
        return deck_sets(store, _corpus_deck_ids(store, commander_names), spelling_owners(store))

    return cache.cached(store, ("corpus_deck_sets", tuple(commander_names)), compute)


def _corpus_hits(store: StudioStore, commander_names: Sequence[str]) -> dict[str, dict[str, int]]:
    """``{card (oracle name): {group: decks}}`` over the non-duplicate source decks bound to the
    commander (see ``_corpus_hits_uncached``). Remembered per store state (read-only result).

    The keys depend on the collection's card names and oracle links, which an importer can
    change in place without moving ``Store.data_epoch``: so this uses the file stamp of
    ``cache``, which every commit changes."""
    return cache.cached(
        store,
        ("corpus_hits", tuple(commander_names)),
        lambda: _corpus_hits_uncached(store, commander_names),
    )


def _corpus_groups(store: StudioStore, commander_names: Sequence[str]) -> dict[str, set[str]]:
    """Deck-id sets per group (``all``, each play group, each cohort, ``tuned``) over the
    non-duplicate source decks bound to the commander. Remembered per store state (read-only)."""
    if not commander_names:
        return {}

    def compute() -> dict[str, set[str]]:
        db = store.connection
        # A commander without any bound source deck has no hits: skip the scan over the corpus
        # (the data report asks this for every commander of the collection).
        for name in set(commander_names):
            if (
                db.execute(
                    "SELECT 1 FROM commander_binding WHERE kind = 'corpus_deck' "
                    "AND commander_name = ? LIMIT 1",
                    (name,),
                ).fetchone()
                is None
            ):
                return {}
        bound, bound_args = bound_to("corpus_deck", "d.deck_id", commander_names)
        groups: dict[str, set[str]] = {ALL_DECKS: set()}
        for row in db.execute(
            f"SELECT d.deck_id, d.play_group FROM corpus_deck d WHERE d.duplicate_of IS NULL{bound}",
            bound_args,
        ):
            groups[ALL_DECKS].add(str(row["deck_id"]))
            groups.setdefault(str(row["play_group"]), set()).add(str(row["deck_id"]))
        for row in db.execute(
            "SELECT c.cohort, c.deck_id FROM corpus_cohort c JOIN corpus_deck d USING (deck_id) "
            f"WHERE d.duplicate_of IS NULL{bound}",
            bound_args,
        ):
            groups.setdefault(str(row["cohort"]), set()).add(str(row["deck_id"]))
        tuned_ids = groups.get("bracket:4", set()) | groups.get("bracket:5", set())
        if tuned_ids:
            groups["tuned"] = tuned_ids
        return groups

    return cache.cached(store, ("corpus_groups", tuple(commander_names)), compute)


def _corpus_hits_uncached(
    store: StudioStore, commander_names: Sequence[str]
) -> dict[str, dict[str, int]]:
    """``{card (oracle name): {group: decks}}`` over the non-duplicate source decks bound to
    the commander, counted by ``universe.deck_sets`` (counted sections, quantity above zero,
    every spelling merged into the card it names). Groups: ``all``, each play group, each
    cohort. A card absent from the result is unknown; a card present has a real count (0
    included) in every group."""
    groups = _corpus_groups(store, commander_names)
    if not groups:
        return {}
    sets = corpus_deck_sets(store, commander_names)
    return {
        card: {group: len(decks & members) for group, members in groups.items()}
        for card, decks in sets.items()
    }


def read_marks(store: StudioStore) -> dict[str, dict[str, object]]:
    """Marks per card id: only cards that carry a mark. Nothing else is read."""
    return {
        str(row["card_id"]): {
            "favorite": bool(row["favorite"]),
            "excluded": bool(row["excluded"]),
            "note": row["note"] or "",
        }
        for row in store.connection.execute(
            "SELECT card_id, favorite, excluded, note FROM card_mark"
        )
    }


def commander_identity(
    store: StudioStore, commander_names: Sequence[str]
) -> tuple[frozenset[str], list[str]]:
    """Colour identity of the commanders (all five colours without a commander) and their
    card ids. Falls back to ``scryfall_card`` (``scryfall:<oracle_id>``) when a commander is
    known to Scryfall but not yet in the collection. Raises KeyError if unknown everywhere."""
    db = store.connection
    identity: frozenset[str] = frozenset() if commander_names else frozenset("WUBRG")
    commander_ids: list[str] = []
    for name in commander_names:
        row = db.execute(
            "SELECT card_id, color_identity FROM card_fact WHERE oracle_name = ?", (name,)
        ).fetchone()
        if row is not None:
            identity |= color_set(row["color_identity"])
            commander_ids.append(str(row["card_id"]))
            continue
        scry = db.execute(
            "SELECT oracle_id, color_identity FROM scryfall_card "
            "WHERE name = ? OR front_name = ? LIMIT 1",
            (name, name),
        ).fetchone()
        if scry is None:
            raise KeyError(name)
        identity |= color_set(scry["color_identity"])
        commander_ids.append(f"scryfall:{scry['oracle_id']}")
    return identity, commander_ids


def pool_members(store: StudioStore, commander_names: Sequence[str]) -> list[sqlite3.Row]:
    """The light form of the pool: the collection cards a deck under these commanders may
    use (legal, in the collection, inside the colour identity), with the columns ranking
    needs. ``pool_cards`` adds everything the builder shows per card."""
    identity, _ids = commander_identity(store, commander_names)
    return [
        row
        for row in store.connection.execute(
            "SELECT c.card_id, c.oracle_name, c.engine_name, c.is_basic_land, c.color_identity "
            "FROM card_fact c JOIN inventory i USING (card_id) "
            "WHERE c.commander_legal = 1 ORDER BY c.oracle_name"
        )
        if color_set(row["color_identity"]) <= identity
    ]


def _edhrec_entry(widest: sqlite3.Row | None, signal: object) -> dict[str, object] | None:
    """The EDHREC figure of a card: the older table row when it has a value, else the
    commander's stored inclusion signal (a share, shown as percent), else None (unknown)."""
    if widest is not None and widest["value"] is not None:
        return {
            "page": str(widest["cohort"]).removeprefix("edhrec:"),
            "pct": widest["value"],
            "numerator": widest["numerator"],
            "denominator": widest["denominator"],
            "origin": "table",
        }
    if isinstance(signal, dict) and signal.get("value") is not None:
        return {
            "page": "Signal-Import (EDHREC)",
            "pct": 100 * float(signal["value"]),
            "numerator": signal.get("numerator"),
            "denominator": signal.get("denominator"),
            "origin": "signal",
        }
    if widest is not None:
        return {
            "page": str(widest["cohort"]).removeprefix("edhrec:"),
            "pct": None,
            "numerator": widest["numerator"],
            "denominator": widest["denominator"],
            "origin": "table",
        }
    return None


# Shared across the builder, evidence and coverage. Name-only rows require
# just one identity across full names and front faces. An unlinked local card
# is a separate possibility, not permission to pick a different Oracle ID.
OBSERVATION_CARD = "COALESCE(o.card_id, mapped.card_id)"
OBSERVATION_SOURCE = """
    FROM observation o LEFT JOIN card linked ON linked.card_id = o.card_id
    LEFT JOIN (
        SELECT oracle_id, MIN(card_id) AS card_id FROM card
        WHERE TRIM(oracle_id) != '' GROUP BY oracle_id HAVING COUNT(*) = 1
    ) mapped ON mapped.oracle_id = o.oracle_id AND o.card_id IS NULL
    WHERE (o.oracle_id IS NULL OR TRIM(o.oracle_id) != '')
      AND (o.card_id IS NULL OR (linked.card_id IS NOT NULL
           AND (o.oracle_id IS NULL OR o.oracle_id = linked.oracle_id)))
      AND (o.card_id IS NOT NULL OR o.oracle_id IS NOT NULL OR
           (SELECT COUNT(*) FROM (
               SELECT c.oracle_id, CASE WHEN NULLIF(TRIM(c.oracle_id), '') IS NULL
                                        THEN c.card_id END
               FROM card c WHERE c.oracle_name = o.card_name
               UNION
               SELECT s.oracle_id, NULL FROM scryfall_card s
               WHERE s.name = o.card_name OR s.front_name = o.card_name
           )) = 1)
"""


def widest_edhrec_rows(
    db: sqlite3.Connection, commander_names: Sequence[str]
) -> dict[str, sqlite3.Row]:
    """The stored EDHREC inclusion row per card id with the widest denominator, over the
    observation cohorts bound to the commander (the builder column and the evidence table
    read their figure from here)."""
    found: dict[str, sqlite3.Row] = {}
    cohort_bound, cohort_args = bound_to("observation_cohort", "o.cohort", commander_names)
    for row in db.execute(
        f"SELECT {OBSERVATION_CARD} AS card_id, o.cohort, o.value, o.numerator, o.denominator "
        f"{OBSERVATION_SOURCE} AND o.metric = 'inclusion_pct' AND {OBSERVATION_CARD} IS NOT NULL{cohort_bound} "
        "ORDER BY o.denominator DESC",
        cohort_args,
    ):
        found.setdefault(str(row["card_id"]), row)
    return found


def role_names(db: sqlite3.Connection) -> dict[str, list[str]]:
    """The role names per oracle id (a card without a row has no role data)."""
    roles: dict[str, list[str]] = {}
    for row in db.execute("SELECT oracle_id, role FROM card_role ORDER BY role"):
        roles.setdefault(str(row["oracle_id"]), []).append(str(row["role"]))
    return roles


# The atlas is keyed by (Oracle ID, mode), not by the optional local card ID.
# Do not expose a crossed legacy link through either ID, even in an unowned lookup.
PLAYGROUP_MULTIPLAYER = (
    " FROM playgroup_card_atlas a WHERE a.format_mode = 'multiplayer' "
    "AND TRIM(a.oracle_id) != '' AND (a.card_id IS NULL OR EXISTS ("
    "SELECT 1 FROM card c WHERE c.card_id = a.card_id AND c.oracle_id = a.oracle_id))"
)


def playgroup_rows(db: sqlite3.Connection) -> dict[str, sqlite3.Row]:
    """Validated multiplayer rows, indexed in the Oracle namespace only."""
    return {
        str(row["oracle_id"]): row
        for row in db.execute(
            "SELECT oracle_id, live_inclusion_pct, median_cast_turn, "
            "winrate_when_cast_pct, observed_winrate_gap_pp, ci_95_lower_pp, ci_95_upper_pp, "
            "conservative_ranking_indicator, fetch_status, times_brought, winrate_when_cast_n, "
            "insufficient_sample, source_id, retrieved_at_utc" + PLAYGROUP_MULTIPLAYER
        )
    }


def playgroup_entry(pg: sqlite3.Row | None) -> dict[str, object] | None:
    """One atlas row as the figures the builder and the evidence table show."""
    if pg is None:
        return None
    return {
        "attribution": "Playgroup.gg (CC BY 4.0)",
        "source_id": pg["source_id"],
        "retrieved_at_utc": pg["retrieved_at_utc"],
        "live_inclusion_pct": pg["live_inclusion_pct"],
        "median_cast_turn": pg["median_cast_turn"],
        "winrate_when_cast_pct": pg["winrate_when_cast_pct"],
        "observed_winrate_gap_pp": pg["observed_winrate_gap_pp"],
        "ci_95_lower_pp": pg["ci_95_lower_pp"],
        "ci_95_upper_pp": pg["ci_95_upper_pp"],
        "conservative_ranking_indicator": pg["conservative_ranking_indicator"],
        "status": pg["fetch_status"],
        "times_brought": pg["times_brought"],
        # the sample behind the gap: games in which the card was cast
        "winrate_when_cast_n": pg["winrate_when_cast_n"],
        "insufficient_sample": bool(pg["insufficient_sample"]),
    }


def _german_alias_names(oracle_id: object, oracle_name: str) -> list[str] | None:
    """The German printed names of a card that differ from its Oracle name, or ``None``
    when the print data holds no German name for it (unknown)."""
    names = load_german_names().names_for(oracle_id)
    if names is None:
        return None
    return [name for name in names if name.casefold() != oracle_name.casefold()]


def _as_int(value: object, default: int = 0) -> int:
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, (int, float)):
        return int(value)
    if isinstance(value, str):
        try:
            return int(value)
        except ValueError:
            return default
    return default


def build_wishlist(
    deck_cards: Sequence[Mapping[str, object] | RevisionCard],
    pool_by_id: Mapping[str, Mapping[str, object]],
) -> dict[str, object]:
    """Count owned vs. missing cards for a deck list and emit a pure wishlist (no prices).

    Each entry contributes ``quantity`` to ``total_count``; ``owned_count`` is capped at the
    number owned in the collection and ``missing_count`` is ``max(0, quantity - owned)``.
    An unresolved pool row or count contributes only to ``unknown_count``.
    Confirmed shortages without a usable catalog name are counted but not exported.
    Only cards with ``missing > 0`` appear in ``missing_cards`` (sorted by name) and in ``text``
    as ``"<missing> <name>"`` lines."""
    aggregated: dict[str, int] = {}
    for entry in deck_cards:
        if isinstance(entry, RevisionCard):
            card_id = str(entry.card_id)
            qty = max(0, int(entry.quantity))
        else:
            raw_id = entry.get("card_id")
            if not raw_id:
                continue
            card_id = str(raw_id)
            qty = max(0, _as_int(entry.get("quantity", 1), 1))
        if qty <= 0:
            continue
        aggregated[card_id] = aggregated.get(card_id, 0) + qty

    total_count = 0
    owned_count = 0
    missing_count = 0
    unknown_count = 0
    unnamed_count = 0
    missing_cards: list[dict[str, object]] = []
    for card_id, qty in aggregated.items():
        card = pool_by_id.get(card_id)
        owned = card.get("owned") if card is not None else None
        if (
            card is None
            or type(owned) is not int
            or not 0 <= owned <= 2**53 - 1
            or (card.get("in_collection") is False and owned != 0)
        ):
            total_count += qty
            unknown_count += qty
            continue
        have = min(qty, owned)
        need = max(0, qty - owned)
        total_count += qty
        owned_count += have
        missing_count += need
        if need > 0:
            name = ""
            for value in (card.get("name"), card.get("oracle_name")):
                if not isinstance(value, str) or any(
                    ord(c) < 32 or 127 <= ord(c) <= 159 or c in "\u2028\u2029" for c in value
                ):
                    continue
                label = value.strip()
                if (
                    label
                    and label != card_id.strip()
                    and not label.lower().startswith(("card:", "scryfall:", "oracle:"))
                    and not re.fullmatch(
                        r"[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}", label, re.IGNORECASE
                    )
                ):
                    name = label
                    break
            if not name:
                unnamed_count += need
                continue
            missing_cards.append(
                {
                    "card_id": card_id,
                    "name": name,
                    "quantity": qty,
                    "owned": owned,
                    "missing": need,
                }
            )
    missing_cards.sort(
        key=lambda item: (
            str(item["name"]).casefold(),
            str(item["name"]),
            str(item["card_id"]),
        )
    )
    text = "\n".join(f"{item['missing']} {item['name']}" for item in missing_cards)
    return {
        "owned_count": owned_count,
        "missing_count": missing_count,
        "unknown_count": unknown_count,
        "unnamed_count": unnamed_count,
        "total_count": total_count,
        "missing_cards": missing_cards,
        "text": text,
    }


def _saved_deck_card_ids(db: sqlite3.Connection, commander_ids: Sequence[str]) -> set[str]:
    """Card ids in a deck draft or in the head revision of a deck branch (not the history) of
    a deck under exactly these commanders: cards the Owner already chose for this commander,
    which the Zukauf pool keeps so a draft never loses them. A deck's commanders are its
    commander-zone cards (of the draft, else of the branch head); ``card_id`` and
    ``scryfall:<oracle_id>`` name the same card."""
    oracle_of = {
        str(row[0]): str(row[1])
        for row in db.execute("SELECT card_id, oracle_id FROM card WHERE oracle_id IS NOT NULL")
    }

    def same_card(card_id: str) -> str:
        if card_id.startswith("scryfall:"):
            return card_id.removeprefix("scryfall:")
        return oracle_of.get(card_id, card_id)

    wanted = frozenset(same_card(str(card_id)) for card_id in commander_ids)
    if not wanted:
        return set()
    heads: dict[tuple[str, ...], list[tuple[str, str]]] = {}
    for row in db.execute(
        "SELECT b.deck_id, b.branch, rc.card_id, rc.zone FROM deck_branch b "
        "JOIN deck_revision_card rc ON rc.revision_id = b.revision_id"
    ):
        heads.setdefault((str(row[0]), str(row[1])), []).append((str(row[2]), str(row[3])))
    lists: dict[tuple[str, ...], list[tuple[str, str]]] = dict(heads)
    for row in db.execute("SELECT deck_id, branch, cards FROM deck_draft"):
        try:
            entries = json.loads(row[2])
        except (TypeError, ValueError):
            continue
        if not isinstance(entries, list):
            continue
        cards = [
            (str(entry["card_id"]), str(entry.get("zone") or "main"))
            for entry in entries
            if isinstance(entry, dict) and entry.get("card_id")
        ]
        key = (str(row[0]), str(row[1]))
        if not any(zone == "commander" for _card, zone in cards):
            # a draft without commander-zone entries keeps the commanders of its branch head
            cards += [item for item in heads.get(key, []) if item[1] == "commander"]
        lists[(*key, "draft")] = cards
    found: set[str] = set()
    for cards in lists.values():
        commanders = frozenset(same_card(card) for card, zone in cards if zone == "commander")
        if commanders == wanted:
            for card, _zone in cards:
                found.add(card)
                found.add(same_card(card))
    return found


def _signals_by_name(
    db: sqlite3.Connection, commander_names: Sequence[str]
) -> dict[str, dict[str, dict[str, object]]]:
    """The stored usage signals per casefolded card name, the same keys ``card_signal_values``
    gives a collection card (``inclusion``, ``synergy``, ``global_inclusion``; a key without
    a row is absent: unknown, never 0). One commander only, like the collection cards."""
    found: dict[str, dict[str, dict[str, object]]] = {}
    if len(commander_names) != 1:
        return found
    wanted = (
        ("inclusion", commander_names[0], "edhrec_commander_inclusion"),
        ("synergy", commander_names[0], "edhrec_commander_synergy"),
        ("global_inclusion", "", "edhrec_global_inclusion"),
    )
    for key, owner, signal in wanted:
        for row in db.execute(
            "SELECT card_name, value, numerator, denominator FROM card_signal "
            "WHERE commander_name = ? AND signal = ? AND value IS NOT NULL ORDER BY card_name",
            (owner, signal),
        ):
            found.setdefault(str(row["card_name"]).casefold(), {}).setdefault(
                key,
                {
                    "value": float(row["value"]),
                    "numerator": row["numerator"],
                    "denominator": row["denominator"],
                },
            )
    return found


def _first_found[T](table: Mapping[str, T], *keys: str) -> T | None:
    for key in keys:
        if key in table:
            return table[key]
    return None


def _unowned_pool_cards(
    store: StudioStore,
    commander_names: Sequence[str],
    identity: frozenset[str],
    *,
    commander_ids: Sequence[str],
    owned_oracle_ids: set[str],
    owned_names_cf: set[str],
    corpus_denominator: int,
    roles: dict[str, list[str]],
    playgroup: dict[str, sqlite3.Row],
    with_signals: bool,
    relevant_pool_statuses: Mapping[str, str] | None = None,
    include_hidden_over_budget: bool = False,
) -> tuple[list[dict[str, object]], dict[str, object]]:
    """Commander-legal Scryfall cards outside the collection and inside the colour identity
    that meet at least one objective criterion (#1648, Co-Lead decision 2026-11-20):

    (a) ``corpus``: listed in at least ``UNOWNED_MIN_CORPUS_PCT`` % of the counted source
        decks bound to the commander (n/N, N = ``corpus_denominator``);
    (b) ``edhrec``: an EDHREC inclusion figure of this commander (bound observation or the
        stored ``edhrec_commander_inclusion`` signal) over at least
        ``UNOWNED_MIN_EDHREC_DENOMINATOR`` decks;
    (c) ``planeswalker`` / ``proliferate``: the literal type line or Oracle text;
    (d) ``in_saved_deck``: already in a deck draft or branch head of a deck under exactly these
        commanders (keeps the Owner's choice; the history does not count).

    Returns the cards (each with ``selected_by``) and the ``unowned_selection`` block (the
    limits, N and the number of cards per criterion). No prices, no subjective ratings."""
    from .images import valid_image_url
    from .labels import card_labels as _card_labels

    db = store.connection
    # Deduplicating casefolded union over the underlying deck-id sets: different spellings
    # (e.g. "Rhystic Study" in deck A and "rhystic study" in deck B) combine without losing
    # variants or double-counting a deck that lists both (#1738).
    corpus_groups = _corpus_groups(store, commander_names)
    sets_cf: dict[str, set[str]] = {}
    if corpus_groups:
        for raw_name, decks in corpus_deck_sets(store, commander_names).items():
            sets_cf.setdefault(raw_name.casefold(), set()).update(decks)
    edhrec_by_name: dict[str, sqlite3.Row] = {}
    edhrec_by_oracle: dict[str, sqlite3.Row] = {}
    cohort_bound, cohort_args = bound_to("observation_cohort", "o.cohort", commander_names)
    for obs in db.execute(
        "SELECT o.card_id, o.card_name, COALESCE(o.oracle_id, linked.oracle_id) AS bound_oracle, "
        "o.cohort, o.value, o.numerator, o.denominator "
        f"{OBSERVATION_SOURCE} AND o.metric = 'inclusion_pct'{cohort_bound} ORDER BY o.denominator DESC",
        cohort_args,
    ):
        if obs["bound_oracle"]:
            edhrec_by_oracle.setdefault(obs["bound_oracle"], obs)
        elif obs["card_id"] is None:
            edhrec_by_name.setdefault(obs["card_name"], obs)
    signals_by_name = _signals_by_name(db, commander_names)
    saved_ids = _saved_deck_card_ids(db, commander_ids)
    card_labels_map = _card_labels(store)

    def wide_enough(denominator: object) -> bool:
        return isinstance(denominator, int) and denominator >= UNOWNED_MIN_EDHREC_DENOMINATOR

    counts: Counter[str] = Counter()
    seen: set[str] = set()
    unowned: list[dict[str, object]] = []
    # One existing catalog card per oracle id (the lowest id), so the join cannot repeat a
    # Scryfall row even if two catalog cards shared an oracle id.
    for row in db.execute(
        "SELECT s.*, x.existing_card_id, "
        "m.favorite AS mark_favorite, m.excluded AS mark_excluded, m.note AS mark_note "
        "FROM scryfall_card s "
        "LEFT JOIN (SELECT oracle_id, MIN(card_id) AS existing_card_id FROM card "
        "WHERE oracle_id IS NOT NULL GROUP BY oracle_id) x ON x.oracle_id = s.oracle_id "
        "LEFT JOIN card_mark m ON m.card_id = x.existing_card_id "
        "WHERE s.commander_legality = 'legal' "
        "ORDER BY s.name"
    ):
        oracle_id = str(row["oracle_id"])
        name = str(row["name"])
        front_name = str(row["front_name"] or name)
        name_cf = name.casefold()
        front_cf = front_name.casefold()
        if oracle_id in owned_oracle_ids or name_cf in owned_names_cf or front_cf in owned_names_cf:
            continue
        if not color_set(row["color_identity"]) <= identity:
            continue
        card_id = str(row["existing_card_id"] or f"scryfall:{oracle_id}")
        if card_id in seen:
            continue
        type_line = str(row["type_line"] or "")
        oracle_text = str(row["oracle_text"] or "")
        # The deck count the threshold reads is the one the card shows (deduplicated case union).
        card_decks: set[str] = set()
        matched_corpus = False
        for key in (name_cf, front_cf) if front_cf != name_cf else (name_cf,):
            if key in sets_cf:
                card_decks |= sets_cf[key]
                matched_corpus = True
        card_hits = (
            {group: len(card_decks & members) for group, members in corpus_groups.items()}
            if matched_corpus
            else None
        )
        widest = max(
            (
                item
                for item in (
                    edhrec_by_oracle.get(oracle_id),
                    edhrec_by_name.get(name),
                    edhrec_by_name.get(front_name),
                )
                if item is not None
            ),
            key=lambda item: -1 if item["denominator"] is None else item["denominator"],
            default=None,
        )
        card_signals = _first_found(signals_by_name, name_cf, front_cf) or {}
        inclusion = card_signals.get("inclusion")
        selected_by: list[str] = []
        if (
            card_hits is not None
            and corpus_denominator > 0
            and card_hits.get(ALL_DECKS, 0) * 100 >= UNOWNED_MIN_CORPUS_PCT * corpus_denominator
        ):
            selected_by.append("corpus")
        if (widest is not None and wide_enough(widest["denominator"])) or (
            inclusion is not None and wide_enough(inclusion.get("denominator"))
        ):
            selected_by.append("edhrec")
        if "planeswalker" in type_line.casefold():
            selected_by.append("planeswalker")
        if "proliferate" in oracle_text.casefold():
            selected_by.append("proliferate")
        if card_id in saved_ids or oracle_id in saved_ids or f"scryfall:{oracle_id}" in saved_ids:
            selected_by.append("in_saved_deck")
        pool_status_val: str | None = None
        if relevant_pool_statuses is not None:
            from . import finder_pool_filter

            pool_status_val = relevant_pool_statuses.get(oracle_id)
            allowed = (
                {
                    finder_pool_filter.POOL_STATUS_WITHIN_BUDGET,
                    finder_pool_filter.POOL_STATUS_OVER_BUDGET_HIDDEN,
                }
                if include_hidden_over_budget
                else {finder_pool_filter.POOL_STATUS_WITHIN_BUDGET}
            )
            if pool_status_val not in allowed:
                continue
            selected_by.append("relevant_pool")
        elif not selected_by:
            continue
        seen.add(card_id)
        counts.update(selected_by)
        image_url_front = valid_image_url(row["image_front"])
        image_url_back = valid_image_url(row["image_back"])
        engine_name = name if row["layout"] == "split" else front_name
        pg = playgroup.get(oracle_id)
        shown_signals = card_signals if with_signals else {}
        entry: dict[str, object] = {
            "card_id": card_id,
            "oracle_id": oracle_id,
            "name": name,
            "names_de": _german_alias_names(oracle_id, name),
            "mana_cost": row["mana_cost"] or "",
            "mana_value": row["mana_value"],
            "type_line": type_line,
            "group": main_type(type_line),
            "text": oracle_text,
            "keywords": _parse_keywords(row["keywords"]),
            "colors": row["color_identity"],
            "power": row["power"],
            "toughness": row["toughness"],
            "basic": type_line.startswith("Basic ") and "Land" in type_line,
            "produced_mana": row["produced_mana"] or "",
            "edhrec_rank": row["edhrec_rank"],
            # None stays None: an unpublished flag is unknown, never a flattened "no".
            "game_changer": (None if row["game_changer"] is None else bool(row["game_changer"])),
            "has_back": image_url_back is not None,
            "has_image": image_url_front is not None,
            "image_url_front": image_url_front,
            "image_url_back": image_url_back,
            "fact_source": "scryfall",
            "sim_status": sim_readiness_status(engine_name),
            "in_collection": False,
            "wishlist_candidate": True,
            "selected_by": selected_by,
            "owned": 0,
            "available": 0,
            "reserved": 0,
            "favorite": bool(row["mark_favorite"]),
            "excluded": bool(row["mark_excluded"]),
            "note": str(row["mark_note"] or ""),
            "labels": card_labels_map.get(card_id, []),
            "roles": roles.get(oracle_id, []),
            "decks": card_hits or {},
            "decks_known": card_hits is not None,
            "edhrec": _edhrec_entry(widest, shown_signals.get("inclusion")),
            "signals": shown_signals,
            "playgroup": playgroup_entry(pg),
        }
        if pool_status_val is not None:
            entry["pool_status"] = pool_status_val
        unowned.append(entry)
    selection_counts = {
        key: counts.get(key, 0)
        for key in ("corpus", "edhrec", "planeswalker", "proliferate", "in_saved_deck")
    }
    if relevant_pool_statuses is not None:
        selection_counts["relevant_pool"] = counts.get("relevant_pool", 0)
    selection: dict[str, object] = {
        "min_corpus_pct": UNOWNED_MIN_CORPUS_PCT,
        "corpus_denominator": corpus_denominator,
        "min_corpus_decks": (
            -(-UNOWNED_MIN_CORPUS_PCT * corpus_denominator // 100) if corpus_denominator else None
        ),
        "min_edhrec_denominator": UNOWNED_MIN_EDHREC_DENOMINATOR,
        "counts": selection_counts,
        "total": len(unowned),
    }
    return unowned, selection


def pool_cards(
    store: StudioStore,
    commander_names: Sequence[str],
    *,
    profile: str | None = None,
    gc_band: str | None = None,
    with_signals: bool = True,
    strength: StrengthSettings | None = None,
    include_unowned: bool = False,
    with_marks: bool = True,
    relevant_pool: bool = False,
    include_hidden_over_budget: bool = False,
) -> dict[str, object]:
    """The collection cards a deck under these commanders may use, with everything the
    builder shows per card. Without any commander the colour filter is off (all legal cards).

    With ``include_unowned=True`` the pool additionally carries relevant Commander-legal
    Scryfall cards outside the collection (``in_collection=False``, ``owned=0``,
    ``wishlist_candidate=True``, no prices).

    With ``profile`` each card additionally carries its counted spread in that deck
    universe (``universe`` per card, plus one ``universe`` block for the whole pool):
    the same figures the tier list shows for the profile, from the same snapshot, so
    the builder and the tier list never show two denominators for one universe. The
    legacy cohort figures stay untouched either way. Raises KeyError for an unknown
    profile and ValueError when the profile is defined for other commanders.

    Without a ``profile`` the builder asks the same ``universe_choice.choose`` as the tier list
    for the same ``strength`` settings (the recommended ones when none are given): when it picks a counted deck-list universe stored for the commander
    (that is, fewer local deck lists than the minimum universe), each card carries ``counted``
    (decks, denominator, share; a card without a row is a counted zero) and the pool carries
    one ``counted_universe`` block.

    ``with_signals`` adds the commander's stored usage signals (``card_signal``, one
    commander only) as ``signals`` per card. The older EDHREC value is used first; the
    stored inclusion signal fills the card's ``edhrec`` entry only where that has no value.

    ``with_marks`` False does not read the Owner's own state (``card_mark``, ``card_label``): the
    collection cards then carry no ``favorite``, ``excluded``, ``note`` or ``labels`` key at all
    (absent, never a false ``False``), so a reader that asks for one fails loudly instead of
    showing an unmarked card. For callers whose answer never contains them (the strength index,
    the evidence answer; #1561): their result depends only on imported data and the settings, so
    a mark click does not drop their remembered answer. Not with ``include_unowned`` (the
    unowned cards carry the marks of the wishlist and the saved decks); that raises ValueError."""
    if include_unowned and not with_marks:
        raise ValueError("include_unowned needs the marks")
    if relevant_pool and not include_unowned:
        raise ValueError("relevant_pool needs include_unowned")
    relevant_statuses: dict[str, str] | None = None
    relevant_summary: dict[str, int] | None = None
    if relevant_pool:
        from . import finder_pool_filter

        _, relevant_statuses, relevant_summary = finder_pool_filter.relevant_unowned_for_builder(
            store,
            commander_names,
            include_hidden_over_budget=include_hidden_over_budget,
        )
    db = store.connection
    identity, commander_ids = commander_identity(store, commander_names)
    hits = _corpus_hits(store, commander_names)
    edhrec = widest_edhrec_rows(db, commander_names)
    roles = role_names(db)
    playgroup = playgroup_rows(db)
    signal_values: dict[str, dict[str, object]] = {}
    if with_signals and len(commander_names) == 1:
        # Imported here: strength_view imports this module.
        from . import strength_view

        names = {
            str(r["card_id"]): str(r["oracle_name"])
            for r in db.execute("SELECT card_id, oracle_name FROM card_fact")
        }
        signal_values = {
            card_id: dict(found)
            for card_id, found in strength_view.card_signal_values(
                store, commander_names[0], list(names), names
            ).items()
        }
    from .images import valid_image_url
    from .labels import card_labels as _card_labels

    card_labels = _card_labels(store) if with_marks else {}
    printing_images: dict[str, tuple[str | None, str | None]] = {}
    for prow in db.execute(
        "SELECT card_id, image_front, image_back FROM card_printing WHERE image_front IS NOT NULL"
    ):
        pf = valid_image_url(prow["image_front"])
        if pf is not None:
            printing_images[str(prow["card_id"])] = (pf, valid_image_url(prow["image_back"]))
    cards: list[dict[str, object]] = []
    mark_columns = "m.favorite, m.excluded, m.note" if with_marks else "NULL AS no_marks"
    mark_join = "LEFT JOIN card_mark m USING (card_id) " if with_marks else ""
    owned_oracle_ids: set[str] = set()
    owned_names_cf: set[str] = set()
    for row in db.execute(
        "SELECT c.*, i.owned_lower_bound, i.available_lower_bound, i.reserved, "
        f"{mark_columns} "
        f"FROM card_fact c JOIN inventory i USING (card_id) {mark_join}"
        "WHERE c.commander_legal = 1 ORDER BY c.oracle_name"
    ):
        if row["oracle_id"]:
            owned_oracle_ids.add(str(row["oracle_id"]))
        owned_names_cf.add(str(row["oracle_name"]).casefold())
        if not color_set(row["color_identity"]) <= identity:
            continue
        card_id = str(row["card_id"])
        widest = edhrec.get(card_id)
        pg = playgroup.get(row["oracle_id"])
        p_front, p_back = printing_images.get(card_id, (None, None))
        image_url_front = p_front if p_front is not None else valid_image_url(row["image_front"])
        image_url_back = (
            p_back
            if (p_front is not None and p_back is not None)
            else valid_image_url(row["image_back"])
        )
        cards.append(
            {
                "card_id": card_id,
                "oracle_id": row["oracle_id"],
                "name": row["oracle_name"],
                # German printed names (#1553), only those that differ from the Oracle name;
                # None: the print data holds none for this card (unknown, not "has none").
                "names_de": _german_alias_names(row["oracle_id"], str(row["oracle_name"])),
                "mana_cost": row["mana_cost"] or "",
                "mana_value": row["mana_value"],
                "type_line": row["type_line"] or "",
                "group": main_type(row["type_line"]),
                "text": row["oracle_text"] or "",
                "keywords": _parse_keywords(row["keywords"]),
                "colors": row["color_identity"],
                "power": row["power"],
                "toughness": row["toughness"],
                "basic": bool(row["is_basic_land"]),
                "produced_mana": row["produced_mana"] or "",
                "edhrec_rank": row["edhrec_rank"],
                # None stays None: an unpublished flag is unknown, never a flattened "no".
                "game_changer": (
                    None if row["game_changer"] is None else bool(row["game_changer"])
                ),
                "has_back": image_url_back is not None,
                "has_image": image_url_front is not None,
                "image_url_front": image_url_front,
                "image_url_back": image_url_back,
                "fact_source": row["fact_source"],
                "sim_status": sim_readiness_status(str(row["oracle_name"])),
                "owned": row["owned_lower_bound"],
                "available": row["available_lower_bound"],
                "reserved": row["reserved"],
                **(
                    {
                        "favorite": bool(row["favorite"]),
                        "excluded": bool(row["excluded"]),
                        "note": row["note"] or "",
                        "labels": card_labels.get(card_id, []),
                    }
                    if with_marks
                    else {}
                ),
                "roles": roles.get(str(row["oracle_id"]), []),
                # ``decks_known`` False: no source deck of the commander names the card under
                # any spelling, so its count is unknown (``decks`` stays empty, kept for older
                # readers); True: ``decks`` holds real counts per group, 0 included.
                "decks": hits.get(str(row["oracle_name"]), {}),
                "decks_known": str(row["oracle_name"]) in hits,
                "edhrec": _edhrec_entry(widest, signal_values.get(card_id, {}).get("inclusion")),
                "signals": signal_values.get(card_id, {}),
                "playgroup": playgroup_entry(pg),
            }
        )
    cohorts = cohort_sizes(store, commander_names)
    # The simulator readiness counts the collection cards; the Zukauf cards get their own count
    # (never mixed into one figure).
    sim_readiness = _sim_readiness_summary(cards)
    unowned_extra: dict[str, object] = {}
    if include_unowned:
        # The three Zukauf fields exist only on request (#1648): the default answer stays
        # byte-identical to the one before the Zukauf mode.
        for card in cards:
            card["in_collection"] = True
            card["wishlist_candidate"] = False
            if relevant_statuses is not None:
                from . import finder_pool_filter

                oid_str = str(card.get("oracle_id") or "")
                card["pool_status"] = relevant_statuses.get(
                    oid_str, finder_pool_filter.POOL_STATUS_OWNED
                )
        unowned, selection = _unowned_pool_cards(
            store,
            commander_names,
            identity,
            commander_ids=commander_ids,
            owned_oracle_ids=owned_oracle_ids,
            owned_names_cf=owned_names_cf,
            corpus_denominator=cohorts.get(ALL_DECKS, 0),
            roles=roles,
            playgroup=playgroup,
            with_signals=with_signals,
            relevant_pool_statuses=relevant_statuses,
            include_hidden_over_budget=include_hidden_over_budget,
        )
        unowned_extra = {
            "sim_readiness_unowned": _sim_readiness_summary(unowned),
            "include_unowned": True,
            "unowned_selection": selection,
        }
        if relevant_pool:
            unowned_extra["relevant_pool"] = True
            unowned_extra["relevant_pool_summary"] = relevant_summary or {}
        cards.extend(unowned)
        cards.sort(key=lambda item: str(item["name"]))
    result: dict[str, object] = {
        "commander_ids": commander_ids,
        # False: the German name files could not be read (the search then knows English only).
        "german_names_available": load_german_names().available,
        "identity": "".join(sorted(identity, key="WUBRG".index)),
        "cohorts": cohorts,
        "corpus_binding": corpus_binding(store, commander_names),
        "small_denominator": SMALL_DENOMINATOR,
        "roles": [str(r[0]) for r in db.execute("SELECT DISTINCT role FROM card_role ORDER BY 1")],
        "sim_readiness": sim_readiness,
        **unowned_extra,
        "cards": cards,
    }
    if profile is not None and gc_band is not None:
        raise ValueError("gc_band and universe profile cannot be combined")
    if profile is None and gc_band is None and with_signals and len(commander_names) == 1:
        # The counted deck-list universe the tier list chooses automatically (the same server
        # function, ``universe_choice.choose``, through ``strength_view``), if it picks one.
        # Skipped for the light read (``with_signals=False``: ranking, import, which only need
        # the cards): it would resolve and count a universe nobody reads.
        from . import strength_view

        # Unowned ``scryfall:<oracle_id>`` cards are matched against stored ``card_signal``
        # rows of the chosen ``decklist_universe:...`` too; without a stored row they stay
        # without ``counted`` (unknown, never 0; #1738).
        found = strength_view.builder_counted_universe(
            store,
            commander_names[0],
            [str(card["card_id"]) for card in cards],
            {str(card["card_id"]): str(card["name"]) for card in cards},
            strength,
        )
        if found is not None:
            choice, observed = found
            for card in cards:
                count = observed.get(str(card["card_id"]))
                if count is not None and count.numerator is not None and count.denominator:
                    card["counted"] = {
                        "hits": count.numerator,
                        "denominator": count.denominator,
                        "share": count.numerator / count.denominator,
                    }
            result["counted_universe"] = dict(choice)
    if profile is not None or gc_band is not None:
        # Imported here, not at module level: sources.py imports this module, and
        # universe_view imports sources — a top-level import would close the circle.
        from . import gc_band as gc_band_mod
        from . import universe_view

        extra_cards = [
            (str(card["card_id"]), str(card["name"]))
            for card in cards
            if card.get("in_collection") is False
        ]
        if gc_band is not None:
            if gc_band not in gc_band_mod.GC_BANDS:
                raise ValueError(
                    f"unknown gc_band: {gc_band!r}; valid values: {list(gc_band_mod.GC_BANDS)}"
                )
            spread = universe_view.pool_spread_for_spec(
                store,
                {"gc_band": [gc_band]},
                commander_names=commander_names,
                label=gc_band,
                extra_cards=extra_cards or None,
            )
        else:
            spread = universe_view.pool_spread(
                store,
                str(profile),
                commander_names=commander_names,
                extra_cards=extra_cards or None,
            )
        by_card = {item["card_id"]: item for item in spread["cards"]}
        for card in cards:
            item = by_card.get(str(card["card_id"]))
            if item is None:
                if card.get("in_collection") is False:
                    # Defensive fallback if a Zukauf card was ever absent from the spread:
                    # keep it under the universe's own denominator as unknown (never the
                    # cohort figure, never 0), so one view never mixes two denominators (#1648).
                    card["universe"] = {
                        "matched": False,
                        "hits": None,
                        "denominator": spread["universe"]["denominator"],
                        "share": None,
                        "reason": UNOWNED_NOT_COUNTED,
                        "filter_card": False,
                    }
                continue
            card["universe"] = {
                "matched": item["matched"],
                "hits": item["hits"],
                "denominator": item["denominator"],
                "share": item["share"],
                "reason": item["reason"],
                "filter_card": item["filter_card"],
            }
        universe_payload: dict[str, object] = {
            **spread["universe"],
            "params": spread["params"],
            "model_version": spread["model_version"],
            "meaning": spread["meaning"],
        }
        if gc_band is not None:
            meta = gc_band_mod.gc_band_metadata(store.connection)
            universe_payload["gc_band"] = gc_band
            universe_payload["gc_band_meta"] = meta
            if meta["marking_status"] == gc_band_mod.MARKING_MISSING:
                # No marked card in the store: no deck has a known band (unknown, never 0).
                universe_payload["empty_reason"] = gc_band_mod.MARKING_MISSING_REASON
        result["universe"] = universe_payload
    return result


def pool_counts(store: StudioStore, commander_names: Sequence[str]) -> dict[str, int]:
    """How many collection cards fall inside the commander's colour identity, and how they
    split by Commander legality: ``legal`` (the pool), ``legality_unknown`` (legality is
    NULL, empty or ``unknown``: excluded from the pool, but listed as unknown and never as illegal) and
    ``not_legal`` (banned or not legal). Raises KeyError for a commander not in the
    collection. Counts only; the pool itself is ``pool_cards``."""
    db = store.connection
    identity: frozenset[str] = frozenset()
    for name in commander_names:
        row = db.execute(
            "SELECT color_identity FROM card_fact WHERE oracle_name = ?", (name,)
        ).fetchone()
        if row is None:
            raise KeyError(name)
        identity |= color_set(row["color_identity"])
    counts = {"in_identity": 0, "legal": 0, "legality_unknown": 0, "not_legal": 0}
    for row in db.execute(
        "SELECT f.color_identity, f.commander_legal, f.fact_source, s.commander_legality "
        "FROM card_fact f JOIN inventory i USING (card_id) "
        "LEFT JOIN scryfall_card s ON s.oracle_id = f.oracle_id"
    ):
        if not color_set(row["color_identity"]) <= identity:
            continue
        counts["in_identity"] += 1
        if row["commander_legal"] == 1:
            counts["legal"] += 1
        elif (
            row["fact_source"] == "scryfall" and row["commander_legality"] in (None, "", "unknown")
        ) or (row["fact_source"] != "scryfall" and row["commander_legal"] is None):
            counts["legality_unknown"] += 1
        else:
            counts["not_legal"] += 1
    return counts


def legality_unknown_in_collection(store: StudioStore) -> int:
    """Collection cards whose Commander legality is unknown (NULL, empty or ``unknown``), any colour."""
    row = store.connection.execute(
        "SELECT COUNT(*) FROM card_fact f JOIN inventory i USING (card_id) "
        "LEFT JOIN scryfall_card s ON s.oracle_id = f.oracle_id "
        "WHERE (f.fact_source = 'scryfall' AND (s.commander_legality IS NULL "
        "OR s.commander_legality IN ('', 'unknown'))) "
        "OR (f.fact_source != 'scryfall' AND f.commander_legal IS NULL)"
    ).fetchone()
    return int(row[0])


_COMBO_PARTNERS_PATH = (
    Path(__file__).resolve().parents[3] / "data" / "meta" / "spellbook_combos.json"
)
_combo_partners_lock = threading.Lock()
_combo_partners: dict[tuple[tuple[str, ...], ContentStamp], frozenset[str]] = {}


def _cached_combo_partners(commander_names: Sequence[str]) -> frozenset[str]:
    """Pure file-based Spellbook combo partners for ``commander_names`` (no SQL queries).

    The combo file is large (parsing it takes about half a second), so the result is kept per
    commander list for as long as the file keeps its content stamp (size and SHA-256, #1615)."""
    from .sources import load_spellbook_combo_partners

    key = (tuple(commander_names), content_stamp(_COMBO_PARTNERS_PATH))
    with _combo_partners_lock:
        if key in _combo_partners:
            return _combo_partners[key]
    partners: set[str] = set()
    for name in commander_names:
        by_card = load_spellbook_combo_partners(
            _COMBO_PARTNERS_PATH, commander=name.split(",")[0].strip()
        )
        for card, others in by_card.items():
            partners.add(card.casefold())
            for other in others:
                partners.add(f"{card.casefold()}||{other.casefold()}")
    result = frozenset(partners)
    with _combo_partners_lock:
        if len(_combo_partners) >= 16:
            _combo_partners.clear()
        _combo_partners[key] = result
    return result


def _cohort_deck_sets(
    store: StudioStore, commander_names: Sequence[str], cohort: str
) -> tuple[int, dict[str, set[str]]]:
    """``(number of non-duplicate source decks of the commander in cohort, {card: decks})``.

    Commander-level work of the card window: the same for every card of the commander, so it is
    remembered per store state, commander list and cohort (read-only result). It reads the
    corpus once through ``corpus_deck_sets`` (shared with the pool counts) and narrows it to the
    cohort, which equals counting ``universe.deck_sets`` over the cohort's decks directly."""

    def compute() -> tuple[int, dict[str, set[str]]]:
        if cohort == ALL_DECKS:
            return len(_corpus_deck_ids(store, commander_names)), corpus_deck_sets(
                store, commander_names
            )
        db = store.connection
        cohort_join, bound_args = bound_to("corpus_deck", "d.deck_id", commander_names)
        params: list[object] = [*bound_args]
        if cohort == "tuned":
            cohort_join += (
                " AND EXISTS (SELECT 1 FROM corpus_cohort cc "
                "WHERE cc.deck_id = d.deck_id AND cc.cohort IN ('bracket:4', 'bracket:5'))"
            )
        else:
            play_groups = {
                str(r[0]) for r in db.execute("SELECT DISTINCT play_group FROM corpus_deck")
            }
            if cohort in play_groups:
                cohort_join += " AND d.play_group = ?"
                params.append(cohort)
            else:
                cohort_join += (
                    " AND EXISTS (SELECT 1 FROM corpus_cohort cc "
                    "WHERE cc.deck_id = d.deck_id AND cc.cohort = ?)"
                )
                params.append(cohort)
        candidates = {
            str(r[0])
            for r in db.execute(
                f"SELECT d.deck_id FROM corpus_deck d WHERE d.duplicate_of IS NULL{cohort_join}",
                params,
            )
        }
        everything = corpus_deck_sets(store, commander_names)
        narrowed = {card: decks & candidates for card, decks in everything.items()}
        return len(candidates), {card: decks for card, decks in narrowed.items() if decks}

    return cache.cached(store, ("cohort_deck_sets", tuple(commander_names), cohort), compute)


def _resolve_scryfall_card_row(db: sqlite3.Connection, card_id: str) -> sqlite3.Row | None:
    if not card_id.startswith("scryfall:"):
        return None
    oracle_id = card_id.removeprefix("scryfall:")
    row: sqlite3.Row | None = db.execute(
        "SELECT ? AS card_id, oracle_id, name AS oracle_name, "
        "CASE WHEN layout = 'split' THEN name ELSE COALESCE(front_name, name) END AS engine_name, "
        "color_identity, mana_cost, mana_value, type_line, oracle_text, "
        "CASE WHEN type_line LIKE 'Basic %Land%' THEN 1 ELSE 0 END AS is_basic_land, "
        "CASE WHEN commander_legality = 'legal' THEN 1 ELSE 0 END AS commander_legal "
        "FROM scryfall_card WHERE oracle_id = ?",
        (card_id, oracle_id),
    ).fetchone()
    return row


def checked_detail_row(
    db: sqlite3.Connection, card_id: str, *, for_swap: bool = False
) -> sqlite3.Row:
    """Read the panel's original columns first, then the exact unmaterialized Finder key."""
    cursor = db.cursor()
    cursor.row_factory = sqlite3.Row
    query = (
        "SELECT oracle_id, mana_value FROM card_fact WHERE card_id = ?"
        if for_swap
        else "SELECT oracle_id, oracle_name, type_line FROM card WHERE card_id = ?"
    )
    row: sqlite3.Row | None = cursor.execute(query, (card_id,)).fetchone()
    if row is None and card_id.startswith("scryfall:"):
        row = cursor.execute(
            "SELECT oracle_id, name AS oracle_name, type_line, mana_value "
            "FROM scryfall_card WHERE oracle_id = ?",
            (card_id.removeprefix("scryfall:"),),
        ).fetchone()
    if row is None or (
        card_id.startswith("scryfall:") and card_id.removeprefix("scryfall:") != row["oracle_id"]
    ):
        raise KeyError(card_id)
    return row


def card_cooccurrence(
    store: StudioStore,
    card_id: str,
    commander_names: Sequence[str],
    *,
    cohort: str = ALL_DECKS,
    limit: int = 25,
) -> dict[str, object]:
    """Other collection cards that appear in the same non-duplicate source decks as ``card_id``.

    Pure count (``DERIVED_DESCRIPTIVE``): ``both_hits`` is the numerator and ``card_decks`` (the
    number of distinct non-duplicate source decks of the commander in ``cohort`` that contain
    ``card_id``) is the denominator. ``lift`` compares P(partner | this card) against P(partner
    in ``cohort``). Counted by the one primitive of ``universe.deck_sets`` (counted sections,
    every spelling merged), the same as the universe view."""
    from .universe import cooccurrence_pairs

    db = store.connection
    # One read serves the target and the pool ids: the statement count of this view is pinned
    # by a test (one grouped pass over the deck rows, no card-fact join).
    ids: dict[str, str] = {}
    oracle_name = ""
    for fact in db.execute(
        "SELECT card_id, oracle_name FROM card_fact WHERE commander_legal = 1 OR card_id = ?",
        (card_id,),
    ):
        ids[str(fact["oracle_name"])] = str(fact["card_id"])
        if str(fact["card_id"]) == card_id:
            oracle_name = str(fact["oracle_name"])
    if not oracle_name:
        scry = _resolve_scryfall_card_row(db, card_id)
        if scry is not None:
            oracle_name = str(scry["oracle_name"])
            ids[oracle_name] = card_id
    if not oracle_name:
        raise KeyError(card_id)
    cohort_decks, sets = _cohort_deck_sets(store, commander_names, cohort)
    own = sets.get(oracle_name, set())
    card_decks = len(own)
    if card_decks == 0:
        return {
            "cohort": cohort,
            "cohort_decks": cohort_decks,
            "card_decks": 0,
            "data_class": "DERIVED_DESCRIPTIVE",
            "cards": [],
        }
    partner_keys = _cached_combo_partners(commander_names)
    own_cf = oracle_name.casefold()
    # cooccurrence_pairs intersects every card's decks with the target's decks.
    pairs = [
        pair for pair in cooccurrence_pairs(sets, oracle_name, None) if pair["card_name"] in ids
    ][:limit]
    cards_out: list[dict[str, object]] = []
    for pair in pairs:
        pname = str(pair["card_name"])
        both = int(pair["decks_together"])
        p_decks = len(sets.get(pname, set()))
        lift: float | None = None
        if cohort_decks > 0 and card_decks > 0 and p_decks > 0:
            lift = round((both / card_decks) / (p_decks / cohort_decks), 4)
        cards_out.append(
            {
                "card_id": ids[pname],
                "name": pname,
                "both_hits": both,
                "card_decks": card_decks,
                "partner_decks": p_decks,
                "cohort_decks": cohort_decks,
                "share": round(both / card_decks, 4),
                "lift": lift,
                "combo_partner": f"{own_cf}||{pname.casefold()}" in partner_keys,
            }
        )
    return {
        "cohort": cohort,
        "cohort_decks": cohort_decks,
        "card_decks": card_decks,
        "data_class": "DERIVED_DESCRIPTIVE",
        "cards": cards_out,
    }


def card_neutral_boards(
    store: StudioStore, card_id: str, commander_names: Sequence[str]
) -> dict[str, object]:
    """Counts of ``card_id`` in neutral non-mainboard source sections (MAYBEBOARD, CUTS, SIDEBOARD).

    Stored in ``neutral_board_row`` and never mixed into mainboard frequencies.
    """
    db = store.connection
    target = db.execute(
        "SELECT oracle_id, oracle_name FROM card_fact WHERE card_id = ?", (card_id,)
    ).fetchone()
    if target is None:
        target = _resolve_scryfall_card_row(db, card_id)
    if target is None:
        raise KeyError(card_id)
    bound, bound_args = bound_to("neutral_source", "n.source_key", commander_names)
    batch_sources = int(
        db.execute(
            f"SELECT COUNT(DISTINCT n.source_key) FROM neutral_board_row n WHERE 1{bound}",
            bound_args,
        ).fetchone()[0]
    )
    if batch_sources == 0:
        return {"batch_sources": 0, "data_class": "DERIVED_DESCRIPTIVE", "sections": []}
    oracle_id = target["oracle_id"]
    oracle_name = str(target["oracle_name"])
    section_totals = {
        str(r["section"]): int(r["n"])
        for r in db.execute(
            "SELECT n.section, COUNT(DISTINCT n.source_key) AS n FROM neutral_board_row n "
            f"WHERE 1{bound} GROUP BY n.section",
            bound_args,
        )
    }
    match_clause = "(n.oracle_id = ? OR n.card_name = ?)" if oracle_id else "n.card_name = ?"
    match_params: list[object] = [oracle_id, oracle_name] if oracle_id else [oracle_name]
    hits_by_section = {
        str(r["section"]): int(r["hits"])
        for r in db.execute(
            "SELECT n.section, COUNT(DISTINCT n.source_key) AS hits FROM neutral_board_row n "
            f"WHERE {match_clause}{bound} GROUP BY n.section",
            [*match_params, *bound_args],
        )
    }
    sections: list[dict[str, object]] = []
    for sec in ("MAYBEBOARD", "CUTS", "SIDEBOARD"):
        sec_den = section_totals.get(sec, 0)
        if sec_den == 0:
            continue
        hits = hits_by_section.get(sec, 0)
        sections.append(
            {
                "section": sec,
                "hits": hits,
                "section_sources": sec_den,
                "batch_sources": batch_sources,
                "share_of_section": round(hits / sec_den, 4),
            }
        )
    return {
        "batch_sources": batch_sources,
        "data_class": "DERIVED_DESCRIPTIVE",
        "sections": sections,
    }


def card_simulations(
    store: StudioStore, card_id: str, commander_names: Sequence[str]
) -> list[dict[str, object]]:
    """Simulated cast opportunities for one card across the stored ``SIMULATED_RESULT`` runs
    of the commander."""
    db = store.connection
    target = db.execute(
        "SELECT oracle_name, engine_name FROM card_fact WHERE card_id = ?", (card_id,)
    ).fetchone()
    if target is None:
        target = _resolve_scryfall_card_row(db, card_id)
    if target is None:
        raise KeyError(card_id)
    bound, bound_args = bound_to("simulation_run", "r.run_id", commander_names)
    rows = db.execute(
        "SELECT r.run_id, r.pod, r.opponent_set_hash, r.table_size, r.pilot_fingerprint, "
        "r.engine_pin, r.bridge_jar_sha256, r.bridge_qualification_state, r.pilot_policy, "
        "r.hand_dwell_status, sc.games_completed, sc.games_offered, sc.games_cast_after_offer, "
        "sc.games_rotted, sc.offered_castable, sc.cast_count, sc.mean_first_cast_round, "
        "sc.first_cast_round_games_reached, sc.first_cast_round_games_not_reached, "
        "sc.first_cast_round_q1, sc.first_cast_round_median, sc.first_cast_round_q3, "
        "sc.first_cast_round_basis "
        "FROM simulation_card sc JOIN simulation_run r USING (run_id) "
        f"WHERE (sc.card_id = ? OR sc.card_name IN (?, ?)){bound} ORDER BY r.pod",
        (card_id, target["oracle_name"], target["engine_name"], *bound_args),
    ).fetchall()
    return [
        {
            **dict(item),
            "first_cast_round_quartiles": (
                {
                    "q1": item["first_cast_round_q1"],
                    "median": item["first_cast_round_median"],
                    "q3": item["first_cast_round_q3"],
                }
                if item["first_cast_round_games_reached"] is not None
                or item["first_cast_round_q1"] is not None
                or item["first_cast_round_median"] is not None
                or item["first_cast_round_q3"] is not None
                else None
            ),
            "bridge_qualification_state": (item["bridge_qualification_state"] or "UNKNOWN"),
            "covered_by_sealed_epoch": (
                item["bridge_qualification_state"] == "ALIGNED_WITH_SEALED_EPOCH"
                and bool(item["bridge_jar_sha256"])
            ),
            "data_class": "SIMULATED_RESULT",
        }
        for item in rows
    ]


def list_simulations(store: StudioStore, commander_names: Sequence[str]) -> list[dict[str, object]]:
    """The stored ``SIMULATED_RESULT`` runs of the commander with their summary metrics and
    per-card cast counts."""
    db = store.connection
    runs: list[dict[str, object]] = []
    bound, bound_args = bound_to("simulation_run", "r.run_id", commander_names)
    for run in db.execute(
        "SELECT r.run_id, r.deck_id, r.pod, r.opponent_ids, r.opponent_set_hash, r.table_size, "
        "r.pilot_fingerprint, r.engine_pin, r.bridge_jar_sha256, r.bridge_qualification_state, "
        "r.pilot_policy, r.seeds, r.games_planned, r.games_completed, r.games_failed, "
        "r.games_drawn, r.games_decided, "
        f"r.wins_fractional, r.win_rate, r.mean_rounds, r.hand_dwell_status "
        f"FROM simulation_run r WHERE 1{bound} "
        "ORDER BY r.pod, r.run_id",
        bound_args,
    ):
        cards = [
            {
                **dict(row),
                "first_cast_round_quartiles": (
                    {
                        "q1": row["first_cast_round_q1"],
                        "median": row["first_cast_round_median"],
                        "q3": row["first_cast_round_q3"],
                    }
                    if row["first_cast_round_games_reached"] is not None
                    or row["first_cast_round_q1"] is not None
                    or row["first_cast_round_median"] is not None
                    or row["first_cast_round_q3"] is not None
                    else None
                ),
            }
            for row in db.execute(
                "SELECT card_id, card_name, games_completed, games_offered, "
                "games_cast_after_offer, games_rotted, offered_castable, cast_count, "
                "mean_first_cast_round, first_cast_round_games_reached, "
                "first_cast_round_games_not_reached, first_cast_round_q1, "
                "first_cast_round_median, first_cast_round_q3, first_cast_round_basis "
                "FROM simulation_card WHERE run_id = ? "
                "ORDER BY games_offered DESC, card_name ASC",
                (run["run_id"],),
            )
        ]
        qual_state = run["bridge_qualification_state"] or "UNKNOWN"
        covered = qual_state == "ALIGNED_WITH_SEALED_EPOCH" and bool(run["bridge_jar_sha256"])
        opponents = _run_opponents(run["opponent_ids"], run["opponent_set_hash"])
        runs.append(
            {
                **dict(run),
                "bridge_qualification_state": qual_state,
                "covered_by_sealed_epoch": covered,
                "seeds": json.loads(str(run["seeds"])),
                # the table the run played (#1688); None = "Gegnersatz unbekannt"
                "opponent_ids": opponents,
                "opponent_set_hash": run["opponent_set_hash"] if opponents is not None else None,
                "data_class": "SIMULATED_RESULT",
                "cards": cards,
            }
        )
    return runs


def unknown_opponents_caveat(runs: int) -> str:
    """The visible reservation of a group of runs without a stored opponent set (#1688): it
    is no cohort; several such runs may have played different opponents."""
    if runs == 1:
        return "Gegnersatz unbekannt: ein Lauf, Gegner nicht gespeichert"
    return "Gegnersatz unbekannt: mehrere Läufe, möglicherweise verschiedene Gegner"


def _run_opponents(raw: object, set_hash: object) -> list[str] | None:
    """The stored opponents of a run in seat order; None when not stored or unreadable."""
    if not set_hash or raw is None:
        return None
    try:
        decoded = json.loads(str(raw))
    except ValueError:
        return None
    return [str(item) for item in decoded] if isinstance(decoded, list) else None


_PROVENANCE_FIELDS = ("pilot_fingerprint", "engine_pin", "bridge_jar_sha256")


def _provenance_mix(pod_runs: Sequence[dict[str, object]]) -> dict[str, object]:
    """What the runs of one row were played with. A row that adds runs from different pilots,
    engine pins or bridge jars is a mix: it is flagged, never silently one figure. A run with a
    field not stored counts as a different (unknown) provenance next to stored ones."""
    values: dict[str, list[str]] = {}
    mixed: list[str] = []
    for name in _PROVENANCE_FIELDS:
        stored = [str(r[name]) for r in pod_runs if r.get(name)]
        distinct = sorted(set(stored))
        values[name + "s"] = distinct
        if len(distinct) > 1 or (distinct and len(stored) < len(pod_runs)):
            mixed.append(name)
    hinweise = (
        [
            "Gemischte Herkunft: Läufe mit verschiedenem "
            + ", ".join(mixed)
            + " (oder nicht gespeichert) sind in einer Zeile zusammengefasst"
        ]
        if mixed
        else []
    )
    return {
        **values,
        "provenance_mixed": bool(mixed),
        "provenance_mixed_fields": mixed,
        "provenance_hinweise": hinweise,
    }


def pod_matchup_matrix(store: StudioStore, commander_names: Sequence[str]) -> dict[str, object]:
    """Aggregate stored simulation runs of the commander by pod, opponent set and table size
    (#1404, #1688). Two runs under one pod name that played different tables are two rows; runs
    without a stored opponent set form their own row "Gegnersatz unbekannt" and are never added
    to a known one."""
    runs = list_simulations(store, commander_names)
    by_pod: dict[tuple[str, str | None, int | None], list[dict[str, object]]] = {}
    for run in runs:
        pod_name = str(run.get("pod") or "unknown")
        set_hash = run["opponent_set_hash"]
        size = run.get("table_size")
        key = (
            pod_name,
            str(set_hash) if set_hash is not None else None,
            int(str(size)) if size is not None else None,
        )
        by_pod.setdefault(key, []).append(run)

    pods_out: list[dict[str, object]] = []
    for key in sorted(by_pod, key=lambda k: (k[0], k[1] is None, k[2] or 0, k[1] or "")):
        pod_name, set_hash, size = key
        pod_runs = by_pod[key]
        planned = sum(int(str(r.get("games_planned") or 0)) for r in pod_runs)
        completed = sum(int(str(r.get("games_completed") or 0)) for r in pod_runs)
        failed = sum(int(str(r.get("games_failed") or 0)) for r in pod_runs)
        wins = round(sum(float(str(r.get("wins_fractional") or 0.0)) for r in pod_runs), 4)
        # The base of the win rate is one for the whole row (#1856, Schema 22a): the games with a
        # winner only when every run stored both ``games_drawn`` and ``games_decided`` (the same
        # predicate as ``runDrawsKnown`` on the page); otherwise all finished games for every
        # run, where a draw counts like a loss. Never a mix of the two. The base is reported.
        draws_known = all(
            r.get("games_decided") is not None and r.get("games_drawn") is not None
            for r in pod_runs
        )
        base = sum(int(str(r["games_decided"])) for r in pod_runs) if draws_known else completed
        win_rate = round(wins / base, 4) if base > 0 else None
        rounds_num = 0.0
        rounds_den = 0
        for r in pod_runs:
            mr = r.get("mean_rounds")
            gc = int(str(r.get("games_completed") or 0))
            if mr is not None and gc > 0:
                rounds_num += float(str(mr)) * gc
                rounds_den += gc
        mean_rounds = round(rounds_num / rounds_den, 2) if rounds_den > 0 else None
        qual_states = sorted(
            {str(r.get("bridge_qualification_state") or "UNKNOWN") for r in pod_runs}
        )
        all_sealed = bool(pod_runs) and all(
            bool(r.get("covered_by_sealed_epoch")) for r in pod_runs
        )
        deck_ids = sorted({str(r["deck_id"]) for r in pod_runs if r.get("deck_id")})
        provenance = _provenance_mix(pod_runs)
        pods_out.append(
            {
                "pod": pod_name,
                "opponent_set_known": set_hash is not None,
                "opponent_set_hash": set_hash,
                "opponent_ids": pod_runs[0]["opponent_ids"] if set_hash is not None else None,
                "table_size": size,
                # the row of unknown opponents is no cohort: its reservation travels with it
                "hinweise": [
                    *([] if set_hash is not None else [unknown_opponents_caveat(len(pod_runs))]),
                    *provenance["provenance_hinweise"],  # type: ignore[misc]
                ],
                **{k: v for k, v in provenance.items() if k != "provenance_hinweise"},
                "runs_count": len(pod_runs),
                "games_planned": planned,
                "games_completed": completed,
                "games_failed": failed,
                "wins_fractional": wins,
                "win_rate": win_rate,
                "win_rate_base": base,
                "win_rate_base_kind": "decided" if draws_known else "completed",
                "draws_known": draws_known,
                "games_drawn": sum(int(str(r["games_drawn"])) for r in pod_runs)
                if draws_known
                else None,
                "games_decided": sum(int(str(r["games_decided"])) for r in pod_runs)
                if draws_known
                else None,
                "mean_rounds": mean_rounds,
                "bridge_qualification_states": qual_states,
                "all_covered_by_sealed_epoch": all_sealed,
                "deck_ids": deck_ids,
            }
        )
    return {
        "schema": "studio-pod-matrix-2",
        "grouping": "pod_opponent_set_and_table_size",
        "data_class": "SIMULATED_RESULT",
        "commander": list(commander_names),
        "total_runs": len(runs),
        "total_games_completed": sum(int(str(r.get("games_completed") or 0)) for r in runs),
        "pods": pods_out,
    }


def card_detail(
    store: StudioStore,
    card_id: str,
    commander_names: Sequence[str],
    *,
    cohort: str = ALL_DECKS,
) -> dict[str, object]:
    """Everything stored about one card under the commander: observations with numerator,
    denominator, address and data class, plus co-occurring cards, neutral boards and
    simulation runs. Source rows bound to another commander are never shown."""
    db = store.connection
    row = db.execute("SELECT * FROM card_fact WHERE card_id = ?", (card_id,)).fetchone()
    if row is None:
        row = _resolve_scryfall_card_row(db, card_id)
    if row is None:
        raise KeyError(card_id)
    cohort_bound, cohort_args = bound_to("observation_cohort", "o.cohort", commander_names)
    # A name may stand in for *absent* identifiers, never override one. DISTINCT
    # includes provenance and context: repeated rows are not independent views.
    observations = [
        dict(item)
        for item in db.execute(
            "SELECT DISTINCT o.cohort, o.metric, o.value, o.numerator, o.denominator, "
            "o.data_class, o.url, o.snapshot, o.source_id, o.bracket_reported, o.role, o.condition "
            f"{OBSERVATION_SOURCE} AND (o.card_id = ? "
            "OR (o.card_id IS NULL AND o.oracle_id = ?) "
            "OR (o.card_id IS NULL AND o.oracle_id IS NULL AND (o.card_name = ? "
            "OR EXISTS (SELECT 1 FROM scryfall_card s WHERE s.oracle_id = ? AND "
            "(s.name = o.card_name OR s.front_name = o.card_name))))) "
            f"{cohort_bound} ORDER BY o.metric, o.denominator DESC, o.source_id, o.snapshot",
            (card_id, row["oracle_id"], row["oracle_name"], row["oracle_id"], *cohort_args),
        )
    ]
    used_in = [
        dict(item)
        for item in db.execute(
            "SELECT b.deck_id, b.branch, d.name FROM deck_branch b JOIN deck d USING (deck_id) "
            "JOIN deck_revision_card rc ON rc.revision_id = b.revision_id WHERE rc.card_id = ?",
            (card_id,),
        )
    ]
    pg_row = db.execute(
        "SELECT a.*" + PLAYGROUP_MULTIPLAYER + " AND a.oracle_id = ?",
        (row["oracle_id"],),
    ).fetchone()
    playgroup_detail: dict[str, object] | None = None
    if pg_row is not None:
        oracle_id = str(pg_row["oracle_id"])
        top_commanders = [
            dict(tc)
            for tc in db.execute(
                "SELECT rank, commander_name, commander_slug, color_identity, decks_count "
                "FROM playgroup_top_commander WHERE oracle_id = ? AND format_mode = 'multiplayer' ORDER BY rank",
                (oracle_id,),
            )
        ]
        final_zones = [
            dict(fz)
            for fz in db.execute(
                "SELECT zone_name, pct, instances_n "
                "FROM playgroup_final_zone WHERE oracle_id = ? AND format_mode = 'multiplayer' ORDER BY zone_name",
                (oracle_id,),
            )
        ]
        warnings: list[object] = []
        if pg_row["quality_warnings_json"]:
            try:
                warnings = json.loads(pg_row["quality_warnings_json"])
            except (ValueError, TypeError):
                # A corrupt column is not "no warnings": say so in the list the reader sees.
                warnings = ["quality_warnings_json is unreadable (UNKNOWN)"]
        playgroup_detail = dict(pg_row)
        playgroup_detail["top_commanders"] = top_commanders
        playgroup_detail["final_zones"] = final_zones
        playgroup_detail["quality_warnings"] = warnings
        playgroup_detail["insufficient_sample"] = bool(pg_row["insufficient_sample"])
        playgroup_detail["attribution"] = "Playgroup.gg (CC BY 4.0)"
        playgroup_detail["disclosure"] = (
            "Live-Korrelation (Playgroup.gg), keine kausale Kartenstärke."
        )

    return {
        "card_id": card_id,
        "sim_status": sim_readiness_status(str(row["oracle_name"])),
        "observations": observations,
        "used_in": used_in,
        "commander": list(commander_names),
        "cooccurrence": card_cooccurrence(store, card_id, commander_names, cohort=cohort),
        "neutral_boards": card_neutral_boards(store, card_id, commander_names),
        "simulations": card_simulations(store, card_id, commander_names),
        "playgroup": playgroup_detail,
    }


def _percentile(values: list[float], share: float) -> float:
    return _percentile_sorted(sorted(values), share)


def _percentile_sorted(ordered: Sequence[float], share: float) -> float:
    position = share * (len(ordered) - 1)
    low = int(position)
    high = min(low + 1, len(ordered) - 1)
    return ordered[low] + (ordered[high] - ordered[low]) * (position - low)


def _span(values: Sequence[float]) -> dict[str, float]:
    """Median and middle half of ``values`` (non-empty), sorted once."""
    ordered = sorted(values)
    return {
        "median": round(median(ordered), 2),
        "p25": round(_percentile_sorted(ordered, 0.25), 2),
        "p75": round(_percentile_sorted(ordered, 0.75), 2),
    }


def cohort_members(
    store: StudioStore, commander_names: Sequence[str]
) -> dict[str, list[sqlite3.Row]]:
    """The commander's source decks (``corpus_deck_stat`` rows) per comparison group: all, each
    play group and each named cohort."""
    db = store.connection
    if not commander_names:
        return {}
    bound, bound_args = bound_to("corpus_deck", "d.deck_id", commander_names)
    rows = db.execute(
        "SELECT s.*, d.play_group FROM corpus_deck_stat s JOIN corpus_deck d USING (deck_id) "
        f"WHERE d.duplicate_of IS NULL{bound}",
        bound_args,
    ).fetchall()
    members: dict[str, list[sqlite3.Row]] = {ALL_DECKS: list(rows)}
    for row in rows:
        members.setdefault(str(row["play_group"]), []).append(row)
    named = db.execute("SELECT cohort, deck_id FROM corpus_cohort").fetchall()
    by_id = {str(row["deck_id"]): row for row in rows}
    for item in named:
        found = by_id.get(str(item["deck_id"]))
        if found is not None:
            members.setdefault(str(item["cohort"]), []).append(found)
    tuned_seen: set[str] = set()
    tuned_rows: list[sqlite3.Row] = []
    for key in ("bracket:4", "bracket:5"):
        for r in members.get(key, []):
            did = str(r["deck_id"])
            if did not in tuned_seen:
                tuned_seen.add(did)
                tuned_rows.append(r)
    if tuned_rows:
        members["tuned"] = tuned_rows
    return members


def cohort_shapes(store: StudioStore, commander_names: Sequence[str]) -> list[dict[str, object]]:
    """How the source decks of the commander are built, per cohort: lands, creatures, average mana value of
    nonland cards (median and middle half). Decks with unresolved cards are left out and
    counted.

    Remembered per store state and commander (``cache.py``, read-only result): the figures
    cost seconds over a full corpus and change only when a write commits."""
    if not commander_names:
        return []
    return cache.cached(
        store,
        ("cohort_shapes", tuple(commander_names)),
        lambda: _cohort_shapes_uncached(store, commander_names),
    )


_ROLE_CHUNK = 900  # deck ids per statement, below SQLite's older variable limit of 999


def _cohort_shapes_uncached(
    store: StudioStore, commander_names: Sequence[str]
) -> list[dict[str, object]]:
    db = store.connection
    members = cohort_members(store, commander_names)
    role_names = [str(r[0]) for r in db.execute("SELECT DISTINCT role FROM card_role ORDER BY 1")]
    # One pass over the rows of every group: a deck sits in several groups, so its figures
    # are read once, not once per group.
    complete_by_group: dict[str, list[sqlite3.Row]] = {
        cohort: [row for row in group if row["resolved"] == row["cards"]]
        for cohort, group in members.items()
    }
    all_complete_ids = sorted(
        {str(row["deck_id"]) for group in complete_by_group.values() for row in group}
    )
    nonland_role_by_deck: dict[str, int] = {}
    role_vectors: dict[str, list[float]] = {}
    if role_names:
        wanted = set(all_complete_ids)
        column = {role: index for index, role in enumerate(role_names)}
        for deck_id, role, cards in db.execute("SELECT deck_id, role, cards FROM corpus_deck_role"):
            if deck_id in wanted and role in column:
                vector = role_vectors.get(deck_id)
                if vector is None:
                    vector = role_vectors[deck_id] = [0.0] * len(role_names)
                vector[column[role]] = float(cards)
        zeros = [0.0] * len(role_names)
        for deck_id in all_complete_ids:
            role_vectors.setdefault(deck_id, zeros)
        # The cards that count as role cards of a nonland kind are fixed per oracle id, so they
        # are worked out once per statement (a materialised CTE), not once per deck row.
        for start in range(0, len(all_complete_ids), _ROLE_CHUNK):
            chunk = all_complete_ids[start : start + _ROLE_CHUNK]
            marks = ", ".join("?" for _ in chunk)
            for row in db.execute(
                "WITH q AS MATERIALIZED (SELECT DISTINCT r.oracle_id FROM card_role r "
                "LEFT JOIN scryfall_card s ON s.oracle_id = r.oracle_id "
                "WHERE SUBSTR(COALESCE(s.type_line, ''), 1, "
                "INSTR(COALESCE(s.type_line, '') || ' // ', ' // ') - 1) NOT LIKE '%Land%') "
                "SELECT k.deck_id, SUM(k.quantity) AS cnt "
                "FROM corpus_deck_card k JOIN q ON q.oracle_id = k.oracle_id "
                f"WHERE k.deck_id IN ({marks}) AND LOWER(k.section) IN ('main', 'mainboard') "
                "AND k.quantity > 0 GROUP BY k.deck_id",
                chunk,
            ):
                nonland_role_by_deck[str(row["deck_id"])] = int(row["cnt"] or 0)
    shapes: list[dict[str, object]] = []
    for cohort, group in members.items():
        complete = complete_by_group[cohort]
        shape: dict[str, object] = {
            "cohort": cohort,
            "decks": len(group),
            "decks_counted": len(complete),
        }
        if complete:
            for field, values in (
                ("lands", [float(row["lands"]) for row in complete]),
                ("creatures", [float(row["creatures"]) for row in complete]),
                (
                    "mana_value",
                    [
                        row["nonland_mana_value"] / row["nonland_cards"]
                        for row in complete
                        if row["nonland_cards"]
                    ],
                ),
            ):
                if values:
                    shape[field] = _span(values)
        if complete and role_names:
            vectors = [role_vectors[str(row["deck_id"])] for row in complete]
            shape["roles"] = {
                role: _span(counts)
                for role, counts in zip(role_names, zip(*vectors, strict=True), strict=True)
            }
            shape["role_coverage_median"] = round(
                median(float(nonland_role_by_deck.get(str(row["deck_id"]), 0)) for row in complete),
                2,
            )
        shapes.append(shape)
    return shapes


def deck_roles(store: StudioStore, cards: Iterable[RevisionCard]) -> dict[str, int]:
    """How many main-deck cards of a list carry each role tag. A card may carry several."""
    counts: Counter[str] = Counter()
    db = store.connection
    for card in cards:
        if card.zone != "main":
            continue
        rows = db.execute(
            "SELECT r.role FROM card c JOIN card_role r USING (oracle_id) WHERE c.card_id = ?",
            (card.card_id,),
        ).fetchall()
        if not rows and card.card_id.startswith("scryfall:"):
            oracle_id = card.card_id.removeprefix("scryfall:")
            rows = db.execute(
                "SELECT r.role FROM card_role r WHERE r.oracle_id = ?",
                (oracle_id,),
            ).fetchall()
        for row in rows:
            counts[str(row["role"])] += card.quantity
    return dict(counts)


def _hypergeom_at_least(total_n: int, success_k: int, draws: int, min_hits: int) -> float | None:
    if total_n < draws or draws <= 0 or success_k < 0 or success_k > total_n:
        return None
    denom = math.comb(total_n, draws)
    if denom == 0:
        return None
    hits = sum(
        math.comb(success_k, i) * math.comb(total_n - success_k, draws - i)
        for i in range(max(min_hits, 0), min(success_k, draws) + 1)
        if 0 <= draws - i <= total_n - success_k
    )
    return round(hits / denom, 4)


def _hypergeom_range(
    total_n: int, success_k: int, draws: int, low_hits: int, high_hits: int
) -> float | None:
    if total_n < draws or draws <= 0 or success_k < 0 or success_k > total_n:
        return None
    denom = math.comb(total_n, draws)
    if denom == 0:
        return None
    hits = sum(
        math.comb(success_k, i) * math.comb(total_n - success_k, draws - i)
        for i in range(max(low_hits, 0), min(high_hits, success_k, draws) + 1)
        if 0 <= draws - i <= total_n - success_k
    )
    return round(hits / denom, 4)


def draw_probabilities(main_cards: int, lands: int) -> dict[str, object] | None:
    """Exact hypergeometric land-draw probabilities on the main deck (``DERIVED_DESCRIPTIVE``).

    Draw windows (#2310 Block A): in multiplayer free-for-all every player draws on
    turn 1, so ``7 + T`` cards are seen by own turn ``T`` (``turn_3_draw_10``,
    ``turn_4_draw_11``). The legacy ``turn_3_draw_9`` / ``turn_4_draw_10`` windows keep
    their exact values and are labelled as what they are: the ``6 + T`` window of the
    starting player of a two-player game, the only player who skips the turn 1 draw.
    They are never silently reinterpreted as multiplayer windows; the land threshold
    stays ``T`` in every window.
    """
    if main_cards < 10:
        return None

    def window(turn: int, draws: int, kind: str, rule: str) -> dict[str, object]:
        return {
            "turn": turn,
            "draws": draws,
            "window": kind,
            "draw_rule": rule,
            "at_least_3_lands": _hypergeom_at_least(main_cards, lands, draws, 3),
            "at_least_4_lands": _hypergeom_at_least(main_cards, lands, draws, 4),
        }

    ffa = "multiplayer_free_for_all"
    ffa_rule = "7+T cards by turn T: every player draws on turn 1"
    two_player = "two_player_starting_player"
    two_player_rule = (
        "6+T cards by turn T: only the two-player starting player skips the turn 1 draw"
    )
    return {
        "data_class": "DERIVED_DESCRIPTIVE",
        "main_cards": main_cards,
        "lands": lands,
        "opening_7": {
            "turn": 0,
            "draws": 7,
            "window": "opening_hand",
            "draw_rule": "7 cards before any draw step",
            "at_least_2_lands": _hypergeom_at_least(main_cards, lands, 7, 2),
            "at_least_3_lands": _hypergeom_at_least(main_cards, lands, 7, 3),
            "between_3_and_4_lands": _hypergeom_range(main_cards, lands, 7, 3, 4),
            "at_least_4_lands": _hypergeom_at_least(main_cards, lands, 7, 4),
        },
        "turn_3_draw_10": window(3, 10, ffa, ffa_rule),
        "turn_4_draw_11": window(4, 11, ffa, ffa_rule),
        "turn_3_draw_9": window(3, 9, two_player, two_player_rule),
        "turn_4_draw_10": window(4, 10, two_player, two_player_rule),
    }


def deck_shape(rows: Iterable[sqlite3.Row]) -> dict[str, object]:
    """Counts of one deck list: size, types, curve, color symbols, mana sources, and
    exact hypergeometric land-draw probabilities."""
    row_list = list(rows)
    identity: set[str] = set()
    for row in row_list:
        if row["zone"] == "commander":
            identity.update(
                letter for letter in str(row["color_identity"] or "") if letter in "WUBRG"
            )
    total = 0
    types: Counter[str] = Counter()
    curve: Counter[int] = Counter()
    pips: Counter[str] = Counter()
    sources: Counter[str] = Counter()
    mana_value_sum = 0.0
    mana_value_known_count = 0
    mana_value_unknown = 0
    nonland = 0
    for row in row_list:
        quantity = int(row["quantity"])
        total += quantity
        if row["zone"] == "commander":
            continue
        group = main_type(row["type_line"])
        types[group] += quantity
        produced = str(row["produced_mana"] or "")
        for letter in produced:
            if not identity or letter in identity or letter == "C":
                sources[letter] += quantity
        if group == "Land":
            continue
        nonland += quantity
        # Unknown mana value is separate, never a 0-mana-value spell (#2310):
        # the curve and the known mean cover known values only.
        if row["mana_value"] is None or row["mana_value"] == "":
            mana_value_unknown += quantity
        else:
            value = float(row["mana_value"])
            mana_value_sum += value * quantity
            mana_value_known_count += quantity
            curve[min(int(value), 7)] += quantity
        front_cost = str(row["mana_cost"] or "").split(" // ")[0]
        for symbol in _SYMBOL.findall(front_cost):
            for letter in "WUBRG":
                if letter in symbol.split("/"):
                    pips[letter] += quantity
    lands = types.get("Land", 0)
    main_cards = lands + nonland
    return {
        "cards": total,
        "types": dict(types),
        "curve": {str(key): curve.get(key, 0) for key in range(8)},
        "pips": dict(pips),
        "mana_sources": dict(sources),
        "lands": lands,
        "creatures": types.get("Creature", 0),
        "nonland": nonland,
        # Full-list mean only when every nonland mana value is known; with
        # unknowns it is null and the known-subset mean/counts say so.
        "mana_value": (
            round(mana_value_sum / mana_value_known_count, 2)
            if mana_value_known_count and not mana_value_unknown
            else None
        ),
        "mana_value_known": (
            round(mana_value_sum / mana_value_known_count, 2) if mana_value_known_count else None
        ),
        "mana_value_known_count": mana_value_known_count,
        "mana_value_unknown": mana_value_unknown,
        "draw_probabilities": draw_probabilities(main_cards, lands),
    }


def diff_lists(
    store: StudioStore,
    base_cards: Sequence[RevisionCard],
    target_cards: Sequence[RevisionCard],
) -> dict[str, object]:
    """Objective card, shape and role difference between two deck lists (``DERIVED_DESCRIPTIVE``)."""
    base_rows = list_rows(store, base_cards)
    target_rows = list_rows(store, target_cards)
    base_by_id = {
        str(r["card_id"]): (int(r["quantity"]), str(r["oracle_name"]), main_type(r["type_line"]))
        for r in base_rows
        if r["zone"] == "main"
    }
    target_by_id = {
        str(r["card_id"]): (int(r["quantity"]), str(r["oracle_name"]), main_type(r["type_line"]))
        for r in target_rows
        if r["zone"] == "main"
    }
    added: list[dict[str, object]] = []
    removed: list[dict[str, object]] = []
    changed: list[dict[str, object]] = []
    added_slots = 0
    removed_slots = 0
    for card_id in sorted(
        set(base_by_id) | set(target_by_id),
        key=lambda cid: (target_by_id.get(cid) or base_by_id[cid])[1],
    ):
        b_item = base_by_id.get(card_id)
        t_item = target_by_id.get(card_id)
        if b_item is None and t_item is not None:
            added.append(
                {"card_id": card_id, "name": t_item[1], "group": t_item[2], "quantity": t_item[0]}
            )
            added_slots += t_item[0]
        elif t_item is None and b_item is not None:
            removed.append(
                {"card_id": card_id, "name": b_item[1], "group": b_item[2], "quantity": b_item[0]}
            )
            removed_slots += b_item[0]
        elif b_item is not None and t_item is not None and b_item[0] != t_item[0]:
            delta = t_item[0] - b_item[0]
            changed.append(
                {
                    "card_id": card_id,
                    "name": t_item[1],
                    "group": t_item[2],
                    "base_quantity": b_item[0],
                    "target_quantity": t_item[0],
                    "delta": delta,
                }
            )
            if delta > 0:
                added_slots += delta
            else:
                removed_slots += -delta
    base_shape = deck_shape(base_rows)
    target_shape = deck_shape(target_rows)
    base_roles = deck_roles(store, base_cards)
    target_roles = deck_roles(store, target_cards)
    all_roles = sorted(set(base_roles) | set(target_roles))
    role_deltas = {
        role: {
            "base": base_roles.get(role, 0),
            "target": target_roles.get(role, 0),
            "delta": target_roles.get(role, 0) - base_roles.get(role, 0),
        }
        for role in all_roles
        if base_roles.get(role, 0) != target_roles.get(role, 0)
    }
    return {
        "data_class": "DERIVED_DESCRIPTIVE",
        "added": added,
        "removed": removed,
        "changed": changed,
        "added_slots": added_slots,
        "removed_slots": removed_slots,
        "base_shape": base_shape,
        "target_shape": target_shape,
        "role_deltas": role_deltas,
    }


class DraftConflict(ValueError):
    """The stored draft or branch state changed in another tab or page."""


def _next_draft_stamp(previous: str | None) -> str:
    """UTC timestamp with microsecond precision that always advances beyond ``previous``."""
    now = datetime.now(UTC)
    if previous:
        try:
            prev_dt = datetime.fromisoformat(previous.replace("Z", "+00:00"))
            if prev_dt.tzinfo is None:
                prev_dt = prev_dt.replace(tzinfo=UTC)
            if now <= prev_dt:
                now = prev_dt + timedelta(microseconds=1)
        except ValueError:
            pass
    stamp = now.strftime("%Y-%m-%dT%H:%M:%S.%fZ")
    if previous and stamp <= previous:
        stamp = (now + timedelta(microseconds=1)).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
    return stamp


def read_draft(store: StudioStore, deck_id: str, branch: str) -> dict[str, object] | None:
    row = store.connection.execute(
        "SELECT cards, base_revision_id, updated_at FROM deck_draft WHERE deck_id = ? "
        "AND branch = ?",
        (deck_id, branch),
    ).fetchone()
    if row is None:
        return None
    return {
        "cards": json.loads(row["cards"]),
        "base_revision_id": row["base_revision_id"],
        "updated_at": row["updated_at"],
    }


def write_draft(
    store: StudioStore,
    deck_id: str,
    branch: str,
    cards: Sequence[RevisionCard],
    base_revision_id: str | None,
    *,
    expected_updated_at: str | None = None,
    expected_base_revision_id: str | None = None,
    check_conflict: bool = False,
) -> str:
    """Keep the list being worked on. When ``check_conflict`` is set, refuse stale overwrites
    with ``DraftConflict`` inside the same write transaction."""
    payload = json.dumps(
        [{"card_id": c.card_id, "quantity": c.quantity, "zone": c.zone} for c in cards]
    )
    db = store.connection
    own_tx = not db.in_transaction
    if own_tx:
        db.execute("BEGIN IMMEDIATE")
    try:
        draft_row = db.execute(
            "SELECT updated_at, base_revision_id FROM deck_draft WHERE deck_id = ? AND branch = ?",
            (deck_id, branch),
        ).fetchone()
        if check_conflict:
            expected_ts = expected_updated_at or None
            if draft_row is not None:
                if expected_ts != str(draft_row["updated_at"]):
                    raise DraftConflict(
                        "Der Entwurf wurde in einem anderen Tab oder auf einer anderen Seite "
                        "geändert. Lade den aktuellen Stand, um nichts zu überschreiben."
                    )
            else:
                if expected_ts is not None:
                    raise DraftConflict(
                        "Der Entwurf wurde in einem anderen Tab gespeichert oder verworfen. "
                        "Lade den aktuellen Stand, um nichts zu überschreiben."
                    )
                if expected_base_revision_id is not None:
                    branch_row = db.execute(
                        "SELECT revision_id FROM deck_branch WHERE deck_id = ? AND branch = ?",
                        (deck_id, branch),
                    ).fetchone()
                    if (
                        branch_row is not None
                        and str(branch_row["revision_id"]) != expected_base_revision_id
                    ):
                        raise DraftConflict(
                            "In einem anderen Tab wurde ein neuer Stand gespeichert. "
                            "Lade den aktuellen Stand, um nichts zu überschreiben."
                        )
        previous = str(draft_row["updated_at"]) if draft_row is not None else None
        stamp = _next_draft_stamp(previous)
        db.execute(
            "INSERT INTO deck_draft(deck_id, branch, cards, base_revision_id, updated_at) "
            "VALUES (?, ?, ?, ?, ?) ON CONFLICT(deck_id, branch) DO UPDATE SET "
            "cards = excluded.cards, base_revision_id = excluded.base_revision_id, "
            "updated_at = excluded.updated_at",
            (deck_id, branch, payload, base_revision_id, stamp),
        )
    except BaseException:
        if own_tx:
            db.rollback()
        raise
    if own_tx:
        db.commit()
    return stamp


class DraftChangeRefused(ValueError):
    """A single-card change the deck rules or the collection do not allow (German sentence)."""


def change_draft_card(
    store: StudioStore, deck_id: str, branch: str, card_id: str, delta: int
) -> dict[str, object]:
    """Add one copy of a card to the working list of a variant, or take one out.

    This is the change another page (the tier list) makes without holding the whole list: it
    starts from the draft, else from the saved state of the variant, and writes a draft. The
    limits are the builder's: only a card of the commander's pool (in the collection,
    commander legal, inside the colour identity of the deck's commanders), one copy, any
    number only for basic lands and "any number of cards named" cards, never more than the
    free copies of the collection. Read and write happen in one write transaction, so two
    changes at the same time never lose a card. Nothing is saved as a revision. ``KeyError``
    for an unknown deck, variant or card.
    """
    if delta not in (1, -1):
        raise ValueError("delta must be 1 or -1")
    with _draft_card_edit(store):
        return _change_draft_card(store, deck_id, branch, card_id, delta)


@contextmanager
def _draft_card_edit(store: StudioStore) -> Iterator[sqlite3.Connection]:
    db = store.connection
    if db.in_transaction:
        raise RuntimeError("change_draft_card needs its own transaction")
    db.execute("BEGIN IMMEDIATE")
    try:
        yield db
        db.commit()
    except BaseException:
        db.rollback()
        raise


def add_shortlisted_card(
    store: StudioStore, expected: VariantView, oracle_id: str
) -> dict[str, object]:
    """One explicit, scope-checked add via the existing collection draft editor."""
    try:
        with _draft_card_edit(store) as db:
            card_id, oracle_name = tam_shortlist_store.draft_collection_card(
                db, expected=expected, oracle_id=oracle_id
            )
            result = _change_draft_card(
                store,
                expected.deck_id,
                expected.branch,
                card_id,
                1,
                absent_oracle=(oracle_id, oracle_name),
            )
    except sqlite3.Error:
        raise ShortlistRefused("store_unavailable") from None
    return {
        **result,
        "deck_id": expected.deck_id,
        "branch": expected.branch,
        "revision_id": expected.revision_id,
        "oracle_id": oracle_id,
    }


def _change_draft_card(
    store: StudioStore,
    deck_id: str,
    branch: str,
    card_id: str,
    delta: int,
    *,
    absent_oracle: tuple[str, str] | None = None,
) -> dict[str, object]:
    db = store.connection
    base = db.execute(
        "SELECT revision_id FROM deck_branch WHERE deck_id = ? AND branch = ?", (deck_id, branch)
    ).fetchone()
    if base is None:
        raise KeyError(f"{deck_id}/{branch}")
    card = db.execute(
        "SELECT c.oracle_id, c.oracle_name, c.is_basic_land, c.oracle_text, c.commander_legal, "
        "c.color_identity, i.card_id AS owned_id, i.owned_lower_bound, i.reserved, i.available_lower_bound "
        "FROM card_fact c LEFT JOIN inventory i USING (card_id) WHERE c.card_id = ?",
        (card_id,),
    ).fetchone()
    if card is None and absent_oracle is None:
        raise KeyError(card_id)
    payload = db.execute(
        "SELECT cards, base_revision_id, updated_at FROM deck_draft "
        "WHERE deck_id = ? AND branch = ?",
        (deck_id, branch),
    ).fetchone()
    if payload is not None:
        entries = [
            RevisionCard(str(e["card_id"]), int(e["quantity"]), str(e["zone"]))
            for e in json.loads(payload["cards"])
        ]
        base_revision = payload["base_revision_id"]
        previous_stamp: str | None = str(payload["updated_at"])
    else:
        entries = [
            RevisionCard(str(row["card_id"]), int(row["quantity"]), str(row["zone"]))
            for row in db.execute(
                "SELECT card_id, quantity, zone FROM deck_revision_card WHERE revision_id = ? "
                "ORDER BY zone, card_id",
                (base["revision_id"],),
            )
        ]
        base_revision = base["revision_id"]
        previous_stamp = None
    if absent_oracle is not None:
        oracle, full_name = absent_oracle
        public_id = f"scryfall:{oracle}"
        rows = db.execute(
            "SELECT card_id, oracle_id, oracle_name FROM card "
            "WHERE oracle_id = ? OR oracle_name = ? OR card_id = ?",
            (oracle, full_name, public_id),
        ).fetchall()
        in_draft = {entry.card_id for entry in entries}
        if any(row[0] in in_draft and row[1] == oracle for row in rows):
            raise ShortlistRefused("already_in_draft")
        # An exact full-name match under a missing or contradictory ID may
        # be another copy. Never use that name to guess the old row's identity.
        if any(
            row[0] in in_draft
            and row[1] != oracle
            and (row[2] == full_name or (row[0] == public_id and row[1] is not None))
            for row in rows
        ):
            raise ShortlistRefused("draft_card_identity_unconfirmed")
        if public_id in in_draft:
            raise ShortlistRefused("already_in_draft")
        if card is None or card["owned_id"] is None:
            raise ShortlistRefused("draft_card_not_collected")
        if card["oracle_id"] != oracle:
            raise ShortlistRefused("card_unavailable")
        if (
            card["oracle_name"] != full_name
            and db.execute(
                "SELECT 1 FROM scryfall_card WHERE name = ? AND oracle_id != ? LIMIT 1",
                (card["oracle_name"], oracle),
            ).fetchone()
            is not None
        ):
            raise ShortlistRefused("draft_card_identity_conflict")
        owned, reserved, free = (
            card["owned_lower_bound"],
            card["reserved"],
            card["available_lower_bound"],
        )
        if (
            type(owned) is not int
            or owned < 1
            or type(reserved) is not int
            or reserved < 0
            or type(free) is not int
            or not 0 <= free <= max(owned - reserved, 0)
        ):
            raise ShortlistRefused("draft_collection_unconfirmed")
    if card is None:
        raise KeyError(card_id)
    name = absent_oracle[1] if absent_oracle is not None else str(card["oracle_name"])
    commanders = [e.card_id for e in entries if e.zone == "commander"]
    if card_id in commanders:
        raise DraftChangeRefused(f"{name} ist der Commander dieses Decks und zählt schon mit.")
    current = sum(e.quantity for e in entries if e.card_id == card_id and e.zone == "main")
    if delta == 1:
        # only a card the builder would offer: owned, commander legal, inside the identity
        identity: frozenset[str] = frozenset()
        for commander_id in commanders:
            row = db.execute(
                "SELECT color_identity FROM card_fact WHERE card_id = ?", (commander_id,)
            ).fetchone()
            identity |= color_set(row["color_identity"] if row else None)
        if card["owned_id"] is None:
            raise DraftChangeRefused(f"{name} ist nicht in deiner Sammlung.")
        if not card["commander_legal"]:
            raise DraftChangeRefused(f"{name} ist im Commander-Format nicht erlaubt.")
        if commanders and not color_set(card["color_identity"]) <= identity:
            raise DraftChangeRefused(
                f"{name} passt nicht in die Farbidentität des Commanders dieses Decks."
            )
        free = max(int(card["available_lower_bound"] or 0), 0)
        any_number = bool(card["is_basic_land"]) or (
            "A deck can have any number of cards named" in str(card["oracle_text"] or "")
        )
        if current >= (free if any_number else min(1, free)):
            if free < 1:
                raise DraftChangeRefused(f"Für {name} ist keine freie Kopie in der Sammlung.")
            if any_number:
                raise DraftChangeRefused(f"Alle freien Kopien von {name} sind schon im Deck.")
            raise DraftChangeRefused(f"{name} ist schon im Deck (nur eine Kopie erlaubt).")
    elif current < 1:
        raise DraftChangeRefused(f"{name} ist nicht im Deck, es gibt nichts zu entfernen.")
    quantity = current + delta
    kept = [e for e in entries if not (e.card_id == card_id and e.zone == "main")]
    if quantity:
        kept.append(RevisionCard(card_id, quantity, "main"))
    stamp = _next_draft_stamp(previous_stamp)
    db.execute(
        "INSERT INTO deck_draft(deck_id, branch, cards, base_revision_id, updated_at) "
        "VALUES (?, ?, ?, ?, ?) ON CONFLICT(deck_id, branch) DO UPDATE SET "
        "cards = excluded.cards, base_revision_id = excluded.base_revision_id, "
        "updated_at = excluded.updated_at",
        (
            deck_id,
            branch,
            json.dumps(
                [{"card_id": c.card_id, "quantity": c.quantity, "zone": c.zone} for c in kept]
            ),
            base_revision,
            stamp,
        ),
    )
    answer: dict[str, object] = {
        "card_id": card_id,
        "name": name,
        "quantity": quantity,
        "deck_cards": sum(e.quantity for e in kept),
        "draft": True,
    }
    if absent_oracle is not None:
        answer["draft_stamp"] = stamp
    return answer


def set_favorite(store: StudioStore, card_id: str, favorite: bool) -> dict[str, object]:
    """Set or clear only the favorite mark of a card; its exclusion and note stay as stored.
    Returns the whole mark. ``KeyError`` for an unknown card."""
    if card_id.startswith("scryfall:"):
        ensure_scryfall_cards(store, [card_id])
    with store.connection as db:
        if db.execute("SELECT 1 FROM card WHERE card_id = ?", (card_id,)).fetchone() is None:
            raise KeyError(card_id)
        db.execute(
            "INSERT INTO card_mark(card_id, favorite, excluded, note, updated_at) "
            "VALUES (?, ?, 0, '', ?) ON CONFLICT(card_id) DO UPDATE SET "
            "favorite = excluded.favorite, updated_at = excluded.updated_at",
            (card_id, int(favorite), now_utc()),
        )
        row = db.execute(
            "SELECT favorite, excluded, note FROM card_mark WHERE card_id = ?", (card_id,)
        ).fetchone()
    return {
        "card_id": card_id,
        "favorite": bool(row["favorite"]),
        "excluded": bool(row["excluded"]),
        "note": str(row["note"] or ""),
    }


def _delete_draft_row(
    db: sqlite3.Connection, deck_id: str, branch: str, keep_based_on: str | None
) -> None:
    if keep_based_on is None:
        db.execute("DELETE FROM deck_draft WHERE deck_id = ? AND branch = ?", (deck_id, branch))
    else:
        db.execute(
            "DELETE FROM deck_draft WHERE deck_id = ? AND branch = ? "
            "AND (base_revision_id IS NULL OR base_revision_id != ?)",
            (deck_id, branch, keep_based_on),
        )


def drop_draft(
    store: StudioStore,
    deck_id: str,
    branch: str,
    *,
    keep_based_on: str | None = None,
    expected_updated_at: str | None = None,
) -> None:
    """Drop the draft of ``branch``. With ``keep_based_on``, a draft whose base is that revision
    stays: it was started on the state just saved and is newer than the save (#1727). With
    ``expected_updated_at``, refuse to delete a newer draft with ``DraftConflict`` inside the
    same write transaction (#1739). A revision save must not drop its draft through this
    helper after committing: it deletes every draft not based on the saved revision,
    including a newer one the saver never saw (#2312). The save binds the exact draft stamp
    inside its own transaction instead (``decks.create_revision_with_draft``)."""
    db = store.connection
    if expected_updated_at is None:
        with db:
            _delete_draft_row(db, deck_id, branch, keep_based_on)
        return
    own_tx = not db.in_transaction
    if own_tx:
        db.execute("BEGIN IMMEDIATE")
    try:
        row = db.execute(
            "SELECT updated_at FROM deck_draft WHERE deck_id = ? AND branch = ?",
            (deck_id, branch),
        ).fetchone()
        if row is not None:
            if str(row["updated_at"]) != expected_updated_at:
                raise DraftConflict(
                    "Der Entwurf wurde in einem anderen Tab oder auf einer anderen Seite "
                    "geändert und wird nicht verworfen. Lade den aktuellen Stand."
                )
            _delete_draft_row(db, deck_id, branch, keep_based_on)
    except BaseException:
        if own_tx:
            db.rollback()
        raise
    if own_tx:
        db.commit()


def set_mark(
    store: StudioStore, card_id: str, *, favorite: bool, excluded: bool, note: str
) -> None:
    """The Owner's own marks on a card: favorite, excluded from suggestions, a note."""
    if card_id.startswith("scryfall:"):
        ensure_scryfall_cards(store, [card_id])
    with store.connection as db:
        if db.execute("SELECT 1 FROM card WHERE card_id = ?", (card_id,)).fetchone() is None:
            raise KeyError(card_id)
        db.execute(
            "INSERT INTO card_mark(card_id, favorite, excluded, note, updated_at) "
            "VALUES (?, ?, ?, ?, ?) ON CONFLICT(card_id) DO UPDATE SET "
            "favorite = excluded.favorite, excluded = excluded.excluded, note = excluded.note, "
            "updated_at = excluded.updated_at",
            (card_id, int(favorite), int(excluded), note, now_utc()),
        )


def list_decks(store: StudioStore) -> list[dict[str, object]]:
    from .labels import deck_labels as _deck_labels

    db = store.connection
    deck_labels = _deck_labels(store)
    decks: list[dict[str, object]] = []
    for deck in db.execute("SELECT deck_id, name, created_at FROM deck ORDER BY name"):
        branches = [
            dict(row)
            for row in db.execute(
                "SELECT b.branch, b.revision_id, r.created_at, r.note, "
                "(SELECT SUM(quantity) FROM deck_revision_card c "
                " WHERE c.revision_id = b.revision_id) AS cards, "
                "(SELECT 1 FROM deck_draft f WHERE f.deck_id = b.deck_id "
                " AND f.branch = b.branch) AS has_draft "
                "FROM deck_branch b JOIN deck_revision r USING (revision_id) "
                "WHERE b.deck_id = ? ORDER BY b.branch",
                (deck["deck_id"],),
            )
        ]
        commanders = [
            str(row[0])
            for row in db.execute(
                "SELECT DISTINCT f.oracle_name FROM deck_branch b JOIN deck_revision_card rc "
                "ON rc.revision_id = b.revision_id AND rc.zone = 'commander' "
                "JOIN card_fact f ON f.card_id = rc.card_id WHERE b.deck_id = ? ORDER BY 1",
                (deck["deck_id"],),
            )
        ]
        decks.append(
            {
                **dict(deck),
                "commanders": commanders,
                "branches": branches,
                "labels": deck_labels.get(str(deck["deck_id"]), []),
            }
        )
    return decks


def history(store: StudioStore, deck_id: str) -> list[dict[str, object]]:
    db = store.connection
    rows = [
        dict(row)
        for row in db.execute(
            "SELECT r.revision_id, r.parent_revision_id, r.note, r.created_at, "
            "(SELECT SUM(quantity) FROM deck_revision_card c "
            " WHERE c.revision_id = r.revision_id) AS cards "
            "FROM deck_revision r WHERE r.deck_id = ? ORDER BY r.created_at DESC, r.rowid DESC",
            (deck_id,),
        )
    ]
    parents: dict[str, str | None] = {
        str(row["revision_id"]): (
            str(row["parent_revision_id"]) if row["parent_revision_id"] is not None else None
        )
        for row in rows
    }
    heads = sorted(
        (
            (str(b["branch"]), str(b["revision_id"]))
            for b in db.execute(
                "SELECT branch, revision_id FROM deck_branch WHERE deck_id = ?", (deck_id,)
            )
        ),
        key=lambda item: (0 if item[0] == "main" else 1, item[0]),
    )
    branch_by_rev: dict[str, str] = {}
    for branch_name, head_rev in heads:
        cur: str | None = head_rev
        seen: set[str] = set()
        while cur is not None and cur not in seen and cur in parents:
            seen.add(cur)
            branch_by_rev.setdefault(cur, branch_name)
            cur = parents[cur]
    for row in rows:
        row["branch"] = branch_by_rev.get(str(row["revision_id"]))
    return rows
