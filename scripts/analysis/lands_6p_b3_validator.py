#!/usr/bin/env python3
"""Hardened schema, rules-source, role-separation, and deduplication validator
for 6-player / Bracket 3 (6P/B3) land mechanics datasets.

Refs #2108.
Scope:
- Validates both the pilot v1 dataset (`mechanics_facts.json`) and batch v2
  datasets (`direct_mana_lands_batch_*.json`, `conditional_fetch_mdfc_lands.json`).
- Enforces strict exact Python types (rejecting int-as-bool), UUID/ISO-8601
  formats, blindness/rubric-hold invariants, local catalog cross-checks
  (`pilot_card_knowledge.json` and `xmage_card_facts.json`), MDFC land-face
  checks, produced-mana consistency, role separation, and cross-file
  deduplication.
"""

from __future__ import annotations

import argparse
from collections import Counter
from dataclasses import dataclass
import json
from pathlib import Path
import re
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_RESEARCH_DIR = (
    REPO_ROOT / "data" / "research" / "direct_mana_lands_6p_b3_20261213"
)
DEFAULT_PILOT_KNOWLEDGE_PATH = (
    REPO_ROOT / "data" / "cards" / "pilot_card_knowledge.json"
)
DEFAULT_XMAGE_FACTS_PATH = REPO_ROOT / "data" / "cards" / "xmage_card_facts.json"

PILOT_SCHEMA_VERSION = "direct-mana-lands-mechanics-1.0.0"
BATCH_SCHEMA_VERSION = "lands-6p-b3-batch-2.0.0"
MAIN_SOURCE_LOCK_SHA = "f0d563fe63b5252515d02609241a0941799fcba4"
RUBRIC_STATUS = "HOLD_MISSING_FROZEN_RUBRIC"
TRACKING_ISSUE = "#2108"

ALLOWED_ROLES = frozenset(
    {
        "direct_mana_land",
        "fetch_land",
        "conditional_mana_land",
        "mdfc_land_face",
    }
)
ALLOWED_BATCH_DECKS = frozenset({"TAM", "CHULANE"})
ALLOWED_LAYOUTS = frozenset({"normal", "modal_dfc", "transform", "meld"})
ALLOWED_COLORS = frozenset({"W", "U", "B", "R", "G"})
CHULANE_COLORS = frozenset({"G", "W", "U"})
ALLOWED_PRODUCED_MANA = frozenset({"W", "U", "B", "R", "G", "C"})
ALLOWED_TAPPED_MODES = frozenset(
    {
        "UNTAPPED",
        "ALWAYS_TAPPED",
        "CONDITIONAL_UNTAPPED",
        "OPTIONAL_UNTAPPED_WITH_COST",
    }
)

FORBIDDEN_BLINDNESS_KEYS = frozenset(
    {
        "owned",
        "ownership",
        "collection_status",
        "price",
        "price_eur",
        "price_usd",
        "edhrec_inclusion",
        "usage_rate",
        "playgroup_usage",
        "guide_pick",
        "simulation_winrate",
        "prior_rating",
        "numeric_score",
        "point_score",
        "tier",
    }
)

REQUIRED_NEGATIVE_CONTROL_PREFIXES = (
    "RIGHT_COLOR_TOO_LATE",
    "COLORLESS_INSTEAD_OF_MISSING_COLOR",
    "SEARCH_TO_HAND_NOT_BATTLEFIELD_MANA",
    "NON_STANDALONE",
)

UUID_RE = re.compile(
    r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$"
)
ISO8601_UTC_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")

_MANA_CLAIM_EXEMPT_PHRASES = (
    "any color",
    "color of a land",
    "commander's color identity",
    "search your library",
    "any type that a land",
)

_DIRECT_MANA_PRODUCER_MARKERS = (
    "add {",
    "add one mana",
    "add two mana",
    "add three mana",
    "add five mana",
    "add an amount of",
)


@dataclass(frozen=True)
class CatalogIndex:
    """In-memory index of local canonical card catalogs."""

    pilot_cards: dict[str, dict[str, Any]]
    xmage_cards: dict[str, dict[str, Any]]
    xmage_aliases: dict[str, str]


_DEFAULT_CATALOG_CACHE: CatalogIndex | None = None


