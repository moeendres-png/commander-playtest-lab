"""Per-card evidence behind the tier list (Refs #1185, R3).

Every figure here is a count with its denominator, a missing value is stated as missing and
never as zero, and the evidence layers stay apart: facts and mechanical features, observed
decks, observed games, verified combos and simulated results. Nothing in this module ranks a
card. The tier of every card is ``UNRATED`` until a model with outcome evidence exists (see
``TIER_POLICY``); frequency in source decks, EDHREC inclusion or lift, and counts of any kind
never set a tier on their own.

The Owner's own marks (favorite, excluded, note) are not read here. They are filters and
availability conditions for the Owner's own use, never a strength signal, and
``tests/unit/test_studio_evidence.py`` pins that: changing a mark must not change one byte of
the evidence.
"""

from __future__ import annotations

import json
import re
import sqlite3
from collections.abc import Sequence
from pathlib import Path

from . import number_contract
from .builder import (
    ALL_DECKS,
    OBSERVATION_CARD,
    OBSERVATION_SOURCE,
    PLAYGROUP_MULTIPLAYER,
    SMALL_DENOMINATOR,
    bound_to,
    pool_cards,
    unknown_opponents_caveat,
)
from .sources import calculate_card_coverage_record, load_spellbook_combo_cards
from .store import StudioStore

EVIDENCE_SCHEMA = "studio-evidence-2"
MECHANICAL_RULES_VERSION = "mechanical-1"

VIEW_GLOBAL = "global"
VIEW_COMMANDER = "commander"
VIEWS = (VIEW_GLOBAL, VIEW_COMMANDER)

LAYER_FACT = "fact"
LAYER_DECK = "observed_deck"
LAYER_GAME = "observed_game"
LAYER_COMBO = "combo_verified"
LAYER_SIMULATED = "simulated_result"
LAYERS = (LAYER_FACT, LAYER_DECK, LAYER_GAME, LAYER_COMBO, LAYER_SIMULATED)
# The layers the page counts as "present" (its sort key "Anzahl vorhandener Schichten" and
# the coverage list). The simulated layer is shown on its own but is not counted: simulation
# outcomes count in the tier list only through the Owner's adjustable weight of the strength
# index (default 0), never through a sort key or a coverage figure (Owner, 2026-11-12).
COVERAGE_LAYERS = (LAYER_FACT, LAYER_DECK, LAYER_GAME, LAYER_COMBO)

PRESENT = "PRESENT"
# Zero hits in a corpus that is known and non-empty: a real descriptive zero, not weakness.
ABSENT_IN_KNOWN_CORPUS = "ABSENT_IN_KNOWN_CORPUS"
# The source exists and was read, and has no row for this card.
NONE_RECORDED = "NONE_RECORDED"
# No source for this layer has been imported yet; the value is unknown, not zero.
NOT_COLLECTED = "NOT_COLLECTED"
NOT_APPLICABLE = "NOT_APPLICABLE"

UNRATED = "UNRATED"
NO_VALIDATED_MODEL = "NO_VALIDATED_OUTCOME_MODEL"

TIER_POLICY: dict[str, object] = {
    "version": "tier-policy-2",
    "tiers": ["S", "A", "B", "C", "D"],
    "validated_model": None,
    "rule": (
        "A measured result rating needs a target defined in advance, a calibrated model and "
        "out-of-sample (leave-commander-out) evidence. No such model exists, so the "
        "outcome-based rating of every card is UNRATED. The only thing the page calls a Tier "
        "(S to D, U) is the strength index of strength.py: an index from the Owner's weights "
        "over counted usage data, not a measured strength. Corpus frequency, EDHREC inclusion "
        "or lift, the Owner's marks and counts of any kind never set the outcome-based rating "
        "on their own. Missing evidence is never a low tier."
    ),
    "never_inputs": [
        "favorite",
        "excluded",
        "note",
        "archetype_label",
        "corpus_frequency",
        "edhrec_inclusion",
    ],
}

_COMBOS_PATH = Path(__file__).resolve().parents[3] / "data" / "meta" / "spellbook_combos.json"
# The data files ``pool_evidence`` reads on every call: part of the key of the remembered
# ``/api/evidence`` answer (``answer_cache``), stamped by content (SHA-256), so a changed file is
# seen at once, also when a rewrite keeps its size and modification time (#1615).
ANSWER_FILES = (_COMBOS_PATH,)
_GAME_COHORT_PREFIXES = ("playgroup",)
_ETB = re.compile(r"\b(?:when|whenever)\b[^.\n]*\benters\b", re.IGNORECASE)
_ADD_MANA = re.compile(r"\badd\b[^.\n]*\{", re.IGNORECASE)


