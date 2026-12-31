"""Stored decks, their commanders and their stored simulation runs, read from the store.

Used by the pages for playing and simulating. Building decks lives in other programs
(``AGENTS.md`` §1); a deck comes here as a text list.
"""

from __future__ import annotations

import functools
import json
from collections.abc import Sequence

from commander_lab.bridge_qualification import (
    outside_qualified_seat_range,
    seat_qualification_fields,
)
from commander_lab.deck_readiness import (
    _CARD_FACTS_PATH,
    _PILOT_KNOWLEDGE_PATH,
    _CardData,
)

from .decks import color_set
from .store import BINDING_KINDS, StudioStore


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
        covered = (
            qual_state == "ALIGNED_WITH_SEALED_EPOCH"
            and bool(run["bridge_jar_sha256"])
            and not outside_qualified_seat_range(run["table_size"])
        )
        opponents = _run_opponents(run["opponent_ids"], run["opponent_set_hash"])
        runs.append(
            {
                **dict(run),
                "bridge_qualification_state": qual_state,
                "covered_by_sealed_epoch": covered,
                **seat_qualification_fields(run["table_size"]),
                "seeds": json.loads(str(run["seeds"])),
                # the table the run played (#1688); None = "Gegnersatz unbekannt"
                "opponent_ids": opponents,
                "opponent_set_hash": run["opponent_set_hash"] if opponents is not None else None,
                "data_class": "SIMULATED_RESULT",
                "cards": cards,
            }
        )
    return runs


def _run_opponents(raw: object, set_hash: object) -> list[str] | None:
    """The stored opponents of a run in seat order; None when not stored or unreadable."""
    if not set_hash or raw is None:
        return None
    try:
        decoded = json.loads(str(raw))
    except ValueError:
        return None
    return [str(item) for item in decoded] if isinstance(decoded, list) else None


def list_decks(store: StudioStore) -> list[dict[str, object]]:
    db = store.connection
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