def load_local_catalogs(
    pilot_knowledge_path: Path = DEFAULT_PILOT_KNOWLEDGE_PATH,
    xmage_facts_path: Path = DEFAULT_XMAGE_FACTS_PATH,
) -> CatalogIndex:
    """Load local pilot_card_knowledge.json and xmage_card_facts.json catalogs."""
    global _DEFAULT_CATALOG_CACHE
    use_cache = (
        pilot_knowledge_path == DEFAULT_PILOT_KNOWLEDGE_PATH
        and xmage_facts_path == DEFAULT_XMAGE_FACTS_PATH
    )
    if use_cache and _DEFAULT_CATALOG_CACHE is not None:
        return _DEFAULT_CATALOG_CACHE

    pilot_raw = json.loads(pilot_knowledge_path.read_text(encoding="utf-8"))
    xmage_raw = json.loads(xmage_facts_path.read_text(encoding="utf-8"))
    index = CatalogIndex(
        pilot_cards=pilot_raw.get("cards", {}),
        xmage_cards=xmage_raw.get("cards", {}),
        xmage_aliases=xmage_raw.get("aliases", {}),
    )
    if use_cache:
        _DEFAULT_CATALOG_CACHE = index
    return index


def _is_strict_bool(value: Any) -> bool:
    return type(value) is bool


def _is_strict_int(value: Any) -> bool:
    return type(value) is int


def _is_nonempty_str(value: Any) -> bool:
    return type(value) is str and len(value.strip()) > 0


def _validate_color_list(value: Any, field_name: str, cid: str) -> list[str]:
    errors: list[str] = []
    if type(value) is not list:
        errors.append(
            f"{cid}: {field_name} must be a list of color strings, got {type(value).__name__}"
        )
        return errors
    seen: set[str] = set()
    for item in value:
        if type(item) is not str or item not in ALLOWED_COLORS:
            errors.append(f"{cid}: invalid color entry {item!r} in {field_name}")
        elif item in seen:
            errors.append(f"{cid}: duplicate color {item!r} in {field_name}")
        else:
            seen.add(item)
    return errors


def _validate_str_list(value: Any, field_name: str, cid: str) -> list[str]:
    errors: list[str] = []
    if type(value) is not list:
        errors.append(
            f"{cid}: {field_name} must be a list of strings, got {type(value).__name__}"
        )
        return errors
    for idx, item in enumerate(value):
        if not _is_nonempty_str(item):
            errors.append(
                f"{cid}: {field_name}[{idx}] must be a non-empty string, got {item!r}"
            )
    return errors


def check_no_forbidden_keys(obj: Any, path: str = "") -> list[str]:
    """Recursively reject forbidden blindness, price, ownership, or score keys."""
    errors: list[str] = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            full = f"{path}.{k}" if path else str(k)
            if isinstance(k, str) and k.lower() in FORBIDDEN_BLINDNESS_KEYS:
                errors.append(f"Forbidden blindness/rubric key present: {full}")
            errors.extend(check_no_forbidden_keys(v, full))
    elif isinstance(obj, list):
        for idx, item in enumerate(obj):
            errors.extend(check_no_forbidden_keys(item, f"{path}[{idx}]"))
    return errors


def compute_direct_immediate_colored_fixer(mechanics: dict[str, Any]) -> bool:
    """Return True iff the land provides immediate standalone colored mana on entry."""
    immediate_colors = mechanics.get("immediate_colors_on_entry", [])
    enters_tapped_mode = mechanics.get("enters_tapped_mode")
    works_standalone_colored = mechanics.get("works_standalone_for_colored_mana") is True
    searches_to_hand = mechanics.get("searches_to_hand_not_battlefield") is True
    if not immediate_colors:
        return False
    if not works_standalone_colored:
        return False
    if searches_to_hand:
        return False
    if enters_tapped_mode == "ALWAYS_TAPPED":
        return False
    return True


def _validate_common_header(
    data: dict[str, Any],
    *,
    expected_schema_version: str,
) -> list[str]:
    errors: list[str] = []
    if data.get("schema_version") != expected_schema_version:
        errors.append(
            f"schema_version must be {expected_schema_version!r}, got {data.get('schema_version')!r}"
        )
    gen_date = data.get("generated_date")
    if type(gen_date) is not str or not DATE_RE.match(gen_date):
        errors.append(f"generated_date must match YYYY-MM-DD, got {gen_date!r}")
    if data.get("tracking_issue") != TRACKING_ISSUE:
        errors.append(
            f"tracking_issue must be {TRACKING_ISSUE!r}, got {data.get('tracking_issue')!r}"
        )
    if data.get("main_source_lock_sha") != MAIN_SOURCE_LOCK_SHA:
        errors.append("main_source_lock_sha mismatch")
    if data.get("rubric_status") != RUBRIC_STATUS:
        errors.append(f"rubric_status must remain {RUBRIC_STATUS}")

    table_ctx = data.get("table_context")
    if type(table_ctx) is not dict:
        errors.append("table_context must be a dict")
    else:
        players = table_ctx.get("players")
        bracket = table_ctx.get("bracket")
        transferable = table_ctx.get("transferable_to_other_tables")
        if not (_is_strict_int(players) and players == 6):
            errors.append(f"table_context.players must be int 6, got {players!r}")
        if not (_is_strict_int(bracket) and bracket == 3):
            errors.append(f"table_context.bracket must be int 3, got {bracket!r}")
        if not (_is_strict_bool(transferable) and transferable is False):
            errors.append(
                f"table_context.transferable_to_other_tables must be strict bool False, got {transferable!r}"
            )
    return errors


