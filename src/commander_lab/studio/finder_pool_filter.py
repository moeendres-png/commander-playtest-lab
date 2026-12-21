"""Studio Finder relevant card pool projection and 4-8P player scaling (#2108).

Integrates the filtered Chulane (WUG) and TAM (WUBRG) card pools into Studio without
deleting any existing working judgments and without leaking raw EUR prices into Chulane
views, H scores, or S-F tier assignment:

- Owned legal cards stay in the pool regardless of price.
- Price-eligible unowned cards (Chulane: creatures <= 5 EUR, others <= 2 EUR;
  TAM: planeswalkers <= 15 EUR, others <= 5 EUR) are admitted.
- Cards with unknown budget status remain explicitly ``budget_unknown`` (never 0 EUR).
- Rated and unrated over-budget unowned cards are reversibly hidden (``over_budget_hidden``)
  and never deleted from the rating store.
- One commander-scoped evaluation anchored at 6P with integrated 4-8P player scaling
  (focus 6-8P) derives effective H(players); brackets stay strictly reference metadata.
"""

from __future__ import annotations

import sqlite3
from collections import Counter
from collections.abc import Mapping, Sequence
from contextlib import closing
from pathlib import Path

from . import card_assessments, player_scaling, provisional_ratings, rating_release_gate
from . import curated_snapshot as source
from .finder_pool_core import (
    COMMANDER_IDENTITIES,
    COMMANDER_ORACLE_IDS,
    COMMANDERS,
    POOL_STATUS_BUDGET_UNKNOWN,
    POOL_STATUS_OVER_BUDGET_HIDDEN,
    POOL_STATUS_OWNED,
    POOL_STATUS_UNCLASSIFIED,
    POOL_STATUS_WITHIN_BUDGET,
    _as_int,
    _as_opt_int,
    _as_str_list,
    _existing_tables,
    budget_cap_cents,
    classify_store_pool,
    has_deck_front,
    load_local_pool_overlay,
    relevant_unowned_for_builder,
)
from .store import DATABASE_NAME, studio_data_dir

POOL_STATUS_PRICE_UNKNOWN = POOL_STATUS_BUDGET_UNKNOWN
_COMMANDER_TO_DECK = {v: k for k, v in COMMANDERS.items()}

__all__ = [
    "COMMANDERS",
    "COMMANDER_IDENTITIES",
    "COMMANDER_ORACLE_IDS",
    "POOL_STATUS_BUDGET_UNKNOWN",
    "POOL_STATUS_OVER_BUDGET_HIDDEN",
    "POOL_STATUS_OWNED",
    "POOL_STATUS_PRICE_UNKNOWN",
    "POOL_STATUS_UNCLASSIFIED",
    "POOL_STATUS_WITHIN_BUDGET",
    "attach_pool_ratings",
    "budget_cap_cents",
    "classify_store_pool",
    "evaluate_studio_release",
    "finder_pool_board",
    "has_deck_front",
    "load_local_pool_overlay",
    "relevant_unowned_for_builder",
]


def _load_usage_by_oid(
    db: sqlite3.Connection,
    commander_name: str,
    oid_to_name: Mapping[str, str],
) -> dict[str, dict[str, card_assessments._Observation]]:
    tables = _existing_tables(db)
    if not ({"card_signal", "source"} <= tables):
        return {}
    name_counts = Counter(oid_to_name.values())
    unique_name_to_oid = {
        name: oid for oid, name in oid_to_name.items() if name and name_counts[name] == 1
    }
    return card_assessments._usage(db, commander_name, unique_name_to_oid)


def _load_working_scores(
    deck: str,
    overlay_records: Mapping[str, Mapping[str, object]],
    studio: Path,
) -> dict[str, dict[str, object]]:
    """Load commander-scoped 6P-anchored working scores without duplicating per seat."""
    scores: dict[str, dict[str, object]] = {}
    sealed = card_assessments.snapshot(deck, studio)
    for oid, row in sealed.items():
        scores[oid] = {
            "oracle_id": oid,
            "name": row["name"],
            "land": bool(row["land"]),
            "role": row["role"],
            "reason": row["reason"],
            "limit": row["limit"],
            "h_base": row["h"],
            "h": row["h"],
            "player_scaling": None,
            "tier": None,
            "status": row["status"],
            "version": row["version"],
            "source": f"comparison_{row['version']}",
        }
    for oid, ov in overlay_records.items():
        if oid in scores or not ov.get("has_rating"):
            continue
        status = str(ov.get("rating_status") or "single")
        h_val = ov.get("h_working")
        if deck == "chulane" and oid == rating_release_gate.CARPET_OF_FLOWERS_OID:
            status = "hold"
            h_val = None
        elif status not in {"reviewed", "single", "hold"}:
            status = "single"
        scores[oid] = {
            "oracle_id": oid,
            "name": str(ov.get("name") or ""),
            "land": "land" in str(ov.get("type_line") or "").split("//", 1)[0].casefold(),
            "role": str(ov.get("rating_role") or ""),
            "reason": "",
            "limit": ov.get("rating_limit"),
            "h_base": h_val,
            "h": h_val,
            "player_scaling": None,
            "tier": None,
            "status": status,
            "version": str(ov.get("rating_version") or "local-overlay"),
            "source": str(ov.get("rating_source") or "local_overlay"),
        }
    return scores


