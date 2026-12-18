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

from . import card_assessments, player_scaling, rating_release_gate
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
    _same_truncated_front,
    budget_cap_cents,
    classify_store_pool,
    has_deck_front,
    land_from_card_type,
    load_local_pool_overlay,
    relevant_unowned_for_builder,
    verified_land_back,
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
            "land": land_from_card_type(ov.get("type_line")),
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
        confidence = str(scaling_obj.get("confidence") or "unassessed")
        scaling_status = (
            "working_single" if confidence == "qualified" and not qualified_mode else confidence
        )
    else:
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


def verified_local_release(
    data_path: Path, deck: str, players: int
) -> tuple[dict[str, object], dict[str, dict[str, object]] | None]:
    """Report display readiness only if the matching imported dataset verifies."""
    gate = rating_release_gate.evaluate_release_gate(deck, players, data_folder=data_path)
    if gate["live_sf_tiers_enabled"] is not True:
        return gate, None
    receipt_sha = gate.get("receipt_sha256")
    qualified = rating_release_gate.load_qualified_ratings(
        data_path,
        deck,
        players,
        expected_receipt_sha256=receipt_sha if isinstance(receipt_sha, str) else None,
    )
    if qualified is None:
        return _fail_closed_missing_dataset_gate(gate), None
    return gate, qualified


def _resolve_release_gate_and_scores(
    data_path: Path,
    deck: str,
    players: int,
    overlay_records: dict[str, dict[str, object]],
    studio: Path,
) -> tuple[
    dict[str, object],
    dict[str, dict[str, object]],
    dict[str, dict[str, object]],
    bool,
    bool,
    bool,
    str,
]:
    """Read working and qualified evidence separately and resolve the release scope."""
    release_gate, qualified_scores = verified_local_release(data_path, deck, players)
    live_sf = bool(release_gate["live_sf_tiers_enabled"])
    nonland_sf = bool(release_gate.get("nonland_sf_tiers_enabled", live_sf))
    land_sf = bool(release_gate.get("land_sf_tiers_enabled", live_sf))

    scores = _load_working_scores(deck, overlay_records, studio)
    if qualified_scores is not None:
        context_status = (
            "qualified_nonland_l3_land_hold"
            if (nonland_sf and not land_sf)
            else "qualified_live_sf"
        )
    else:
        context_status = "working_evidence_6p_anchor_4_8p_scaling"

    return (
        release_gate,
        scores,
        qualified_scores or {},
        live_sf,
        nonland_sf,
        land_sf,
        context_status,
    )