def validate_entry(
    row: Any,
    catalog: CatalogIndex,
    *,
    is_batch: bool,
    expected_deck: str | None = None,
    allowed_roles: set[str] | frozenset[str] = ALLOWED_ROLES,
) -> list[str]:
    """Validate a single candidate entry against strict types, local catalogs, and role rules."""
    errors: list[str] = []
    if type(row) is not dict:
        return [f"Entry must be a dict, got {type(row).__name__}"]

    raw_cid = row.get("candidate_id")
    cid = raw_cid if _is_nonempty_str(raw_cid) else "<missing_candidate_id>"
    if not _is_nonempty_str(raw_cid):
        errors.append(f"{cid}: candidate_id must be a non-empty string")

    deck = row.get("deck")
    if expected_deck is not None:
        if deck != expected_deck:
            errors.append(f"{cid}: expected deck={expected_deck!r}, got {deck!r}")
    else:
        if type(deck) is not str or deck not in ALLOWED_BATCH_DECKS:
            errors.append(f"{cid}: deck must be one of {sorted(ALLOWED_BATCH_DECKS)}, got {deck!r}")

    role = row.get("role")
    if not is_batch:
        if role != "direct_mana_land":
            errors.append(f"{cid}: pilot role must be 'direct_mana_land', got {role!r}")
    else:
        if type(role) is not str or role not in allowed_roles:
            errors.append(
                f"{cid}: role {role!r} not in allowed_roles {sorted(allowed_roles)}"
            )

    card_name = row.get("card_name")
    if not _is_nonempty_str(card_name):
        errors.append(f"{cid}: card_name must be a non-empty string")

    evaluated_face = row.get("evaluated_face")
    if not _is_nonempty_str(evaluated_face):
        errors.append(f"{cid}: evaluated_face must be a non-empty string")

    oracle_id = row.get("oracle_id")
    if type(oracle_id) is not str or not UUID_RE.match(oracle_id):
        errors.append(f"{cid}: oracle_id must be a canonical lowercase UUID, got {oracle_id!r}")

    layout = row.get("layout")
    if type(layout) is not str or layout not in ALLOWED_LAYOUTS:
        errors.append(f"{cid}: invalid layout {layout!r}")

    type_line = row.get("type_line")
    if not _is_nonempty_str(type_line):
        errors.append(f"{cid}: type_line must be a non-empty string")
    elif "Land" not in type_line:
        errors.append(f"{cid}: type_line must contain 'Land', got {type_line!r}")

    color_identity = row.get("color_identity")
    ci_errors = _validate_color_list(color_identity, "color_identity", cid)
    errors.extend(ci_errors)

    if row.get("commander_legality") != "legal":
        errors.append(
            f"{cid}: commander_legality must be 'legal', got {row.get('commander_legality')!r}"
        )

    oracle_text = row.get("oracle_text")
    if not _is_nonempty_str(oracle_text):
        errors.append(f"{cid}: oracle_text must be a non-empty string")

    retrieved_at = row.get("scryfall_retrieved_at")
    if type(retrieved_at) is not str or not ISO8601_UTC_RE.match(retrieved_at):
        errors.append(
            f"{cid}: scryfall_retrieved_at must match ISO-8601 UTC YYYY-MM-DDTHH:MM:SSZ, got {retrieved_at!r}"
        )

    local_discrepancy = row.get("local_oracle_discrepancy")
    if not _is_strict_bool(local_discrepancy):
        errors.append(
            f"{cid}: local_oracle_discrepancy must be strict bool, got {type(local_discrepancy).__name__}"
        )

    if row.get("rating_status") != RUBRIC_STATUS:
        errors.append(
            f"{cid}: rating_status must be {RUBRIC_STATUS!r}, got {row.get('rating_status')!r}"
        )

    # Deck color-identity legality
    if not ci_errors and type(color_identity) is list:
        ci_set = set(color_identity)
        if deck == "CHULANE" and not ci_set.issubset(CHULANE_COLORS):
            errors.append(
                f"{cid}: color_identity {sorted(ci_set)} not legal in CHULANE (GWU)"
            )
        if deck == "TAM" and not ci_set.issubset(ALLOWED_COLORS):
            errors.append(
                f"{cid}: color_identity {sorted(ci_set)} not legal in TAM (WUBRG)"
            )

    # Mechanics validation
    mech = row.get("mechanics")
    mech_valid_for_predicate = False
    if type(mech) is not dict:
        errors.append(f"{cid}: mechanics must be a dict, got {type(mech).__name__}")
    else:
        required_color_fields = [
            "immediate_colors_on_entry",
            "delayed_or_conditional_colors",
        ]
        batch_color_fields = [
            "restricted_immediate_colors",
            "unrestricted_conditional_colors",
        ]
        for field in required_color_fields:
            if field not in mech:
                errors.append(f"{cid}: mechanics missing required field {field!r}")
            else:
                errors.extend(_validate_color_list(mech[field], f"mechanics.{field}", cid))

        for field in batch_color_fields:
            if field in mech:
                errors.extend(_validate_color_list(mech[field], f"mechanics.{field}", cid))
            elif is_batch:
                errors.append(
                    f"{cid}: batch v2 mechanics missing required field {field!r}"
                )

        strict_bool_fields = (
            "immediate_colorless_on_entry",
            "works_standalone_for_any_mana",
            "works_standalone_for_colored_mana",
            "searches_to_hand_not_battlefield",
            "direct_immediate_colored_fixer",
        )
        bools_ok = True
        for bfield in strict_bool_fields:
            if bfield not in mech:
                errors.append(f"{cid}: mechanics missing required bool field {bfield!r}")
                bools_ok = False
            elif not _is_strict_bool(mech[bfield]):
                errors.append(
                    f"{cid}: mechanics.{bfield} must be strict bool, got {type(mech[bfield]).__name__} ({mech[bfield]!r})"
                )
                bools_ok = False

        mode = mech.get("enters_tapped_mode")
        mode_ok = type(mode) is str and mode in ALLOWED_TAPPED_MODES
        if not mode_ok:
            errors.append(f"{cid}: invalid mechanics.enters_tapped_mode {mode!r}")

        if "enters_tapped_condition" not in mech:
            errors.append(f"{cid}: mechanics missing enters_tapped_condition")
        else:
            cond = mech["enters_tapped_condition"]
            if cond is not None and not _is_nonempty_str(cond):
                errors.append(
                    f"{cid}: mechanics.enters_tapped_condition must be non-empty str or None, got {cond!r}"
                )

        if "costs_and_prerequisites" not in mech:
            errors.append(f"{cid}: mechanics missing costs_and_prerequisites")
        else:
            errors.extend(
                _validate_str_list(
                    mech["costs_and_prerequisites"],
                    "mechanics.costs_and_prerequisites",
                    cid,
                )
            )

        if (
            bools_ok
            and mode_ok
            and type(mech.get("immediate_colors_on_entry")) is list
        ):
            mech_valid_for_predicate = True
            expected_fixer = compute_direct_immediate_colored_fixer(mech)
            if mech["direct_immediate_colored_fixer"] is not expected_fixer:
                errors.append(
                    f"{cid}: mechanics.direct_immediate_colored_fixer={mech['direct_immediate_colored_fixer']} "
                    f"!= computed {expected_fixer}"
                )

    # Local catalog cross-checks
    if _is_nonempty_str(card_name):
        local_pilot = catalog.pilot_cards.get(card_name)
        if local_pilot is None:
            errors.append(
                f"{cid}: card_name {card_name!r} not found in pilot_card_knowledge.json"
            )

        in_xmage = (
            card_name in catalog.xmage_cards
            or catalog.xmage_aliases.get(card_name) in catalog.xmage_cards
        )
        if not in_xmage:
            errors.append(
                f"{cid}: card_name {card_name!r} not found in xmage_card_facts.json (direct or alias)"
            )

        if local_pilot is not None:
            local_ci = set(local_pilot.get("color_identity", []))
            if not ci_errors and type(color_identity) is list:
                if set(color_identity) != local_ci:
                    errors.append(
                        f"{cid}: color_identity {sorted(set(color_identity))} != "
                        f"local pilot_card_knowledge.json {sorted(local_ci)}"
                    )

            local_type_line = local_pilot.get("type_line", "")
            local_oracle_text = local_pilot.get("oracle_text", "")

            if layout == "normal":
                if _is_nonempty_str(evaluated_face) and evaluated_face != card_name:
                    errors.append(
                        f"{cid}: single-faced card evaluated_face {evaluated_face!r} != card_name {card_name!r}"
                    )
                if _is_nonempty_str(type_line) and type_line != local_type_line:
                    errors.append(
                        f"{cid}: single-faced type_line {type_line!r} != local {local_type_line!r}"
                    )
                if _is_nonempty_str(oracle_text) and oracle_text != local_oracle_text:
                    errors.append(
                        f"{cid}: single-faced oracle_text does not match pilot_card_knowledge.json for {card_name!r}"
                    )
            elif layout == "modal_dfc":
                parts = card_name.split(" // ", 1) if " // " in card_name else [card_name]
                front_face_name = parts[0]
                back_face_name = parts[1] if len(parts) == 2 else None
                front_is_land = "Land" in local_type_line
                if not front_is_land:
                    if _is_nonempty_str(evaluated_face) and evaluated_face == front_face_name:
                        errors.append(
                            f"{cid}: MDFC evaluated_face {evaluated_face!r} must be the land face, not non-land front face"
                        )
                    elif (
                        back_face_name is not None
                        and _is_nonempty_str(evaluated_face)
                        and evaluated_face != back_face_name
                    ):
                        errors.append(
                            f"{cid}: MDFC evaluated_face {evaluated_face!r} must match land back face {back_face_name!r}"
                        )
                    if _is_nonempty_str(oracle_text) and oracle_text == local_oracle_text:
                        errors.append(
                            f"{cid}: MDFC oracle_text matches non-land front face in pilot_card_knowledge.json"
                        )
                    if _is_strict_bool(local_discrepancy) and local_discrepancy is False:
                        errors.append(
                            f"{cid}: local_oracle_discrepancy must be True when pilot_card_knowledge.json omits MDFC land back face"
                        )

            # Mana claim cross-check against produced_mana
            if (
                type(mech) is dict
                and _is_nonempty_str(oracle_text)
                and role != "fetch_land"
            ):
                produced_mana = local_pilot.get("produced_mana")
                if isinstance(produced_mana, list):
                    pm_set = set(produced_mana)
                    ot_lower = oracle_text.lower()
                    is_exempt = any(
                        phrase in ot_lower for phrase in _MANA_CLAIM_EXEMPT_PHRASES
                    )
                    if (
                        pm_set.issubset(ALLOWED_PRODUCED_MANA)
                        and pm_set != ALLOWED_PRODUCED_MANA
                        and not is_exempt
                    ):
                        for field in (
                            "immediate_colors_on_entry",
                            "delayed_or_conditional_colors",
                            "restricted_immediate_colors",
                            "unrestricted_conditional_colors",
                        ):
                            claimed = mech.get(field)
                            if isinstance(claimed, list):
                                extra = set(claimed) - pm_set
                                if extra:
                                    errors.append(
                                        f"{cid}: mechanics.{field} claims colors {sorted(extra)} "
                                        f"not in local produced_mana {sorted(pm_set)}"
                                    )

    # Role separation checks
    if _is_nonempty_str(oracle_text) and type(mech) is dict:
        ot_lower = oracle_text.lower()
        if role == "fetch_land":
            if mech.get("direct_immediate_colored_fixer") is not False:
                errors.append(
                    f"{cid}: fetch_land must have direct_immediate_colored_fixer=False"
                )
            if mech.get("immediate_colors_on_entry") != []:
                errors.append(
                    f"{cid}: fetch_land must have immediate_colors_on_entry=[]"
                )
            if "sacrifice" not in ot_lower and "search your library" not in ot_lower:
                errors.append(
                    f"{cid}: fetch_land oracle_text must mention sacrifice or search your library"
                )
        elif role == "mdfc_land_face":
            if layout != "modal_dfc":
                errors.append(
                    f"{cid}: mdfc_land_face must have layout='modal_dfc', got {layout!r}"
                )
            if not (_is_nonempty_str(card_name) and " // " in card_name):
                errors.append(
                    f"{cid}: mdfc_land_face card_name must contain ' // ', got {card_name!r}"
                )
        elif is_batch and role == "direct_mana_land":
            if layout == "modal_dfc":
                errors.append(
                    f"{cid}: MDFC land backs must use role='mdfc_land_face', not 'direct_mana_land'"
                )
            is_land_search = "search your library for a" in ot_lower and any(
                term in ot_lower
                for term in (
                    "land card",
                    "forest",
                    "island",
                    "plains",
                    "swamp",
                    "mountain",
                )
            )
            has_direct_mana_ability = any(
                marker in ot_lower for marker in _DIRECT_MANA_PRODUCER_MARKERS
            )
            if is_land_search and not has_direct_mana_ability:
                errors.append(
                    f"{cid}: fetch land must use role='fetch_land', not 'direct_mana_land'"
                )

    _ = mech_valid_for_predicate
    return errors