def mechanical_features(type_line: str, text: str, produced_mana: str) -> list[dict[str, object]]:
    """Deterministic features read from the type line and the Oracle text.

    Each feature carries the rule that decides it. They state what a card is or says, not how
    good it is, and the rules are versioned (``MECHANICAL_RULES_VERSION``).
    """
    front = type_line.split(" // ")[0]
    return [
        {
            "feature": "creature_spell",
            "holds": "Creature" in front,
            "rule": "the front face is a creature",
        },
        {"feature": "land", "holds": "Land" in front, "rule": "the front face is a land"},
        {
            "feature": "enters_trigger_text",
            "holds": bool(_ETB.search(text)),
            "rule": "the text has a 'when or whenever ... enters' trigger (own or another)",
        },
        {
            "feature": "produces_mana",
            "holds": bool(produced_mana) or bool(_ADD_MANA.search(text)),
            "rule": "Scryfall lists produced mana, or the text says 'Add {...}'",
        },
    ]


def _role_claims(db: sqlite3.Connection) -> dict[str, list[dict[str, object]]]:
    claims: dict[str, list[dict[str, object]]] = {}
    seen: set[tuple[object, ...]] = set()
    for row in db.execute(
        "SELECT oracle_id, role, role_origin, original_tag, mapping_rule FROM card_role_claim "
        "ORDER BY oracle_id, role, role_origin, original_tag, mapping_rule"
    ):
        key = tuple(row)
        if key in seen:
            continue
        seen.add(key)
        claims.setdefault(str(row["oracle_id"]), []).append(
            {
                "role": row["role"],
                "origin": row["role_origin"],
                "original_tag": row["original_tag"],
                "mapping_rule": row["mapping_rule"],
            }
        )
    return claims


def _is_game_cohort(cohort: str) -> bool:
    return cohort.startswith(_GAME_COHORT_PREFIXES)


def _observations(
    db: sqlite3.Connection, name_to_id: dict[str, str], commander_names: Sequence[str]
) -> dict[str, list[dict[str, object]]]:
    """Stored observation rows per card id, keeping numerator, denominator and snapshot.

    Only cohorts bound to the commander; without a commander only cohorts bound to none."""
    rows: dict[str, list[dict[str, object]]] = {}
    if commander_names:
        bound, bound_args = bound_to("observation_cohort", "o.cohort", commander_names)
    else:
        bound, bound_args = (
            " AND NOT EXISTS (SELECT 1 FROM commander_binding cb "
            "WHERE cb.kind = 'observation_cohort' AND cb.key = o.cohort)",
            [],
        )
    seen: set[tuple[object, ...]] = set()
    for row in db.execute(
        f"SELECT {OBSERVATION_CARD} AS card_id, o.oracle_id, o.card_name, o.cohort, o.metric, o.value, "
        "o.numerator, o.denominator, o.data_class, o.url, o.snapshot, o.source_id, "
        f"o.bracket_reported, o.role, o.condition {OBSERVATION_SOURCE}{bound} "
        "ORDER BY o.cohort, o.metric, o.denominator DESC",
        bound_args,
    ):
        card_id = row["card_id"]
        if card_id is None and row["oracle_id"] is None:
            card_id = name_to_id.get(str(row["card_name"]))
        # The first three fields are alternate keys, not independent evidence.
        key = (card_id, *row[3:])
        if card_id is None or key in seen:
            continue
        seen.add(key)
        denominator = row["denominator"]
        snapshot = row["snapshot"] or None
        rows.setdefault(str(card_id), []).append(
            {
                "cohort": row["cohort"],
                "source_id": row["source_id"],
                "bracket_reported": row["bracket_reported"],
                "role": row["role"],
                "condition": row["condition"],
                "metric": row["metric"],
                "value": row["value"],
                "numerator": row["numerator"],
                "denominator": denominator,
                "denominator_known": denominator is not None,
                "small_denominator": denominator is not None and denominator < SMALL_DENOMINATOR,
                "snapshot": snapshot,
                "snapshot_known": snapshot is not None,
                "data_class": row["data_class"],
                "url": row["url"],
            }
        )
    return rows


# The simulated layer groups the runs by the table they played (#1688): one group per opponent
# set (``simulation_run.opponent_set_hash``, the opponents in seat order) and table size. Runs of
# two groups are never added up; runs without a stored opponent set form their own group
# "Gegnersatz unbekannt", which is never added to a known group and never shown as 0.
SIM_GROUPING = "opponent_set_and_table_size"
SIM_UNKNOWN_SET = "Gegnersatz unbekannt"
_SIM_BEZUG = "Partien (nach dem Angebot gespielt / angeboten)"
_SIM_QUELLE = "Studio-Simulation (XMage), Läufe dieses Commanders"

type _SimKey = tuple[str | None, int | None]


def _sim_table(table_size: int | None) -> str:
    return "Tischgröße unbekannt" if table_size is None else f"Tisch mit {table_size} Sitzen"


def _sim_label(opponent_ids: list[str] | None, table_size: int | None) -> str:
    if opponent_ids is None:
        return f"{SIM_UNKNOWN_SET} · {_sim_table(table_size)}"
    return f"Gegnersatz {', '.join(opponent_ids)} · {_sim_table(table_size)}"


