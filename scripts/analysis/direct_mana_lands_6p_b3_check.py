#!/usr/bin/env python3
"""Deterministic mechanics-fact builder and validator for the direct mana lands 6P/B3 pilot.

Refs #2108.
Scope:
- Direct mana lands for 6 players / Bracket 3 (6P/B3).
- Strictly separated datasets for TAM (Tam, the Possibility, WUBRG) and
  Chulane (Chulane, Teller of Tales, GWU).
- Mechanics facts and negative controls only; no numeric point scale is invented
  while the frozen 6P/B3 rubric is missing on main.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_FACTS_PATH = (
    REPO_ROOT
    / "data"
    / "research"
    / "direct_mana_lands_6p_b3_20261213"
    / "mechanics_facts.json"
)

ALLOWED_TAPPED_MODES = frozenset(
    {
        "UNTAPPED",
        "ALWAYS_TAPPED",
        "CONDITIONAL_UNTAPPED",
        "OPTIONAL_UNTAPPED_WITH_COST",
    }
)

ALLOWED_COLORS = frozenset({"W", "U", "B", "R", "G"})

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

MAIN_SOURCE_LOCK_SHA = "f0d563fe63b5252515d02609241a0941799fcba4"
RUBRIC_STATUS = "HOLD_MISSING_FROZEN_RUBRIC"


def compute_direct_immediate_colored_fixer(mechanics: dict[str, Any]) -> bool:
    """Return True iff the land provides immediate standalone colored mana on entry."""
    immediate_colors = mechanics.get("immediate_colors_on_entry", [])
    enters_tapped_mode = mechanics.get("enters_tapped_mode")
    works_standalone_colored = bool(mechanics.get("works_standalone_for_colored_mana"))
    searches_to_hand = bool(mechanics.get("searches_to_hand_not_battlefield"))
    if not immediate_colors:
        return False
    if not works_standalone_colored:
        return False
    if searches_to_hand:
        return False
    if enters_tapped_mode == "ALWAYS_TAPPED":
        return False
    return True


def _check_no_forbidden_keys(obj: Any, path: str = "") -> list[str]:
    errors: list[str] = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            full = f"{path}.{k}" if path else k
            if k.lower() in FORBIDDEN_BLINDNESS_KEYS:
                errors.append(f"Forbidden blindness/rubric key present: {full}")
            errors.extend(_check_no_forbidden_keys(v, full))
    elif isinstance(obj, list):
        for idx, item in enumerate(obj):
            errors.extend(_check_no_forbidden_keys(item, f"{path}[{idx}]"))
    return errors


def validate_mechanics_dataset(data: dict[str, Any]) -> list[str]:
    """Validate structural, rules, blindness, and negative-control invariants."""
    errors: list[str] = []

    if data.get("main_source_lock_sha") != MAIN_SOURCE_LOCK_SHA:
        errors.append("main_source_lock_sha mismatch")
    if data.get("rubric_status") != RUBRIC_STATUS:
        errors.append("rubric_status must remain HOLD_MISSING_FROZEN_RUBRIC")

    table_ctx = data.get("table_context", {})
    if table_ctx.get("players") != 6 or table_ctx.get("bracket") != 3:
        errors.append("table_context must be players=6, bracket=3")
    if table_ctx.get("transferable_to_other_tables") is not False:
        errors.append("table_context.transferable_to_other_tables must be False")

    errors.extend(_check_no_forbidden_keys(data))

    neg = data.get("negative_controls", [])
    tam = data.get("tam_fresh_cases", [])
    chu = data.get("chulane_fresh_cases", [])

    if len(neg) < 8:
        errors.append(f"Expected at least 8 negative controls, got {len(neg)}")
    if len(tam) != 12:
        errors.append(f"Expected exactly 12 TAM fresh cases, got {len(tam)}")
    if len(chu) != 12:
        errors.append(f"Expected exactly 12 Chulane fresh cases, got {len(chu)}")

    seen_ids: set[str] = set()
    for section_name, rows, expected_deck in [
        ("negative_controls", neg, "SHARED_NEGATIVE_CONTROL"),
        ("tam_fresh_cases", tam, "TAM"),
        ("chulane_fresh_cases", chu, "CHULANE"),
    ]:
        for row in rows:
            cid = row.get("candidate_id", "<missing>")
            if cid in seen_ids:
                errors.append(f"Duplicate candidate_id: {cid}")
            seen_ids.add(cid)

            if row.get("deck") != expected_deck:
                errors.append(f"{cid}: expected deck={expected_deck}, got {row.get('deck')}")
            if row.get("role") != "direct_mana_land":
                errors.append(f"{cid}: role must be direct_mana_land")
            if row.get("rating_status") != RUBRIC_STATUS:
                errors.append(f"{cid}: rating_status must be {RUBRIC_STATUS}")
            if row.get("commander_legality") != "legal":
                errors.append(f"{cid}: commander_legality must be legal")
            if not row.get("oracle_id"):
                errors.append(f"{cid}: missing oracle_id")
            if not row.get("oracle_text"):
                errors.append(f"{cid}: missing oracle_text")

            if expected_deck == "CHULANE":
                ci = set(row.get("color_identity", []))
                if not ci.issubset({"G", "W", "U"}):
                    errors.append(f"{cid}: color_identity {ci} not legal in Chulane (GWU)")
            if expected_deck == "TAM":
                ci = set(row.get("color_identity", []))
                if not ci.issubset(ALLOWED_COLORS):
                    errors.append(f"{cid}: invalid color_identity {ci}")

            mech = row.get("mechanics", {})
            mode = mech.get("enters_tapped_mode")
            if mode not in ALLOWED_TAPPED_MODES:
                errors.append(f"{cid}: invalid enters_tapped_mode {mode}")

            for color_field in ("immediate_colors_on_entry", "delayed_or_conditional_colors"):
                vals = mech.get(color_field, [])
                if not set(vals).issubset(ALLOWED_COLORS):
                    errors.append(f"{cid}: invalid colors in {color_field}: {vals}")

            expected_fixer = compute_direct_immediate_colored_fixer(mech)
            if mech.get("direct_immediate_colored_fixer") != expected_fixer:
                errors.append(
                    f"{cid}: direct_immediate_colored_fixer={mech.get('direct_immediate_colored_fixer')} "
                    f"!= computed {expected_fixer}"
                )

            if section_name == "negative_controls":
                if not row.get("negative_control_category"):
                    errors.append(f"{cid}: missing negative_control_category")
                if mech.get("direct_immediate_colored_fixer") is not False:
                    errors.append(
                        f"{cid}: negative control must fail direct_immediate_colored_fixer predicate"
                    )

    # Check required negative-control categories are all covered
    neg_cats = {r.get("negative_control_category") for r in neg}
    required_prefixes = (
        "RIGHT_COLOR_TOO_LATE",
        "COLORLESS_INSTEAD_OF_MISSING_COLOR",
        "SEARCH_TO_HAND_NOT_BATTLEFIELD_MANA",
        "NON_STANDALONE",
    )
    for prefix in required_prefixes:
        if not any(cat and cat.startswith(prefix) for cat in neg_cats):
            errors.append(f"Missing negative control category with prefix {prefix}")

    return errors


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build_neutral_blind_packet(data: dict[str, Any], deck: str) -> dict[str, Any]:
    """Build a strictly neutral blind packet for a single deck (TAM or CHULANE).

    Contains ONLY card identity, evaluated face, type line, exact Oracle text,
    commander deck plan, and 6P/B3 table context. Zero ownership, price, usage,
    guide picks, simulations, or prior ratings.
    """
    if deck == "TAM":
        rows = data["tam_fresh_cases"]
        commander = data["commanders"]["TAM"]
    elif deck == "CHULANE":
        rows = data["chulane_fresh_cases"]
        commander = data["commanders"]["CHULANE"]
    else:
        raise ValueError(f"Unsupported deck: {deck}")

    cards_out = []
    for row in rows:
        cards_out.append(
            {
                "candidate_id": row["candidate_id"],
                "card_name": row["card_name"],
                "evaluated_face": row["evaluated_face"],
                "oracle_id": row["oracle_id"],
                "layout": row["layout"],
                "type_line": row["type_line"],
                "color_identity": row["color_identity"],
                "commander_legality": row["commander_legality"],
                "oracle_text": row["oracle_text"],
                "front_face_summary": row.get("front_face_summary"),
            }
        )

    return {
        "schema_version": "direct-mana-lands-blind-packet-1.0.0",
        "deck": deck,
        "table_context": data["table_context"],
        "rubric_status": data["rubric_status"],
        "commander": commander,
        "role": "direct_mana_land",
        "candidate_count": len(cards_out),
        "candidates": cards_out,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate direct mana lands 6P/B3 mechanics facts.")
    parser.add_argument(
        "--facts",
        type=Path,
        default=DEFAULT_FACTS_PATH,
        help="Path to mechanics_facts.json",
    )
    parser.add_argument(
        "--export-blind-dir",
        type=Path,
        default=None,
        help="Optional directory outside repo to export neutral blind packets (TAM & CHULANE).",
    )
    args = parser.parse_args()

    data = json.loads(args.facts.read_text(encoding="utf-8"))
    errors = validate_mechanics_dataset(data)
    if errors:
        for err in errors:
            print(f"ERROR: {err}")
        return 1

    print(
        json.dumps(
            {
                "status": "PASS",
                "facts_file": str(args.facts),
                "sha256": sha256_file(args.facts),
                "counts": {
                    "negative_controls": len(data["negative_controls"]),
                    "tam_fresh_cases": len(data["tam_fresh_cases"]),
                    "chulane_fresh_cases": len(data["chulane_fresh_cases"]),
                },
                "rubric_status": data["rubric_status"],
            },
            indent=2,
        )
    )

    if args.export_blind_dir is not None:
        args.export_blind_dir.mkdir(parents=True, exist_ok=True)
        for deck in ("TAM", "CHULANE"):
            pkt = build_neutral_blind_packet(data, deck)
            out_path = args.export_blind_dir / f"blind_packet_{deck.lower()}.json"
            out_path.write_text(json.dumps(pkt, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
            print(f"Exported {deck} blind packet: {out_path} (sha256={sha256_file(out_path)})")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