def validate_pilot_dataset(
    data: dict[str, Any],
    *,
    catalog: CatalogIndex | None = None,
) -> list[str]:
    """Validate the pilot v1 mechanics_facts.json dataset with hardened checks."""
    if type(data) is not dict:
        return [f"Pilot dataset must be a dict, got {type(data).__name__}"]
    cat = catalog or load_local_catalogs()
    errors: list[str] = []
    errors.extend(
        _validate_common_header(data, expected_schema_version=PILOT_SCHEMA_VERSION)
    )
    errors.extend(check_no_forbidden_keys(data))

    neg = data.get("negative_controls")
    tam = data.get("tam_fresh_cases")
    chu = data.get("chulane_fresh_cases")

    if type(neg) is not list:
        errors.append("negative_controls must be a list")
        neg = []
    elif len(neg) < 8:
        errors.append(f"Expected at least 8 negative controls, got {len(neg)}")

    if type(tam) is not list:
        errors.append("tam_fresh_cases must be a list")
        tam = []
    elif len(tam) != 12:
        errors.append(f"Expected exactly 12 TAM fresh cases, got {len(tam)}")

    if type(chu) is not list:
        errors.append("chulane_fresh_cases must be a list")
        chu = []
    elif len(chu) != 12:
        errors.append(f"Expected exactly 12 Chulane fresh cases, got {len(chu)}")

    seen_ids: set[str] = set()
    seen_tuples: set[tuple[str, str, str]] = set()
    for section_name, rows, expected_deck in (
        ("negative_controls", neg, "SHARED_NEGATIVE_CONTROL"),
        ("tam_fresh_cases", tam, "TAM"),
        ("chulane_fresh_cases", chu, "CHULANE"),
    ):
        for row in rows:
            errors.extend(
                validate_entry(
                    row,
                    cat,
                    is_batch=False,
                    expected_deck=expected_deck,
                    allowed_roles=frozenset({"direct_mana_land"}),
                )
            )
            if type(row) is not dict:
                continue
            cid = row.get("candidate_id")
            if _is_nonempty_str(cid):
                if cid in seen_ids:
                    errors.append(f"Duplicate candidate_id in pilot: {cid}")
                seen_ids.add(cid)
            oid = row.get("oracle_id")
            deck = row.get("deck")
            face = row.get("evaluated_face")
            if _is_nonempty_str(oid) and _is_nonempty_str(deck) and _is_nonempty_str(face):
                key = (oid, deck, face)
                if key in seen_tuples:
                    errors.append(
                        f"Duplicate (oracle_id, deck, evaluated_face) in pilot: {key}"
                    )
                seen_tuples.add(key)

            if section_name == "negative_controls":
                nc_cat = row.get("negative_control_category")
                if not _is_nonempty_str(nc_cat):
                    errors.append(f"{cid}: missing negative_control_category")
                mech = row.get("mechanics")
                if type(mech) is dict and mech.get("direct_immediate_colored_fixer") is not False:
                    errors.append(
                        f"{cid}: negative control must fail direct_immediate_colored_fixer predicate"
                    )

    neg_cats = {
        r.get("negative_control_category")
        for r in neg
        if isinstance(r, dict) and _is_nonempty_str(r.get("negative_control_category"))
    }
    for prefix in REQUIRED_NEGATIVE_CONTROL_PREFIXES:
        if not any(cat_name.startswith(prefix) for cat_name in neg_cats):
            errors.append(f"Missing negative control category with prefix {prefix}")

    return errors