def _provisional_score(row: Mapping[str, object]) -> dict[str, object]:
    """Working-score shape for a verified provisional row; never a tier, never qualified."""
    return {
        "oracle_id": row["oracle_id"],
        "name": row["name"],
        "land": row["land"] is True,
        "role": row["role"],
        "reason": row["reason"],
        "limit": row["limit"],
        "h_base": row["h_base"],
        "h": row["h_base"],
        "player_scaling": row["player_scaling"],
        "tier": None,
        "status": "hold" if row["status"] == provisional_ratings.STATUS_HOLD else "single",
        "version": provisional_ratings.PROVISIONAL_VERSION,
        "source": provisional_ratings.PROVISIONAL_SOURCE,
        "provisional": True,
    }


def _add_provisional_scores(
    scores: dict[str, dict[str, object]], data_path: Path, deck: str
) -> int:
    """Add provisional rows only for cards without any existing working score.

    Land rows are loaded as well (#2462); the lane guard decides per card whether the claimed land
    flag agrees with the card's resolved type.
    """
    loaded = provisional_ratings.load_provisional_ratings(data_path, deck)
    if not loaded:
        return 0
    added = 0
    for oid, row in loaded.items():
        if oid in scores:
            continue
        if deck == "chulane" and oid == rating_release_gate.CARPET_OF_FLOWERS_OID:
            continue
        scores[oid] = _provisional_score(row)
        added += 1
    return added


_SUPPLEMENT_STATUSES = frozenset({"single", "reviewed"})


def _add_provisional_scaling(
    scores: dict[str, dict[str, object]], data_path: Path, deck: str
) -> int:
    """Give older working judgments a provisional scaling; H, status, version, source stay.

    Only a score that has a valid H (0..100, 5-step), status single or reviewed and no scaling of its own is
    eligible, a land included (#2462). Provisional rows, HOLD rows, Carpet of Flowers (Chulane)
    and cards with a verified rules companion scaling are never touched.
    """
    loaded = provisional_ratings.load_provisional_scaling(data_path, deck)
    if not loaded:
        return 0
    applied = 0
    for oid, supplement in loaded.items():
        existing = scores.get(oid)
        if existing is None or existing.get("provisional") is True:
            continue
        if deck == "chulane" and oid == rating_release_gate.CARPET_OF_FLOWERS_OID:
            continue
        h_base = _as_opt_int(existing.get("h_base"))
        if (
            existing.get("status") not in _SUPPLEMENT_STATUSES
            or h_base is None
            or not 0 <= h_base <= 100
            or h_base % player_scaling.DELTA_STEP != 0
            or existing.get("player_scaling") is not None
            or player_scaling.companion_scaling_for_name(str(existing.get("name") or ""))
            is not None
        ):
            continue
        updated = dict(existing)
        updated["player_scaling"] = supplement["player_scaling"]
        updated["provisional"] = True
        updated["provisional_scaling_only"] = True
        scores[oid] = updated
        applied += 1
    return applied


def _apply_provisional_corrections(
    scores: dict[str, dict[str, object]], data_path: Path, deck: str
) -> int:
    """Replace a provisional H by its owner correction; return how many corrections were read.

    A correction applies only to a real provisional row (not a scaling-only older judgment) whose
    current H still equals the correction's ``h_old``. The stored rows file is never touched;
    the effective row is copied, marked and keeps the original H. A stale correction, a hold row
    or a card without a provisional row stays unapplied (the board counts the difference). A land
    row corrects like any other; the lane guards and the Chulane Carpet hold apply later.
    """
    loaded = provisional_ratings.load_provisional_corrections(data_path, deck)
    if not loaded:
        return 0
    for oid, correction in loaded.items():
        existing = scores.get(oid)
        if (
            existing is None
            or existing.get("provisional") is not True
            or existing.get("provisional_scaling_only") is True
            or existing.get("provisional_corrected") is True
            or existing.get("status") == "hold"
            or _as_opt_int(existing.get("h_base")) != correction["h_old"]
        ):
            continue
        updated = dict(existing)
        updated["h_base"] = correction["h_new"]
        updated["h"] = correction["h_new"]
        updated["provisional_corrected"] = True
        updated["h_provisional_original"] = correction["h_old"]
        scores[oid] = updated
    return len(loaded)


def _is_provisional(score_row: Mapping[str, object] | None) -> bool:
    return score_row is not None and score_row.get("provisional") is True