def _select_display_rating(
    working: Mapping[str, object] | None,
    imported: Mapping[str, object] | None,
    observed_land: bool | None,
    *,
    nonland_enabled: bool,
    land_enabled: bool,
    eligibility_confirmed: bool,
    lane_conflict: bool = False,
    verified_back_land: bool = False,
) -> tuple[Mapping[str, object] | None, bool, bool]:
    """Project an allowed numeric row, without masking existing working evidence."""
    historic_land = working.get("land") if working is not None else None
    if verified_back_land and observed_land is True and historic_land is False:
        # A legacy front-only label is not contrary evidence for a verified land reverse.
        historic_land = None
    observed = {flag for flag in (observed_land, historic_land) if type(flag) is bool}
    is_land = True in observed
    if (
        imported is not None
        and eligibility_confirmed
        and not lane_conflict
        and len(observed) == 1
        and imported.get("land") is is_land
    ):
        h = imported.get("h_base")
        lane_enabled = land_enabled if is_land else nonland_enabled
        if (
            lane_enabled
            and imported.get("status") == "reviewed"
            and type(h) is int
            and 0 <= h <= 100
            and h % player_scaling.DELTA_STEP == 0
        ):
            return imported, True, is_land
    return working, False, is_land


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
    # The browser needs only bounded counts, never archive or ownership samples.
    overlay_counts = (
        {
            label: value
            for label, key in (
                ("relevant_total", "new_relevant_total"),
                ("over_budget_rated_preserved", "excluded_over_budget_rated"),
                ("budget_unknown_unowned", "budget_unknown_unowned"),
            )
            if type(value := overlay_summary.get(key, overlay_summary.get(label))) is int
            and value >= 0
        }
        if overlay_summary
        else None
    )
    (
        release_gate,
        scores,
        imported_scores,
        live_sf,
        nonland_sf,
        land_sf,
        context_status,
    ) = _resolve_release_gate_and_scores(data_path, deck, players, overlay_records, studio)

    store_classified: dict[str, dict[str, object]] = {}
    known_ineligible: set[str] = set()
    usage_by_oid: dict[str, dict[str, card_assessments._Observation]] = {}
    collection_available = False
    eligibility_read = False
    db_path = data_path / DATABASE_NAME
    if db_path.is_file():
        try:
            with closing(
                sqlite3.connect(db_path.resolve().as_uri() + "?mode=ro", uri=True, timeout=1)
            ) as db:
                db.row_factory = sqlite3.Row
                db.execute("BEGIN")
                store_classified = classify_store_pool(
                    db, deck, overlay=overlay_records, known_ineligible=known_ineligible
                )
                name_map = {oid: str(entry["name"]) for oid, entry in store_classified.items()}
                for oid, sc_item in scores.items():
                    name_map.setdefault(oid, str(sc_item.get("name") or ""))
                usage_by_oid = _load_usage_by_oid(db, COMMANDERS[deck], name_map)
                collection_available = "inventory" in _existing_tables(db)
                eligibility_read = True
        except (sqlite3.Error, OSError, ValueError):
            store_classified = {}

    if not store_classified and overlay_records:
        for oid, ov in overlay_records.items():
            tl = str(ov.get("type_line") or "")
            store_classified[oid] = {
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
                "land": land_from_card_type(tl),
                "lane_land": land_from_card_type(tl),
                "lane_conflict": False,
                "eligibility_confirmed": False,
            }

    all_oids = (set(store_classified) | set(scores) | set(imported_scores)) - known_ineligible
    all_rows: list[dict[str, object]] = []
    status_counts: Counter[str] = Counter()
    rating_counts: Counter[str] = Counter()
    over_budget_rated_preserved = 0
    budget_unknown_count = 0
    scaling_assessed_count = 0
    scaling_affected_count = 0

    for oid in all_oids:
        card_row: Mapping[str, object] | None = store_classified.get(oid)
        observed_land = card_row.get("lane_land") if card_row else None
        confirmed = eligibility_read and bool(card_row and card_row.get("eligibility_confirmed"))
        conflict = bool(card_row and card_row.get("lane_conflict"))
        verified_type = str(card_row.get("verified_multiface_type") or "") if card_row else ""
        score_row, is_qualified, is_land = _select_display_rating(
            scores.get(oid),
            imported_scores.get(oid),
            observed_land if type(observed_land) is bool else None,
            nonland_enabled=nonland_sf,
            land_enabled=land_sf,
            eligibility_confirmed=confirmed,
            lane_conflict=conflict,
            verified_back_land=verified_land_back(verified_type),
        )
        name = str((card_row and card_row["name"]) or (score_row and score_row["name"]) or "")
        if not name:
            continue
        pool_status = str((card_row and card_row["pool_status"]) or POOL_STATUS_UNCLASSIFIED)
        rating_status = str((score_row and score_row["status"]) or "unrated")
        raw_h_base = (
            (score_row.get("h_base") if "h_base" in score_row else score_row.get("h"))
            if score_row is not None
            else None
        )
        h_base: int | None = _as_opt_int(raw_h_base)

        if (
            deck == "chulane"
            and oid == rating_release_gate.CARPET_OF_FLOWERS_OID
            and not is_qualified
        ):
            h_base = None
            rating_status = "hold"

        scaling_obj, scaling_delta, board_h, scaling_status, scaling_affected = (
            _resolve_row_scaling(
                name=name,
                score_row=score_row,
                qualified_mode=is_qualified,
                players=players,
                h_base=h_base,
            )
        )
        if scaling_obj is not None:
            scaling_assessed_count += 1
        if scaling_affected:
            scaling_affected_count += 1

        seat_qualified = is_qualified and (
            players == player_scaling.ANCHOR_PLAYERS
            or (scaling_status == "qualified" and scaling_delta is not None)
        )
        tier_val = rating_release_gate.h_to_sf_tier(board_h) if seat_qualified else None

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
            "qualification_status": "qualified" if seat_qualified else "working_only",
            "eligibility_status": (
                "verified"
                if confirmed
                else "conflict"
                if conflict
                else "unknown"
                if eligibility_read
                else "unavailable"
            ),
            "anchor_qualification_status": "qualified" if is_qualified else "working_only",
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
        "evidence_only": not live_sf,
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
        "overlay_summary": overlay_counts,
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
    (
        release_gate,
        scores,
        imported_scores,
        live_sf,
        nonland_sf,
        land_sf,
        _,
    ) = _resolve_release_gate_and_scores(data_path, deck, players, overlay_records, studio)

    type_evidence: dict[str, dict[str, object]] = {}
    known_ineligible: set[str] = set()
    db_path = data_path / DATABASE_NAME
    eligibility_read = False
    if imported_scores and db_path.is_file():
        try:
            with closing(
                sqlite3.connect(db_path.resolve().as_uri() + "?mode=ro", uri=True, timeout=1)
            ) as db:
                db.row_factory = sqlite3.Row
                db.execute("BEGIN")
                type_evidence = classify_store_pool(
                    db, deck, overlay=overlay_records, known_ineligible=known_ineligible
                )
                eligibility_read = True
        except (sqlite3.Error, OSError, ValueError):
            # A locally verifiable working H remains available even without
            # current eligibility facts; it must not acquire a live tier.
            pass
    for group_key in ("cards", "unowned"):
        raw_list = payload.get(group_key)
        if not isinstance(raw_list, list):
            continue
        for card in raw_list:
            if not isinstance(card, dict):
                continue
            oid = str(card.get("oracle_id") or "")
            name = str(card.get("name") or "")
            observed_land = land_from_card_type(card.get("type_line"))
            if observed_land is None and card.get("group") == "Land":
                observed_land = True
            facts = type_evidence.get(oid)
            known_lane = facts.get("lane_land") if facts else None
            verified_type = str(facts.get("verified_multiface_type") or "") if facts else ""
            if _same_truncated_front(card.get("type_line"), verified_type):
                observed_land = None
            contradicts_payload = (
                type(known_lane) is bool
                and observed_land is not None
                and known_lane is not observed_land
            )
            conflict = contradicts_payload or bool(facts and facts.get("lane_conflict"))
            confirmed = (
                eligibility_read
                and oid not in known_ineligible
                and not conflict
                and bool(facts and facts.get("eligibility_confirmed"))
            )
            score_row, is_qualified, _is_land = _select_display_rating(
                scores.get(oid),
                imported_scores.get(oid),
                known_lane if type(known_lane) is bool else observed_land,
                nonland_enabled=nonland_sf,
                land_enabled=land_sf,
                eligibility_confirmed=confirmed,
                lane_conflict=conflict,
                verified_back_land=verified_land_back(verified_type),
            )
            rating_status = str((score_row and score_row.get("status")) or "unrated")
            raw_h_base = (
                (score_row.get("h_base") if "h_base" in score_row else score_row.get("h"))
                if score_row is not None
                else None
            )
            h_base = _as_opt_int(raw_h_base)
            if (
                deck == "chulane"
                and oid == rating_release_gate.CARPET_OF_FLOWERS_OID
                and not is_qualified
            ):
                h_base = None
                rating_status = "hold"

            scaling_obj, s_delta, eff_h, s_status, s_affected = _resolve_row_scaling(
                name=name,
                score_row=score_row,
                qualified_mode=is_qualified,
                players=players,
                h_base=h_base,
            )
            seat_qualified = is_qualified and (
                players == player_scaling.ANCHOR_PLAYERS
                or (s_status == "qualified" and s_delta is not None)
            )
            tier_val = rating_release_gate.h_to_sf_tier(eff_h) if seat_qualified else None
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
            card["rating_qualification_status"] = "qualified" if seat_qualified else "working_only"
            card["rating_anchor_qualification_status"] = (
                "qualified" if is_qualified else "working_only"
            )
            card["rating_eligibility_status"] = (
                "verified"
                if confirmed
                else "conflict"
                if conflict
                else "ineligible"
                if oid in known_ineligible
                else "unknown"
                if eligibility_read
                else "unavailable"
            )

    payload["rating_deck"] = deck
    payload["rating_players"] = players
    payload["rating_release_status"] = release_gate["release_status"]
    payload["rating_live_sf_enabled"] = live_sf
    payload["bracket_scoring_removed"] = True
    return payload