def validate_batch_dataset(
    data: dict[str, Any],
    *,
    catalog: CatalogIndex | None = None,
) -> list[str]:
    """Validate a batch v2 dataset (`lands-6p-b3-batch-2.0.0`)."""
    if type(data) is not dict:
        return [f"Batch dataset must be a dict, got {type(data).__name__}"]
    cat = catalog or load_local_catalogs()
    errors: list[str] = []
    errors.extend(
        _validate_common_header(data, expected_schema_version=BATCH_SCHEMA_VERSION)
    )
    errors.extend(check_no_forbidden_keys(data))

    if not _is_nonempty_str(data.get("batch_id")):
        errors.append("batch_id must be a non-empty string")

    raw_allowed_roles = data.get("allowed_roles")
    allowed_roles: set[str] = set()
    if type(raw_allowed_roles) is not list or len(raw_allowed_roles) == 0:
        errors.append("allowed_roles must be a non-empty list")
    else:
        for role in raw_allowed_roles:
            if type(role) is not str or role not in ALLOWED_ROLES:
                errors.append(f"Invalid role in allowed_roles: {role!r}")
            elif role in allowed_roles:
                errors.append(f"Duplicate role in allowed_roles: {role!r}")
            else:
                allowed_roles.add(role)

    entries = data.get("entries")
    if type(entries) is not list or len(entries) == 0:
        errors.append("entries must be a non-empty list")
        return errors

    effective_roles = allowed_roles if allowed_roles else set(ALLOWED_ROLES)
    seen_ids: set[str] = set()
    seen_tuples: set[tuple[str, str, str]] = set()
    for row in entries:
        errors.extend(
            validate_entry(
                row,
                cat,
                is_batch=True,
                expected_deck=None,
                allowed_roles=effective_roles,
            )
        )
        if type(row) is not dict:
            continue
        cid = row.get("candidate_id")
        if _is_nonempty_str(cid):
            if cid in seen_ids:
                errors.append(f"Duplicate candidate_id in batch: {cid}")
            seen_ids.add(cid)
        oid = row.get("oracle_id")
        deck = row.get("deck")
        face = row.get("evaluated_face")
        if _is_nonempty_str(oid) and _is_nonempty_str(deck) and _is_nonempty_str(face):
            key = (oid, deck, face)
            if key in seen_tuples:
                errors.append(
                    f"Duplicate (oracle_id, deck, evaluated_face) in batch: {key}"
                )
            seen_tuples.add(key)

    return errors