def _sim_opponents(raw: object) -> list[str] | None:
    try:
        decoded = json.loads(str(raw)) if raw is not None else None
    except ValueError:
        return None
    return [str(item) for item in decoded] if isinstance(decoded, list) else None


def _sim_zahl(group: dict[str, object], key: _SimKey) -> dict[str, object] | None:
    """The group's figure in the number contract (B3): n/N games, origin, opponent set."""
    offered = int(str(group["games_offered"]))
    cast = int(str(group["games_cast_after_offer"]))
    opponents = group["opponent_ids"]
    known = isinstance(opponents, list)
    stands = group.pop("_stands")
    stand_hash = next(iter(stands)) if isinstance(stands, set) and len(stands) == 1 else None
    hinweise = [
        f"{group['runs']} Läufe gegen genau diesen Tisch; nie mit einem anderen Gegnersatz "
        "oder einer anderen Tischgröße summiert."
        if known
        else f"{group['runs']} Läufe ohne gespeicherten Gegnersatz (vor #1688 gespeichert; Läufe "
        "vor #1658 spielten möglicherweise gegen einen Ersatz-Tisch). Eigene Gruppe, nie zu "
        "einem bekannten Gegnersatz addiert; ihre Läufe können untereinander verschiedene "
        "Tische gespielt haben.",
    ]
    if stand_hash is None:
        hinweise.append("Deck-Stand unbekannt oder mehrere Deck-Stände in dieser Gruppe.")
    if offered == 0:
        hinweise.append("Karte in keiner Partie angeboten: Anteil unbekannt.")
    repeated_ids = group.pop("_repeated_ids", None)
    repeated_runs = len(repeated_ids) if isinstance(repeated_ids, set) else 0
    if repeated_runs == 1:
        hinweise.append("1 identisch wiederholter Serienlauf nicht doppelt gezählt.")
    elif repeated_runs > 1:
        hinweise.append(f"{repeated_runs} identisch wiederholte Serienläufe nicht doppelt gezählt.")
    contained_ids = group.pop("_contained_ids", None)
    if isinstance(contained_ids, set) and contained_ids:
        hinweise.append(
            f"Nicht doppelt gezählt: {len(contained_ids)} Lauf/Läufe, deren Seeds vollständig in "
            "einem größeren Lauf enthalten sind."
        )
    overlap_ids = group.pop("_overlap_ids", None)
    if isinstance(overlap_ids, set) and overlap_ids:
        hinweise.append(
            f"Nicht gezählt: {len(overlap_ids)} Lauf/Läufe mit teilweise gleichen Seeds wie ein "
            "mindestens so großer Lauf; auch ihre übrigen Partien fehlen in dieser Zahl."
        )
    contradicting_ids = group.pop("_contradicting_ids", None)
    if isinstance(contradicting_ids, set) and contradicting_ids:
        hinweise.append(
            f"Nicht addiert: {len(contradicting_ids)} Lauf/Läufe, deren Zahlen dem größeren Lauf "
            "mit denselben Seeds widersprechen (mehr Angebote oder Würfe als dort)."
        )
    conflicting_ids = group.pop("_conflicting_ids", None)
    conflicting_runs = len(conflicting_ids) if isinstance(conflicting_ids, set) else 0
    if conflicting_runs == 1:
        hinweise.append(
            "1 Lauf mit demselben Schlüssel aber abweichenden Zahlen wurde nicht als identische "
            "Wiederholung entfernt."
        )
    elif conflicting_runs > 1:
        hinweise.append(
            f"{conflicting_runs} Läufe mit demselben Schlüssel aber abweichenden Zahlen wurden "
            "nicht als identische Wiederholung entfernt."
        )
    hash_key, size = key
    suffix = (hash_key or "unbekannt")[:16] + ("" if size is None else f".t{size}")
    try:
        return number_contract.zahl(
            f"evidence.sim.cast_after_offer.{suffix}",
            "Nach dem Angebot gespielt",
            cast / offered if offered > 0 else None,
            klasse=number_contract.SIMULIERT,
            einheit="Anteil",
            quelle=_SIM_QUELLE,
            n=cast,
            N=offered,
            bezug=_SIM_BEZUG,
            kohorte=str(group["label"]),
            stand_hash=stand_hash,
            pilot=number_contract.PILOT_KONSTANTE,
            hinweise=hinweise,
        )
    except ValueError:
        # inconsistent source rows (more casts than offers): the figure is left out, the
        # counts of the group stay visible
        return None