def _lane_guarded(
    score_row: Mapping[str, object] | None, is_land: bool
) -> Mapping[str, object] | None:
    """Row to use in the lane: a real provisional row counts only if its land flag is right.

    A real provisional row whose claimed ``land`` flag differs from the card's resolved type is
    dropped (fail closed: neither a land row on a nonland nor a nonland row on a land). A
    scaling-only row whose working land flag differs from the card's resolved type keeps the
    older working H and status; only the provisional scaling supplement is withdrawn (store and
    working land flags may differ, in either direction).
    """
    if not _is_provisional(score_row) or score_row is None:
        return score_row
    flag_agrees = (score_row.get("land") is True) == is_land
    if score_row.get("provisional_scaling_only") is not True:
        return score_row if flag_agrees else None
    if flag_agrees:
        return score_row
    return _withdrawn_scaling(score_row)


def _withdrawn_scaling(score_row: Mapping[str, object]) -> Mapping[str, object]:
    """The older working row without its provisional scaling supplement."""
    restored = dict(score_row)
    restored["player_scaling"] = None
    restored["provisional"] = False
    restored["provisional_scaling_only"] = False
    return restored


def _is_land_scaling_only(score_row: Mapping[str, object] | None, is_land: bool) -> bool:
    """A land whose only provisional part is the scaling supplement over an older working H."""
    return (
        is_land
        and score_row is not None
        and _is_provisional(score_row)
        and score_row.get("provisional_scaling_only") is True
    )


def _land_scaling_needs_lane(
    score_row: Mapping[str, object] | None, is_land: bool, lane_open: bool
) -> Mapping[str, object] | None:
    """Withdraw a land's scaling supplement while the lane is closed (never a marker without it)."""
    if lane_open or score_row is None or not _is_land_scaling_only(score_row, is_land):
        return score_row
    return _withdrawn_scaling(score_row)


def _land_from_older_h(
    enabled: bool,
    is_land: bool,
    score_row: Mapping[str, object] | None,
    carpet_hold: bool,
    qualified: bool,
) -> bool:
    """A land with an older stored working H (single or reviewed) joins the open lane (#2462).

    Only a valid H counts, a HOLD or an H outside the 5-step scale gets nothing; the row itself
    (H, status, version, source) is never changed. An older land that carries the scaling
    supplement is still such a land, not a real provisional row.
    """
    if (
        not enabled
        or not is_land
        or carpet_hold
        or qualified
        or score_row is None
        or (_is_provisional(score_row) and score_row.get("provisional_scaling_only") is not True)
        or score_row.get("status") not in _SUPPLEMENT_STATUSES
    ):
        return False
    raw = score_row.get("h_base") if "h_base" in score_row else score_row.get("h")
    h = _as_opt_int(raw)
    return h is not None and 0 <= h <= 100 and h % player_scaling.DELTA_STEP == 0


def _resolve_row_scaling(
    *,
    name: str,
    score_row: Mapping[str, object] | None,
    qualified_mode: bool,
    players: int,
    h_base: int | None,
) -> tuple[dict[str, object] | None, int | None, int | None, str, bool]:
    raw_scaling = score_row.get("player_scaling") if score_row is not None else None
    scaling_obj: dict[str, object] | None = None
    scaling_status = "unassessed"

    if isinstance(raw_scaling, Mapping):
        scaling_obj = dict(raw_scaling)
        scaling_status = (
            "qualified"
            if qualified_mode
            else str(scaling_obj.get("confidence") or "working_single")
        )
    elif not qualified_mode:
        companion = player_scaling.companion_scaling_for_name(name)
        if companion is not None:
            scaling_obj = companion
            scaling_status = "verified_rules_companion"

    if h_base is None:
        return (
            scaling_obj,
            player_scaling.scaling_delta(scaling_obj, players),
            None,
            scaling_status,
            player_scaling.is_scaling_affected(scaling_obj),
        )

    delta = player_scaling.scaling_delta(scaling_obj, players)
    eff = player_scaling.effective_h(h_base, scaling_obj, players)
    return (
        scaling_obj,
        delta,
        eff,
        scaling_status,
        player_scaling.is_scaling_affected(scaling_obj),
    )


def _fail_closed_missing_dataset_gate(release_gate: dict[str, object]) -> dict[str, object]:
    """Downgrade a receipt-only PASS gate to STOP when the qualified dataset is absent or invalid."""
    downgraded = dict(release_gate)
    downgraded["release_status"] = "STOP"
    downgraded["live_sf_tiers_enabled"] = False
    downgraded["nonland_sf_tiers_enabled"] = False
    downgraded["land_sf_tiers_enabled"] = False
    downgraded["evidence_only"] = True
    raw_gates = downgraded.get("gates")
    gates = dict(raw_gates) if isinstance(raw_gates, Mapping) else {}
    gates["qualified_dataset_integrity"] = {
        "status": "STOP",
        "detail": (
            "Qualified ratings dataset is missing, unreadable, or failed SHA-256 verification."
        ),
    }
    downgraded["gates"] = gates
    raw_blocking = downgraded.get("blocking_gates")
    blocking = [str(item) for item in raw_blocking] if isinstance(raw_blocking, list) else []
    if "qualified_dataset_integrity" not in blocking:
        blocking.append("qualified_dataset_integrity")
    downgraded["blocking_gates"] = blocking
    return downgraded