def _iter_pilot_rows(data: dict[str, Any]) -> list[tuple[str, dict[str, Any]]]:
    rows: list[tuple[str, dict[str, Any]]] = []
    for section in ("negative_controls", "tam_fresh_cases", "chulane_fresh_cases"):
        section_rows = data.get(section, [])
        if isinstance(section_rows, list):
            for row in section_rows:
                if isinstance(row, dict):
                    rows.append((section, row))
    return rows


def validate_all_packages(
    pilot_path: Path | None,
    batch_paths: list[Path],
    *,
    catalog: CatalogIndex | None = None,
) -> dict[str, Any]:
    """Validate pilot + all batch files and enforce global cross-file deduplication."""
    cat = catalog or load_local_catalogs()

    all_errors: list[str] = []
    file_summaries: list[dict[str, Any]] = []
    total_by_deck: Counter[str] = Counter()
    total_by_role: Counter[str] = Counter()
    total_entries = 0

    global_candidate_ids: dict[str, str] = {}
    global_tuples: dict[tuple[str, str, str], str] = {}
    duplicate_candidate_ids: list[str] = []
    duplicate_tuples: list[dict[str, Any]] = []

    def _record_entry(
        row: dict[str, Any],
        source_label: str,
        *,
        check_tuple_dedup: bool,
    ) -> None:
        cid = row.get("candidate_id")
        if _is_nonempty_str(cid):
            if cid in global_candidate_ids:
                duplicate_candidate_ids.append(cid)
                all_errors.append(
                    f"Cross-file duplicate candidate_id {cid!r}: "
                    f"{global_candidate_ids[cid]} and {source_label}"
                )
            else:
                global_candidate_ids[cid] = source_label

        if check_tuple_dedup:
            oid = row.get("oracle_id")
            deck = row.get("deck")
            face = row.get("evaluated_face")
            if (
                _is_nonempty_str(oid)
                and _is_nonempty_str(deck)
                and _is_nonempty_str(face)
            ):
                key = (oid, deck, face)
                if key in global_tuples:
                    duplicate_tuples.append(
                        {
                            "oracle_id": oid,
                            "deck": deck,
                            "evaluated_face": face,
                            "first_seen": global_tuples[key],
                            "duplicate_in": source_label,
                        }
                    )
                    all_errors.append(
                        f"Cross-file duplicate (oracle_id, deck, evaluated_face) {key}: "
                        f"{global_tuples[key]} and {source_label}"
                    )
                else:
                    global_tuples[key] = source_label

    if pilot_path is not None:
        pilot_data = json.loads(pilot_path.read_text(encoding="utf-8"))
        pilot_errors = validate_pilot_dataset(pilot_data, catalog=cat)
        all_errors.extend(f"{pilot_path.name}: {e}" for e in pilot_errors)

        deck_counts: Counter[str] = Counter()
        role_counts: Counter[str] = Counter()
        pilot_rows = _iter_pilot_rows(pilot_data)
        for section, row in pilot_rows:
            deck = str(row.get("deck", "<missing>"))
            role = str(row.get("role", "<missing>"))
            deck_counts[deck] += 1
            role_counts[role] += 1
            total_by_deck[deck] += 1
            total_by_role[role] += 1
            total_entries += 1
            _record_entry(
                row,
                f"{pilot_path.name}:{section}",
                check_tuple_dedup=(section in ("tam_fresh_cases", "chulane_fresh_cases")),
            )

        file_summaries.append(
            {
                "file": str(pilot_path),
                "schema_version": pilot_data.get("schema_version"),
                "entry_count": len(pilot_rows),
                "counts_by_deck": dict(sorted(deck_counts.items())),
                "counts_by_role": dict(sorted(role_counts.items())),
                "status": "PASS" if not pilot_errors else "FAIL",
                "error_count": len(pilot_errors),
                "errors": pilot_errors,
            }
        )

    for bpath in batch_paths:
        batch_data = json.loads(bpath.read_text(encoding="utf-8"))
        batch_errors = validate_batch_dataset(batch_data, catalog=cat)
        all_errors.extend(f"{bpath.name}: {e}" for e in batch_errors)

        deck_counts = Counter()
        role_counts = Counter()
        entries = batch_data.get("entries", [])
        if isinstance(entries, list):
            for row in entries:
                if not isinstance(row, dict):
                    continue
                deck = str(row.get("deck", "<missing>"))
                role = str(row.get("role", "<missing>"))
                deck_counts[deck] += 1
                role_counts[role] += 1
                total_by_deck[deck] += 1
                total_by_role[role] += 1
                total_entries += 1
                _record_entry(row, bpath.name, check_tuple_dedup=True)

        file_summaries.append(
            {
                "file": str(bpath),
                "batch_id": batch_data.get("batch_id"),
                "schema_version": batch_data.get("schema_version"),
                "entry_count": len(entries) if isinstance(entries, list) else 0,
                "counts_by_deck": dict(sorted(deck_counts.items())),
                "counts_by_role": dict(sorted(role_counts.items())),
                "status": "PASS" if not batch_errors else "FAIL",
                "error_count": len(batch_errors),
                "errors": batch_errors,
            }
        )

    dedup_ok = len(duplicate_candidate_ids) == 0 and len(duplicate_tuples) == 0
    return {
        "status": "PASS" if not all_errors else "FAIL",
        "rubric_status": RUBRIC_STATUS,
        "files": file_summaries,
        "totals": {
            "file_count": len(file_summaries),
            "entry_count": total_entries,
            "counts_by_deck": dict(sorted(total_by_deck.items())),
            "counts_by_role": dict(sorted(total_by_role.items())),
        },
        "deduplication": {
            "status": "PASS" if dedup_ok else "FAIL",
            "unique_candidate_ids": len(global_candidate_ids),
            "unique_oracle_deck_face_tuples": len(global_tuples),
            "duplicate_candidate_ids": duplicate_candidate_ids,
            "duplicate_oracle_deck_face_tuples": duplicate_tuples,
        },
        "error_count": len(all_errors),
        "errors": all_errors,
    }


def discover_research_files(research_dir: Path) -> tuple[Path | None, list[Path]]:
    """Discover pilot mechanics_facts.json and all batch v2 files in research_dir."""
    pilot_path = research_dir / "mechanics_facts.json"
    pilot = pilot_path if pilot_path.is_file() else None
    batch_paths = sorted(research_dir.glob("direct_mana_lands_batch_*.json"))
    cond_path = research_dir / "conditional_fetch_mdfc_lands.json"
    if cond_path.is_file():
        batch_paths.append(cond_path)
    return pilot, batch_paths


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Hardened validator for 6P/B3 land mechanics pilot and batch packages."
    )
    parser.add_argument(
        "--research-dir",
        type=Path,
        default=DEFAULT_RESEARCH_DIR,
        help="Directory containing mechanics_facts.json and batch JSON files.",
    )
    args = parser.parse_args()

    pilot_path, batch_paths = discover_research_files(args.research_dir)
    if pilot_path is None and not batch_paths:
        print(
            json.dumps(
                {
                    "status": "FAIL",
                    "error": f"No pilot or batch files found in {args.research_dir}",
                },
                indent=2,
            )
        )
        return 1

    summary = validate_all_packages(pilot_path, batch_paths)
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    return 0 if summary["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