def _sim_run_key(
    row: sqlite3.Row, set_hash: str | None, size: int | None
) -> tuple[frozenset[int], tuple[object, ...]] | None:
    """Replay identity of a ``simulation_run`` row as (seeds, the rest), or None if incomplete."""
    raw_seeds = row["seeds"]
    if not isinstance(raw_seeds, str):
        return None
    try:
        parsed = json.loads(raw_seeds)
    except (TypeError, ValueError):
        return None
    if not isinstance(parsed, list) or not parsed or not all(type(s) is int for s in parsed):
        return None
    deck_hash = row["deck_hash"]
    engine_pin = row["engine_pin"]
    jar_sha = row["bridge_jar_sha256"]
    pilot_fp = row["pilot_fingerprint"]
    pilot_policy = row["pilot_policy"]
    if any(
        not isinstance(val, str) or not val
        for val in (deck_hash, set_hash, engine_pin, jar_sha, pilot_fp, pilot_policy)
    ):
        return None
    if size is None or engine_pin == "UNKNOWN":
        return None
    rest = (deck_hash, set_hash, size, engine_pin, jar_sha, pilot_fp, pilot_policy)
    return frozenset(parsed), rest


def _simulations(
    db: sqlite3.Connection, name_to_id: dict[str, str], commander_names: Sequence[str]
) -> dict[str, list[dict[str, object]]]:
    """Cast counts per card over the simulation runs bound to the commander, one group per
    opponent set and table size (#1688): never one total over different tables."""
    by_card: dict[str, dict[_SimKey, dict[str, object]]] = {}
    # per card, group and replay identity without the seeds: the runs already counted, as
    # (seeds, counts, run, complete)
    seen_runs: dict[
        tuple[str, _SimKey, tuple[object, ...]],
        list[tuple[frozenset[int], tuple[int, int, int], str, bool]],
    ] = {}
    bound, bound_args = bound_to("simulation_run", "sc.run_id", commander_names)
    for row in db.execute(
        "SELECT sc.card_id, sc.card_name, sc.run_id, sc.games_offered, "
        "sc.games_cast_after_offer, sc.cast_count, r.opponent_ids, r.opponent_set_hash, "
        "r.table_size, r.deck_hash, r.seeds, r.engine_pin, r.bridge_jar_sha256, "
        "r.pilot_fingerprint, r.pilot_policy, r.games_planned, r.games_completed, "
        "r.games_failed FROM simulation_card sc "
        f"JOIN simulation_run r ON r.run_id = sc.run_id WHERE 1{bound} "
        # the run with more games first, so a run inside or across it is the one left out
        "ORDER BY r.games_completed DESC, "
        "CASE WHEN r.games_planned > 0 AND r.games_completed = r.games_planned "
        "AND COALESCE(r.games_failed, 0) = 0 THEN 0 ELSE 1 END, "
        "CASE WHEN json_valid(r.seeds) THEN json_array_length(r.seeds) ELSE 0 END DESC, sc.run_id",
        bound_args,
    ):
        card_id = row["card_id"] or name_to_id.get(str(row["card_name"]))
        if card_id is None:
            continue
        set_hash = row["opponent_set_hash"] or None
        opponents = _sim_opponents(row["opponent_ids"]) if set_hash is not None else None
        if opponents is None:
            set_hash = None  # no readable opponent list: the set is unknown, not a guess
        size = int(row["table_size"]) if row["table_size"] is not None else None
        key: _SimKey = (set_hash, size)
        groups = by_card.setdefault(str(card_id), {})
        group = groups.get(key)
        if group is None:
            group = groups[key] = {
                "opponent_set_known": set_hash is not None,
                "opponent_set_hash": set_hash,
                "opponent_ids": opponents,
                "table_size": size,
                "label": _sim_label(opponents, size),
                "runs": 0,
                "repeated_runs": 0,
                "games_offered": 0,
                "games_cast_after_offer": 0,
                "cast_count": 0,
                "_stands": set(),
                "_repeated_ids": set(),
                "_contained_ids": set(),
                "_overlap_ids": set(),
                "_contradicting_ids": set(),
                "_conflicting_ids": set(),
            }
        run_id = str(row["run_id"])
        offered = int(row["games_offered"])
        cast_after_offer = int(row["games_cast_after_offer"])
        cast_count = int(row["cast_count"])
        planned = row["games_planned"]
        completed = row["games_completed"]
        failed = row["games_failed"]
        is_complete = (
            type(planned) is int
            and planned > 0
            and completed == planned
            and (failed is None or failed == 0)
        )
        replay_key = _sim_run_key(row, set_hash, size)
        if replay_key is not None:
            seeds, rest = replay_key
            seen = seen_runs.setdefault((str(card_id), key, rest), [])
            counts = (offered, cast_after_offer, cast_count)
            others = [entry for entry in seen if entry[2] != run_id]
            complete = [(other, c) for other, c, _, done in others if done]
            same = [c for other, c in complete if other == seeds]
            # counts of the complete runs that hold every game of this one
            inside = [c for other, c in complete if seeds <= other]
            left_out: str | None = None
            if is_complete and counts in same:
                left_out = "_repeated_ids"
            elif is_complete and same:
                conflicting_ids = group["_conflicting_ids"]
                if isinstance(conflicting_ids, set):
                    conflicting_ids.add(run_id)
            elif any(n > most for c in inside for n, most in zip(counts, c, strict=True)):
                left_out = "_contradicting_ids"
            elif inside and not is_complete:
                # Its games are all inside a complete run: prefer that one without claiming
                # the partial row was an identical repeat.
                continue
            elif any(seeds <= other for other, *_ in others):
                left_out = "_contained_ids"
            elif any(seeds & other for other, *_ in others):
                left_out = "_overlap_ids"
            if left_out is not None:
                ids = group[left_out]
                if isinstance(ids, set) and run_id not in ids:
                    ids.add(run_id)
                    group["repeated_runs"] = int(str(group["repeated_runs"])) + 1
                continue
            seen.append((seeds, counts, run_id, is_complete))
        group["runs"] = int(str(group["runs"])) + 1
        group["games_offered"] = int(str(group["games_offered"])) + offered
        group["games_cast_after_offer"] = (
            int(str(group["games_cast_after_offer"])) + cast_after_offer
        )
        group["cast_count"] = int(str(group["cast_count"])) + cast_count
        stands = group["_stands"]
        if isinstance(stands, set):
            stands.add(row["deck_hash"])
    result: dict[str, list[dict[str, object]]] = {}
    for card_id, groups in by_card.items():
        ordered = sorted(
            groups.items(),
            key=lambda item: (
                item[0][0] is None,
                item[0][1] is None,
                item[0][1] or 0,
                str(item[1]["label"]),
            ),
        )
        out: list[dict[str, object]] = []
        for key, group in ordered:
            runs = int(str(group["runs"]))
            # unknown opponents are no cohort: the label and the cell say so, also when the
            # figure itself is left out (#1688)
            caveat = None if group["opponent_set_known"] else unknown_opponents_caveat(runs)
            group["vorbehalt"] = caveat
            if caveat is not None:
                group["label"] = f"{caveat} · {_sim_table(key[1])}"
            group["zahl"] = _sim_zahl(group, key)
            group["cast_after_offer_of"] = group["games_offered"]
            out.append(group)
        result[card_id] = out
    return result