def evaluate_studio_release(
    data_path: Path, deck: str, players: int
) -> tuple[dict[str, object], dict[str, dict[str, object]]]:
    """Pair the Studio tier gate with the exact installed receipt and verified rows."""
    gate = rating_release_gate.evaluate_release_gate(deck, players, data_folder=data_path)
    if gate["live_sf_tiers_enabled"] is not True:
        return gate, {}
    pin = gate.get("receipt_sha256")
    scores = (
        rating_release_gate.load_qualified_ratings(
            data_path, deck, players, expected_receipt_sha256=pin
        )
        if isinstance(pin, str)
        else None
    )
    if scores is None:
        return _fail_closed_missing_dataset_gate(gate), {}
    return gate, scores


def _resolve_release_gate_and_scores(
    data_path: Path,
    deck: str,
    players: int,
    overlay_records: dict[str, dict[str, object]],
    studio: Path,
) -> tuple[dict[str, object], dict[str, dict[str, object]], set[str], str, int]:
    """Preserve working judgments and layer only in-scope qualified data over them.

    The last element is the number of verified provisional corrections that were read (0 unless
    the provisional lane may be filled).
    """
    gate, imported = evaluate_studio_release(data_path, deck, players)
    scores = _load_working_scores(deck, overlay_records, studio)
    qualified_oids: set[str] = set()
    for oid, row in imported.items():
        flag = "land_sf_tiers_enabled" if row["land"] else "nonland_sf_tiers_enabled"
        if gate[flag] is not True:
            continue
        # A HOLD from the qualification panel is not a new qualified judgment;
        # retain valid working evidence for this card (without granting a tier).
        if row["status"] == "hold" and oid in scores:
            continue
        scores[oid] = row
        qualified_oids.add(oid)
    provisional_added = 0
    corrections_read = 0
    blocking = gate.get("blocking_gates")
    integrity_failed = isinstance(blocking, list) and "qualified_dataset_integrity" in blocking
    if gate["live_sf_tiers_enabled"] is not True and not integrity_failed:
        # Separate lane: no qualified data is live, so owner-local provisional judgments may
        # fill cards that have no working score. They never replace one and never get a tier.
        provisional_added = _add_provisional_scores(scores, data_path, deck)
        provisional_added += _add_provisional_scaling(scores, data_path, deck)
        corrections_read = _apply_provisional_corrections(scores, data_path, deck)
    if provisional_added:
        context_status = "provisional_working_sf"
    elif gate["live_sf_tiers_enabled"] is not True:
        context_status = "working_evidence_6p_anchor_4_8p_scaling"
    elif gate["land_sf_tiers_enabled"] is not True:
        context_status = "qualified_nonland_l3_land_hold"
    else:
        context_status = "qualified_live_sf"
    return gate, scores, qualified_oids, context_status, corrections_read


def _requires_carpet_hold(
    deck: str, oid: str, gate: Mapping[str, object], qualified_oids: set[str]
) -> bool:
    # Preserve HOLD in L3. Only a later fully qualified, validated scenario may
    # use the existing exception in the import parser; a working H never does.
    return (
        deck == "chulane"
        and oid == rating_release_gate.CARPET_OF_FLOWERS_OID
        and (gate["land_sf_tiers_enabled"] is not True or oid not in qualified_oids)
    )


def _row_tier(
    gate: Mapping[str, object],
    qualified: bool,
    is_land: bool,
    ratings: Mapping[str, object] | None,
    h: int | None,
    delta: int | None,
) -> str | None:
    # Gate applies per lane; only a verified row may contribute a tier.
    # None is missing scaling at non-anchor seats, not a proved zero delta.
    flag = "land_sf_tiers_enabled" if is_land else "nonland_sf_tiers_enabled"
    if (
        not qualified
        or gate[flag] is not True
        or not ratings
        or ratings.get("status") != "reviewed"
        or ratings.get("land") != is_land
        or h is None
        or delta is None
    ):
        return None
    tier = rating_release_gate.h_to_sf_tier(h)
    return tier if tier == ratings.get("tier") else None


def _row_tier_provisional(
    enabled: bool,
    provisional: bool,
    is_land: bool,
    rating_status: str,
    h: int | None,
    delta: int | None,
) -> str | None:
    """Provisional S-F label from the H band alone; separate from the qualified ``tier``.

    A land (#2462) needs no scaling delta; every other row does.
    """
    # A land needs no scaling: at 4 and 8 seats without one its H stays the 6P anchor value.
    if (
        not enabled
        or not provisional
        or rating_status == "hold"
        or h is None
        or (delta is None and not is_land)
    ):
        return None
    return rating_release_gate.h_to_sf_tier(h)


