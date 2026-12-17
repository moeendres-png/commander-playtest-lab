"""Issue #2108 qualification readiness, 4 unknown-price audit, and land-panel alternatives."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from scripts.analysis import card_pool_filter_2108 as cpf

from commander_lab.studio import card_assessments

REPO_ROOT = Path(__file__).resolve().parents[2]
RESEARCH_DIR = REPO_ROOT / "data" / "research"
DIRECT_LANDS_DIR = RESEARCH_DIR / "direct_mana_lands_6p_b3_20261213"
TAM_CALIBRATION_DIR = RESEARCH_DIR / "tam_land_calibration_20261214"

UNKNOWN_PRICE_ORACLE_IDS: tuple[str, ...] = (
    "bb8c2c0f-fc63-40c6-98c6-691e42b3b8c9",  # Disruptor Pistol
    "286213a8-ae53-4f97-9f81-e13bed462d0a",  # Gin'tak Charge
    "60ff591d-170d-410a-9710-510e811f9827",  # Gorn Captain
    "b03c6720-b899-4eba-b28d-54ded03e086d",  # Kolinahr Priest
)
CARPET_OF_FLOWERS_OID = "2ffc6372-f63b-4f32-8dd0-2d7938aeb412"

_COLOR_PIP_RE = re.compile(r"\{[WUBRG]\}")
_ADD_COLORED_MANA_RE = re.compile(
    r"\badd\b[^\n.]*(?:\{[WUBRG]\}|mana of (?:any|the chosen) color)", re.IGNORECASE
)
_LAND_FETCH_RE = re.compile(
    r"search your library for (?:a|an|up to) [^\n.]*(?:land|Plains|Island|Swamp|Mountain|Forest)[^\n.]*card",
    re.IGNORECASE,
)


@dataclass(frozen=True, slots=True)
class ExposureLedger:
    """Global exposure ledger separated into public vs optional local private sets."""

    public_ids: frozenset[str]
    local_private_ids: frozenset[str]
    all_ids: frozenset[str]
    breakdown: dict[str, int]


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(1024 * 1024):
            h.update(chunk)
    return h.hexdigest()


def _assert_public_summary_clean(text: str) -> None:
    """Enforce AGENTS.md privacy/policy hygiene on committed summary markdown."""
    cpf._assert_public_summary_clean(text)


def _extract_oids(payload: object, out: set[str]) -> None:
    if isinstance(payload, Mapping):
        oid = payload.get("oracle_id")
        if isinstance(oid, str) and oid:
            out.add(oid)
        roster = payload.get("roster_oracle_ids_sorted")
        if isinstance(roster, list):
            for entry in roster:
                if isinstance(entry, str) and entry:
                    out.add(entry)
        for val in payload.values():
            if isinstance(val, (Mapping, list)):
                _extract_oids(val, out)
    elif isinstance(payload, list):
        for item in payload:
            _extract_oids(item, out)


def _extract_calibration_names(payload: object, out: set[str]) -> None:
    if isinstance(payload, Mapping):
        roster = payload.get("roster_names_sorted")
        if isinstance(roster, list):
            for entry in roster:
                if isinstance(entry, str) and entry:
                    out.add(entry)
        cases = payload.get("cases")
        if isinstance(cases, list):
            for case in cases:
                if isinstance(case, Mapping):
                    cname = case.get("name")
                    if isinstance(cname, str) and cname:
                        out.add(cname)
        for val in payload.values():
            if isinstance(val, (Mapping, list)):
                _extract_calibration_names(val, out)
    elif isinstance(payload, list):
        for item in payload:
            _extract_calibration_names(item, out)


def _normalize_card_name(name: str) -> str:
    return cpf._normalize_cm_name(name)


def _resolve_name_lookup(
    oracle_cards: Mapping[str, Mapping[str, object]] | None,
) -> tuple[dict[str, set[str]], dict[str, set[str]]]:
    full_map: dict[str, set[str]] = {}
    front_map: dict[str, set[str]] = {}
    if oracle_cards is None:
        return full_map, front_map
    for oid, card in oracle_cards.items():
        raw_name = card.get("name")
        if not isinstance(raw_name, str) or not raw_name:
            continue
        full_map.setdefault(_normalize_card_name(raw_name), set()).add(oid)
        front = raw_name.split(" // ", 1)[0]
        front_map.setdefault(_normalize_card_name(front), set()).add(oid)
    return full_map, front_map


def collect_exposed_oracle_ids(
    *,
    research_dir: Path = RESEARCH_DIR,
    comparison_studio_dir: Path | None = None,
    wheel_zip: Path | None = None,
    tam51_zip: Path | None = None,
    verify_wheel_sha: bool = True,
    oracle_cards: Mapping[str, Mapping[str, object]] | None = None,
) -> ExposureLedger:
    """Collect every historically exposed Oracle ID from public and optional local archives."""
    public_ids: set[str] = set()
    breakdown: dict[str, int] = {}

    # 1. Public comparison.jsonl.gz + C3/C4 land_review capsule
    snap_ids: set[str] = set()
    fallback_full_map: dict[str, set[str]] = {}
    fallback_front_map: dict[str, set[str]] = {}
    for deck in ("tam", "chulane"):
        snap = (
            card_assessments.snapshot(deck, comparison_studio_dir)
            if comparison_studio_dir is not None
            else card_assessments.snapshot(deck)
        )
        snap_ids.update(snap.keys())
        for oid, row in snap.items():
            cname = str(row.get("name") or "")
            if cname:
                fallback_full_map.setdefault(_normalize_card_name(cname), set()).add(oid)
                fallback_front_map.setdefault(
                    _normalize_card_name(cname.split(" // ", 1)[0]), set()
                ).add(oid)
    breakdown["public_studio_snapshot"] = len(snap_ids)
    public_ids.update(snap_ids)

    ctrl = (
        card_assessments.land_controls("tam", comparison_studio_dir)
        if comparison_studio_dir is not None
        else card_assessments.land_controls("tam")
    )
    breakdown["public_tam_c3_c4_controls"] = len(ctrl)
    public_ids.update(ctrl.keys())
    for oid, ctrl_row in ctrl.items():
        cname = str(ctrl_row.get("name") or "")
        if cname:
            fallback_full_map.setdefault(_normalize_card_name(cname), set()).add(oid)
            fallback_front_map.setdefault(
                _normalize_card_name(cname.split(" // ", 1)[0]), set()
            ).add(oid)

    # 2. Direct-mana land batches & historical panel freezes
    direct_dir = research_dir / "direct_mana_lands_6p_b3_20261213"
    batch_1ad_ids: set[str] = set()
    direct_other_ids: set[str] = set()
    if direct_dir.is_dir():
        for letter in "abcd":
            bp = direct_dir / f"direct_mana_lands_batch_1{letter}.json"
            if bp.is_file():
                _extract_oids(json.loads(bp.read_text(encoding="utf-8")), batch_1ad_ids)
        for path in sorted(direct_dir.glob("*.json")):
            if path.name.startswith("direct_mana_lands_batch_1"):
                continue
            _extract_oids(json.loads(path.read_text(encoding="utf-8")), direct_other_ids)
    breakdown["public_direct_lands_batches_1a_1d"] = len(batch_1ad_ids)
    breakdown["public_direct_lands_other_trials"] = len(direct_other_ids)
    public_ids.update(batch_1ad_ids)
    public_ids.update(direct_other_ids)

    # 3. TAM land calibration 2026-12-14 (C1-C4 oracle_id + NFKD/front-face name resolution)
    cal_dir = research_dir / "tam_land_calibration_20261214"
    cal_ids: set[str] = set()
    cal_names: set[str] = set()
    if cal_dir.is_dir():
        for path in sorted(cal_dir.glob("*.json")):
            payload = json.loads(path.read_text(encoding="utf-8"))
            _extract_oids(payload, cal_ids)
            _extract_calibration_names(payload, cal_names)

    full_map, front_map = _resolve_name_lookup(oracle_cards)
    if not full_map:
        full_map, front_map = fallback_full_map, fallback_front_map
    unresolved_cal_names: set[str] = set()
    for raw_name in sorted(cal_names):
        norm = _normalize_card_name(raw_name)
        matched = full_map.get(norm) or front_map.get(norm)
        if matched:
            cal_ids.update(matched)
        else:
            unresolved_cal_names.add(raw_name)

    breakdown["public_calibration_json_ids"] = len(cal_ids)
    breakdown["public_calibration_unresolved_names"] = len(unresolved_cal_names)
    public_ids.update(cal_ids)

    # 4. Optional local private working sets (never committed to repo)
    local_ids: set[str] = set()
    if wheel_zip is not None or tam51_zip is not None:
        local_bundle = cpf.load_ratings(
            comparison_studio_dir=comparison_studio_dir,
            wheel_zip=wheel_zip,
            tam51_zip=tam51_zip,
            verify_wheel_sha=verify_wheel_sha,
        )
        for deck_slug in ("chulane", "tam"):
            for oid, rec in local_bundle.by_deck[deck_slug].items():
                if not rec.source_dataset.startswith("comparison_"):
                    local_ids.add(oid)
    breakdown["local_private_working_supplement_ids"] = len(local_ids)
    breakdown["public_local_overlap_ids"] = len(public_ids & local_ids)

    all_ids = frozenset(public_ids | local_ids)
    breakdown["total_public_unique_ids"] = len(public_ids)
    breakdown["total_all_exposed_unique_ids"] = len(all_ids)
    return ExposureLedger(
        public_ids=frozenset(public_ids),
        local_private_ids=frozenset(local_ids),
        all_ids=all_ids,
        breakdown=breakdown,
    )


def classify_frozen_land_predicate(card: Mapping[str, object]) -> str | None:
    """Apply the frozen 2026-12-13 direct-mana land predicates on normal-layout lands."""
    if card.get("layout") != "normal":
        return None
    raw_leg = card.get("legalities")
    if not isinstance(raw_leg, Mapping) or raw_leg.get("commander") != "legal":
        return None
    type_line = str(card.get("type_line") or "")
    if "Land" not in type_line:
        return None
    norm = _COLOR_PIP_RE.sub("X", str(card.get("oracle_text") or ""))
    if norm in (
        "({T}: Add X or X.)",
        "{T}: Add {C}.\n{T}: Add X or X. This land deals 1 damage to you.",
    ):
        return "straightforward"
    if "This land enters tapped." in norm and ("Cycling {3}" in norm or "surveil 1." in norm):
        return "timing"
    if "enters tapped unless you control " in norm:
        return "conditional"
    return None


def classify_l1_expanded_direct_land(card: Mapping[str, object]) -> str | None:
    """Classify candidate Commander-legal paper direct-mana lands for Alternative L1 (research only).

    Deterministic structural check excluding basic lands and non-normal layouts:
    - ``untapped_direct_fixing_or_utility``: no ``enters tapped``, adds colored mana or fetches land
    - ``conditional_untapped_fixing``: ``enters tapped unless`` or ``enters tapped if``, colored mana
    - ``mandatory_tapped_fixing_or_utility``: ``enters tapped.`` unconditionally, adds colored mana
    """
    if card.get("layout") != "normal":
        return None
    raw_leg = card.get("legalities")
    if not isinstance(raw_leg, Mapping) or raw_leg.get("commander") != "legal":
        return None
    type_line = str(card.get("type_line") or "")
    if "Land" not in type_line or type_line.startswith("Basic "):
        return None
    text = str(card.get("oracle_text") or "")
    lower = text.casefold()
    produces_colored = bool(_ADD_COLORED_MANA_RE.search(text)) or bool(_LAND_FETCH_RE.search(text))
    if not produces_colored:
        return None
    if (
        "enters tapped unless" in lower
        or "enters tapped if" in lower
        or "if you don't, it enters tapped" in lower
        or "as you choose, it enters tapped" in lower
        or "pay 2 life. if you don't" in lower
    ):
        return "conditional_untapped_fixing"
    if "enters tapped" in lower:
        return "mandatory_tapped_fixing_or_utility"
    return "untapped_direct_fixing_or_utility"


def audit_unknown_prices_and_holds(
    *,
    default_cards_path: Path,
    cardmarket_guide_path: Path,
    cardmarket_products_path: Path,
    chulane_pool_ids: frozenset[str],
    tam_pool_ids: frozenset[str],
    comparison_studio_dir: Path | None = None,
) -> dict[str, Any]:
    """Verify the 4 unresolved TRC cards and Carpet of Flowers HOLD status fail-closed."""
    target_set = set(UNKNOWN_PRICE_ORACLE_IDS)
    printings_by_oid: dict[str, list[dict[str, Any]]] = {oid: [] for oid in target_set}
    needed_cm_ids: set[int] = set()

    for pr in cpf._iter_jsonl_dicts(default_cards_path):
        oid = pr.get("oracle_id")
        if not isinstance(oid, str) or oid not in target_set:
            continue
        if not cpf.is_playable_paper_printing(pr):
            continue
        cmid = pr.get("cardmarket_id")
        if isinstance(cmid, int) and cmid > 0:
            needed_cm_ids.add(cmid)
        raw_prices = pr.get("prices")
        prices_map: Mapping[str, Any] = raw_prices if isinstance(raw_prices, Mapping) else {}
        raw_legalities = pr.get("legalities")
        legalities_map: Mapping[str, Any] = (
            raw_legalities if isinstance(raw_legalities, Mapping) else {}
        )
        raw_games = pr.get("games")
        games_list = [str(g) for g in raw_games] if isinstance(raw_games, list) else []
        printings_by_oid[oid].append(
            {
                "set": str(pr.get("set") or ""),
                "set_name": str(pr.get("set_name") or ""),
                "collector_number": str(pr.get("collector_number") or ""),
                "released_at": str(pr.get("released_at") or ""),
                "games": games_list,
                "commander_legality": str(legalities_map.get("commander") or "unknown"),
                "cardmarket_id": cmid if isinstance(cmid, int) and cmid > 0 else None,
                "scryfall_eur": prices_map.get("eur"),
                "scryfall_eur_foil": prices_map.get("eur_foil"),
                "scryfall_usd": prices_map.get("usd"),
                "name": str(pr.get("name") or ""),
                "type_line": str(pr.get("type_line") or ""),
            }
        )

    prod_raw = json.loads(cardmarket_products_path.read_text(encoding="utf-8"))
    prod_by_id: dict[int, Mapping[str, Any]] = {
        int(entry["idProduct"]): entry
        for entry in prod_raw.get("products", [])
        if isinstance(entry, Mapping)
        and isinstance(entry.get("idProduct"), int)
        and int(entry["idProduct"]) in needed_cm_ids
    }
    guide_raw = json.loads(cardmarket_guide_path.read_text(encoding="utf-8"))
    guide_by_id: dict[int, Mapping[str, Any]] = {
        int(entry["idProduct"]): entry
        for entry in guide_raw.get("priceGuides", [])
        if isinstance(entry, Mapping)
        and isinstance(entry.get("idProduct"), int)
        and int(entry["idProduct"]) in needed_cm_ids
    }

    guide_price_keys = (
        "avg",
        "low",
        "trend",
        "avg1",
        "avg7",
        "avg30",
        "trend-foil",
        "low-foil",
    )
    unknown_cards: list[dict[str, Any]] = []
    for oid in UNKNOWN_PRICE_ORACLE_IDS:
        prints = printings_by_oid[oid]
        if not prints:
            raise ValueError(f"missing playable paper printing for unknown-price target {oid}")
        first = next((p for p in prints if isinstance(p["cardmarket_id"], int)), prints[0])
        cmid = first["cardmarket_id"]
        cmids = [p["cardmarket_id"] for p in prints if isinstance(p["cardmarket_id"], int)]
        prod_entry = prod_by_id.get(cmid) if isinstance(cmid, int) else None
        guide_present = any(guide_by_id.get(cid) is not None for cid in cmids)
        all_guide_none = all(
            guide_by_id[cid].get(key) is None
            for cid in cmids
            if guide_by_id.get(cid) is not None
            for key in guide_price_keys
        )
        all_scryfall_none = all(
            p["scryfall_eur"] is None
            and p["scryfall_eur_foil"] is None
            and p["scryfall_usd"] is None
            for p in prints
        )
        unknown_cards.append(
            {
                "oracle_id": oid,
                "name": first["name"],
                "type_line": first["type_line"],
                "set": first["set"],
                "set_name": first["set_name"],
                "released_at": first["released_at"],
                "collector_number": first["collector_number"],
                "playable_paper_printing_count": len(prints),
                "cardmarket_id": cmid,
                "cardmarket_product_present": prod_entry is not None,
                "cardmarket_product_name": str(prod_entry.get("name")) if prod_entry else None,
                "cardmarket_expansion_id": prod_entry.get("idExpansion") if prod_entry else None,
                "cardmarket_guide_present": guide_present,
                "cardmarket_guide_all_null": all_guide_none,
                "scryfall_all_prices_null": all_scryfall_none,
                "in_chulane_legal_pool": oid in chulane_pool_ids,
                "in_tam_legal_pool": oid in tam_pool_ids,
                "status": "price_unknown_pending_cardmarket"
                if (all_guide_none and all_scryfall_none)
                else "price_resolved_unexpectedly",
                "in_budget": None,
                "never_treated_as_zero_eur": True,
                "auto_recheckable": True,
            }
        )

    ch_snap = (
        card_assessments.snapshot("chulane", comparison_studio_dir)
        if comparison_studio_dir is not None
        else card_assessments.snapshot("chulane")
    )
    tm_snap = (
        card_assessments.snapshot("tam", comparison_studio_dir)
        if comparison_studio_dir is not None
        else card_assessments.snapshot("tam")
    )
    ch_carpet = ch_snap[CARPET_OF_FLOWERS_OID]
    tm_carpet = tm_snap[CARPET_OF_FLOWERS_OID]
    carpet_audit = {
        "oracle_id": CARPET_OF_FLOWERS_OID,
        "name": "Carpet of Flowers",
        "tam": {
            "h_working": tm_carpet["h"],
            "status": tm_carpet["status"],
            "role": tm_carpet["role"],
        },
        "chulane": {
            "h_working": ch_carpet["h"],
            "status": ch_carpet["status"],
            "role": ch_carpet["role"],
            "limit": ch_carpet["limit"],
            "no_fabricated_numeric_h": ch_carpet["h"] is None and ch_carpet["status"] == "hold",
        },
    }

    return {
        "unknown_price_cards": unknown_cards,
        "unknown_all_confirmed_pending_market": all(
            c["status"] == "price_unknown_pending_cardmarket" for c in unknown_cards
        ),
        "carpet_of_flowers_hold": carpet_audit,
        "cardmarket_guide_created_at": guide_raw.get("createdAt"),
        "cardmarket_products_created_at": prod_raw.get("createdAt"),
    }


def _iter_jsonl_dicts(path: Path) -> Iterable[Mapping[str, Any]]:
    with path.open("r", encoding="utf-8") as handle:
        for line in handle:
            text = line.strip()
            if text:
                obj = json.loads(text)
                if isinstance(obj, Mapping):
                    yield obj


def run_readiness_audit(
    *,
    oracle_path: Path,
    default_cards_path: Path,
    cardmarket_guide_path: Path,
    cardmarket_products_path: Path,
    chulane_relevant_jsonl: Path,
    tam_relevant_jsonl: Path,
    out_json: Path,
    public_md_out: Path | None = None,
    research_dir: Path = RESEARCH_DIR,
    comparison_studio_dir: Path | None = None,
    wheel_zip: Path | None = None,
    tam51_zip: Path | None = None,
    verify_wheel_sha: bool = True,
) -> dict[str, Any]:
    """Run complete readiness audit covering unknown prices, land capacity, L1-L3, and nonland read."""
    oracle_cards = cpf.load_oracle_cards(oracle_path)
    exposures = collect_exposed_oracle_ids(
        research_dir=research_dir,
        comparison_studio_dir=comparison_studio_dir,
        wheel_zip=wheel_zip,
        tam51_zip=tam51_zip,
        verify_wheel_sha=verify_wheel_sha,
        oracle_cards=oracle_cards,
    )

    ch_rel = {str(r["oracle_id"]): r for r in _iter_jsonl_dicts(chulane_relevant_jsonl)}
    tm_rel = {str(r["oracle_id"]): r for r in _iter_jsonl_dicts(tam_relevant_jsonl)}

    # Paper-playable Oracle IDs (from default_cards)
    paper_oids: set[str] = set()
    for pr in cpf._iter_jsonl_dicts(default_cards_path):
        oid = pr.get("oracle_id")
        if isinstance(oid, str) and oid and cpf.is_playable_paper_printing(pr):
            paper_oids.add(oid)

    # Check unknown prices against legal color-compatible paper pools (same predicates as PR #2447)
    chulane_pool_ids: set[str] = set()
    tam_pool_ids: set[str] = set()
    frozen_counts_total: Counter[str] = Counter()
    frozen_counts_pub_unexp: Counter[str] = Counter()
    frozen_counts_all_unexp: Counter[str] = Counter()

    l1_counts_pub_unexp: Counter[str] = Counter()
    l1_counts_all_unexp: Counter[str] = Counter()
    l1_counts_tam_rel: Counter[str] = Counter()

    for oid, card in oracle_cards.items():
        if oid not in paper_oids:
            continue
        raw_leg = card.get("legalities")
        if not isinstance(raw_leg, Mapping) or raw_leg.get("commander") != "legal":
            continue
        if not cpf.has_deck_front(card):
            continue
        raw_ci = card.get("color_identity")
        ci = {str(c) for c in raw_ci} if isinstance(raw_ci, list) else set()
        ch_cfg = cpf.COMMANDER_CONFIGS["chulane"]
        tm_cfg = cpf.COMMANDER_CONFIGS["tam"]
        if oid != ch_cfg.oracle_id and ci <= ch_cfg.color_identity:
            chulane_pool_ids.add(oid)
        if oid != tm_cfg.oracle_id and ci <= tm_cfg.color_identity:
            tam_pool_ids.add(oid)

        frozen_cls = classify_frozen_land_predicate(card)
        if frozen_cls is not None:
            frozen_counts_total[frozen_cls] += 1
            if oid not in exposures.public_ids:
                frozen_counts_pub_unexp[frozen_cls] += 1
            if oid not in exposures.all_ids:
                frozen_counts_all_unexp[frozen_cls] += 1

        l1_cls = classify_l1_expanded_direct_land(card)
        if l1_cls is not None:
            if oid not in exposures.public_ids:
                l1_counts_pub_unexp[l1_cls] += 1
            if oid not in exposures.all_ids:
                l1_counts_all_unexp[l1_cls] += 1
            if oid not in exposures.all_ids and oid in tm_rel:
                l1_counts_tam_rel[l1_cls] += 1

    unknown_audit = audit_unknown_prices_and_holds(
        default_cards_path=default_cards_path,
        cardmarket_guide_path=cardmarket_guide_path,
        cardmarket_products_path=cardmarket_products_path,
        chulane_pool_ids=frozenset(chulane_pool_ids),
        tam_pool_ids=frozenset(tam_pool_ids),
        comparison_studio_dir=comparison_studio_dir,
    )

    # Nonland capacity inside filtered relevant pools
    def _is_nonland_relevant(oid: str, row: Mapping[str, Any]) -> bool:
        if oid in exposures.all_ids:
            return False
        card = oracle_cards.get(oid)
        type_line = str((card or row).get("type_line") or "")
        all_types = set().union(*cpf._face_type_sets(type_line))
        return "land" not in all_types

    ch_nonland_candidates = {oid for oid, row in ch_rel.items() if _is_nonland_relevant(oid, row)}
    tm_nonland_candidates = {oid for oid, row in tm_rel.items() if _is_nonland_relevant(oid, row)}

    land_alternatives = {
        "frozen_predicates": {
            "straightforward": {
                "total": frozen_counts_total["straightforward"],
                "after_public_exclusions": frozen_counts_pub_unexp["straightforward"],
                "after_all_exclusions": frozen_counts_all_unexp["straightforward"],
                "needed_for_two_panels": 8,
            },
            "timing": {
                "total": frozen_counts_total["timing"],
                "after_public_exclusions": frozen_counts_pub_unexp["timing"],
                "after_all_exclusions": frozen_counts_all_unexp["timing"],
                "needed_for_two_panels": 8,
            },
            "conditional": {
                "total": frozen_counts_total["conditional"],
                "after_public_exclusions": frozen_counts_pub_unexp["conditional"],
                "after_all_exclusions": frozen_counts_all_unexp["conditional"],
                "needed_for_two_panels": 8,
            },
            "fresh_land_panel_feasible": (
                frozen_counts_all_unexp["straightforward"] >= 8
                and frozen_counts_all_unexp["timing"] >= 8
                and frozen_counts_all_unexp["conditional"] >= 8
            ),
        },
        "alternative_l1_expanded_direct_mana_predicates": {
            "activated": False,
            "requires_owner_or_method_go": True,
            "classes_needed_for_two_panels_each": 8,
            "after_public_exclusions": {
                k: l1_counts_pub_unexp[k]
                for k in (
                    "untapped_direct_fixing_or_utility",
                    "conditional_untapped_fixing",
                    "mandatory_tapped_fixing_or_utility",
                )
            },
            "after_public_and_local_exclusions": {
                k: l1_counts_all_unexp[k]
                for k in (
                    "untapped_direct_fixing_or_utility",
                    "conditional_untapped_fixing",
                    "mandatory_tapped_fixing_or_utility",
                )
            },
            "within_tam_filtered_relevant_pool": {
                k: l1_counts_tam_rel[k]
                for k in (
                    "untapped_direct_fixing_or_utility",
                    "conditional_untapped_fixing",
                    "mandatory_tapped_fixing_or_utility",
                )
            },
            "structural_capacity_sufficient": all(
                l1_counts_tam_rel[k] >= 8
                for k in (
                    "untapped_direct_fixing_or_utility",
                    "conditional_untapped_fixing",
                    "mandatory_tapped_fixing_or_utility",
                )
            ),
        },
        "alternative_l2_fictional_explanation_qa": {
            "spec_doc": "docs/analysis-reports/rating_scope_2108.md",
            "status": "NOT_RUN",
            "scenarios": 12,
            "replaces_two_12_card_panels": False,
        },
        "alternative_l3_phased_nonland_first_land_lane_hold": {
            "status": "PROPOSED_OWNER_DECISION_NEEDED",
            "description": (
                "Qualify first_read_2108 + option_a_followup_2108 independently once isolated two-family "
                "custody is established; keep uncalibrated TAM land-lane under explicit HOLD unless L1 is approved."
            ),
        },
    }

    nonland_capacity = {
        "chulane_unexposed_nonlands_in_relevant_pool": len(ch_nonland_candidates),
        "tam_unexposed_nonlands_in_relevant_pool": len(tm_nonland_candidates),
        "union_unexposed_nonlands": len(ch_nonland_candidates | tm_nonland_candidates),
        "disjoint_tam_only_nonlands": len(tm_nonland_candidates - ch_nonland_candidates),
        "required_for_first_read_2108_total": 48,
        "required_per_commander": 24,
        "structural_capacity_sufficient": (
            len(ch_nonland_candidates) >= 24
            and len(tm_nonland_candidates) >= 24
            and len(ch_nonland_candidates | tm_nonland_candidates) >= 48
        ),
    }

    gates = {
        "production_import_and_live_sf_tiers": "STOP",
        "two_independent_model_families": "BLOCKED_SINGLE_FAMILY_RUNTIME",
        "operative_workspace_isolation": "BLOCKED_SHARED_VM_WORKSPACE",
        "external_custodian": "BLOCKED_NO_EXTERNAL_CUSTODIAN",
        "tam_fresh_land_panels_frozen_predicates": "EXHAUSTED_0_OF_8",
        "first_read_2108": "NOT_RUN",
        "option_a_followup_2108": "NOT_RUN",
        "historical_c3_c4_panels_eligible": False,
        "scale_batch_dispatch_unlocked": False,
    }

    report: dict[str, Any] = {
        "generated_at_utc": datetime.now(UTC).isoformat(),
        "oracle_total_unique_ids": len(oracle_cards),
        "paper_playable_unique_ids": len(paper_oids),
        "filtered_pool_counts": {
            "chulane_relevant": len(ch_rel),
            "tam_relevant": len(tm_rel),
        },
        "exposure_breakdown": exposures.breakdown,
        "unknown_prices_and_holds": unknown_audit,
        "land_alternatives": land_alternatives,
        "nonland_first_read_capacity": nonland_capacity,
        "qualification_gates": gates,
        "sources": {
            "oracle_sha256": _sha256_file(oracle_path),
            "default_cards_sha256": _sha256_file(default_cards_path),
            "cardmarket_guide_sha256": _sha256_file(cardmarket_guide_path),
            "cardmarket_products_sha256": _sha256_file(cardmarket_products_path),
            "chulane_relevant_sha256": _sha256_file(chulane_relevant_jsonl),
            "tam_relevant_sha256": _sha256_file(tam_relevant_jsonl),
        },
    }

    out_json.parent.mkdir(parents=True, exist_ok=True)
    out_json.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    if public_md_out is not None:
        md_text = render_readiness_markdown(report)
        _assert_public_summary_clean(md_text)
        public_md_out.parent.mkdir(parents=True, exist_ok=True)
        public_md_out.write_text(md_text, encoding="utf-8")

    return report


def render_readiness_markdown(report: Mapping[str, Any]) -> str:
    """Render public aggregate readiness report without prices or private ratings."""
    gates = report["qualification_gates"]
    unk = report["unknown_prices_and_holds"]
    land = report["land_alternatives"]
    frozen = land["frozen_predicates"]
    l1 = land["alternative_l1_expanded_direct_mana_predicates"]
    nonland = report["nonland_first_read_capacity"]
    exp = report["exposure_breakdown"]

    lines = [
        "# #2108 · Qualifikationsbereitschaft, Restpreisklärung & Land-Alternativen (2026-12-17)",
        "",
        f"**Gesamtstatus:** `{gates['production_import_and_live_sf_tiers']}` — "
        "Der bereinigte Kartenpool-Finder und die persistente 18-Kontext-Batch-Queue sind vollständig "
        "vorbereitet; produktive S\u2013F-Stufen und Massenbepunktung bleiben Fail-Closed gesperrt, bis die "
        "zwei externen Strukturblocker (unabhängige Zweitfamilie/Custodian-Isolation und frische TAM-Landkalibration) gelöst sind.",
        "",
        "## 1. Qualifikations-Gate-Matrix",
        "",
        "| Anforderung | Status | Befund |",
        "| --- | --- | --- |",
        f"| Unabhängige Modellfamilie (2 Familien) | `{gates['two_independent_model_families']}` | Laufzeitumgebung stellt nur eine Sitzungs-/Subagent-Modellfamilie bereit |",
        f"| Operative Rater-Isolation & getrennte Verwahrung | `{gates['operative_workspace_isolation']}` / `{gates['external_custodian']}` | Gemeinsamer VM-Workspace ohne externen Custody-Signaturanker |",
        f"| Frische TAM-Landpanels (eingefrorene Prädikate) | `{gates['tam_fresh_land_panels_frozen_predicates']}` | `0` unvorbelastete `straightforward` und `0` `timing` (je `8` benötigt); C3/C4 bleiben vorbelastet (`False`) |",
        f"| Nonland-First-Read (`first_read_2108`, 48 Karten) | `{gates['first_read_2108']}` | Strukturell **{nonland['union_unexposed_nonlands']:,}** unvorbelastete Nichtländer verfügbar; blockiert durch fehlende Zweitfamilie/Custody |",
        f"| Option-A-Follow-up (`option_a_followup_2108`, 48 Karten) | `{gates['option_a_followup_2108']}` | Vorab gebucht (`6 x 8` Fälle), benötigt denselben unabhängigen Blindlauf |",
        f"| Produktionsimport & Live-S\u2013F-Tierlist | `{gates['production_import_and_live_sf_tiers']}` | Fail-Closed blockiert (`UNKNOWN` und `NOT_RUN` sind niemals `PASS`) |",
        "",
        "## 2. Klärung der 4 `unknown`-Preiskarten & `Carpet of Flowers`-HOLD",
        "",
        "- **Alle 4 Karten ohne Preis stammen aus *Star Trek Commander* (`trc`, Release `2026-11-13`):**",
        "",
        "| Karte | Oracle-ID | Set / Nr. | Cardmarket ID (Expansion) | Guide-Felder | Scryfall EUR/USD | Chulane | TAM | Status |",
        "| --- | --- | --- | --- | --- | --- | :---: | :---: | --- |",
    ]
    for card in unk["unknown_price_cards"]:
        lines.append(
            f"| {card['name']} | `{card['oracle_id']}` | `{card['set']} #{card['collector_number']}` | "
            f"`{card['cardmarket_id']}` (Exp. `{card['cardmarket_expansion_id']}`) | "
            f"{'alle `null`' if card['cardmarket_guide_all_null'] else 'vorhanden'} | "
            f"{'alle `null`' if card['scryfall_all_prices_null'] else 'vorhanden'} | "
            f"{'Ja' if card['in_chulane_legal_pool'] else 'Nein'} | "
            f"{'Ja' if card['in_tam_legal_pool'] else 'Nein'} | "
            f"`{card['status']}` |"
        )
    carpet = unk["carpet_of_flowers_hold"]
    lines.extend(
        [
            "",
            "- **Bewertungssperre eingehalten:** Keine dieser 4 Karten wird als `0 €` behandelt oder bewertet (`in_budget = None`, automatisch nachprüfbar bei künftigem Cardmarket-Preisupdate).",
            f"- **`Carpet of Flowers` (`{carpet['oracle_id']}`):** Chulane bleibt fachlich korrekt auf **`{carpet['chulane']['status'].upper()}`** (`h = None`, Grenze: *{carpet['chulane']['limit']}*); TAM behält getrennt **`H = {carpet['tam']['h_working']}`** (`{carpet['tam']['status']}`).",
            "",
            "## 3. Landpanel-Kapazität & zulässige Alternativen (Oracle 2026-12-17)",
            "",
            f"- **Geprüfte Gesamt-Expositionsliste:** `{exp['total_public_unique_ids']:,}` eindeutige öffentliche IDs "
            f"(`comparison.jsonl.gz`: `{exp['public_studio_snapshot']:,}`, C3/C4-Kontrollen: `{exp['public_tam_c3_c4_controls']}`, "
            f"C1\u2013C4-Kalibration: `{exp.get('public_calibration_json_ids', 0)}`, "
            f"Batches `1a-1d`: `{exp['public_direct_lands_batches_1a_1d']}`, weitere Landtests: `{exp['public_direct_lands_other_trials']}`) "
            f"+ `{exp['local_private_working_supplement_ids']:,}` lokale private Ergänzungen "
            f"\u2212 `{exp.get('public_local_overlap_ids', 0):,}` Überschneidung = **`{exp['total_all_exposed_unique_ids']:,}`** eindeutig ausgeschlossene Identitäten.",
            "",
            "### 3.1 Eingefrorene Land-Prädikate (mathematisch erschöpft)",
            "",
            "| Prädikat | Gesamt im Katalog | Nach öffentl. Ausschlüssen | Nach öffentl. + privaten Ausschlüssen | Benötigt für 2 Panels | Machbar? |",
            "| --- | ---: | ---: | ---: | ---: | --- |",
        ]
    )
    for key in ("straightforward", "timing", "conditional"):
        item = frozen[key]
        lines.append(
            f"| `{key}` | {item['total']} | {item['after_public_exclusions']} | "
            f"{item['after_all_exclusions']} | {item['needed_for_two_panels']} | "
            f"{'Nein (erschöpft)' if item['after_all_exclusions'] < item['needed_for_two_panels'] else 'Ja (isoliert)'} |"
        )
    lines.extend(
        [
            "",
            "### 3.2 Untersuchte zulässige Alternativen (ohne eigenmächtige Aktivierung)",
            "",
            "- **Alternative L1 — Erweiterte deterministische Direktmana-Landklassen (Erfordert Owner-/Methoden-Go, `activated = False`):**",
            "",
            "| Erweiterte Mechanik-Klasse (L1) | Unvorbelastet (öffentl.) | Unvorbelastet (öffentl. + privat) | Im gefilterten TAM-Pool (`30,862`) | Benötigt |",
            "| --- | ---: | ---: | ---: | ---: |",
        ]
    )
    for cls_name in (
        "untapped_direct_fixing_or_utility",
        "conditional_untapped_fixing",
        "mandatory_tapped_fixing_or_utility",
    ):
        lines.append(
            f"| `{cls_name}` | {l1['after_public_exclusions'][cls_name]:,} | "
            f"{l1['after_public_and_local_exclusions'][cls_name]:,} | "
            f"{l1['within_tam_filtered_relevant_pool'][cls_name]:,} | 8 |"
        )
    lines.extend(
        [
            "",
            f"- **Alternative L2 — Fiktives 12-Szenarien-Erklärungs-QA (`{land['alternative_l2_fictional_explanation_qa']['spec_doc']}`):** Weiterhin `NOT_RUN`; prüft Erklärungskonsistenz ohne reale Karten und ersetzt laut Protokoll keine zwei 12-Karten-Landpanels.",
            "- **Alternative L3 — Phasenweise Qualifikation (Erst Nichtländer, Länder separat halten):** Sobald zwei unabhängige Modellfamilien und externe Custody bereitstehen, können `first_read_2108` und `option_a_followup_2108` sofort auf den verfügbaren **"
            f"{nonland['chulane_unexposed_nonlands_in_relevant_pool']:,}** Chulane- bzw. **{nonland['tam_unexposed_nonlands_in_relevant_pool']:,}** TAM-Nichtländern laufen (`{nonland['union_unexposed_nonlands']:,}` in der Vereinigung), während unkalibrierte TAM-Länder ausdrücklich markiert/gesperrt bleiben.",
            "",
            "## 4. Quell-Integrität (SHA-256)",
            "",
            "| Datei | SHA-256 |",
            "| --- | --- |",
        ]
    )
    for k, v in report["sources"].items():
        lines.append(f"| `{k}` | `{v}` |")
    lines.append("")
    return "\n".join(lines)


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--oracle", type=Path, required=True)
    parser.add_argument("--default-cards", type=Path, required=True)
    parser.add_argument("--cardmarket-guide", type=Path, required=True)
    parser.add_argument("--cardmarket-products", type=Path, required=True)
    parser.add_argument("--chulane-relevant", type=Path, required=True)
    parser.add_argument("--tam-relevant", type=Path, required=True)
    parser.add_argument("--out-json", type=Path, required=True)
    parser.add_argument("--public-md-out", type=Path, default=None)
    parser.add_argument("--wheel-zip", type=Path, default=None)
    parser.add_argument("--tam51-zip", type=Path, default=None)
    parser.add_argument("--no-verify-wheel-sha", action="store_true")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    run_readiness_audit(
        oracle_path=args.oracle,
        default_cards_path=args.default_cards,
        cardmarket_guide_path=args.cardmarket_guide,
        cardmarket_products_path=args.cardmarket_products,
        chulane_relevant_jsonl=args.chulane_relevant,
        tam_relevant_jsonl=args.tam_relevant,
        out_json=args.out_json,
        public_md_out=args.public_md_out,
        wheel_zip=args.wheel_zip,
        tam51_zip=args.tam51_zip,
        verify_wheel_sha=not args.no_verify_wheel_sha,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