def _figure_row(figure: dict[str, object]) -> dict[str, object]:
    """The commander's inclusion figure as one evidence row, with its origin."""
    denominator = figure["denominator"]
    captured = figure.get("snapshot")  # only a stored signal knows its capture date
    return {
        "cohort": f"edhrec:{figure['page']}",
        "metric": "inclusion_pct",
        "value": figure["pct"],
        "numerator": figure["numerator"],
        "denominator": denominator,
        "denominator_known": denominator is not None,
        "small_denominator": isinstance(denominator, int) and denominator < SMALL_DENOMINATOR,
        "snapshot": captured,
        "snapshot_known": captured is not None,
        "data_class": "NORMALIZED_SOURCE",
        "url": None,
        "source": "card_signal",
    }


def _edhrec_summary(
    items: list[dict[str, object]], figure: dict[str, object] | None = None
) -> dict[str, object]:
    """Compact view of the EDHREC rows. Inclusion, lift and synergy stay separate fields.

    ``widest_inclusion`` is the commander's figure of ``builder._edhrec_entry`` when
    there is one: the same value the builder table and sort use."""
    inclusion = [item for item in items if item["metric"] == "inclusion_pct"]
    widest: dict[str, object] | None = None
    if figure is not None:
        widest = _figure_row(figure)
    for item in inclusion if widest is None else []:
        den = item["denominator"]
        if widest is None or (isinstance(den, int) and den > int(str(widest["denominator"] or 0))):
            widest = item
    return {
        "inclusion_views": len(inclusion),
        "lift_views": sum(1 for item in items if item["metric"] == "lift"),
        "synergy_views": sum(1 for item in items if item["metric"] == "synergy_pct"),
        "widest_inclusion": None
        if widest is None
        else {
            key: widest[key]
            for key in (
                "cohort",
                "value",
                "numerator",
                "denominator",
                "small_denominator",
                "snapshot_known",
                "data_class",
                "source",
            )
            if key in widest
        },
        "any_snapshot_unknown": any(not item["snapshot_known"] for item in items),
        "any_small_denominator": any(item["small_denominator"] for item in items),
    }