def _is_companion_provisional(
    enabled: bool,
    already_provisional: bool,
    is_land: bool,
    rating_status: str,
    scaling_status: str,
    h: int | None,
    delta: int | None,
) -> bool:
    """A working row whose only scaling is the rules-verified companion fallback (not live)."""
    return (
        enabled
        and not already_provisional
        and not is_land
        and rating_status in _SUPPLEMENT_STATUSES
        and scaling_status == "verified_rules_companion"
        and h is not None
        and delta is not None
    )


def _overlay_as_store(
    overlay_records: Mapping[str, Mapping[str, object]],
) -> dict[str, dict[str, object]]:
    """Store-shaped rows from the local overlay when the store itself cannot be read."""
    out: dict[str, dict[str, object]] = {}
    for oid, ov in overlay_records.items():
        tl = str(ov.get("type_line") or "")
        out[oid] = {
            "oracle_id": oid,
            "name": str(ov.get("name") or ""),
            "type_line": tl,
            "layout": str(ov.get("layout") or "normal"),
            "mana_cost": "",
            "keywords": [],
            "image_url_front": None,
            "image_url_back": None,
            "color_identity": str(ov.get("color_identity") or ""),
            "budget_category": str(ov.get("budget_category") or "Sonstige"),
            "pool_status": str(ov.get("pool_status") or POOL_STATUS_BUDGET_UNKNOWN),
            "in_budget": ov.get("in_budget"),
            "ownership_status": str(ov.get("ownership_status") or "nicht_besitz"),
            "owned": str(ov.get("ownership_status") or "").startswith("besitz"),
            "owned_qty": _as_int(ov.get("owned_qty")),
            "free": _as_int(ov.get("available_qty")),
            "reserved": _as_int(ov.get("reserved_qty")),
            "card_id": f"scryfall:{oid}",
            "land": "land" in tl.split("//", 1)[0].casefold(),
        }
    return out


def _classify_store_readonly(
    data_path: Path, deck: str, overlay_records: dict[str, dict[str, object]]
) -> dict[str, dict[str, object]]:
    """The board's store classification (store land types included), without usage data."""
    classified: dict[str, dict[str, object]] = {}
    db_path = data_path / DATABASE_NAME
    if db_path.is_file():
        try:
            with closing(
                sqlite3.connect(db_path.resolve().as_uri() + "?mode=ro", uri=True, timeout=1)
            ) as db:
                db.row_factory = sqlite3.Row
                db.execute("BEGIN")
                classified = classify_store_pool(db, deck, overlay=overlay_records)
        except (sqlite3.Error, OSError, ValueError):
            classified = {}
    if not classified and overlay_records:
        classified = _overlay_as_store(overlay_records)
    return classified


def _provisional_lane_open(
    deck: str,
    release_gate: Mapping[str, object],
    context_status: str,
    scores: Mapping[str, Mapping[str, object]],
    store_classified: Mapping[str, Mapping[str, object]],
    qualified_oids: set[str],
) -> bool:
    """The one decision for the provisional lane, shared by the board and the pool attach.

    Open only while the live gate is closed, the context is the provisional working one and at
    least one real provisional row (land rows included, #2462) survives the lane guard and the
    carpet hold. Companion-scaled rows, older land H and an older land with only the scaling
    supplement never open the lane themselves.
    """
    if release_gate["live_sf_tiers_enabled"] is True or context_status != "provisional_working_sf":
        return False
    for oid in set(store_classified) | set(scores):
        card_row = store_classified.get(oid)
        score_row: Mapping[str, object] | None = scores.get(oid)
        name = (card_row and card_row["name"]) or (score_row and score_row["name"])
        if not name:
            continue
        is_land = bool(card_row["land"] if card_row else score_row and score_row.get("land"))
        score_row = _lane_guarded(score_row, is_land)
        if (
            _is_provisional(score_row)
            and not _is_land_scaling_only(score_row, is_land)
            and not _requires_carpet_hold(deck, oid, release_gate, qualified_oids)
        ):
            return True
    return False


