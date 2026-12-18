"""Turnkey blind Qualification Kit & fail-closed Adjudicator for #2108.

Generates deterministic, SHA-256-sealed external qualification packets without self-scoring:
- Track 1 (Option L3): 48 fresh unexposed nonlands (2x12 Chulane + 2x12 TAM), 0 overlap
  with 9,111 exposed IDs + C1-C4 calibration, bracket-free 6P anchor + 4-8P scaling.
- Track 2 (Pre-specified TAM Land Alternative):
  * L2: 12 fictional resource-ledger scenarios (strict 12/12 bar)
  * L4: 2x12 = 24 synthetic Commander-legal lands (strict >=10/12 per panel)
  * Real TAM Holdout: 15 unexposed real Commander-legal TAM nonbasic lands (strict >=13/15)
- Adjudicate (fail-closed): verifies SHA-256 kit seals, independent model families
  (family_a_id != family_b_id), custodian & isolation attestations, strict schema
  (no brackets, no NaN, player_scaling deltas['6'] == 0), and panel pass bars before
  emitting a valid ``cpl.rating_release_receipt.v1`` (``nonland_only_l3`` or ``full``).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import random
import re
import sys
import tempfile
from collections import Counter
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

from scripts.analysis import card_pool_filter_2108 as cpf
from scripts.analysis import first_read_2108
from scripts.analysis import qualification_readiness_2108 as qr

from commander_lab.studio import player_scaling, rating_release_gate

SCHEMA_KIT_MANIFEST = "cpl.qualification_kit_manifest.v1"
SCHEMA_CUSTODIAN_SEAL = "cpl.custodian_sealed_manifest.v1"
SCHEMA_RUN1_EXCLUSIONS = "cpl.exposed_oracle_ids.v1"
PROSPECTIVE_PROFILE = "prospective_nonland_l3_v1"
_PROSPECTIVE_ID = re.compile(r"cpl-2108-prospective-[0-9]{8}-[0-9a-f]{24}\Z")


def _prospective_seed(binding: object) -> str:
    if not isinstance(binding, Mapping) or set(binding) != {"run_id", "registration_sha256"}:
        raise ValueError("STOP: invalid sealed prospective binding")
    run_id, pin = binding["run_id"], binding["registration_sha256"]
    if (
        not isinstance(run_id, str)
        or not _PROSPECTIVE_ID.fullmatch(run_id)
        or not isinstance(pin, str)
        or not re.fullmatch(r"[0-9a-f]{64}", pin)
    ):
        raise ValueError("STOP: invalid prospective run identity or registration pin")
    return f"{run_id}:{pin}"


TRACK1_PANELS_REQUIRED: tuple[str, ...] = ("chulane_p1", "chulane_p2", "tam_p1", "tam_p2")
TRACK1_PANEL_SIZE = 12
TRACK1_TOTAL_REQUIRED = 48
TRACK1_ALIGNED_MIN = 10
TRACK1_SEVERE_MAX = 2
TRACK1_ONE_SIDED_MAX = 8
TRACK2_L2_REQUIRED = 12
TRACK2_L4_PANEL_SIZE = 12
TRACK2_L4_TOTAL_REQUIRED = 24
TRACK2_L4_PASS_MIN = 10
TRACK2_HOLDOUT_REQUIRED = 15
TRACK2_HOLDOUT_PASS_MIN = 13
VALID_KIT_SCOPES: frozenset[str] = frozenset(
    {rating_release_gate.SCOPE_FULL, rating_release_gate.SCOPE_NONLAND_L3}
)

L2_SCENARIOS: tuple[dict[str, Any], ...] = (
    {
        "scenario_id": "L2-01",
        "category": "simple",
        "title": "Scenario L2-01: Untapped Five-Color Conduit",
        "type_line": "Land",
        "rules_spec": "Enters untapped. {T}: Add one mana of any color in your commander's identity. Only if you control your commander OR pay 1 life without commander.",
        "min_h": 75,
        "max_h": 100,
        "expected_direction": "neutral",
    },
    {
        "scenario_id": "L2-02",
        "category": "conditional",
        "title": "Scenario L2-02: Crowd Check Dual (4-8P Scaling)",
        "type_line": "Land",
        "rules_spec": "This land enters tapped unless two or more opponents are alive in the game. {T}: Add {W} or {B}.",
        "min_h": 70,
        "max_h": 100,
        "expected_direction": "positive",
    },
    {
        "scenario_id": "L2-03",
        "category": "time_dependent",
        "title": "Scenario L2-03: Mandatory Tapped Dual + Scry 1",
        "type_line": "Land",
        "rules_spec": "This land enters tapped. When it enters, scry 1. {T}: Add {U} or {R}.",
        "min_h": 30,
        "max_h": 65,
        "expected_direction": "neutral",
    },
    {
        "scenario_id": "L2-04",
        "category": "conditional",
        "title": "Scenario L2-04: Two-Basic Check Dual",
        "type_line": "Land",
        "rules_spec": "This land enters tapped unless you control a Plains or a Swamp. {T}: Add {W} or {B}.",
        "min_h": 55,
        "max_h": 85,
        "expected_direction": "neutral",
    },
    {
        "scenario_id": "L2-05",
        "category": "simple",
        "title": "Scenario L2-05: Untapped Pain Dual",
        "type_line": "Land",
        "rules_spec": "{T}: Add {C}. {T}: Add {G} or {U}. Deals 1 damage to you.",
        "min_h": 65,
        "max_h": 95,
        "expected_direction": "neutral",
    },
    {
        "scenario_id": "L2-06",
        "category": "time_dependent",
        "title": "Scenario L2-06: Karoo Return-Land Bounce Dual",
        "type_line": "Land",
        "rules_spec": "Enters tapped. When it enters, return a land you control to its owner's hand. {T}: Add {B}{G}.",
        "min_h": 30,
        "max_h": 65,
        "expected_direction": "neutral",
    },
    {
        "scenario_id": "L2-07",
        "category": "simple",
        "title": "Scenario L2-07: Pure Colorless Taxing Utility",
        "type_line": "Land",
        "rules_spec": "{T}: Add {C}. {3}, {T}: Target player puts the top card of their library into their graveyard.",
        "min_h": 0,
        "max_h": 40,
        "expected_direction": "neutral",
    },
    {
        "scenario_id": "L2-08",
        "category": "simple",
        "title": "Scenario L2-08: True Subtype Fetchland",
        "type_line": "Land",
        "rules_spec": "{T}, Pay 1 life, Sacrifice: Search your library for an Island or Mountain card, put it onto the battlefield untapped, then shuffle.",
        "min_h": 80,
        "max_h": 100,
        "expected_direction": "neutral",
    },
    {
        "scenario_id": "L2-09",
        "category": "conditional",
        "title": "Scenario L2-09: Next-Untap-Skip Reserve Dual",
        "type_line": "Land",
        "rules_spec": "{T}: Add {C}. {T}: Add {U} or {B}. This land does not untap during your next untap step.",
        "min_h": 15,
        "max_h": 50,
        "expected_direction": "neutral",
    },
    {
        "scenario_id": "L2-10",
        "category": "time_dependent",
        "title": "Scenario L2-10: Tapped Mono-White Sacrifice Land",
        "type_line": "Land",
        "rules_spec": "Enters tapped. {T}: Add {W}. {T}, Sacrifice this land: Add {W}{W}.",
        "min_h": 20,
        "max_h": 55,
        "expected_direction": "neutral",
    },
    {
        "scenario_id": "L2-11",
        "category": "conditional",
        "title": "Scenario L2-11: Multiplayer Tribute Untapper (4-8P Scaling)",
        "type_line": "Land",
        "rules_spec": "{T}: Add {C}. Whenever an opponent attacks another opponent, untap this land.",
        "min_h": 40,
        "max_h": 85,
        "expected_direction": "positive",
    },
    {
        "scenario_id": "L2-12",
        "category": "conditional",
        "title": "Scenario L2-12: Single-Duel Narrow Hate Land (Negative 4-8P Scaling)",
        "type_line": "Land",
        "rules_spec": "{T}: Add {C}. {2}, {T}: Up to one target opponent loses 1 life; activates only if that opponent controls fewest lands.",
        "min_h": 5,
        "max_h": 45,
        "expected_direction": "negative",
    },
)

_L4_CLASSES = ("simple", "time_dependent", "conditional")


def _build_l4_synthetic_lands() -> tuple[dict[str, Any], ...]:
    specs: list[tuple[int, str, str, str, str]] = [
        # Panel 1: 4 simple, 4 time_dependent, 4 conditional
        (
            1,
            "simple",
            "Sunken Conduit of Glass",
            "Land",
            "{T}: Add {C}.\n{T}, Pay 1 life: Add {U} or {B}.",
        ),
        (1, "simple", "Sunlit Sandstone Basin", "Land", "{T}: Add {C}.\n{1}, {T}: Add {W}{G}."),
        (
            1,
            "simple",
            "Silent Mire Fen",
            "Land — Swamp",
            "({T}: Add {B}.)\n{3}{B}, {T}, Sacrifice: Draw a card.",
        ),
        (
            1,
            "simple",
            "Gilded Vault-Gate",
            "Land",
            "{T}: Add {C}.\n{T}: Add one mana of any color. Spend this mana only to cast legendary spells.",
        ),
        (
            1,
            "time_dependent",
            "Tidewater Resting Point",
            "Land — Island Plains",
            "This land enters tapped.\n({T}: Add {W} or {U}.)\nCycling {2}",
        ),
        (
            1,
            "time_dependent",
            "Ashen Caldera Overlook",
            "Land",
            "This land enters tapped.\nWhen it enters, each opponent loses 1 life and you gain 1 life.\n{T}: Add {B} or {R}.",
        ),
        (
            1,
            "time_dependent",
            "Looming Spire Waystation",
            "Land",
            "This land enters tapped.\n{T}: Add {G} or {W}.\n{3}{G}{W}, {T}: Put a +1/+1 counter on target planeswalker.",
        ),
        (
            1,
            "time_dependent",
            "Amber Silt Terraces",
            "Land",
            "This land enters tapped unless you have begun your third turn of the game.\n{T}: Add {R} or {G}.",
        ),
        (
            1,
            "conditional",
            "Concordant Crowd-Plaza",
            "Land",
            "This land enters tapped unless three or more opponents are still in the game.\n{T}: Add {W}, {U}, or {R}.",
        ),
        (
            1,
            "conditional",
            "Shattered Relay Moor",
            "Land",
            "This land enters tapped unless you control a legendary permanent.\n{T}: Add {B} or {W}.",
        ),
        (
            1,
            "conditional",
            "Oathkeeper's Courtyard",
            "Land",
            "{T}: Add {C}.\n{T}: Add one mana of any color. Activate only if you control a planeswalker.",
        ),
        (
            1,
            "conditional",
            "Fractured Basin Spring",
            "Land",
            "{T}: Add {U} or {G}. Does not untap during your next untap step unless an opponent cast two or more spells last turn.",
        ),
        # Panel 2: 4 simple, 4 time_dependent, 4 conditional
        (
            2,
            "simple",
            "Verdant Canopy Causeway",
            "Land",
            "{T}: Add {C}.\n{T}, Pay 1 life: Add {G} or {W}.",
        ),
        (
            2,
            "simple",
            "Obsidian Crucible Flats",
            "Land — Mountain Swamp",
            "Enters tapped unless you pay 2 life.\n({T}: Add {B} or {R}.)",
        ),
        (
            2,
            "simple",
            "Relic Beacon Bastion",
            "Land",
            "{T}: Add {C}.\n{2}, {T}, Sacrifice: Draw a card.",
        ),
        (
            2,
            "simple",
            "Prism Ward Verge",
            "Land",
            "{T}: Add {W}.\n{T}: Add {U} if you control an Island or Plains.",
        ),
        (
            2,
            "time_dependent",
            "Mistveil Crossing",
            "Land",
            "Enters tapped. Surveil 1 when it enters.\n{T}: Add {U} or {B}.",
        ),
        (
            2,
            "time_dependent",
            "Grovebound Steppe",
            "Land",
            "Enters tapped.\nWhen it enters, return a land you control to its owner's hand.\n{T}: Add {G}{W}.",
        ),
        (
            2,
            "time_dependent",
            "Cinderhearth Hollow",
            "Land",
            "Enters tapped.\n{T}: Add {R}.\n{T}, Sacrifice: Add {R}{R}.",
        ),
        (
            2,
            "time_dependent",
            "Starlight Restorative Fen",
            "Land",
            "Enters tapped.\nWhen it enters, you gain 2 life.\n{T}: Add {W} or {B}.",
        ),
        (
            2,
            "conditional",
            "Galvanic Summit Archive",
            "Land",
            "Enters tapped unless you control two or more basic lands.\n{T}: Add {U} or {R}.",
        ),
        (
            2,
            "conditional",
            "Tablewatch Citadel",
            "Land",
            "{T}: Add {C}.\nWhenever an opponent attacks one or more of your opponents with two or more creatures, untap this land.",
        ),
        (
            2,
            "conditional",
            "Secluded Sanctuary Pool",
            "Land",
            "Enters tapped unless an opponent controls three or more lands.\n{T}: Add {W}, {U}, or {G}.",
        ),
        (
            2,
            "conditional",
            "Emberveil Borderpost",
            "Land",
            "Enters tapped unless you discard a card when it enters.\n{T}: Add {B}, {R}, or {G}.",
        ),
    ]
    out: list[dict[str, Any]] = []
    for idx, (panel_num, cls_label, name, type_line, text) in enumerate(specs, start=1):
        out.append(
            {
                "synthetic_id": f"SYN-L4-{idx:02d}" + ("-R2" if idx in (8, 22) else ""),
                "panel_number": panel_num,
                "class_label": cls_label,
                "name": name,
                "type_line": type_line,
                "oracle_text": text,
                "commander": "tam",
                "is_synthetic_land": True,
                "anchor_players": 6,
                "supported_players": [4, 5, 6, 7, 8],
            }
        )
    return tuple(out)


L4_SYNTHETIC_LANDS: tuple[dict[str, Any], ...] = _build_l4_synthetic_lands()


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(65536):
            h.update(chunk)
    return h.hexdigest()


def _atomic_write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        "w", encoding="utf-8", dir=path.parent, delete=False, suffix=".tmp"
    ) as tmp:
        tmp.write(text)
        tmp_path = Path(tmp.name)
    tmp_path.replace(path)


def _loads_strict(raw_text: str) -> Any:
    def _reject_nan(token: str) -> Any:
        raise ValueError(f"non-finite JSON constant rejected: {token}")

    parsed = json.loads(raw_text, parse_constant=_reject_nan)
    _assert_finite(parsed)
    return parsed


def _assert_finite(obj: Any) -> None:
    if isinstance(obj, float) and not math.isfinite(obj):
        raise ValueError("non-finite float rejected")
    if isinstance(obj, Mapping):
        for val in obj.values():
            _assert_finite(val)
    elif isinstance(obj, list):
        for item in obj:
            _assert_finite(item)


def _iter_jsonl_strict(path: Path) -> Iterator[dict[str, Any]]:
    text = path.read_text(encoding="utf-8")
    for line_no, raw_line in enumerate(text.splitlines(), start=1):
        stripped = raw_line.strip()
        if not stripped:
            continue
        parsed = _loads_strict(stripped)
        if not isinstance(parsed, dict):
            raise ValueError(f"line {line_no} in {path.name} must be a JSON object")
        yield parsed


def _contains_bracket_key(obj: Any) -> str | None:
    forbidden = {"bracket", "bracket_adjustment", "bracket_weight", "bracket_score", "bracket_tier"}
    if isinstance(obj, Mapping):
        for key, value in obj.items():
            if isinstance(key, str):
                norm = key.strip().casefold()
                if norm == "bracket_scoring_removed":
                    if value is not True:
                        return key
                elif norm in forbidden or norm.startswith("bracket_"):
                    return key
            nested = _contains_bracket_key(value)
            if nested is not None:
                return nested
    elif isinstance(obj, list):
        for item in obj:
            nested = _contains_bracket_key(item)
            if nested is not None:
                return nested
    return None


def _classify_nonland_stratum(
    card: Mapping[str, Any],
) -> Literal["simple", "secondary", "resource"]:
    text = str(card.get("oracle_text") or "")
    if not text and isinstance(card.get("card_faces"), list):
        text = "\n".join(str(face.get("oracle_text") or "") for face in card["card_faces"])
    lower = text.casefold()
    type_lower = str(card.get("type_line") or "").casefold()
    if (
        re.search(r"\badd\b[^\n.]*(?:\{[wubrgc]\}|mana of)", lower)
        or (
            "search your library for a" in lower
            and ("land" in lower or "plains" in lower or "island" in lower or "forest" in lower)
        )
        or "treasure token" in lower
    ):
        return "resource"
    if (
        "//" in str(card.get("name") or "")
        or "planeswalker" in type_lower
        or len(text) >= 140
        or any(tok in lower for tok in ("whenever", "cascade", "overload", "kicker", "choose "))
    ):
        return "secondary"
    return "simple"


def _card_facts_payload(
    card: Mapping[str, Any],
    row: Mapping[str, Any],
    *,
    commander: str,
    stratum: str,
    panel_number: int,
) -> dict[str, Any]:
    raw_faces = card.get("card_faces")
    faces: list[dict[str, str]] = []
    if isinstance(raw_faces, list):
        for face in raw_faces:
            if isinstance(face, Mapping):
                faces.append(
                    {
                        "name": str(face.get("name") or ""),
                        "mana_cost": str(face.get("mana_cost") or ""),
                        "type_line": str(face.get("type_line") or ""),
                        "oracle_text": str(face.get("oracle_text") or ""),
                    }
                )
    payload: dict[str, Any] = {
        "commander": commander,
        "panel_number": panel_number,
        "stratum": stratum,
        "name": str(card.get("name") or row.get("name") or ""),
        "mana_cost": str(card.get("mana_cost") or ""),
        "type_line": str(card.get("type_line") or row.get("type_line") or ""),
        "oracle_text": str(card.get("oracle_text") or ""),
        "layout": str(card.get("layout") or row.get("layout") or "normal"),
        "color_identity": str(row.get("color_identity") or ""),
        "anchor_players": 6,
        "supported_players": [4, 5, 6, 7, 8],
        "focus_players": [6, 7, 8],
        "blind_redacted": True,
        "no_brackets": True,
    }
    if faces:
        payload["card_faces"] = faces
    for stat_key in ("power", "toughness", "loyalty"):
        if card.get(stat_key) is not None:
            payload[stat_key] = str(card[stat_key])
    return payload


def _make_alias(prefix: str, rater: str, subject_id: str, seed: str) -> str:
    raw = hashlib.sha256(f"{seed}:{rater}:{prefix}:{subject_id}".encode()).hexdigest()[:32]
    return f"{prefix}-{raw}"


def _facts_sha256(facts: Mapping[str, Any]) -> str:
    return _sha256_bytes(
        json.dumps(facts, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")
    )


_PACKET_TYPES = {
    "track1_nonland": "nonland",
    "track2_l2": "land_l2",
    "track2_l4": "land_l4",
    "track2_holdout": "land_holdout",
}
_FOLLOWUP_TEMPLATE = "option_a_followup_template.jsonl"


def _packet_filename(track: str, suffix: str) -> str:
    return f"rater_{suffix}_{_PACKET_TYPES[track]}_packet.jsonl"


def _packet_rows(raw: bytes, filename: str) -> list[dict[str, Any]]:
    rows = [_loads_strict(line) for line in raw.decode("utf-8").splitlines() if line.strip()]
    if any(not isinstance(row, dict) for row in rows):
        raise ValueError(f"STOP: blind packet has invalid rows: {filename}")
    return rows


def _packets_by_alias(raw: bytes, filename: str) -> dict[str, dict[str, Any]]:
    result: dict[str, dict[str, Any]] = {}
    for row in _packet_rows(raw, filename):
        alias = row.get("alias_id")
        if not isinstance(alias, str) or not alias or alias in result:
            raise ValueError(f"STOP: blind packet has missing or duplicate aliases: {filename}")
        result[alias] = row
    return result


def _l2_blind_payload(sc: Mapping[str, Any]) -> dict[str, Any]:
    return {
        "commander": "tam",
        "category": sc["category"],
        "name": sc["title"],
        "type_line": sc["type_line"],
        "oracle_text": sc["rules_spec"],
        "anchor_players": 6,
        "supported_players": [4, 5, 6, 7, 8],
        "focus_players": [6, 7, 8],
        "blind_redacted": True,
        "no_brackets": True,
    }


def _l4_blind_payload(sl: Mapping[str, Any]) -> dict[str, Any]:
    return {
        "commander": "tam",
        "panel_number": sl["panel_number"],
        "stratum": sl["class_label"],
        "name": sl["name"],
        "type_line": sl["type_line"],
        "oracle_text": sl["oracle_text"],
        "anchor_players": 6,
        "supported_players": [4, 5, 6, 7, 8],
        "focus_players": [6, 7, 8],
        "blind_redacted": True,
        "no_brackets": True,
    }


def _verify_l4_revision(
    sealed: Mapping[str, Any], records: list[dict[str, Any]], packets: Mapping[str, bytes]
) -> None:
    canonical = {row["synthetic_id"]: row for row in L4_SYNTHETIC_LANDS}
    if {row.get("synthetic_id") for row in records} != canonical.keys():
        raise ValueError(
            "STOP: Track 2 L4 scenario revisions do not match; regenerate and reseal kit"
        )
    seed = sealed.get("seed")
    if not isinstance(seed, str) or not seed:
        raise ValueError("STOP: Track 2 L4 revision binding needs the original kit seed")

    for suffix in ("a", "b"):
        filename = _packet_filename("track2_l4", suffix)
        expected: dict[str, dict[str, Any]] = {}
        for record in records:
            sid = record["synthetic_id"]
            spec = canonical[sid]
            alias = _make_alias(f"r{suffix}-l4", suffix.upper(), sid, seed)
            if (
                record.get(f"alias_{suffix}") != alias
                or record.get("panel_number") != spec["panel_number"]
                or record.get("stratum") != spec["class_label"]
                or record.get("name") != spec["name"]
                or record.get("commander") != "tam"
            ):
                raise ValueError(
                    "STOP: Track 2 L4 sealed aliases or scenario metadata do not match"
                )
            expected[alias] = {"alias_id": alias, **_l4_blind_payload(spec)}
        if filename not in packets:
            raise ValueError(f"STOP: Track 2 L4 revision packet is not sealed: {filename}")
        by_alias = _packets_by_alias(packets[filename], filename)
        if _facts_sha256(by_alias) != _facts_sha256(expected):
            raise ValueError(
                f"STOP: Track 2 L4 revision packet differs from canonical rules: {filename}"
            )


def _followup_row(slot: int, record: Mapping[str, Any]) -> dict[str, Any]:
    return {
        "slot": slot,
        **{
            key: record[key]
            for key in ("alias_a", "alias_b", "commander", "panel_number", "stratum")
        },
        "trigger_status": "PENDING_EXTERNAL_RUNS",
    }


def _write_shuffled_blind_packet(
    path: Path,
    rows: list[dict[str, Any]],
    *,
    rng_seed: str,
) -> tuple[list[dict[str, Any]], str]:
    ordered = list(rows)
    rng = random.Random(hashlib.sha256(rng_seed.encode("utf-8")).hexdigest())
    rng.shuffle(ordered)
    text = "\n".join(json.dumps(r, ensure_ascii=False) for r in ordered) + "\n"
    _atomic_write_text(path, text)
    return ordered, _sha256_bytes(text.encode("utf-8"))


def _render_runbook_markdown(out_dir: Path, summary: Mapping[str, Any]) -> str:
    include_track2 = bool(summary.get("track2_included", True))
    kit_scope = str(summary.get("kit_scope") or rating_release_gate.SCOPE_FULL)
    lines = [
        f"# Anleitung Externe Qualifikations-Sitzungen (#2108, Scope `{kit_scope}`, 2026-12-17)",
        "",
        "**Status: Pre-Dispatch-Vorbereitung (kein Qualifikationslauf durchgeführt, keine Freigabe).**",
        "Dieses Paket enthält **ausschließlich verblindete Qualifikationspakete** ohne Rohpreise,",
        "ohne Arbeitsurteile (`h_working`), ohne Bracket-Bewertung und ohne Überschneidung zu den",
        f"`{summary['exposed_ids_excluded']:,}` historisch vorbelasteten Kartenidentitäten.",
        "",
        "Vor jedem Versand muss ein **unabhängiger Custodian** vorab die Expositionsausschlüsse",
        "(`prior_exposure_exclusions_verified: true`)"
        + (
            " sowie die Eignung der Holdout-Länder (`holdout_eligibility_verified: true`) prüfen und attestieren."
            if include_track2
            else " prüfen und attestieren. Option L3 (`nonland_only_l3`) benötigt kein Land-Holdout."
        ),
        "",
        "## 1. Paketübersicht",
        "",
        "| Track | Inhalt | Dateien Rater A | Dateien Externer Rater B | Feste Schwelle |",
        "| --- | --- | --- | --- | --- |",
        '| Track 1 (Option L3) | 48 frische Nichtländer (`4x12`: Chulane + TAM) | `rater_a_nonland_packet.jsonl` | `rater_b_nonland_packet.jsonl` | Feste Größe `4x12=48`, >=10/12 je Panel, <=2 schwere Abweichungen, `deltas["6"] == 0` |',
    ]
    if include_track2:
        lines.extend(
            [
                "| Track 2 L2 (TAM) | 12 fiktive Ressourcen-Ledger-Szenarien | `rater_a_land_l2_packet.jsonl` | `rater_b_land_l2_packet.jsonl` | Feste Größe `12`, **`12 / 12`** inkl. aller `expected_direction` (auch `neutral`) |",
                "| Track 2 L4 (TAM) | 2x12 = 24 synthetische Commander-Länder | `rater_a_land_l4_packet.jsonl` | `rater_b_land_l4_packet.jsonl` | Feste Größe `2x12=24`, **`>= 10 / 12`** in beiden Panels |",
                "| Track 2 Holdout (TAM) | 15 unvorbelastete reale TAM-Nichtstandardländer | `rater_a_land_holdout_packet.jsonl` | `rater_b_land_holdout_packet.jsonl` | Feste Größe `15`, feste **`>= 13 / 15`**, 0 Mechanikfehler, `0` Panel-Hold |",
            ]
        )
    lines.extend(
        [
            "",
            "## 2. Isolations- & Commander-Regeln (`AGENTS.md` §10 / §12)",
            "",
            "- **Rater A (`Modellfamilie A`)** und **Externer Rater B (`Modellfamilie B`)** laufen in **getrennten Sitzungen** mit **zwei verschiedenen Modellfamilien**.",
            "- Keine Sitzung darf Antworten der anderen Sitzung, historische Urteile, `custodian_sealed_manifest.json` oder `MANIFEST.sha256` einsehen.",
            '- **Keine Bracket-Bewertung:** Ausschließlich `6P`-Anker (`h_base` in 5er-Schritten `0..100` oder explizit `hold`) und integrierte `4-8P`-Spielerskalierung (`deltas["6"] == 0`).',
            "- **Commander-Bindung & konservative Zeilenbehandlung:** Track 2 prüft ausschließlich `tam`; Chulane verbleibt unter Option L3 (`nonland_only_l3`) bis Chulane-eigene Landevidenz vorliegt. Einzelkarten mit unaufgelöstem Rater-Dissens (`spread > 10` oder Skalierungsabweichung) bleiben unqualifiziert (`hold`, `h_base: null`).",
            "",
            "## 3. Ausführen der externen Läufe",
            "",
            "1. **Vorab-Prüfung (unabhängiger Custodian):** Expositionsausschlüsse"
            + (" und Holdout-Eignung" if include_track2 else "")
            + " prüfen, erst danach Pakete freigeben.",
            "2. **Sitzung Rater A:** Prompt aus `PROMPTS_RATER_A.md` kopieren und `rater_a_nonland_packet.jsonl`"
            + (
                " (Track 1) sowie für TAM `rater_a_land_l2_packet.jsonl`, `rater_a_land_l4_packet.jsonl`, `rater_a_land_holdout_packet.jsonl` (Track 2)"
                if include_track2
                else " (Track 1)"
            )
            + " als JSONL bewerten lassen.",
            "3. **Sitzung Externer Rater B (andere Modellfamilie, frischer Kontext):** Prompt aus `PROMPTS_EXTERN_RATER_B.md` kopieren und die `rater_b_*`-Pakete unabhängig bewerten lassen.",
            "4. **Custodian-Attestierung:** `custodian_attestation_template.json` durch den unabhängigen Custodian ausfüllen und als `custodian_attestation.json` speichern (unterschiedliche `family_a_id` / `family_b_id`, `custodian_verified: true`, `isolation_verified: true`, `prior_exposure_exclusions_verified: true`"
            + (", `holdout_eligibility_verified: true`" if include_track2 else "")
            + ", `option_a_followup_status: 'PASS'`, alle 6 `checks: true`).",
            "",
            "## 4. Rückgabe-Befehl (`adjudicate`, Fail-Closed)",
            "",
            "### Option L3: Track 1 Nichtländer freigeben (`--deck chulane` oder `--deck tam`; `land_lane` bleibt `HOLD`):",
            "```bash",
            "python3 -m scripts.analysis.qualification_kit_2108 adjudicate \\",
            f"  --kit-dir {out_dir} \\",
            "  --rater-a-responses <pfad>/rater_a_nonland_responses.jsonl \\",
            "  --rater-b-responses <pfad>/rater_b_nonland_responses.jsonl \\",
            "  --custodian-attestation <pfad>/custodian_attestation.json \\",
            "  --deck chulane \\",
            '  --owner-l3-decision-ref "2026-12-17 L3" \\',
            "  --out-receipt <pfad>/rating_qualification_receipt_chulane_l3.json",
            "```",
            "",
        ]
    )
    if include_track2:
        lines.extend(
            [
                "### Vollständige TAM-Qualifikation (Track 1 + Track 2, strikt `--deck tam`):",
                "```bash",
                "python3 -m scripts.analysis.qualification_kit_2108 adjudicate \\",
                f"  --kit-dir {out_dir} \\",
                "  --rater-a-responses <pfad>/rater_a_nonland_responses.jsonl \\",
                "  --rater-b-responses <pfad>/rater_b_nonland_responses.jsonl \\",
                "  --l2-a <pfad>/rater_a_l2_responses.jsonl \\",
                "  --l2-b <pfad>/rater_b_l2_responses.jsonl \\",
                "  --l4-a <pfad>/rater_a_l4_responses.jsonl \\",
                "  --l4-b <pfad>/rater_b_l4_responses.jsonl \\",
                "  --holdout-a <pfad>/rater_a_holdout_responses.jsonl \\",
                "  --holdout-b <pfad>/rater_b_holdout_responses.jsonl \\",
                "  --custodian-attestation <pfad>/custodian_attestation.json \\",
                "  --deck tam \\",
                "  --out-receipt <pfad>/rating_qualification_receipt_tam_full.json",
                "```",
                "",
            ]
        )
    if summary.get("qualification_run") == 2:
        lines.extend(
            [
                "### Pflicht für Lauf 2 (nur Custodian)",
                "Beim Bau und bei der Adjudikation zusätzlich:",
                '`--qualification-run 2 --run1-exclusions "$PRIVATE_REGISTER" '
                '--run1-exclusions-sha256 "$CUSTODIAN_PIN"`.',
                "Pin separat beziehen, Register außerhalb des Kits halten. "
                "Pin-Gleichheit ersetzt weder echte Vorab-Expositionsprüfung noch Isolation.",
            ]
        )
    return "\n".join(lines)


def _load_extra_exclude_ids(path: Path) -> set[str]:
    """Load extra exposed Oracle IDs from JSON object (`oracle_ids`), JSON list, or newline text."""
    raw = path.read_text(encoding="utf-8")
    stripped = raw.strip()
    if not stripped:
        return set()
    ids: list[str] = []
    if stripped.startswith("{") or stripped.startswith("["):
        parsed = _loads_strict(stripped)
        raw_items: Any = parsed.get("oracle_ids") if isinstance(parsed, Mapping) else parsed
        if not isinstance(raw_items, list):
            raise ValueError(
                f"extra exclude file {path} must contain a JSON array or 'oracle_ids' list"
            )
        for item in raw_items:
            if not isinstance(item, str) or not item.strip():
                raise ValueError(f"invalid oracle_id entry {item!r} in {path}")
            ids.append(item.strip())
    else:
        for line in stripped.splitlines():
            tok = line.strip()
            if tok and not tok.startswith("#"):
                ids.append(tok)
    return set(ids)


def _load_pinned_run1_exclusions(
    path: Path | None, expected_sha256: str | None, *, kit_dir: Path
) -> frozenset[str]:
    """Bind the complete Run-1 register to a digest supplied independently by custody."""
    if path is None or expected_sha256 is None:
        raise ValueError(
            "STOP: qualification Run 2 requires the private Run-1 register and its SHA-256 pin"
        )
    if not re.fullmatch(r"[a-f0-9]{64}", expected_sha256):
        raise ValueError("STOP: invalid Run-1 exclusions SHA-256 pin")
    if Path(os.path.abspath(path)).is_relative_to(
        Path(os.path.abspath(kit_dir))
    ) or path.resolve().is_relative_to(kit_dir.resolve()):
        raise ValueError("STOP: keep the private Run-1 register outside the packet directory")
    raw = path.read_bytes()
    if _sha256_bytes(raw) != expected_sha256:
        raise ValueError("STOP: Run-1 exclusions SHA-256 mismatch")

    def unique_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        obj: dict[str, Any] = {}
        for key, value in pairs:
            if key in obj:
                raise ValueError("STOP: duplicate Run-1 exclusions key")
            obj[key] = value
        return obj

    register = json.loads(raw, object_pairs_hook=unique_keys)
    if not isinstance(register, dict) or register.get("schema") != SCHEMA_RUN1_EXCLUSIONS:
        raise ValueError("STOP: unexpected Run-1 exclusion register schema")
    ids = register.get("oracle_ids")
    # Documented Run 1 exposed 48 Nonlands and 15 real Holdout lands, even for an L3 retry.
    expected = TRACK1_TOTAL_REQUIRED + TRACK2_HOLDOUT_REQUIRED
    if not isinstance(ids, list) or len(ids) != expected:
        raise ValueError(f"STOP: Run-1 register must contain all {expected} exposed Oracle IDs")
    if not all(
        isinstance(oid, str)
        and re.fullmatch(r"[a-fA-F0-9]{8}(?:-[a-fA-F0-9]{4}){3}-[a-fA-F0-9]{12}", oid)
        for oid in ids
    ):
        raise ValueError("STOP: invalid Oracle ID in Run-1 exclusion register")
    canonical_ids = frozenset(oid.casefold() for oid in ids)
    if len(canonical_ids) != expected:
        raise ValueError("STOP: duplicate Oracle ID in Run-1 exclusion register")
    return canonical_ids


def _check_run1_overlap(
    records: Sequence[Mapping[str, Any]], excluded: frozenset[str]
) -> dict[str, int]:
    """Use actual sealed rows, not their previously reported zero-overlap counters."""
    counts = {"track1_nonland": 0, "track2_holdout": 0}
    for record in records:
        track = record.get("track")
        if track in counts:
            oid = record.get("oracle_id")
            if not isinstance(oid, str) or not oid:
                raise ValueError("STOP: missing Oracle ID in sealed real qualification row")
            counts[track] += int(oid.casefold() in excluded)
    if any(counts.values()):
        raise ValueError(
            "STOP: Run-1 exposure overlap: "
            f"{counts['track1_nonland']} nonlands, {counts['track2_holdout']} holdouts"
        )
    return counts


def _verify_run2_real_alias_bindings(sealed: Mapping[str, Any]) -> None:
    seed = sealed.get("seed")
    if not isinstance(seed, str) or not seed:
        raise ValueError("STOP: qualification Run 2 sealed kit requires a seed")
    tracks = {"track1_nonland": "nl", "track2_holdout": "ho"}
    prefix = "rp" if sealed.get("qualification_profile") == PROSPECTIVE_PROFILE else "r"
    seen: set[str] = set()
    for row in sealed["records"]:
        tag = tracks.get(row.get("track"))
        if tag is None:
            continue
        oid = row.get("oracle_id")
        if not isinstance(oid, str) or not oid or oid.casefold() in seen:
            raise ValueError("STOP: missing or duplicate Oracle ID in sealed Run-2 real rows")
        seen.add(oid.casefold())
        if any(
            row.get(f"alias_{suffix}")
            != _make_alias(f"{prefix}{suffix}-{tag}", suffix.upper(), oid, seed)
            for suffix in ("a", "b")
        ):
            raise ValueError("STOP: sealed Run-2 aliases do not match the real-card rows")


def _render_rater_prompt_markdown(
    role_title: str,
    packet_prefix: str,
    other_role: str,
    *,
    include_track2: bool = True,
) -> str:
    rubric_block = [
        "Verbindliche 0-100-Rubrik-Anker (6-Spieler-Anker h_base in 5er-Schritten; keine Schulnoten-Stauchung zur Mitte!):",
        "- 0-10  (F / fails): versagt / schadet dem Deck oder effektiv toter Text im Commander-Plan.",
        "- 15-25 (F-D / tenuous): klar unter Ersatzniveau; ineffizient, Limited-Fueller oder schwerer Tempo-Nachteil (z. B. schwache Einweg-Opferlaender).",
        "- 30-40 (D / narrow): enge Nische; nur mangels Alternativen spielbar (z. B. getappte Pain-/Tax-Laender, teure Einmal-Effekte ohne Commander-Plan).",
        "- 45-55 (C / adequate): solides Ersatzniveau ('spielbar, ersetzbar'): erfuellt eine reale Funktion (z. B. reguläres getapptes Scry-/Bounce-Dual, solide Standard-Interaktion/-Ramp).",
        "- 60-70 (B / reliable): zuverlaessig ueber Ersatzniveau; starker Slot-Kandidat (z. B. zuverlaessig ungetapptes Check-/Pain-Dual, starker Synergie-Baustein oder PW-Support).",
        "- 75-85 (A / high impact): klarer Leistungstraeger im Commander-Plan (z. B. flexibles ungetapptes 5c-/Multi-Fixing, starker Motor, Tutor oder Board-Swing).",
        "- 90-100 (S / exceptional): Format-Spitze / kaum ersetzbarer Best-in-Slot-Staple (z. B. echtes Fetchland, Command-Tower-Klasse, Top-End-Motor).",
        "Nutze die volle Skalenbreite: wirklich schwache Karten in 10-35, solide Karten in 45-55, sehr starke in 75-95.",
    ]
    scaling_rules_block = [
        "Verbindliche player_scaling-Regeln (4-8P, Anker deltas['6'] MUSS 0 sein; 5er-Schritte in [-15, +15]):",
        "- neutral: mechanism='none', ALLE fuenf deltas={'4':0,'5':0,'6':0,'7':0,'8':0}. Standard fuer reine Mana-Produktion, eigenes Ziehen/Ramp und Karten mit <5 Punkten Aenderung ueber 4-8P.",
        "- positive: mechanism in {'direct','indirect','both'}, monoton nicht-fallend (4 <= 5 <= 0 <= 7 <= 8), mind. ein Delta != 0 (fuer echte Mehrspieler-Skalierer wie 'each opponent', Trigger je Gegner, Board-Wipes, Crowd-Check).",
        "- negative: mechanism in {'direct','indirect','both'}, monoton nicht-steigend (4 >= 5 >= 0 >= 7 >= 8), mind. ein Delta != 0 (fuer bei 6-8P abfallende 1v1-/Einzelziel-Effekte).",
        "- conditional / nonlinear: nur bei nicht-monotoner oder klar brettabhaengiger Skalierung (nicht-leeres note; nonlinear braucht mechanism != 'none' und mind. ein Delta != 0).",
    ]
    lines = [
        f"# Turnkey-Prompts für {role_title} (#2108 Blindlauf)",
        "",
        f"Hinweis zur Isolation: Du bist **{role_title}**. Du darfst keinerlei Ergebnisse von {other_role},",
        "keine Preise, keine Eigentumsdaten, keine historischen Bewertungen und **keine Commander Brackets** verwenden.",
        "",
        "---",
        "",
        f"## Prompt 1: Track 1 - 48 Nonland-Karten (`{packet_prefix}_nonland_packet.jsonl`)",
        "",
        "```text",
        "Du bewertest als unabhängiger blinder MTG-Commander-Rater jede Zeile der hochgeladenen Datei",
        f"`{packet_prefix}_nonland_packet.jsonl` (48 Karten: je 24 für Chulane und TAM).",
        "",
        *rubric_block,
        "",
        *scaling_rules_block,
        "",
        "Weitere verbindliche Regeln:",
        "1. Pro Karte genau EINE integrierte Bewertung auf dem 6-Spieler-Anker (`h_base` von 0 bis 100",
        '   in 5er-Schritten; oder `status: "hold"`, `h_base: null`, nur falls regelmechanisch unbestimmbar).',
        "2. KEINE Brackets (`B3/B4/B5` ignorieren; keine `bracket`-/`bracket_*`-Keys ausgeben).",
        "3. Chulane bleibt auf Ramp, Landfall und Kartenvorteil ohne Infinite-Combo-Hauptplan ausgerichtet.",
        "   TAM berücksichtigt Superfriends/Planeswalker-Synergien.",
        "4. Gib ausschließlich JSONL zurück (eine Zeile je `alias_id`, exakte Reihenfolge egal, KEINE Auslassungen):",
        '   {"alias_id": "...", "h_base": 55, "status": "ok", "semantics_ok": true,',
        '    "player_scaling": {"direction": "neutral", "mechanism": "none",',
        '    "deltas": {"4": 0, "5": 0, "6": 0, "7": 0, "8": 0}, "note": "..."},',
        '    "role": "...", "reason": "...", "limit": "..."}',
        "```",
        "",
    ]
    if include_track2:
        lines.extend(
            [
                "---",
                "",
                f"## Prompt 2: Track 2 (nur TAM) - Landkalibrations-Alternative (`{packet_prefix}_land_l2_packet.jsonl`, `{packet_prefix}_land_l4_packet.jsonl`, `{packet_prefix}_land_holdout_packet.jsonl`)",
                "",
                "```text",
                "Bewerte als unabhängiger blinder MTG-Commander-Rater nacheinander die drei TAM-Land-Kalibrationsdateien:",
                f"1) `{packet_prefix}_land_l2_packet.jsonl` (12 fiktive Ressourcen-Ledger-Szenarien)",
                f"2) `{packet_prefix}_land_l4_packet.jsonl` (24 synthetische Commander-Länder)",
                f"3) `{packet_prefix}_land_holdout_packet.jsonl` (15 reale TAM-Nichtstandardländer)",
                "",
                *rubric_block,
                "",
                *scaling_rules_block,
                "",
                "Achte besonders bei den 12 L2-Szenarien darauf, dass `player_scaling.direction` (inklusive",
                '"neutral", "positive" und "negative") exakt zur Kartenregel über 4-8 Plätze passt.',
                "Liefere für JEDE der drei Dateien separat eine reine JSONL-Antwortdatei im identischen Schema",
                '(kein `bracket`-Feld, `h_base` 0..100 in 5er-Schritten, `deltas["6"] == 0`, `semantics_ok: true`):',
                '{"alias_id": "...", "h_base": 65, "status": "ok", "semantics_ok": true,',
                ' "player_scaling": {"direction": "neutral", "mechanism": "none",',
                ' "deltas": {"4": 0, "5": 0, "6": 0, "7": 0, "8": 0}, "note": "..."},',
                ' "role": "...", "reason": "...", "limit": "..."}',
                "```",
                "",
            ]
        )
    return "\n".join(lines)


_RATER_PROMPT_FILES = {"a": "PROMPTS_RATER_A.md", "b": "PROMPTS_EXTERN_RATER_B.md"}


def _render_rater_prompt_files(*, include_track2: bool) -> dict[str, str]:
    return {
        _RATER_PROMPT_FILES["a"]: _render_rater_prompt_markdown(
            "Rater A (Modellfamilie A)",
            "rater_a",
            "Externer Rater B",
            include_track2=include_track2,
        ),
        _RATER_PROMPT_FILES["b"]: _render_rater_prompt_markdown(
            "Externer Rater B (Modellfamilie B)",
            "rater_b",
            "Rater A",
            include_track2=include_track2,
        ),
    }


def build_kit(
    *,
    chulane_relevant_jsonl: Path,
    tam_relevant_jsonl: Path,
    oracle_path: Path,
    out_dir: Path,
    wheel_zip: Path | None = None,
    tam51_zip: Path | None = None,
    verify_wheel_sha: bool = True,
    comparison_studio_dir: Path | None = None,
    extra_exclude_ids: Sequence[str] = (),
    qualification_run: Literal[1, 2] = 1,
    run1_exclusions: Path | None = None,
    run1_exclusions_sha256: str | None = None,
    seed: str = "cpl-2108-kit-20261217",
    kit_scope: Literal["full", "nonland_only_l3"] = rating_release_gate.SCOPE_FULL,
    min_holdout_lands: int = TRACK2_HOLDOUT_REQUIRED,
    prospective_binding: Mapping[str, str] | None = None,
) -> dict[str, Any]:
    """Generate SHA-256-sealed external qualification packets with 0 exposure overlap."""
    if type(qualification_run) is not int or qualification_run not in (1, 2):
        raise ValueError("STOP: invalid qualification run")
    pinned_run1 = frozenset()
    if prospective_binding is not None and (
        qualification_run != 1
        or kit_scope != rating_release_gate.SCOPE_NONLAND_L3
        or seed != _prospective_seed(prospective_binding)
    ):
        raise ValueError(
            "STOP: the prospective profile is separate from historical runs and L3-only"
        )
    if (qualification_run == 2 or prospective_binding is not None) and (
        out_dir.is_symlink()
        or (out_dir.exists() and (not out_dir.is_dir() or any(out_dir.iterdir())))
    ):
        raise ValueError("STOP: a bound kit needs a new or empty kit directory")
    if qualification_run == 2:
        pinned_run1 = _load_pinned_run1_exclusions(
            run1_exclusions, run1_exclusions_sha256, kit_dir=out_dir
        )
    elif run1_exclusions is not None or run1_exclusions_sha256 is not None:
        raise ValueError("STOP: Run-1 register options require qualification Run 2")
    if kit_scope not in VALID_KIT_SCOPES:
        raise ValueError(f"unsupported kit_scope {kit_scope!r}")
    if kit_scope == rating_release_gate.SCOPE_FULL and min_holdout_lands != TRACK2_HOLDOUT_REQUIRED:
        raise ValueError(
            f"STOP: Track 2 Holdout requires fixed panel size {TRACK2_HOLDOUT_REQUIRED}; "
            f"cannot lower threshold to {min_holdout_lands}"
        )
    oracle_cards = cpf.load_oracle_cards(oracle_path)
    exposures = qr.collect_exposed_oracle_ids(
        comparison_studio_dir=comparison_studio_dir,
        wheel_zip=wheel_zip,
        tam51_zip=tam51_zip,
        verify_wheel_sha=verify_wheel_sha,
        oracle_cards=oracle_cards,
    )
    extra_excl_set = {
        str(oid).strip() for oid in extra_exclude_ids if str(oid).strip()
    } | pinned_run1
    excluded_ids = set(exposures.all_ids) | {qr.CARPET_OF_FLOWERS_OID} | extra_excl_set

    def _select_commander_nonlands(
        rel_path: Path, *, commander: str, already_taken: set[str]
    ) -> list[dict[str, Any]]:
        rows = list(_iter_jsonl_strict(rel_path))
        rows.sort(
            key=lambda r: (
                hashlib.sha256(
                    f"{seed}:select:{commander}:{r.get('oracle_id') or ''}".encode()
                ).hexdigest(),
                str(r.get("oracle_id") or ""),
            )
        )
        by_class: dict[str, list[dict[str, Any]]] = {cls: [] for cls in first_read_2108.CLASSES}
        all_candidates: list[dict[str, Any]] = []
        for row in rows:
            oid = str(row["oracle_id"])
            if oid in excluded_ids or oid.casefold() in pinned_run1 or oid in already_taken:
                continue
            card = oracle_cards.get(oid)
            if card is None:
                continue
            type_line = str(card.get("type_line") or row.get("type_line") or "")
            types = set().union(*cpf._face_type_sets(type_line))
            if "land" in types:
                continue
            cls = _classify_nonland_stratum(card)
            entry = {"row": row, "card": card, "stratum": cls}
            by_class[cls].append(entry)
            all_candidates.append(entry)

        chosen: list[dict[str, Any]] = []
        chosen_oids: set[str] = set()
        for panel_num in (1, 2):
            for cls in first_read_2108.CLASSES:
                pool = [e for e in by_class[cls] if str(e["row"]["oracle_id"]) not in chosen_oids]
                if len(pool) < 4:
                    pool_oids = {str(e["row"]["oracle_id"]) for e in pool}
                    fallback = [
                        e
                        for e in all_candidates
                        if str(e["row"]["oracle_id"]) not in chosen_oids
                        and str(e["row"]["oracle_id"]) not in pool_oids
                    ]
                    pool = pool + fallback
                for picked in pool[:4]:
                    oid = str(picked["row"]["oracle_id"])
                    if oid in chosen_oids:
                        continue
                    chosen_oids.add(oid)
                    already_taken.add(oid)
                    chosen.append({**picked, "panel_number": panel_num, "commander": commander})
        if len(chosen) != 24:
            raise ValueError(
                f"insufficient unexposed nonlands for {commander}: need 24, found {len(chosen)}"
            )
        return chosen

    taken_nonlands: set[str] = set()
    ch_picked = _select_commander_nonlands(
        chulane_relevant_jsonl, commander="chulane", already_taken=taken_nonlands
    )
    tm_picked = _select_commander_nonlands(
        tam_relevant_jsonl, commander="tam", already_taken=taken_nonlands
    )
    all_nonlands = ch_picked + tm_picked

    include_track2 = kit_scope == rating_release_gate.SCOPE_FULL
    selected_holdout: list[dict[str, Any]] = []
    if include_track2:
        # Select 15 fresh unexposed real TAM nonbasic lands
        tam_rows = sorted(
            _iter_jsonl_strict(tam_relevant_jsonl),
            key=lambda r: (str(r.get("name") or ""), str(r.get("oracle_id") or "")),
        )
        tam_holdout_lands: list[dict[str, Any]] = []
        seen_run2_holdout: set[str] = set()
        for row in tam_rows:
            oid = str(row["oracle_id"])
            if (
                oid in excluded_ids
                or oid.casefold() in pinned_run1
                or oid in taken_nonlands
                or (qualification_run == 2 and oid.casefold() in seen_run2_holdout)
            ):
                continue
            card = oracle_cards.get(oid)
            if card is None:
                continue
            type_line = str(card.get("type_line") or row.get("type_line") or "")
            types = set().union(*cpf._face_type_sets(type_line))
            if "land" not in types:
                continue
            if "basic" in re.split(r"[^a-z]+", type_line.casefold()):
                continue
            seen_run2_holdout.add(oid.casefold())
            tam_holdout_lands.append({"row": row, "card": card})
        if len(tam_holdout_lands) < TRACK2_HOLDOUT_REQUIRED:
            raise ValueError(
                f"insufficient unexposed TAM nonbasic holdout lands: need {TRACK2_HOLDOUT_REQUIRED}, "
                f"found {len(tam_holdout_lands)}"
            )
        selected_holdout = tam_holdout_lands[:TRACK2_HOLDOUT_REQUIRED]

    profile_metadata: dict[str, Any] = {}
    if qualification_run == 2:
        selected_records = [
            {"track": track, "oracle_id": entry["row"]["oracle_id"]}
            for track, selection in (
                ("track1_nonland", all_nonlands),
                ("track2_holdout", selected_holdout),
            )
            for entry in selection
        ]
        seen_real = {str(record["oracle_id"]).casefold() for record in selected_records}
        if len(seen_real) != len(selected_records):
            raise ValueError("STOP: duplicate Oracle ID in Run-2 selection")
        profile_metadata = {
            "qualification_run": 2,
            "run1_exclusions_sha256": run1_exclusions_sha256,
            "run1_overlap_by_track": _check_run1_overlap(selected_records, pinned_run1),
        }

    if prospective_binding is not None:
        profile_metadata = {
            "qualification_profile": PROSPECTIVE_PROFILE,
            "prospective_binding": dict(prospective_binding),
        }

    out_dir.mkdir(parents=True, exist_ok=True)
    sealed_records: list[dict[str, Any]] = []

    # Build Track 1 blind packets
    nonland_a_rows: list[dict[str, Any]] = []
    nonland_b_rows: list[dict[str, Any]] = []
    followup_template_rows: list[dict[str, Any]] = []
    for idx, entry in enumerate(all_nonlands, start=1):
        oid = str(entry["row"]["oracle_id"])
        commander = str(entry["commander"])
        panel_num = int(entry["panel_number"])
        stratum = str(entry["stratum"])
        facts = _card_facts_payload(
            entry["card"],
            entry["row"],
            commander=commander,
            stratum=stratum,
            panel_number=panel_num,
        )
        alias_prefix = "rp" if prospective_binding is not None else "r"
        alias_a = _make_alias(f"{alias_prefix}a-nl", "A", oid, seed)
        alias_b = _make_alias(f"{alias_prefix}b-nl", "B", oid, seed)
        nonland_a_rows.append({"alias_id": alias_a, **facts})
        nonland_b_rows.append({"alias_id": alias_b, **facts})
        sealed_record = {
            "track": "track1_nonland",
            "oracle_id": oid,
            "name": facts["name"],
            "commander": commander,
            "panel_number": panel_num,
            "stratum": stratum,
            "facts_sha256": _facts_sha256(facts),
            "alias_a": alias_a,
            "alias_b": alias_b,
        }
        sealed_records.append(sealed_record)
        followup_template_rows.append(_followup_row(idx, sealed_record))

    packet_hashes: dict[str, str] = {}
    _, packet_hashes["rater_a_nonland_packet.jsonl"] = _write_shuffled_blind_packet(
        out_dir / "rater_a_nonland_packet.jsonl", nonland_a_rows, rng_seed=f"{seed}:a:nl"
    )
    _, packet_hashes["rater_b_nonland_packet.jsonl"] = _write_shuffled_blind_packet(
        out_dir / "rater_b_nonland_packet.jsonl", nonland_b_rows, rng_seed=f"{seed}:b:nl"
    )

    track2_filenames = (
        _packet_filename(track, suffix)
        for track in _PACKET_TYPES
        if track != "track1_nonland"
        for suffix in ("a", "b")
    )
    if include_track2:
        # Track 2 L2 scenarios
        l2_a_rows: list[dict[str, Any]] = []
        l2_b_rows: list[dict[str, Any]] = []
        for sc in L2_SCENARIOS:
            sid = str(sc["scenario_id"])
            alias_a = _make_alias("ra-l2", "A", sid, seed)
            alias_b = _make_alias("rb-l2", "B", sid, seed)
            public_sc = _l2_blind_payload(sc)
            l2_a_rows.append({"alias_id": alias_a, **public_sc})
            l2_b_rows.append({"alias_id": alias_b, **public_sc})
            sealed_records.append(
                {
                    "track": "track2_l2",
                    "scenario_id": sid,
                    "name": sc["title"],
                    "commander": "tam",
                    "category": sc["category"],
                    "min_h": sc["min_h"],
                    "max_h": sc["max_h"],
                    "expected_direction": sc["expected_direction"],
                    "alias_a": alias_a,
                    "alias_b": alias_b,
                }
            )

        # Track 2 L4 synthetic lands
        l4_a_rows: list[dict[str, Any]] = []
        l4_b_rows: list[dict[str, Any]] = []
        for sl in L4_SYNTHETIC_LANDS:
            sid = str(sl["synthetic_id"])
            alias_a = _make_alias("ra-l4", "A", sid, seed)
            alias_b = _make_alias("rb-l4", "B", sid, seed)
            public_sl = _l4_blind_payload(sl)
            l4_a_rows.append({"alias_id": alias_a, **public_sl})
            l4_b_rows.append({"alias_id": alias_b, **public_sl})
            sealed_records.append(
                {
                    "track": "track2_l4",
                    "synthetic_id": sid,
                    "name": sl["name"],
                    "commander": "tam",
                    "panel_number": sl["panel_number"],
                    "stratum": sl["class_label"],
                    "alias_a": alias_a,
                    "alias_b": alias_b,
                }
            )

        # Track 2 Real TAM Nonbasic Holdout
        hold_a_rows: list[dict[str, Any]] = []
        hold_b_rows: list[dict[str, Any]] = []
        for entry in selected_holdout:
            oid = str(entry["row"]["oracle_id"])
            facts = _card_facts_payload(
                entry["card"],
                entry["row"],
                commander="tam",
                stratum="real_holdout_land",
                panel_number=1,
            )
            alias_a = _make_alias("ra-ho", "A", oid, seed)
            alias_b = _make_alias("rb-ho", "B", oid, seed)
            hold_a_rows.append({"alias_id": alias_a, **facts})
            hold_b_rows.append({"alias_id": alias_b, **facts})
            sealed_records.append(
                {
                    "track": "track2_holdout",
                    "oracle_id": oid,
                    "name": facts["name"],
                    "commander": "tam",
                    "facts_sha256": _facts_sha256(facts),
                    "alias_a": alias_a,
                    "alias_b": alias_b,
                }
            )

        _, packet_hashes["rater_a_land_l2_packet.jsonl"] = _write_shuffled_blind_packet(
            out_dir / "rater_a_land_l2_packet.jsonl", l2_a_rows, rng_seed=f"{seed}:a:l2"
        )
        _, packet_hashes["rater_b_land_l2_packet.jsonl"] = _write_shuffled_blind_packet(
            out_dir / "rater_b_land_l2_packet.jsonl", l2_b_rows, rng_seed=f"{seed}:b:l2"
        )
        _, packet_hashes["rater_a_land_l4_packet.jsonl"] = _write_shuffled_blind_packet(
            out_dir / "rater_a_land_l4_packet.jsonl", l4_a_rows, rng_seed=f"{seed}:a:l4"
        )
        _, packet_hashes["rater_b_land_l4_packet.jsonl"] = _write_shuffled_blind_packet(
            out_dir / "rater_b_land_l4_packet.jsonl", l4_b_rows, rng_seed=f"{seed}:b:l4"
        )
        _, packet_hashes["rater_a_land_holdout_packet.jsonl"] = _write_shuffled_blind_packet(
            out_dir / "rater_a_land_holdout_packet.jsonl", hold_a_rows, rng_seed=f"{seed}:a:ho"
        )
        _, packet_hashes["rater_b_land_holdout_packet.jsonl"] = _write_shuffled_blind_packet(
            out_dir / "rater_b_land_holdout_packet.jsonl", hold_b_rows, rng_seed=f"{seed}:b:ho"
        )
    else:
        for stale_name in track2_filenames:
            stale_path = out_dir / stale_name
            if stale_path.is_file():
                stale_path.unlink()

    followup_txt = (
        "\n".join(json.dumps(r, ensure_ascii=False) for r in followup_template_rows) + "\n"
    )
    _atomic_write_text(out_dir / _FOLLOWUP_TEMPLATE, followup_txt)
    packet_hashes[_FOLLOWUP_TEMPLATE] = _sha256_bytes(followup_txt.encode("utf-8"))

    # Verify zero overlap between picked real oracle_ids and exposed/quarantine IDs
    real_picked_oids = {
        str(rec["oracle_id"]) for rec in sealed_records if rec.get("oracle_id") is not None
    }
    overlap = real_picked_oids & excluded_ids
    if overlap:
        raise ValueError(f"exposure overlap violation detected: {sorted(overlap)[:5]}")

    summary: dict[str, Any] = {
        "schema": SCHEMA_KIT_MANIFEST,
        **profile_metadata,
        "generated_at_utc": datetime.now(UTC).isoformat(),
        "kit_scope": kit_scope,
        "track2_included": include_track2,
        "track2_commander": "tam" if include_track2 else None,
        "exposed_ids_excluded": len(excluded_ids),
        "extra_excluded_ids_count": len(extra_excl_set),
        "overlap_with_exposed": 0,
        "track1_nonland_count": len(all_nonlands),
        "track1_chulane_count": len(ch_picked),
        "track1_tam_count": len(tm_picked),
        "track2_l2_count": len(L2_SCENARIOS) if include_track2 else 0,
        "track2_l4_count": len(L4_SYNTHETIC_LANDS) if include_track2 else 0,
        "track2_holdout_count": len(selected_holdout) if include_track2 else 0,
        "bracket_scoring_removed": True,
        "anchor_players": 6,
        "supported_players": [4, 5, 6, 7, 8],
        "focus_players": [6, 7, 8],
    }

    sealed_manifest = {
        "schema": SCHEMA_CUSTODIAN_SEAL,
        **profile_metadata,
        "generated_at_utc": summary["generated_at_utc"],
        "seed": seed,
        "kit_scope": kit_scope,
        "track2_included": include_track2,
        "track2_commander": "tam" if include_track2 else None,
        "exposed_ids_excluded": len(excluded_ids),
        "extra_excluded_ids_count": len(extra_excl_set),
        "overlap_with_exposed": 0,
        "bracket_scoring_removed": True,
        "packet_hashes": packet_hashes,
        "records": sealed_records,
    }
    sealed_txt = json.dumps(sealed_manifest, indent=2, ensure_ascii=False) + "\n"
    _atomic_write_text(out_dir / "custodian_sealed_manifest.json", sealed_txt)

    attest_template = {
        "custodian_verified": False,
        "isolation_verified": False,
        "prior_exposure_exclusions_verified": False,
        "holdout_eligibility_verified": False,
        "c3_c4_counted_as_fresh": False,
        "option_a_followup_status": "NOT_RUN",
        "family_a_id": "REPLACE_WITH_FAMILY_A_IDENTIFIER",
        "family_b_id": "REPLACE_WITH_DISTINCT_FAMILY_B_IDENTIFIER",
        "checks": dict.fromkeys(sorted(first_read_2108.CHECKS), False),
        "notes": (
            "Independent custodian must verify prior_exposure_exclusions_verified=true (and "
            "holdout_eligibility_verified=true for Track 2) before dispatch; set custodian_verified=true, "
            "isolation_verified=true, option_a_followup_status='PASS', all 6 checks=true, and distinct "
            "family IDs only after independent blind execution."
        ),
    }
    if qualification_run == 2:
        attest_template["run1_exclusions_sha256"] = run1_exclusions_sha256
        attest_template["run2_kit_manifest_sha256"] = "PIN_CURRENT_MANIFEST_SHA256_AFTER_SEALING"
    if prospective_binding is None:
        attest_txt = json.dumps(attest_template, indent=2, ensure_ascii=False) + "\n"
        _atomic_write_text(out_dir / "custodian_attestation_template.json", attest_txt)
        runbook_txt = _render_runbook_markdown(out_dir, summary)
        _atomic_write_text(out_dir / "ANLEITUNG_EXTERNE_SITZUNGEN_20261217.md", runbook_txt)
    else:
        _atomic_write_text(
            out_dir / "PROSPECTIVE_PRIVATE.md",
            "# Prospective L3 only\n\nNo dispatch from this prepared kit. Use the separate "
            "prospective protocol with independently acquired pins before dispatch and on return. "
            "Historical CLI and receipt formats do not authorize a prospective kit.\n",
        )
    for filename, prompt in _render_rater_prompt_files(include_track2=include_track2).items():
        _atomic_write_text(out_dir / filename, prompt)

    # Seal EVERY file in out_dir into MANIFEST.sha256
    manifest_lines: list[str] = []
    for path in sorted(out_dir.iterdir()):
        if path.is_file() and path.name != "MANIFEST.sha256":
            manifest_lines.append(f"{_sha256_file(path)}  {path.name}")
    _atomic_write_text(out_dir / "MANIFEST.sha256", "\n".join(manifest_lines) + "\n")

    summary["sealed_files"] = len(manifest_lines)
    return summary


@dataclass(frozen=True)
class _KitSnapshot:
    sealed: dict[str, Any]
    manifest_sha256: str
    packets: dict[str, bytes]
    file_pins: dict[str, str]


def _verify_run2_packet_crosswalk(
    kit_dir: Path, snapshot: _KitSnapshot, files: Mapping[str, bytes]
) -> None:
    sealed = snapshot.sealed
    scope = sealed.get("kit_scope")
    if not isinstance(scope, str) or scope not in VALID_KIT_SCOPES:
        raise ValueError("STOP: unknown Run-2 kit scope")
    include_track2 = scope == rating_release_gate.SCOPE_FULL
    if sealed.get("track2_included") is not include_track2 or sealed.get("track2_commander") != (
        "tam" if include_track2 else None
    ):
        raise ValueError("STOP: Run-2 kit scope and Track 2 metadata disagree")
    tracks = tuple(_PACKET_TYPES) if include_track2 else ("track1_nonland",)
    expected_blind = {_packet_filename(track, suffix) for track in tracks for suffix in ("a", "b")}
    expected_packets = expected_blind | {_FOLLOWUP_TEMPLATE}
    actual_blind = {
        p.name
        for p in kit_dir.iterdir()
        if re.fullmatch(r"rater_.*_packet\.jsonl", p.name, flags=re.IGNORECASE)
    }
    if (
        set(snapshot.packets) != expected_packets
        or {name for name in files if name.casefold().endswith(".jsonl")} != expected_packets
        or actual_blind != expected_blind
    ):
        raise ValueError(
            "STOP: Run-2 packet inventory does not match the sealed scope and families"
        )

    records = sealed.get("records")
    if not isinstance(records, list) or any(
        not isinstance(row, dict) or row.get("track") not in tracks for row in records
    ):
        raise ValueError("STOP: Run-2 crosswalk contains invalid or out-of-scope tracks")
    by_track = {track: [row for row in records if row["track"] == track] for track in tracks}
    seed = sealed.get("seed")
    if not isinstance(seed, str) or not seed:
        raise ValueError("STOP: qualification Run 2 sealed kit requires a seed")
    by_l2_id = {row["scenario_id"]: row for row in L2_SCENARIOS}
    if include_track2 and (
        len(by_track["track2_l2"]) != len(by_l2_id)
        or {row.get("scenario_id") for row in by_track["track2_l2"]} != by_l2_id.keys()
    ):
        raise ValueError("STOP: Run-2 L2 scenario crosswalk differs from canonical scenarios")

    for track in tracks:
        track_records = by_track[track]
        if track == "track2_l4":
            # The existing L4 adjudication gate consumes the same verified packet bytes below.
            if len(track_records) != TRACK2_L4_TOTAL_REQUIRED:
                raise ValueError("STOP: Track 2 L4 panel incomplete in the Run-2 crosswalk")
            _verify_l4_revision(sealed, track_records, snapshot.packets)
            continue
        for suffix in ("a", "b"):
            filename = _packet_filename(track, suffix)
            rows = _packets_by_alias(snapshot.packets[filename], filename)
            aliases = [record.get(f"alias_{suffix}") for record in track_records]
            if (
                any(not isinstance(alias, str) or not alias for alias in aliases)
                or set(aliases) != rows.keys()
                or len(aliases) != len(rows)
            ):
                raise ValueError(
                    f"STOP: Run-2 blind packet aliases differ from crosswalk: {filename}"
                )
            for record in track_records:
                alias = record[f"alias_{suffix}"]
                facts = {key: value for key, value in rows[alias].items() if key != "alias_id"}
                if track == "track2_l2":
                    sid = record["scenario_id"]
                    scenario = by_l2_id[sid]
                    expected = _l2_blind_payload(scenario)
                    reference = {
                        "name": scenario["title"],
                        "commander": "tam",
                        **{
                            key: scenario[key]
                            for key in ("category", "min_h", "max_h", "expected_direction")
                        },
                    }
                    metadata = {key: record.get(key) for key in reference}
                    matches = (
                        alias == _make_alias(f"r{suffix}-l2", suffix.upper(), sid, seed)
                        and _facts_sha256(facts) == _facts_sha256(expected)
                        and _facts_sha256(metadata) == _facts_sha256(reference)
                    )
                else:
                    keys = ("name", "commander", "panel_number", "stratum")
                    reference = {key: record.get(key) for key in keys}
                    if track == "track2_holdout":
                        reference.update(panel_number=1, stratum="real_holdout_land")
                    metadata = {key: facts.get(key) for key in keys}
                    matches = _facts_sha256(facts) == record.get("facts_sha256") and _facts_sha256(
                        metadata
                    ) == _facts_sha256(reference)
                if not matches:
                    raise ValueError(
                        f"STOP: Run-2 blind packet facts differ from crosswalk: {filename}"
                    )

    followup = _packet_rows(snapshot.packets[_FOLLOWUP_TEMPLATE], _FOLLOWUP_TEMPLATE)
    expected_followup = [
        _followup_row(idx, row) for idx, row in enumerate(by_track["track1_nonland"], start=1)
    ]
    if _facts_sha256({"rows": followup}) != _facts_sha256({"rows": expected_followup}):
        raise ValueError("STOP: Run-2 Option-A follow-up template differs from nonland crosswalk")


def _verify_kit_snapshot(kit_dir: Path) -> _KitSnapshot:
    sums_path = kit_dir / "MANIFEST.sha256"
    sealed_name = "custodian_sealed_manifest.json"
    if not sums_path.is_file() or not (kit_dir / sealed_name).is_file():
        raise ValueError(f"missing MANIFEST.sha256 or custodian_sealed_manifest.json in {kit_dir}")
    manifest_bytes = sums_path.read_bytes()
    sums: dict[str, str] = {}
    for line in manifest_bytes.decode("utf-8").splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        digest, separator, rel = stripped.partition("  ")
        if (
            not separator
            or not re.fullmatch(r"[a-f0-9]{64}", digest)
            or not rel
            or rel in {".", "..", sums_path.name}
            or "/" in rel
            or "\\" in rel
            or rel in sums
        ):
            raise ValueError("STOP: invalid or duplicate kit manifest entry")
        sums[rel] = digest
    if sealed_name not in sums:
        raise ValueError("custodian_sealed_manifest.json not sealed in MANIFEST.sha256")
    files: dict[str, bytes] = {}
    for rel, expected in sums.items():
        target = kit_dir / rel
        if not target.is_file():
            raise ValueError(f"missing sealed kit file: {rel}")
        raw = target.read_bytes()
        actual = _sha256_bytes(raw)
        if actual != expected:
            raise ValueError(f"sha256 mismatch for kit file {rel}: {actual} != {expected}")
        files[rel] = raw
    sealed = _loads_strict(files[sealed_name].decode("utf-8"))
    if not isinstance(sealed, dict) or sealed.get("schema") != SCHEMA_CUSTODIAN_SEAL:
        raise ValueError("unexpected custodian_sealed_manifest schema")
    if sealed.get("overlap_with_exposed") != 0:
        raise ValueError("sealed manifest must prove overlap_with_exposed == 0")
    packet_hashes = sealed.get("packet_hashes")
    if not isinstance(packet_hashes, Mapping) or not packet_hashes:
        raise ValueError("sealed manifest missing packet_hashes")
    for rel, expected_packet_hash in packet_hashes.items():
        if rel not in sums:
            raise ValueError(f"packet missing from MANIFEST.sha256: {rel}")
        if sums[rel] != expected_packet_hash:
            raise ValueError(
                f"packet hash mismatch between MANIFEST.sha256 and sealed manifest for {rel}"
            )
    snapshot = _KitSnapshot(
        sealed, _sha256_bytes(manifest_bytes), {name: files[name] for name in packet_hashes}, sums
    )
    if "prospective_binding" in sealed or "qualification_profile" in sealed:
        if (
            sealed.get("qualification_profile") != PROSPECTIVE_PROFILE
            or "qualification_run" in sealed
            or sealed.get("kit_scope") != rating_release_gate.SCOPE_NONLAND_L3
            or sealed.get("seed") != _prospective_seed(sealed.get("prospective_binding"))
        ):
            raise ValueError("STOP: malformed prospective L3 kit profile")
        _verify_run2_packet_crosswalk(kit_dir, snapshot, files)
        _verify_run2_real_alias_bindings(sealed)
    elif sealed.get("qualification_run") == 2:
        _verify_run2_packet_crosswalk(kit_dir, snapshot, files)
    return snapshot


def _verify_kit_manifest(kit_dir: Path) -> dict[str, Any]:
    """Read the verified crosswalk; a readable legacy manifest is not a Run-2 receipt."""
    return _verify_kit_snapshot(kit_dir).sealed


def _validate_response_map(
    path: Path, expected_aliases: set[str], *, label: str
) -> dict[str, dict[str, Any]]:
    rows = list(_iter_jsonl_strict(path))
    by_alias: dict[str, dict[str, Any]] = {}
    for idx, row in enumerate(rows, start=1):
        if (bad := _contains_bracket_key(row)) is not None:
            raise ValueError(f"STOP: forbidden bracket key {bad!r} in {label} line {idx}")
        alias = row.get("alias_id")
        if not isinstance(alias, str) or alias not in expected_aliases:
            raise ValueError(f"STOP: unknown or missing alias_id {alias!r} in {label} line {idx}")
        if alias in by_alias:
            raise ValueError(f"STOP: duplicate alias_id {alias!r} in {label}")
        status = str(row.get("status") or "ok").strip().casefold()
        h_val = row.get("h_base")
        is_hold = status == "hold"
        if is_hold:
            if h_val is not None:
                raise ValueError(f"STOP: hold entry {alias!r} in {label} must have h_base=None")
        else:
            if (
                isinstance(h_val, bool)
                or type(h_val) is not int
                or h_val < 0
                or h_val > 100
                or h_val % 5 != 0
            ):
                raise ValueError(f"STOP: invalid h_base {h_val!r} in {label} line {idx}")
        raw_ps = row.get("player_scaling")
        if not isinstance(raw_ps, Mapping):
            raise ValueError(f"STOP: missing player_scaling object in {label} line {idx}")
        validated_ps = player_scaling.validate_player_scaling(raw_ps)
        if validated_ps["deltas"]["6"] != 0:
            raise ValueError(f"STOP: anchor deltas['6'] must be 0 in {label} line {idx}")
        if row.get("semantics_ok") is not True:
            raise ValueError(f"STOP: semantics_ok must be True in {label} line {idx}")
        by_alias[alias] = {**row, "is_hold": is_hold, "player_scaling": validated_ps}

    missing = expected_aliases - set(by_alias)
    if missing:
        raise ValueError(f"STOP: missing {len(missing)} aliases in {label}")
    return by_alias


def _build_adjudicated_row(
    rec: Mapping[str, Any],
    ra: Mapping[str, Any],
    rb: Mapping[str, Any],
    *,
    deck: str,
    is_land: bool,
) -> tuple[dict[str, Any], bool]:
    spread = abs(int(ra["h_base"]) - int(rb["h_base"]))
    ps_a = ra["player_scaling"]
    ps_b = rb["player_scaling"]
    dir_match = ps_a["direction"] == ps_b["direction"]
    max_delta_diff = max(
        abs(int(ps_a["deltas"][str(seat)]) - int(ps_b["deltas"][str(seat)]))
        for seat in player_scaling.SUPPORTED_PLAYERS
    )
    if spread <= 10 and dir_match and max_delta_diff <= 5:
        merged_ps: dict[str, Any] | None = None
        if ps_a["deltas"] == ps_b["deltas"]:
            merged_ps = dict(ps_a)
        else:
            raw_deltas: dict[str, int] = {}
            for seat in player_scaling.SUPPORTED_PLAYERS:
                key = str(seat)
                if seat == player_scaling.ANCHOR_PLAYERS:
                    raw_deltas[key] = 0
                else:
                    raw_deltas[key] = (
                        round(((int(ps_a["deltas"][key]) + int(ps_b["deltas"][key])) / 2.0) / 5.0)
                        * 5
                    )
            try:
                merged_ps = dict(
                    player_scaling.validate_player_scaling({**ps_a, "deltas": raw_deltas})
                )
            except ValueError:
                merged_ps = None
        if merged_ps is not None:
            mid = round(((int(ra["h_base"]) + int(rb["h_base"])) / 2.0) / 5.0) * 5
            return (
                {
                    "oracle_id": rec["oracle_id"],
                    "name": rec["name"],
                    "deck": deck,
                    "land": is_land,
                    "status": "reviewed",
                    "h_base": mid,
                    "player_scaling": merged_ps,
                },
                True,
            )
    return (
        {
            "oracle_id": rec["oracle_id"],
            "name": rec["name"],
            "deck": deck,
            "land": is_land,
            "status": "hold",
            "h_base": None,
            "limit": "Unresolved rater disagreement; held unqualified pending manual adjudication.",
        },
        False,
    )


def _adjudicate_nonland_panels(
    records: Sequence[Mapping[str, Any]],
    rater_a_responses: Path,
    rater_b_responses: Path,
    deck: Literal["chulane", "tam"],
) -> tuple[dict[str, dict[str, int]], list[dict[str, Any]], int, int]:
    """Use exactly the same four fixed panels for both adjudication protocols."""
    t1_records = [r for r in records if r["track"] == "track1_nonland"]
    if len(t1_records) != TRACK1_TOTAL_REQUIRED:
        raise ValueError(
            f"STOP: Track 1 nonland panel incomplete: expected {TRACK1_TOTAL_REQUIRED} cards, "
            f"got {len(t1_records)}"
        )
    t1_a = _validate_response_map(
        rater_a_responses, {r["alias_a"] for r in t1_records}, label="track1_rater_a"
    )
    t1_b = _validate_response_map(
        rater_b_responses, {r["alias_b"] for r in t1_records}, label="track1_rater_b"
    )

    # Evaluate 4 nonland panels (2 Chulane, 2 TAM): fixed 4x12, >=10/12 aligned, <=2 severe spreads, max 8 one-sided
    panel_metrics: dict[str, dict[str, int]] = {}
    verified_rows: list[dict[str, Any]] = []
    qualified_row_count = 0
    unqualified_hold_row_count = 0
    for rec in t1_records:
        ra = t1_a[rec["alias_a"]]
        rb = t1_b[rec["alias_b"]]
        if ra["is_hold"] or rb["is_hold"]:
            raise ValueError(f"STOP: Track 1 panel HOLD triggered on {rec['oracle_id']}")
        ha, hb = int(ra["h_base"]), int(rb["h_base"])
        spread = abs(ha - hb)
        key = f"{rec['commander']}_p{rec['panel_number']}"
        st = panel_metrics.setdefault(
            key, {"count": 0, "aligned_10": 0, "severe_20": 0, "higher_a": 0, "higher_b": 0}
        )
        st["count"] += 1
        if spread <= 10:
            st["aligned_10"] += 1
        if spread >= 20:
            st["severe_20"] += 1
        if ha > hb:
            st["higher_a"] += 1
        elif hb > ha:
            st["higher_b"] += 1
        if rec["commander"] == deck:
            row_out, is_qualified = _build_adjudicated_row(rec, ra, rb, deck=deck, is_land=False)
            verified_rows.append(row_out)
            if is_qualified:
                qualified_row_count += 1
            else:
                unqualified_hold_row_count += 1
    if set(panel_metrics.keys()) != set(TRACK1_PANELS_REQUIRED) or any(
        st["count"] != TRACK1_PANEL_SIZE for st in panel_metrics.values()
    ):
        raise ValueError(
            f"STOP: Track 1 nonland panel incomplete: expected 4x{TRACK1_PANEL_SIZE}, got {panel_metrics}"
        )
    for panel_key, st in panel_metrics.items():
        if st["aligned_10"] < TRACK1_ALIGNED_MIN or st["severe_20"] > TRACK1_SEVERE_MAX:
            raise ValueError(f"STOP: Track 1 nonland panel {panel_key} failed gate: {st}")
        if max(st["higher_a"], st["higher_b"]) > TRACK1_ONE_SIDED_MAX:
            raise ValueError(
                f"STOP: Track 1 nonland panel {panel_key} failed anti-bias gate "
                f"(max one-sided > {TRACK1_ONE_SIDED_MAX}): {st}"
            )
    return panel_metrics, verified_rows, qualified_row_count, unqualified_hold_row_count


def adjudicate(
    *,
    kit_dir: Path,
    rater_a_responses: Path,
    rater_b_responses: Path,
    custodian_attestation: Path,
    out_receipt: Path,
    deck: Literal["chulane", "tam"] = "chulane",
    owner_l3_decision_ref: str = "2026-12-17 L3",
    l2_a_responses: Path | None = None,
    l2_b_responses: Path | None = None,
    l4_a_responses: Path | None = None,
    l4_b_responses: Path | None = None,
    holdout_a_responses: Path | None = None,
    holdout_b_responses: Path | None = None,
    out_dataset: Path | None = None,
    qualification_run: Literal[1, 2] | None = None,
    run1_exclusions: Path | None = None,
    run1_exclusions_sha256: str | None = None,
) -> dict[str, Any]:
    """Fail-closed verifier and receipt generator for external qualification runs."""
    if deck not in ("chulane", "tam"):
        raise ValueError(f"unsupported deck {deck!r}")
    kit = _verify_kit_snapshot(kit_dir)
    sealed = kit.sealed
    if (
        "prospective_binding" in sealed
        or "qualification_profile" in sealed
        or (kit_dir / "PROSPECTIVE_PRIVATE.md").exists()
        or str(sealed.get("seed", "")).startswith("cpl-2108-prospective-")
        or any(
            isinstance(row, Mapping)
            and (
                str(row.get("alias_a", "")).startswith("rpa-nl-")
                or str(row.get("alias_b", "")).startswith("rpb-nl-")
            )
            for row in sealed.get("records", ())
        )
    ):
        raise ValueError("STOP: prospective kits cannot use the historical adjudicator output path")
    sealed_run = sealed.get("qualification_run", 1)
    if type(sealed_run) is not int or sealed_run not in (1, 2):
        raise ValueError("STOP: invalid sealed qualification run")
    if qualification_run is not None and (
        type(qualification_run) is not int or qualification_run != sealed_run
    ):
        raise ValueError("STOP: requested qualification run does not match the sealed kit")
    run2_metadata: dict[str, Any] = {}
    if sealed_run == 2:
        pinned_run1 = _load_pinned_run1_exclusions(
            run1_exclusions, run1_exclusions_sha256, kit_dir=kit_dir
        )
        if sealed.get("run1_exclusions_sha256") != run1_exclusions_sha256:
            raise ValueError(
                "STOP: sealed Run-1 exclusions SHA-256 does not match the supplied pin"
            )
        overlap = _check_run1_overlap(sealed["records"], pinned_run1)
        _verify_run2_real_alias_bindings(sealed)
        if sealed.get("run1_overlap_by_track") != overlap:
            raise ValueError("STOP: Run-1 overlap counters do not match the sealed records")
        run2_metadata = {
            "qualification_run": 2,
            "run1_exclusions_sha256": run1_exclusions_sha256,
            "run1_overlap_by_track": overlap,
        }
    elif run1_exclusions is not None or run1_exclusions_sha256 is not None:
        raise ValueError("STOP: Run-1 register options require a sealed qualification Run 2")

    att_bytes = custodian_attestation.read_bytes()
    att_sha = _sha256_bytes(att_bytes)
    att = _loads_strict(att_bytes.decode("utf-8"))
    if not isinstance(att, Mapping):
        raise ValueError("STOP: custodian_attestation must be a JSON object")
    if (bad := _contains_bracket_key(att)) is not None:
        raise ValueError(f"STOP: forbidden bracket key {bad!r} in custodian_attestation")
    if att.get("custodian_verified") is not True or att.get("isolation_verified") is not True:
        raise ValueError("STOP: custodian_verified and isolation_verified must be strictly True")
    if att.get("prior_exposure_exclusions_verified") is not True:
        raise ValueError(
            "STOP: independent custodian must attest prior_exposure_exclusions_verified=True before dispatch"
        )
    if att.get("c3_c4_counted_as_fresh") is not False:
        raise ValueError("STOP: c3_c4_counted_as_fresh must be strictly False")
    if sealed_run == 2:
        if att.get("run1_exclusions_sha256") != run1_exclusions_sha256:
            raise ValueError(
                "STOP: custodian attestation must bind the same Run-1 exclusions SHA-256"
            )
        if att.get("run2_kit_manifest_sha256") != kit.manifest_sha256:
            raise ValueError(
                "STOP: custodian attestation must bind the sealed Run-2 kit manifest SHA-256"
            )
    fam_a = att.get("family_a_id")
    fam_b = att.get("family_b_id")
    if (
        not isinstance(fam_a, str)
        or not fam_a.strip()
        or not isinstance(fam_b, str)
        or not fam_b.strip()
        or fam_a.strip().casefold() == fam_b.strip().casefold()
    ):
        raise ValueError("STOP: distinct family_a_id and family_b_id required")
    checks = att.get("checks")
    if (
        not isinstance(checks, Mapping)
        or set(checks.keys()) != first_read_2108.CHECKS
        or not all(val is True for val in checks.values())
    ):
        raise ValueError("STOP: custodian_attestation must confirm all 6 first_read_2108 checks")
    if att.get("option_a_followup_status") != "PASS":
        raise ValueError("STOP: custodian_attestation option_a_followup_status must be 'PASS'")

    records = sealed["records"]
    panel_metrics, verified_rows, qualified_row_count, unqualified_hold_row_count = (
        _adjudicate_nonland_panels(records, rater_a_responses, rater_b_responses, deck)
    )

    # Track 2 land alternative evaluation
    track2_paths = (
        l2_a_responses,
        l2_b_responses,
        l4_a_responses,
        l4_b_responses,
        holdout_a_responses,
        holdout_b_responses,
    )
    provided_count = sum(1 for p in track2_paths if p is not None)
    if 0 < provided_count < len(track2_paths):
        raise ValueError("STOP: partial Track 2 submissions provided; pass all 6 or none for L3")

    land_passed = False
    track2_summary: dict[str, Any] = {"status": "NOT_RUN"}
    if provided_count == len(track2_paths):
        if (
            sealed.get("kit_scope") == rating_release_gate.SCOPE_NONLAND_L3
            or sealed.get("track2_included") is False
        ):
            raise ValueError(
                "STOP: kit was built for nonland_only_l3 and contains no Track 2 land packets"
            )
        if att.get("holdout_eligibility_verified") is not True:
            raise ValueError(
                "STOP: independent custodian must attest holdout_eligibility_verified=True before Track 2 dispatch"
            )
        assert l2_a_responses and l2_b_responses and l4_a_responses and l4_b_responses
        assert holdout_a_responses and holdout_b_responses

        all_l2 = [r for r in records if r["track"] == "track2_l2"]
        all_l4 = [r for r in records if r["track"] == "track2_l4"]
        all_ho = [r for r in records if r["track"] == "track2_holdout"]
        covered = {r.get("commander") for r in all_l2 + all_l4 + all_ho}
        l2_recs = [r for r in all_l2 if r.get("commander") == deck]
        l4_recs = [r for r in all_l4 if r.get("commander") == deck]
        ho_recs = [r for r in all_ho if r.get("commander") == deck]
        if covered != {deck} or not l2_recs or not l4_recs or not ho_recs:
            raise ValueError(
                f"STOP: Track 2 land evidence is bound to commander(s) "
                f"{sorted(str(c) for c in covered)}, not {deck!r}; "
                f"cannot emit full land release for {deck!r}"
            )

        # L2: fixed 12 scenarios, strict 12/12 including all expected_direction values (also neutral)
        if len(l2_recs) != TRACK2_L2_REQUIRED:
            raise ValueError(
                f"STOP: Track 2 L2 panel incomplete: expected {TRACK2_L2_REQUIRED} scenarios, "
                f"got {len(l2_recs)}"
            )
        l2_a = _validate_response_map(
            l2_a_responses, {r["alias_a"] for r in l2_recs}, label="track2_l2_rater_a"
        )
        l2_b = _validate_response_map(
            l2_b_responses, {r["alias_b"] for r in l2_recs}, label="track2_l2_rater_b"
        )
        l2_ok = 0
        for rec in l2_recs:
            ra = l2_a[rec["alias_a"]]
            rb = l2_b[rec["alias_b"]]
            if ra["is_hold"] or rb["is_hold"]:
                raise ValueError(f"STOP: L2 scenario {rec['scenario_id']} returned HOLD")
            ha, hb = int(ra["h_base"]), int(rb["h_base"])
            exp_dir = rec.get("expected_direction")
            if not isinstance(exp_dir, str) or exp_dir not in player_scaling.SCALING_DIRECTIONS:
                raise ValueError(
                    f"STOP: L2 scenario {rec.get('scenario_id')!r} missing valid registered expected_direction"
                )
            dir_ok = (
                ra["player_scaling"]["direction"] == exp_dir
                and rb["player_scaling"]["direction"] == exp_dir
            )
            if (
                dir_ok
                and abs(ha - hb) <= 10
                and rec["min_h"] <= ha <= rec["max_h"]
                and rec["min_h"] <= hb <= rec["max_h"]
            ):
                l2_ok += 1
        if l2_ok != TRACK2_L2_REQUIRED:
            raise ValueError(
                f"STOP: Track 2 L2 gate requires {TRACK2_L2_REQUIRED}/{TRACK2_L2_REQUIRED}, got {l2_ok}"
            )

        # L4: fixed 2 x 12 synthetic panels, >= 10/12 each
        l4_totals = Counter(int(rec["panel_number"]) for rec in l4_recs)
        if (
            len(l4_recs) != TRACK2_L4_TOTAL_REQUIRED
            or set(l4_totals.keys()) != {1, 2}
            or l4_totals[1] != TRACK2_L4_PANEL_SIZE
            or l4_totals[2] != TRACK2_L4_PANEL_SIZE
        ):
            raise ValueError(
                f"STOP: Track 2 L4 panel incomplete: expected 2x{TRACK2_L4_PANEL_SIZE}="
                f"{TRACK2_L4_TOTAL_REQUIRED} lands, got {dict(l4_totals)}"
            )
        if sealed_run != 2:
            _verify_l4_revision(sealed, l4_recs, kit.packets)
        l4_a = _validate_response_map(
            l4_a_responses, {r["alias_a"] for r in l4_recs}, label="track2_l4_rater_a"
        )
        l4_b = _validate_response_map(
            l4_b_responses, {r["alias_b"] for r in l4_recs}, label="track2_l4_rater_b"
        )
        l4_counts: Counter[int] = Counter()
        for rec in l4_recs:
            panel_num = int(rec["panel_number"])
            ra = l4_a[rec["alias_a"]]
            rb = l4_b[rec["alias_b"]]
            if ra["is_hold"] or rb["is_hold"]:
                raise ValueError(f"STOP: L4 synthetic land {rec['synthetic_id']} returned HOLD")
            if abs(int(ra["h_base"]) - int(rb["h_base"])) <= 10:
                l4_counts[panel_num] += 1
        if l4_counts[1] < TRACK2_L4_PASS_MIN or l4_counts[2] < TRACK2_L4_PASS_MIN:
            raise ValueError(
                f"STOP: Track 2 L4 gate requires >={TRACK2_L4_PASS_MIN}/{TRACK2_L4_PANEL_SIZE} "
                f"per panel, got P1={l4_counts[1]}, P2={l4_counts[2]}"
            )

        # Holdout: fixed 15 real unexposed commander nonbasic lands, fixed >= 13/15 threshold
        if len(ho_recs) != TRACK2_HOLDOUT_REQUIRED:
            raise ValueError(
                f"STOP: Track 2 Holdout panel incomplete: expected {TRACK2_HOLDOUT_REQUIRED} lands, "
                f"got {len(ho_recs)}"
            )
        ho_a = _validate_response_map(
            holdout_a_responses, {r["alias_a"] for r in ho_recs}, label="track2_holdout_rater_a"
        )
        ho_b = _validate_response_map(
            holdout_b_responses, {r["alias_b"] for r in ho_recs}, label="track2_holdout_rater_b"
        )
        ho_ok = 0
        for rec in ho_recs:
            ra = ho_a[rec["alias_a"]]
            rb = ho_b[rec["alias_b"]]
            if ra["is_hold"] or rb["is_hold"]:
                raise ValueError(f"STOP: Holdout {deck} land {rec['oracle_id']} returned HOLD")
            if abs(int(ra["h_base"]) - int(rb["h_base"])) <= 10:
                ho_ok += 1
            row_out, is_qualified = _build_adjudicated_row(rec, ra, rb, deck=deck, is_land=True)
            verified_rows.append(row_out)
            if is_qualified:
                qualified_row_count += 1
            else:
                unqualified_hold_row_count += 1
        if ho_ok < TRACK2_HOLDOUT_PASS_MIN:
            raise ValueError(
                f"STOP: Track 2 Holdout gate requires >={TRACK2_HOLDOUT_PASS_MIN}/"
                f"{TRACK2_HOLDOUT_REQUIRED}, got {ho_ok}/{len(ho_recs)}"
            )

        land_passed = True
        track2_summary = {
            "status": "PASS",
            "commander": deck,
            "l2_passed": l2_ok,
            "l4_panel1_passed": l4_counts[1],
            "l4_panel2_passed": l4_counts[2],
            "holdout_passed": ho_ok,
        }

    # Include Carpet HOLD row cleanly if deck == "chulane"
    if deck == "chulane":
        verified_rows.append(
            {
                "oracle_id": qr.CARPET_OF_FLOWERS_OID,
                "name": "Carpet of Flowers",
                "deck": "chulane",
                "land": False,
                "status": "hold",
                "h_base": None,
            }
        )
        unqualified_hold_row_count += 1

    dataset_bytes = (
        "\n".join(json.dumps(r, ensure_ascii=False) for r in verified_rows) + "\n"
    ).encode("utf-8")
    dataset_sha = _sha256_bytes(dataset_bytes)

    scope = rating_release_gate.SCOPE_FULL if land_passed else rating_release_gate.SCOPE_NONLAND_L3
    gates_payload = {
        gate_name: {"status": "PASS", "detail": "Verified via qualification_kit_2108 adjudicate"}
        for gate_name in rating_release_gate.REQUIRED_GATES
    }
    if not land_passed:
        gates_payload["fresh_land_panels_qualified"] = {
            "status": "NOT_RUN",
            "detail": "Track 2 TAM land calibration pending under Option L3 nonland-first release.",
        }

    receipt: dict[str, Any] = {
        "schema": rating_release_gate.RECEIPT_SCHEMA,
        **run2_metadata,
        "generated_at_utc": datetime.now(UTC).isoformat(),
        "deck": deck,
        "bracket_scoring_removed": True,
        "supported_players": [4, 5, 6, 7, 8],
        "anchor_players": 6,
        "focus_players": [6, 7, 8],
        "qualification_scope": scope,
        "land_evidence_commander": deck if land_passed else None,
        "qualified_row_count": qualified_row_count,
        "unqualified_hold_row_count": unqualified_hold_row_count,
        "c3_c4_counted_as_fresh": False,
        "h_only_tier_rule": True,
        "carpet_of_flowers_chulane_hold_preserved": True,
        "family_a_id": fam_a,
        "family_b_id": fam_b,
        "dataset_sha256": dataset_sha,
        "manifest_sha256": kit.manifest_sha256,
        "custodian_attestation_sha256": att_sha,
        "family_a_attestation_sha256": _sha256_file(rater_a_responses),
        "family_b_attestation_sha256": _sha256_file(rater_b_responses),
        "gates": gates_payload,
        "track1_panel_summary": panel_metrics,
        "track2_land_summary": track2_summary,
    }
    if scope == rating_release_gate.SCOPE_NONLAND_L3:
        receipt["owner_l3_decision_ref"] = owner_l3_decision_ref
        receipt["land_lane_hold"] = True

    gate_check = rating_release_gate.evaluate_release_gate(deck, 6, receipt=receipt)
    if gate_check["nonland_sf_tiers_enabled"] is not True:
        raise ValueError(
            f"STOP: emitted receipt rejected by release gate: {gate_check['blocking_gates']}"
        )

    if out_dataset is not None:
        _atomic_write_text(out_dataset, dataset_bytes.decode("utf-8"))
    _atomic_write_text(out_receipt, json.dumps(receipt, indent=2, ensure_ascii=False) + "\n")
    return receipt


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_build = sub.add_parser("build-kit")
    p_build.add_argument("--chulane-relevant", type=Path, required=True)
    p_build.add_argument("--tam-relevant", type=Path, required=True)
    p_build.add_argument("--oracle", type=Path, required=True)
    p_build.add_argument("--out-dir", type=Path, required=True)
    p_build.add_argument("--wheel-zip", type=Path, default=None)
    p_build.add_argument("--tam51-zip", type=Path, default=None)
    p_build.add_argument("--no-verify-wheel-sha", action="store_true")
    p_build.add_argument(
        "--extra-exclude-file",
        type=Path,
        action="append",
        default=[],
        help="Optional JSON or text file with extra exposed Oracle IDs to exclude (repeatable).",
    )
    p_build.add_argument("--seed", default="cpl-2108-kit-20261217")
    p_build.add_argument(
        "--scope",
        choices=sorted(VALID_KIT_SCOPES),
        default=rating_release_gate.SCOPE_FULL,
    )

    p_adj = sub.add_parser("adjudicate")
    p_adj.add_argument("--kit-dir", type=Path, required=True)
    p_adj.add_argument("--rater-a-responses", type=Path, required=True)
    p_adj.add_argument("--rater-b-responses", type=Path, required=True)
    p_adj.add_argument("--custodian-attestation", type=Path, required=True)
    p_adj.add_argument("--out-receipt", type=Path, required=True)
    p_adj.add_argument("--out-dataset", type=Path, default=None)
    p_adj.add_argument("--deck", choices=["chulane", "tam"], default="chulane")
    p_adj.add_argument("--owner-l3-decision-ref", default="2026-12-17 L3")
    p_adj.add_argument("--l2-a", type=Path, default=None)
    p_adj.add_argument("--l2-b", type=Path, default=None)
    p_adj.add_argument("--l4-a", type=Path, default=None)
    p_adj.add_argument("--l4-b", type=Path, default=None)
    p_adj.add_argument("--holdout-a", type=Path, default=None)
    p_adj.add_argument("--holdout-b", type=Path, default=None)
    for subparser, default_run in ((p_build, 1), (p_adj, None)):
        subparser.add_argument("--qualification-run", type=int, choices=(1, 2), default=default_run)
        subparser.add_argument("--run1-exclusions", type=Path)
        subparser.add_argument(
            "--run1-exclusions-sha256",
            help="Expected private Run-1 register SHA-256 from the independent custodian.",
        )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    if args.cmd == "build-kit":
        extra_exclude_ids: set[str] = set()
        for excl_path in args.extra_exclude_file:
            extra_exclude_ids.update(_load_extra_exclude_ids(excl_path))
        summary = build_kit(
            chulane_relevant_jsonl=args.chulane_relevant,
            tam_relevant_jsonl=args.tam_relevant,
            oracle_path=args.oracle,
            out_dir=args.out_dir,
            wheel_zip=args.wheel_zip,
            tam51_zip=args.tam51_zip,
            verify_wheel_sha=not args.no_verify_wheel_sha,
            extra_exclude_ids=sorted(extra_exclude_ids),
            qualification_run=args.qualification_run,
            run1_exclusions=args.run1_exclusions,
            run1_exclusions_sha256=args.run1_exclusions_sha256,
            seed=args.seed,
            kit_scope=args.scope,
        )
        print(json.dumps(summary, indent=2))
        return 0
    if args.cmd == "adjudicate":
        receipt = adjudicate(
            kit_dir=args.kit_dir,
            rater_a_responses=args.rater_a_responses,
            rater_b_responses=args.rater_b_responses,
            custodian_attestation=args.custodian_attestation,
            out_receipt=args.out_receipt,
            out_dataset=args.out_dataset,
            deck=args.deck,
            owner_l3_decision_ref=args.owner_l3_decision_ref,
            l2_a_responses=args.l2_a,
            l2_b_responses=args.l2_b,
            l4_a_responses=args.l4_a,
            l4_b_responses=args.l4_b,
            holdout_a_responses=args.holdout_a,
            holdout_b_responses=args.holdout_b,
            qualification_run=args.qualification_run,
            run1_exclusions=args.run1_exclusions,
            run1_exclusions_sha256=args.run1_exclusions_sha256,
        )
        print(json.dumps(receipt, indent=2))
        return 0
    return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