def _card_evidence(
    card: dict[str, object],
    *,
    view: str,
    cohorts: dict[str, int],
    roles: dict[str, list[dict[str, object]]],
    observations: dict[str, list[dict[str, object]]],
    simulations: dict[str, list[dict[str, object]]],
    combo_cards: set[str],
    atlas_collected: bool,
    detail: bool,
) -> dict[str, object]:
    card_id = str(card["card_id"])
    oracle_id = str(card.get("oracle_id") or "")
    rows = observations.get(card_id, [])
    edhrec_rows = [row for row in rows if not _is_game_cohort(str(row["cohort"]))]
    game_rows = [row for row in rows if _is_game_cohort(str(row["cohort"]))]
    commander_view = view == VIEW_COMMANDER

    # Fact layer: facts and rule-based features. Roles keep their origin.
    claims = roles.get(oracle_id, [])
    fact: dict[str, object] = {
        "status": PRESENT,
        "data_class": "FACT",
        "mana_value": card["mana_value"],
        "colors": card["colors"],
        "type_line": card["type_line"],
        "fact_source": card["fact_source"],
        "rules_version": MECHANICAL_RULES_VERSION,
        "features": mechanical_features(
            str(card["type_line"]), str(card["text"]), str(card["produced_mana"])
        ),
        "roles": claims,
    }

    # Deck layer: only what is bound to the named commander is shown in the commander view.
    deck_items: list[dict[str, object]] = []
    deck_status = NOT_COLLECTED
    edhrec: dict[str, object] | None = None
    if card.get("edhrec_rank") is not None:
        deck_items.append(
            {
                "kind": "edhrec_rank_global",
                "rank": card["edhrec_rank"],
                "denominator_known": False,
                "data_class": "ORIGINAL_SOURCE",
                "note": "global popularity rank from the Scryfall bulk; lower is more popular",
            }
        )
        # The global rank says nothing about this commander: it sets the status only in
        # the global view, never in the commander view.
        if not commander_view:
            deck_status = PRESENT
    if commander_view:
        decks = card.get("decks")
        # ``decks_known`` False: no source deck of the commander names the card, so its
        # count is unknown, never 0; True: ``decks`` holds real counts per group.
        hits = decks if isinstance(decks, dict) else {}
        decks_known = bool(card.get("decks_known"))
        for cohort, size in cohorts.items():
            deck_items.append(
                {
                    "kind": "corpus",
                    "cohort": cohort,
                    # ``decks_known`` False: the card is unknown to the decks, never 0.
                    "decks": int(hits.get(cohort, 0)) if decks_known else None,
                    "decks_known": decks_known,
                    "of": size,
                    "small_denominator": size < SMALL_DENOMINATOR,
                    "data_class": "DERIVED_DESCRIPTIVE",
                }
            )
        total = cohorts.get(ALL_DECKS, 0)
        # The commander's inclusion comes from ONE function (``builder._edhrec_entry``,
        # card_signal first, observations second): the figure the pool carries is the one
        # shown here, whichever store it came from. A stored row without a value is unknown.
        raw_figure = card.get("edhrec")
        # An observation figure is one of the observation rows already listed (the widest).
        figure = (
            raw_figure
            if isinstance(raw_figure, dict)
            and raw_figure.get("origin") == "signal"
            and raw_figure.get("pct") is not None
            else None
        )
        if figure is not None:
            edhrec_rows = [_figure_row(figure), *edhrec_rows]
        measured = [row for row in edhrec_rows if row["value"] is not None]
        if int(hits.get(ALL_DECKS, 0)) > 0 or measured:
            deck_status = PRESENT
        elif total > 0:
            deck_status = ABSENT_IN_KNOWN_CORPUS
        edhrec = _edhrec_summary(measured, figure)
        edhrec["rows_without_value"] = len(edhrec_rows) - len(measured)
    deck_layer: dict[str, object] = {
        "status": deck_status,
        "items": deck_items,
        "edhrec": edhrec,
        "cohorts_overlap_never_add": True,
    }
    if detail and commander_view:
        deck_layer["edhrec_rows"] = edhrec_rows

    # Game layer: real game events across all commanders (Playgroup card atlas). The figures
    # are observed correlations with their own sample sizes, never a causal card strength.
    atlas = card.get("playgroup")
    atlas_ok = isinstance(atlas, dict) and atlas.get("status") == "OK"
    if atlas_ok or game_rows:
        game_status = PRESENT
    elif atlas_collected:
        game_status = NONE_RECORDED
    else:
        game_status = NOT_COLLECTED
    game_layer: dict[str, object] = {
        "status": game_status,
        "rows": game_rows if detail else len(game_rows),
        "atlas": atlas if isinstance(atlas, dict) else None,
        "population": "all commanders, Playgroup Live games only",
        "data_class": "OBSERVED_GAME",
        "note": "observed correlation with pilot, pod and survivorship bias; not a causal effect"
        if game_status == PRESENT
        else "the game-event source has no usable row for this card"
        if game_status == NONE_RECORDED
        else "no game-event source imported yet (Playgroup card atlas)",
    }

    # Combo layer and simulation layer only make sense for a named commander.
    if commander_view:
        combo_layer: dict[str, object] = {
            "status": (
                NOT_COLLECTED
                if not combo_cards
                else PRESENT
                if str(card["name"]) in combo_cards
                else NONE_RECORDED
            ),
            "data_class": "COMBO_VERIFIED",
            "note": "a listed combo is not proof of strength or of an engine pass",
        }
        sim = simulations.get(card_id) or []
        sim_layer: dict[str, object] = {
            "status": PRESENT if sim else NONE_RECORDED if simulations else NOT_COLLECTED,
            "data_class": "SIMULATED_RESULT",
            # one entry per opponent set and table size, never a total over them (#1688)
            "grouping": SIM_GROUPING,
            "group_count": len(sim),
            "groups": sim,
        }
    else:
        combo_layer = {"status": NOT_APPLICABLE, "data_class": "COMBO_VERIFIED"}
        sim_layer = {"status": NOT_APPLICABLE, "data_class": "SIMULATED_RESULT"}

    layers: dict[str, dict[str, object]] = {
        LAYER_FACT: fact,
        LAYER_DECK: deck_layer,
        LAYER_GAME: game_layer,
        LAYER_COMBO: combo_layer,
        LAYER_SIMULATED: sim_layer,
    }
    present = [name for name in COVERAGE_LAYERS if layers[name]["status"] == PRESENT]
    missing = [
        name
        for name in COVERAGE_LAYERS
        if layers[name]["status"] in {NOT_COLLECTED, ABSENT_IN_KNOWN_CORPUS}
    ]

    needs: list[str] = []
    if layers[LAYER_GAME]["status"] != PRESENT:
        needs.append("NO_GAME_EVIDENCE")
    elif isinstance(atlas, dict) and atlas.get("insufficient_sample"):
        needs.append("SMALL_GAME_SAMPLE")
    if layers[LAYER_DECK]["status"] == ABSENT_IN_KNOWN_CORPUS:
        needs.append("NOT_OBSERVED_IN_CORPUS")
    if edhrec is not None and edhrec["any_small_denominator"]:
        needs.append("SMALL_DENOMINATOR")
    if edhrec is not None and edhrec["any_snapshot_unknown"]:
        needs.append("EDHREC_TIME_UNKNOWN")
    if not claims:
        needs.append("NO_ROLE_CLAIM")

    coverage: dict[str, object] = {
        "present": present,
        "missing": missing,
        "needs": needs,
        "gap_grade": None,
        "research_priority": None,
    }
    if commander_view:
        record = calculate_card_coverage_record(
            card, combo_cards, corpus_denominator=cohorts.get(ALL_DECKS, 0)
        )
        coverage["gap_grade"] = record.coverage_grade
        coverage["research_priority"] = {
            "score": record.research_priority_score,
            "data_class": "HEURISTIC_MODEL",
            "long_tail": record.is_long_tail_candidate,
        }

    raw_keywords = card.get("keywords")
    keywords = [str(kw) for kw in raw_keywords] if isinstance(raw_keywords, list) else []

    return {
        "card_id": card_id,
        "name": card["name"],
        "oracle_id": oracle_id,
        "mana_value": card["mana_value"],
        "type_line": card["type_line"],
        "text": card.get("text") or "",
        "keywords": keywords,
        "group": card["group"],
        "colors": card["colors"],
        "has_image": card["has_image"],
        "has_back": card["has_back"],
        "image_url_front": card.get("image_url_front"),
        "image_url_back": card.get("image_url_back"),
        "available": card["available"],
        "rating": {
            "status": UNRATED,
            "tier": None,
            "reason": NO_VALIDATED_MODEL,
            "model_version": None,
        },
        "layers": layers,
        "coverage": coverage,
    }