def finder_pool_board(
    deck: str,
    players: int = player_scaling.ANCHOR_PLAYERS,
    folder: str | Path | None = None,
    studio: Path = source.STUDIO,
    *,
    include_hidden: bool = False,
) -> dict[str, object]:
    """Build bracket-free Finder board with 4-8P player scaling and release gate."""
    deck, players = rating_release_gate.validate_context(deck, players)
    data_path = Path(folder) if folder is not None else studio_data_dir()
    overlay_records, overlay_summary = load_local_pool_overlay(data_path, deck)
    release_gate, scores, qualified_oids, context_status, corrections_read = (
        _resolve_release_gate_and_scores(data_path, deck, players, overlay_records, studio)
    )

    store_classified: dict[str, dict[str, object]] = {}
    usage_by_oid: dict[str, dict[str, card_assessments._Observation]] = {}
    collection_available = False
    db_path = data_path / DATABASE_NAME
    if db_path.is_file():
        try:
            with closing(
                sqlite3.connect(db_path.resolve().as_uri() + "?mode=ro", uri=True, timeout=1)
            ) as db:
                db.row_factory = sqlite3.Row
                db.execute("BEGIN")
                store_classified = classify_store_pool(db, deck, overlay=overlay_records)
                name_map = {oid: str(entry["name"]) for oid, entry in store_classified.items()}
                for oid, sc_item in scores.items():
                    name_map.setdefault(oid, str(sc_item.get("name") or ""))
                usage_by_oid = _load_usage_by_oid(db, COMMANDERS[deck], name_map)
                collection_available = "inventory" in _existing_tables(db)
        except (sqlite3.Error, OSError, ValueError):
            store_classified = {}

    if not store_classified and overlay_records:
        store_classified = _overlay_as_store(overlay_records)

    provisional_enabled = _provisional_lane_open(
        deck, release_gate, context_status, scores, store_classified, qualified_oids
    )
    if context_status == "provisional_working_sf" and not provisional_enabled:
        # No real provisional row survives the land guard: the lane is closed, companion rows
        # carry no marker.
        context_status = "working_evidence_6p_anchor_4_8p_scaling"
    provisional_row_count = 0
    provisional_scaling_only_count = 0
    provisional_companion_count = 0
    provisional_corrected_count = 0
    provisional_land_count = 0
    all_oids = set(store_classified) | set(scores)
    all_rows: list[dict[str, object]] = []
    status_counts: Counter[str] = Counter()
    rating_counts: Counter[str] = Counter()
    over_budget_rated_preserved = 0
    budget_unknown_count = 0
    scaling_assessed_count = 0
    scaling_affected_count = 0

    for oid in all_oids:
        card_row: Mapping[str, object] | None = store_classified.get(oid)
        score_row: Mapping[str, object] | None = scores.get(oid)
        name = str((card_row and card_row["name"]) or (score_row and score_row["name"]) or "")
        if not name:
            continue
        is_land = bool(card_row["land"] if card_row else score_row and score_row.get("land"))
        score_row = _land_scaling_needs_lane(
            _lane_guarded(score_row, is_land), is_land, provisional_enabled
        )
        pool_status = str((card_row and card_row["pool_status"]) or POOL_STATUS_UNCLASSIFIED)
        rating_status = str((score_row and score_row["status"]) or "unrated")
        raw_h_base = (
            (score_row.get("h_base") if "h_base" in score_row else score_row.get("h"))
            if score_row is not None
            else None
        )
        h_base: int | None = _as_opt_int(raw_h_base)

        carpet_hold = _requires_carpet_hold(deck, oid, release_gate, qualified_oids)
        if carpet_hold:
            h_base = None
            rating_status = "hold"
        is_provisional = _is_provisional(score_row) and not carpet_hold
        land_older_h = _land_from_older_h(
            provisional_enabled, is_land, score_row, carpet_hold, oid in qualified_oids
        )
        if land_older_h:
            is_provisional = True

        scaling_obj, scaling_delta, board_h, scaling_status, scaling_affected = (
            _resolve_row_scaling(
                name=name,
                score_row=score_row,
                qualified_mode=oid in qualified_oids,
                players=players,
                h_base=h_base,
            )
        )
        if scaling_obj is not None:
            scaling_assessed_count += 1
        if scaling_affected:
            scaling_affected_count += 1

        tier_val = _row_tier(
            release_gate, oid in qualified_oids, is_land, score_row, board_h, scaling_delta
        )
        companion_prov = _is_companion_provisional(
            provisional_enabled,
            is_provisional,
            is_land,
            rating_status,
            scaling_status,
            board_h,
            scaling_delta,
        )
        if companion_prov:
            is_provisional = True
            provisional_companion_count += 1
        tier_prov = _row_tier_provisional(
            provisional_enabled, is_provisional, is_land, rating_status, board_h, scaling_delta
        )
        scaling_only = (
            is_provisional
            and score_row is not None
            and (score_row.get("provisional_scaling_only") is True)
        )
        if is_provisional and not companion_prov and not land_older_h:
            provisional_row_count += 1
        land_marker = bool(provisional_enabled and is_land and is_provisional and not carpet_hold)
        if land_marker:
            provisional_land_count += 1
        if scaling_only:
            provisional_scaling_only_count += 1
        corrected = bool(
            provisional_enabled
            and is_provisional
            and not carpet_hold
            and not companion_prov
            and score_row is not None
            and score_row.get("provisional_corrected") is True
        )
        if corrected:
            provisional_corrected_count += 1

        status_counts[pool_status] += 1
        rating_counts[rating_status] += 1
        if pool_status == POOL_STATUS_OVER_BUDGET_HIDDEN and rating_status != "unrated":
            over_budget_rated_preserved += 1
        if pool_status == POOL_STATUS_BUDGET_UNKNOWN:
            budget_unknown_count += 1

        row_obj: dict[str, object] = {
            "oracle_id": oid,
            "name": name,
            "card_id": str((card_row and card_row["card_id"]) or f"scryfall:{oid}"),
            "type_line": str((card_row and card_row["type_line"]) or ""),
            "layout": str((card_row and card_row["layout"]) or "normal"),
            "mana_cost": str((card_row and card_row["mana_cost"]) or ""),
            "keywords": _as_str_list(card_row["keywords"]) if card_row else [],
            "color_identity": str((card_row and card_row["color_identity"]) or ""),
            "land": is_land,
            "pool_status": pool_status,
            "budget_category": str((card_row and card_row["budget_category"]) or "Sonstige"),
            "in_budget": card_row["in_budget"] if card_row else None,
            "ownership_status": str((card_row and card_row["ownership_status"]) or "nicht_besitz"),
            "owned": bool(card_row and card_row["owned"]),
            "free": _as_int(card_row.get("free")) if card_row else 0,
            "reserved": _as_int(card_row.get("reserved")) if card_row else 0,
            "status": rating_status,
            "h_base": h_base,
            "h": board_h,
            "scaling_delta": scaling_delta,
            "scaling_direction": str(scaling_obj["direction"]) if scaling_obj else "unassessed",
            "scaling_mechanism": str(scaling_obj["mechanism"]) if scaling_obj else "none",
            "scaling_status": scaling_status,
            "scaling_affected": scaling_affected,
            "player_scaling": scaling_obj,
            "tier": tier_val,
            "provisional": is_provisional,
            "provisional_scaling_only": scaling_only,
            "provisional_companion_scaling": companion_prov,
            "provisional_land": land_marker,
            "tier_provisional": tier_prov,
            "provisional_corrected": corrected,
            "h_provisional_original": (
                _as_opt_int(score_row.get("h_provisional_original"))
                if corrected and score_row is not None
                else None
            ),
            "role": str((score_row and score_row.get("role")) or ""),
            "reason": str((score_row and score_row.get("reason")) or ""),
            "limit": score_row.get("limit") if score_row else None,
            "version": str((score_row and score_row.get("version")) or "unrated"),
            "image_url_front": card_row["image_url_front"] if card_row else None,
            "image_url_back": card_row["image_url_back"] if card_row else None,
            "observations": usage_by_oid.get(oid, {}),
        }
        all_rows.append(row_obj)

    all_rows.sort(key=lambda r: (str(r["name"]).casefold(), str(r["oracle_id"])))
    visible_rows = (
        all_rows
        if include_hidden
        else [r for r in all_rows if r["pool_status"] != POOL_STATUS_OVER_BUDGET_HIDDEN]
    )
    hidden_count = sum(1 for r in all_rows if r["pool_status"] == POOL_STATUS_OVER_BUDGET_HIDDEN)
    return {
        "schema": "cpl.finder_pool_board.v2",
        "deck": deck,
        "commander": COMMANDERS[deck],
        "commander_oracle_id": COMMANDER_ORACLE_IDS[deck],
        "players": players,
        "anchor_players": player_scaling.ANCHOR_PLAYERS,
        "supported_players": list(player_scaling.SUPPORTED_PLAYERS),
        "focus_players": list(player_scaling.FOCUS_PLAYERS),
        "bracket_scoring_removed": True,
        "reference_deck_metadata_only": True,
        "context_id": f"{deck}_{players}p",
        "context_status": context_status,
        "no_cross_context_transfer": False,
        "evidence_only": release_gate["evidence_only"],
        "provisional_sf_tiers_enabled": provisional_enabled,
        "provisional_row_count": provisional_row_count,
        "provisional_scaling_only_count": provisional_scaling_only_count,
        "provisional_companion_scaling_count": provisional_companion_count,
        "provisional_corrected_count": provisional_corrected_count,
        "provisional_land_count": provisional_land_count,
        "provisional_correction_stale_count": (
            max(corrections_read - provisional_corrected_count, 0) if provisional_enabled else 0
        ),
        "h_determines_tier_alone": True,
        "separate_signals": ["deck_fit", "usage", "budget", "ownership", "simulation"],
        "release_gate": release_gate,
        "collection_available": collection_available,
        "include_hidden": include_hidden,
        "counts": {
            "total_catalog_rows": len(all_rows),
            "visible_rows": len(visible_rows),
            "relevant_active": (
                status_counts[POOL_STATUS_OWNED] + status_counts[POOL_STATUS_WITHIN_BUDGET]
            ),
            "relevant_owned": status_counts[POOL_STATUS_OWNED],
            "relevant_within_budget": status_counts[POOL_STATUS_WITHIN_BUDGET],
            "over_budget_hidden": hidden_count,
            "over_budget_rated_preserved": over_budget_rated_preserved,
            "budget_unknown": budget_unknown_count,
            "unclassified_no_local_budget": status_counts[POOL_STATUS_UNCLASSIFIED],
            "reviewed": rating_counts["reviewed"],
            "single": rating_counts["single"],
            "hold": rating_counts["hold"],
            "unrated": rating_counts["unrated"],
            "scaling_assessed": scaling_assessed_count,
            "scaling_affected": scaling_affected_count,
        },
        "overlay_summary": overlay_summary,
        "rows": visible_rows,
    }


