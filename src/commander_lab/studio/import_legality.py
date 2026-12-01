"""Live deck import legality preview and fixable error rows (#1919).

Parses pasted decklists with explicit Commander / Partner / Companion fields,
resolves card facts from the Studio store, delegates construction/engine checks
to ``engine_check.check_rows``, and emits per-card fixable error rows without
creating a second Rules Engine.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Final

from . import engine_check
from .store import StudioStore

SCHEMA_IMPORT_PREVIEW: Final = "studio-import-legality-1"

_LINE_RE: Final = re.compile(r"^\s*(?:(?P<qty>\d+)\s*x?\s+)?(?P<name>.+?)\s*$")
_TAG_RE: Final = re.compile(r"^\s*(commander|partner|companion)\s*:\s*(.+?)\s*$", re.IGNORECASE)
_COLOR_ORDER: Final = ("W", "U", "B", "R", "G")


def _clean_colors(raw: object) -> set[str]:
    text = str(raw or "").upper()
    return {ch for ch in text if ch in _COLOR_ORDER}


def _format_colors(colors: set[str]) -> str:
    ordered = [c for c in _COLOR_ORDER if c in colors]
    return "".join(ordered) if ordered else "C"


def parse_import_text(
    text: str,
    *,
    commander: str | None = None,
    partner: str | None = None,
    companion: str | None = None,
) -> dict[str, object]:
    """Parse decklist text with explicit Commander, Partner, and Companion fields."""
    eff_commander = (commander or "").strip() or None
    eff_partner = (partner or "").strip() or None
    eff_companion = (companion or "").strip() or None
    mainboard: list[dict[str, object]] = []
    unresolved_lines: list[str] = []
    in_sideboard = False

    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or line.startswith("//"):
            continue
        low = line.lower()
        if low in {"deck", "mainboard", "main"}:
            in_sideboard = False
            continue
        if low in {"sideboard", "sideboard:"}:
            in_sideboard = True
            continue
        tag_match = _TAG_RE.match(line)
        if tag_match:
            role = tag_match.group(1).lower()
            name = tag_match.group(2).strip()
            if role == "commander" and eff_commander is None:
                eff_commander = name
            elif role == "partner" and eff_partner is None:
                eff_partner = name
            elif role == "companion" and eff_companion is None:
                eff_companion = name
            continue
        if line.upper().startswith("SB:"):
            line = line[3:].strip()
            in_sideboard = True
        match = _LINE_RE.match(line)
        if not match:
            unresolved_lines.append(raw_line)
            continue
        qty = int(match.group("qty") or 1)
        name = match.group("name").strip()
        if not name or qty <= 0:
            unresolved_lines.append(raw_line)
            continue
        if in_sideboard and eff_companion is None and qty == 1:
            # Keep sideboard lines in mainboard check unless explicitly tagged as companion.
            mainboard.append({"name": name, "quantity": qty, "zone": "main"})
        else:
            mainboard.append({"name": name, "quantity": qty, "zone": "main"})

    return {
        "commander": eff_commander,
        "partner": eff_partner,
        "companion": eff_companion,
        "mainboard": mainboard,
        "unresolved_lines": unresolved_lines,
    }


def _lookup_card(store: StudioStore, name: str) -> dict[str, object] | None:
    row = store.connection.execute(
        "SELECT card_id, oracle_name, engine_name, color_identity, mana_value, "
        "type_line, is_basic_land, commander_legal "
        "FROM card_fact WHERE LOWER(oracle_name) = LOWER(?) OR LOWER(engine_name) = LOWER(?) "
        "LIMIT 1",
        (name, name),
    ).fetchone()
    if row is None:
        return None
    return {
        "card_id": row["card_id"],
        "oracle_name": str(row["oracle_name"]),
        "engine_name": str(row["engine_name"] or row["oracle_name"]),
        "color_identity": str(row["color_identity"] or ""),
        "mana_value": row["mana_value"],
        "type_line": str(row["type_line"] or ""),
        "is_basic_land": bool(row["is_basic_land"]),
        "commander_legal": int(row["commander_legal"]) if row["commander_legal"] is not None else 1,
    }


def preview_import_legality(
    store: StudioStore,
    data_folder: str | Path,
    *,
    text: str = "",
    cards: Sequence[Mapping[str, object]] | None = None,
    commander: str | None = None,
    partner: str | None = None,
    companion: str | None = None,
) -> dict[str, object]:
    """Run live import preview with per-card fixable error rows and ``engine_check``."""
    parsed = parse_import_text(text, commander=commander, partner=partner, companion=companion)
    eff_commander = parsed["commander"]
    eff_partner = parsed["partner"]
    eff_companion = parsed["companion"]
    entries: list[dict[str, object]] = []
    if cards is not None:
        for item in cards:
            entries.append(
                {
                    "name": str(item.get("name") or item.get("oracle_name") or "").strip(),
                    "quantity": int(str(item.get("quantity") or 1)),
                    "zone": str(item.get("zone") or "main"),
                }
            )
    else:
        raw_mb = parsed["mainboard"]
        if isinstance(raw_mb, list):
            entries.extend(raw_mb)

    rows: list[dict[str, object]] = []
    fixable_rows: list[dict[str, object]] = []
    curve: dict[str, int] = {str(i): 0 for i in range(7)}
    curve["7+"] = 0

    def _add_card(name: str, qty: int, zone: str) -> dict[str, object] | None:
        fact = _lookup_card(store, name)
        if fact is None:
            fixable_rows.append(
                {
                    "card_name": name,
                    "error_class": "unknown_card",
                    "reason": f"{name}: Karte im Katalog nicht gefunden.",
                    "fix_action": "remove",
                }
            )
            return None
        rows.append(
            {
                "card_id": fact["card_id"],
                "oracle_name": fact["oracle_name"],
                "engine_name": fact["engine_name"],
                "color_identity": fact["color_identity"],
                "is_basic_land": fact["is_basic_land"],
                "quantity": qty,
                "zone": zone,
            }
        )
        mv = fact["mana_value"]
        if zone == "main" and isinstance(mv, (int, float)) and "Land" not in str(fact["type_line"]):
            bucket = "7+" if int(mv) >= 7 else str(max(0, int(mv)))
            curve[bucket] += qty
        return fact

    cmd_colors: set[str] = set()
    cmd_facts: list[dict[str, object]] = []
    if isinstance(eff_commander, str) and eff_commander:
        cf = _add_card(eff_commander, 1, "commander")
        if cf is not None:
            cmd_facts.append(cf)
            cmd_colors |= _clean_colors(cf["color_identity"])
            if cf["commander_legal"] == 0:
                fixable_rows.append(
                    {
                        "card_name": cf["oracle_name"],
                        "error_class": "ban_tier",
                        "ban_tier": "banned_as_commander",
                        "reason": f"{cf['oracle_name']}: als Commander nicht legal / gebannt.",
                        "fix_action": "replace_commander",
                    }
                )
    if isinstance(eff_partner, str) and eff_partner:
        pf = _add_card(eff_partner, 1, "commander")
        if pf is not None:
            cmd_facts.append(pf)
            cmd_colors |= _clean_colors(pf["color_identity"])
            if pf["commander_legal"] == 0:
                fixable_rows.append(
                    {
                        "card_name": pf["oracle_name"],
                        "error_class": "ban_tier",
                        "ban_tier": "banned_as_partner",
                        "reason": f"{pf['oracle_name']}: als Partner nicht legal / gebannt.",
                        "fix_action": "remove",
                    }
                )

    seen_counts: dict[str, int] = {}
    for entry in entries:
        cname = str(entry["name"])
        qty = int(str(entry["quantity"]))
        zone = str(entry.get("zone") or "main")
        fact = _add_card(cname, qty, zone)
        if fact is None:
            continue
        oname = str(fact["oracle_name"])
        seen_counts[oname] = seen_counts.get(oname, 0) + qty
        if not fact["is_basic_land"] and seen_counts[oname] > 1:
            fixable_rows.append(
                {
                    "card_name": oname,
                    "error_class": "duplicates",
                    "reason": f"{oname}: mehrfach enthalten ({seen_counts[oname]}x, Singleton-Regel).",
                    "fix_action": "remove",
                }
            )
        if fact["commander_legal"] == 0:
            fixable_rows.append(
                {
                    "card_name": oname,
                    "error_class": "ban_tier",
                    "ban_tier": "banned_everywhere",
                    "reason": f"{oname}: im Commander-Format gebannt / nicht legal.",
                    "fix_action": "remove",
                }
            )
        if cmd_facts:
            card_colors = _clean_colors(fact["color_identity"])
            offending = card_colors - cmd_colors
            if offending:
                off_str = _format_colors(offending)
                cmd_str = _format_colors(cmd_colors)
                fixable_rows.append(
                    {
                        "card_name": oname,
                        "error_class": "color_identity",
                        "offending_colors": off_str,
                        "reason": f"{oname}: Farbidentität {off_str} liegt außerhalb {cmd_str}.",
                        "fix_action": "remove",
                    }
                )

    expected_cards = 101 if eff_companion else 100
    total_cards = sum(int(str(r["quantity"])) for r in rows)
    if total_cards != expected_cards:
        fixable_rows.append(
            {
                "card_name": "",
                "error_class": "deck_size",
                "reason": f"Deckgröße {total_cards} statt exakt {expected_cards} Karten.",
                "fix_action": "adjust_size",
            }
        )

    eng = engine_check.check_rows(rows, data_folder)
    if fixable_rows:
        status = "FAIL"
        headline = f"{len(fixable_rows)} Legalitäts- oder Aufbau-Problem(e) gefunden"
    else:
        status = str(eng["status"])
        headline = str(eng["headline"])

    return {
        "schema": SCHEMA_IMPORT_PREVIEW,
        "status": status,
        "headline": headline,
        "commander": eff_commander,
        "partner": eff_partner,
        "companion": eff_companion,
        "total_cards": total_cards,
        "expected_cards": expected_cards,
        "mana_curve": curve,
        "fixable_rows": fixable_rows,
        "unresolved_lines": parsed["unresolved_lines"],
        "engine_check": eng,
    }