def pool_evidence(
    store: StudioStore,
    commander_names: Sequence[str],
    *,
    view: str = VIEW_COMMANDER,
    only_card_id: str | None = None,
    detail: bool = False,
) -> dict[str, object]:
    """Evidence for every pool card (or one), in a deterministic order (by name).

    ``view`` is ``commander`` (everything bound to the named commander) or ``global`` (only
    what does not depend on a commander; there the pool has no colour filter).
    """
    if view not in VIEWS:
        raise ValueError(view)
    names = tuple(commander_names) if view == VIEW_COMMANDER else ()
    pool = pool_cards(store, names, with_marks=False)
    db = store.connection
    raw_cards = pool["cards"]
    cohorts = pool["cohorts"]
    if not isinstance(raw_cards, list) or not isinstance(cohorts, dict):
        raise TypeError("pool_cards returned an unexpected shape")
    name_to_id: dict[str, str] = {}
    for row in db.execute("SELECT card_id, oracle_name, engine_name FROM card_fact"):
        name_to_id[str(row["oracle_name"])] = str(row["card_id"])
        name_to_id.setdefault(str(row["engine_name"]), str(row["card_id"]))
    roles = _role_claims(db)
    observations = _observations(db, name_to_id, names)
    simulations = _simulations(db, name_to_id, names)
    combo_cards: set[str] = set()
    for name in names:
        # The combo file names commanders by their short name (the part before the comma).
        combo_cards |= load_spellbook_combo_cards(_COMBOS_PATH, commander=name.split(",")[0])
    atlas_collected = (
        db.execute(
            "SELECT 1" + PLAYGROUP_MULTIPLAYER + " AND a.fetch_status = 'OK' LIMIT 1"
        ).fetchone()
        is not None
    )
    cards: list[dict[str, object]] = []
    for card in raw_cards:
        if only_card_id is not None and card["card_id"] != only_card_id:
            continue
        cards.append(
            _card_evidence(
                card,
                view=view,
                cohorts={str(k): int(v) for k, v in cohorts.items()},
                roles=roles,
                observations=observations,
                simulations=simulations,
                combo_cards=combo_cards,
                atlas_collected=atlas_collected,
                detail=detail,
            )
        )
    layer_status: dict[str, dict[str, int]] = {name: {} for name in LAYERS}
    for item in cards:
        item_layers = item["layers"]
        if not isinstance(item_layers, dict):
            raise TypeError("layers must be a mapping")
        for name in LAYERS:
            status = str(item_layers[name]["status"])
            layer_status[name][status] = layer_status[name].get(status, 0) + 1
    return {
        "schema": EVIDENCE_SCHEMA,
        "view": view,
        "commander": list(names),
        "tier_policy": TIER_POLICY,
        "cohorts": cohorts,
        "corpus_binding": pool["corpus_binding"],
        "small_denominator": SMALL_DENOMINATOR,
        "summary": {
            "cards": len(cards),
            "unrated": len(cards),
            "layer_status": layer_status,
        },
        "cards": cards,
    }