def attach_pool_ratings(
    payload: dict[str, object],
    commander_names: Sequence[str],
    *,
    players: int = player_scaling.ANCHOR_PLAYERS,
    folder: str | Path | None = None,
    studio: Path = source.STUDIO,
) -> dict[str, object]:
    """Attach commander-scoped 4-8P ratings/scaling onto a Deckbuilder /api/pool payload."""
    if type(players) is not int or players not in player_scaling.SUPPORTED_PLAYERS:
        raise ValueError(f"unsupported table size (expected 4..8): {players!r}")
    if len(commander_names) != 1 or commander_names[0] not in _COMMANDER_TO_DECK:
        return payload

    deck = _COMMANDER_TO_DECK[commander_names[0]]
    data_path = Path(folder) if folder is not None else studio_data_dir()
    overlay_records, _ = load_local_pool_overlay(data_path, deck)
    release_gate, scores, qualified_oids, context_status, _corrections_read = (
        _resolve_release_gate_and_scores(data_path, deck, players, overlay_records, studio)
    )
    provisional_enabled = _provisional_lane_open(
        deck,
        release_gate,
        context_status,
        scores,
        _classify_store_readonly(data_path, deck, overlay_records),
        qualified_oids,
    )

    for group_key in ("cards", "unowned"):
        raw_list = payload.get(group_key)
        if not isinstance(raw_list, list):
            continue
        for card in raw_list:
            if not isinstance(card, dict):
                continue
            oid = str(card.get("oracle_id") or "")
            name = str(card.get("name") or "")
            score_row: Mapping[str, object] | None = scores.get(oid)
            group = card.get("group")
            is_land = group == "Land" if group else bool(score_row and score_row.get("land"))
            score_row = _land_scaling_needs_lane(
                _lane_guarded(score_row, is_land), is_land, provisional_enabled
            )
            rating_status = str((score_row and score_row.get("status")) or "unrated")
            raw_h_base = (
                (score_row.get("h_base") if "h_base" in score_row else score_row.get("h"))
                if score_row is not None
                else None
            )
            h_base = _as_opt_int(raw_h_base)
            carpet_hold = _requires_carpet_hold(deck, oid, release_gate, qualified_oids)
            if carpet_hold:
                h_base = None
                rating_status = "hold"

            scaling_obj, s_delta, eff_h, s_status, s_affected = _resolve_row_scaling(
                name=name,
                score_row=score_row,
                qualified_mode=oid in qualified_oids,
                players=players,
                h_base=h_base,
            )
            tier_val = _row_tier(
                release_gate, oid in qualified_oids, is_land, score_row, eff_h, s_delta
            )
            card["rating_status"] = rating_status
            card["rating_h_base"] = h_base
            card["rating_h"] = eff_h
            card["rating_scaling_delta"] = s_delta
            card["rating_scaling_direction"] = (
                str(scaling_obj["direction"]) if scaling_obj else "unassessed"
            )
            card["rating_scaling_note"] = str(scaling_obj["note"]) if scaling_obj else ""
            card["rating_scaling_status"] = s_status
            card["rating_scaling_affected"] = s_affected
            card["rating_tier"] = tier_val
            # Provisional H is a marked working value; it never carries a tier here.
            is_prov = _is_provisional(score_row) and not carpet_hold
            companion_prov = _is_companion_provisional(
                provisional_enabled,
                is_prov,
                is_land,
                rating_status,
                s_status,
                eff_h,
                s_delta,
            )
            land_older_h = _land_from_older_h(
                provisional_enabled, is_land, score_row, carpet_hold, oid in qualified_oids
            )
            is_prov = is_prov or companion_prov or land_older_h
            land_marker = bool(provisional_enabled and is_land and is_prov and not carpet_hold)
            card["rating_provisional_land"] = land_marker
            card["rating_tier_provisional"] = (
                _row_tier_provisional(
                    provisional_enabled, is_prov, True, rating_status, eff_h, s_delta
                )
                if land_marker
                else None
            )
            card["rating_provisional"] = is_prov
            card["rating_provisional_companion_scaling"] = companion_prov
            corrected = bool(
                provisional_enabled
                and is_prov
                and not carpet_hold
                and not companion_prov
                and score_row is not None
                and score_row.get("provisional_corrected") is True
            )
            card["rating_provisional_corrected"] = corrected
            card["rating_h_provisional_original"] = (
                _as_opt_int(score_row.get("h_provisional_original"))
                if corrected and score_row is not None
                else None
            )
            # Scaling-only: the H is the older working H, only the 4-8P scaling is provisional.
            card["rating_provisional_scaling_only"] = bool(
                is_prov and score_row is not None and score_row.get("provisional_scaling_only")
            )

    payload["rating_deck"] = deck
    payload["rating_players"] = players
    payload["rating_release_status"] = release_gate["release_status"]
    payload["rating_live_sf_enabled"] = release_gate["live_sf_tiers_enabled"]
    payload["bracket_scoring_removed"] = True
    return payload