def card_evidence(
    store: StudioStore,
    card_id: str,
    commander_names: Sequence[str],
    *,
    view: str = VIEW_COMMANDER,
) -> dict[str, object]:
    """Full evidence of one card including every stored observation row."""
    result = pool_evidence(store, commander_names, view=view, only_card_id=card_id, detail=True)
    cards = result["cards"]
    if not isinstance(cards, list) or not cards:
        raise KeyError(card_id)
    card = cards[0]
    return {
        "schema": EVIDENCE_SCHEMA,
        "view": view,
        "commander": result["commander"],
        "tier_policy": TIER_POLICY,
        "cohorts": result["cohorts"],
        "small_denominator": SMALL_DENOMINATOR,
        "card": card,
    }


def role_alternatives(
    store: StudioStore,
    card_id: str,
    commander_names: Sequence[str],
    *,
    in_deck: Sequence[str] = (),
    skip: Sequence[str] = (),
    limit: int = 25,
) -> dict[str, object]:
    """Free pool cards that hold at least one role of ``card_id``: function alternatives.

    This is a comparison of function, not a claim that a swap is better. The order is
    deterministic and descriptive only: more shared roles first, then the smaller difference
    in mana value, then the name. No outcome evidence exists, so ``improvement_claimed`` is
    always false. Marks are not read: the caller names the cards it does not want listed
    (``skip``, for example the ones the Owner excluded), which changes only which candidates
    are listed and never their order or any figure.
    """
    result = pool_evidence(store, commander_names, view=VIEW_COMMANDER)
    cards = result["cards"]
    if not isinstance(cards, list):
        raise TypeError("pool_evidence returned an unexpected shape")

    def roles_of(card: dict[str, object]) -> set[str]:
        layers = card["layers"]
        if not isinstance(layers, dict):
            raise TypeError("layers must be a mapping")
        claims = layers[LAYER_FACT]["roles"]
        return {str(claim["role"]) for claim in claims}

    target = next((card for card in cards if card["card_id"] == card_id), None)
    if target is None:
        raise KeyError(card_id)
    target_roles = roles_of(target)
    target_mv = target["mana_value"]
    left_out = {card_id, *in_deck, *skip}
    found: list[tuple[int, float, str, dict[str, object]]] = []
    for card in cards:
        available = card["available"]
        if card["card_id"] in left_out or not isinstance(available, int) or available <= 0:
            continue
        shared = sorted(target_roles & roles_of(card))
        if not shared:
            continue
        mana_value = card["mana_value"]
        delta = (
            None
            if mana_value is None or target_mv is None
            else float(str(mana_value)) - float(str(target_mv))
        )
        found.append(
            (
                -len(shared),
                float("inf") if delta is None else abs(delta),
                str(card["name"]),
                {
                    "card": card,
                    "shared_roles": shared,
                    "only_candidate_roles": sorted(roles_of(card) - target_roles),
                    "missing_roles": sorted(target_roles - roles_of(card)),
                    "mana_value_delta": delta,
                    "improvement_claimed": False,
                },
            )
        )
    found.sort(key=lambda item: item[:3])
    # ``total`` counts every candidate; the page says how many of them it does not show.
    return {
        "schema": EVIDENCE_SCHEMA,
        "card": target,
        "roles": sorted(target_roles),
        "status": "NO_ROLE_CLAIM" if not target_roles else "OK",
        "order": "shared roles (more first), mana value difference (smaller first), name",
        "basis": "function only; no outcome evidence, so no swap is called an improvement",
        "total": len(found),
        "alternatives": [item[3] for item in found[:limit]],
    }
