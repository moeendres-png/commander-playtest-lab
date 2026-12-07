#!/usr/bin/env python3
"""Deterministic builder for Chulane Rating v4.1 dataset (data/card_understanding/card_understanding_v4.jsonl).

Refs #2108. Implements the Owner-approved 4-layer architecture (2026-12-07,
``docs/analysis-reports/rating_v4_1_festlegung_und_handover_20261207.md``):
- Preserves all frozen Rating v4 Final raw inputs/outputs untouched.
- Never modifies archived ``card_understanding_v2_1.jsonl`` or ``pooled.jsonl``.
- Primary display judgement: ``band`` (S/A/B/C/D/F) + ``H_hol`` (panel median of ``G_hol``
  scored in steps of 5 AFTER the structured K1-K5 + N_risk analysis; explicitly labelled
  as exploratory calibration decision per Owner GO 2026-12-07).
- Separate risk axis: ``N_risk`` + ``n_risk_band`` (not double-subtracted in ``H_hol``).
- Full audit trail preserved: ``G_ref`` / ``H_ref``, ``G_ref_pre``, ``G_nodbl``, all 6
  criterion medians, individual rater scores (R1/R2/R3), ``spannweite``, ``marke``,
  ``konsistenz_delta``, arbitration metadata, 80-claim audit flags, and deterministic
  sub-package tags derived from ``data/decks/chulane_current.txt`` and Oracle text.

Pure Python standard library, byte-deterministic, neutral (no model, vendor, or personal names).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import statistics
import sys
from collections import Counter
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

SCHEMA_ROW = "card-understanding-v4-1"
SCHEMA_META = "card-understanding-v4-meta-1"
DATASET_VERSION = "v4.1"
DATASET_RUBRIC = "chulane-rubric-v4-final-k1k5"
DATASET_COMMANDER = "Chulane, Teller of Tales"
DATASET_BRACKET = 3
SPREAD_FLOOR = 8
NOISE_GATE = 10

CRITERIA: tuple[str, ...] = ("K1", "K2", "K3", "K4", "K5", "N_risk")
PANEL_RATERS: tuple[str, ...] = ("R1", "R2", "R3")

# Transparent regex patterns detecting Oracle-text reliance on deck sub-packages.
_SUBPKG_CLUE_PAYOFF_RE = re.compile(
    r"\b(?:clue|clues|investigate)\b",
    re.IGNORECASE,
)
_SUBPKG_ARTIFACT_PAYOFF_RE = re.compile(
    r"\b(?:artifacts? you control|affinity for artifacts|metalcraft|"
    r"control (?:\w+ or more |an )?artifact|sacrifice an artifact|"
    r"whenever an artifact|improvise|tap two untapped artifacts|"
    r"activated abilities of artifacts|enchant artifact)\b",
    re.IGNORECASE,
)
_SUBPKG_TOKEN_PAYOFF_RE = re.compile(
    r"\b(?:if one or more tokens would be created|tokens? you control|"
    r"if a creature token entered|if you created a token this turn|"
    r"sacrifice a token|populate|whenever you create|"
    r"if you would create a clue, food, or treasure token)\b",
    re.IGNORECASE,
)
_SUBPKG_AURA_EQUIP_RE = re.compile(
    r"\b(?:search your library for an aura or equipment|"
    r"aura or equipment card|auras? and/or equipment|enchanted creature you control)\b",
    re.IGNORECASE,
)
_SUBPKG_FOOD_TREASURE_RE = re.compile(
    r"\b(?:food tokens?|treasure tokens?|sacrifice a food|sacrifice a treasure)\b",
    re.IGNORECASE,
)


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def compact_json(obj: object) -> str:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def pretty_json(obj: object) -> str:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, indent=2) + "\n"


def score_band(value: float) -> str:
    """Six-tier deckbuilding band matching GUIDE_v4_final.md boundaries."""
    if value >= 90.0 - 1e-9:
        return "S"
    if value >= 75.0 - 1e-9:
        return "A"
    if value >= 60.0 - 1e-9:
        return "B"
    if value >= 45.0 - 1e-9:
        return "C"
    if value >= 25.0 - 1e-9:
        return "D"
    return "F"


def risk_band(n_risk: float) -> str:
    """Four-step descriptive risk category for separate N_risk display."""
    if n_risk >= 70.0 - 1e-9:
        return "sehr_hoch"
    if n_risk >= 50.0 - 1e-9:
        return "hoch"
    if n_risk >= 25.0 - 1e-9:
        return "mittel"
    return "niedrig"


def span_mark(span: float) -> str:
    if span < 10.0 - 1e-9:
        return "scharf"
    if span < 15.0 - 1e-9:
        return "mittel"
    return "unscharf"


def calc_g_nodbl(kmed: Mapping[str, float], art: str) -> float:
    """Anti-double-counting deterministic formula: core + 0.35 * K3_sym (N_risk reported separately)."""
    k1 = float(kmed["K1"])
    k2 = float(kmed["K2"])
    k3 = float(kmed["K3"])
    k4 = float(kmed["K4"])
    k5 = float(kmed["K5"])
    if art == "land":
        core = 0.30 * k1 + 0.30 * k2 + 0.15 * k4 + 0.25 * k5
    else:
        core = 0.30 * k1 + 0.25 * k2 + 0.20 * k4 + 0.25 * k5
    return round(max(0.0, min(100.0, core + 0.35 * k3)), 4)


def parse_deck_names(deck_path: Path) -> set[str]:
    names: set[str] = set()
    for raw_line in deck_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or line in {"Commander", "Deck", "Sideboard"}:
            continue
        parts = line.split(" ", 1)
        if len(parts) == 2 and parts[0].isdigit():
            names.add(parts[1].strip())
        else:
            names.add(line)
    return names


def is_in_deck(card_name: str, deck_names: set[str]) -> bool:
    if card_name in deck_names:
        return True
    if " // " in card_name:
        front = card_name.split(" // ", 1)[0].strip()
        return front in deck_names
    return False


def parse_input_blocks(inputs_dir: Path) -> dict[str, dict[str, Any]]:
    """Extract deterministic metadata (roles, game_changer, oracle_text, type_line) from R1 frozen inputs."""
    meta: dict[str, dict[str, Any]] = {}
    for fp in sorted(inputs_dir.glob("input_fullrun_R1_*.jsonl")):
        for line in fp.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            obj = json.loads(line)
            oid = str(obj["oracle_id"])
            cb = str(obj["card_block"])
            lines = cb.splitlines()
            ot_lines: list[str] = []
            in_ot = False
            type_line = ""
            mana_cost = ""
            main_role = "none"
            roles: list[str] = []
            for ln in lines:
                if ln.startswith("Oracle text:"):
                    in_ot = True
                    continue
                if in_ot:
                    if ln.startswith("  "):
                        ot_lines.append(ln.strip())
                    else:
                        in_ot = False
                if ln.startswith("Type line:"):
                    type_line = ln.split(":", 1)[1].split("|", 1)[0].strip()
                elif ln.startswith("Mana cost:"):
                    mana_cost = ln.split(":", 1)[1].split("|", 1)[0].strip()
                elif ln.startswith("Roles "):
                    after = ln.split(":", 1)[1].strip()
                    if " | main:" in after:
                        rlist, mr = after.split(" | main:", 1)
                        main_role = mr.strip()
                        roles = [x.strip() for x in rlist.split(";") if x.strip()]
                    else:
                        roles = [
                            x.strip() for x in after.split(";") if x.strip() and x.strip() != "none"
                        ]
            meta[oid] = {
                "game_changer": "Game Changer: yes" in cb,
                "oracle_text": "\n".join(ot_lines),
                "type_line": type_line,
                "mana_cost": mana_cost,
                "main_role": main_role,
                "roles": sorted(set(roles)),
            }
    return meta


def load_raw_rater_scores(rater_dir: Path) -> dict[str, dict[str, dict[str, float]]]:
    """Return {oracle_id: {rater: {criterion: value}}} for all 3 panel raters."""
    out: dict[str, dict[str, dict[str, float]]] = {}
    for rater in PANEL_RATERS:
        for fp in sorted(rater_dir.glob(f"output_fullrun_{rater}_*.jsonl")):
            for line in fp.read_text(encoding="utf-8").splitlines():
                if not line.strip():
                    continue
                obj = json.loads(line)
                oid = str(obj["oracle_id"])
                out.setdefault(oid, {})[rater] = {
                    str(k): float(v) for k, v in obj["scores"].items()
                }
    return out


def detect_subpackage_tags(
    oracle_text: str,
    art: str,
    k3: float,
    g_hol: float,
    in_deck: bool,
    roles: Sequence[str],
) -> tuple[list[str], str]:
    """Deterministic sub-package classification.

    Separates true standalone ratings from cards whose printed text depends on a deck
    sub-package (such as the Clue/Investigate/Artifact-Token package in chulane_current.txt).
    """
    tags: list[str] = []
    if art != "land":
        if _SUBPKG_CLUE_PAYOFF_RE.search(oracle_text):
            tags.append("clue_investigate")
        if _SUBPKG_FOOD_TREASURE_RE.search(oracle_text):
            tags.append("artifact_tokens")
        if _SUBPKG_ARTIFACT_PAYOFF_RE.search(oracle_text):
            tags.append("artifact_density")
        if _SUBPKG_TOKEN_PAYOFF_RE.search(oracle_text):
            tags.append("token_synergy")
        if _SUBPKG_AURA_EQUIP_RE.search(oracle_text):
            tags.append("aura_equipment")
    if "board_wipe" in roles:
        tags.append("board_wipe_class")

    # Mark cards whose base standalone rating is materially affected by lacking sub-package support.
    payoff_tags = [t for t in tags if t != "board_wipe_class"]
    if payoff_tags and (
        (in_deck and g_hol <= 55.0)
        or (
            k3 < 0.0
            and any(
                t in payoff_tags
                for t in ("clue_investigate", "artifact_density", "token_synergy", "aura_equipment")
            )
        )
    ):
        context_mode = "paket_abhaengig"
    elif "board_wipe_class" in tags:
        context_mode = "board_wipe"
    elif art == "land":
        context_mode = "land"
    else:
        context_mode = "standalone"
    return sorted(set(tags)), context_mode


def build_dataset(
    *,
    result_path: Path,
    inputs_dir: Path,
    rater_dir: Path,
    claim_audit_path: Path,
    deck_path: Path,
    out_jsonl: Path,
    out_meta: Path,
    out_sums: Path | None = None,
    pre_result_path: Path | None = None,
    adjudications_path: Path | None = None,
    arbitration_decisions_path: Path | None = None,
) -> dict[str, Any]:
    result = json.loads(result_path.read_text(encoding="utf-8"))
    cards: Mapping[str, Any] = result["cards"]
    block_meta = parse_input_blocks(inputs_dir)
    raw_scores = load_raw_rater_scores(rater_dir)
    deck_names = parse_deck_names(deck_path)

    arb_reviews: dict[str, dict[str, Any]] = {}
    if arbitration_decisions_path is not None and arbitration_decisions_path.is_file():
        arb_doc = json.loads(arbitration_decisions_path.read_text(encoding="utf-8"))
        for a_oid, a_rec in arb_doc.get("cards", {}).items():
            lead = a_rec.get("lead") or {}
            prop = a_rec.get("proposal") or {}
            s2r = a_rec.get("slot_to_rater") or {}
            flagged_slots = list(prop.get("flagged_slots") or [])
            flagged_raters = sorted(str(s2r[str(s)]) for s in flagged_slots if str(s) in s2r)
            arb_reviews[str(a_oid)] = {
                "selection": str(a_rec.get("selection", "")),
                "dispute_kind": str((a_rec.get("arbiter") or {}).get("dispute_kind", "")),
                "proposal": str(prop.get("proposal", "")),
                "decision": str(lead.get("decision", "")) if lead else "pending",
                "flagged_raters": flagged_raters,
                "immaterial_slip_raters": sorted(
                    str(x) for x in lead.get("immaterial_slip_raters", [])
                ),
                "rationale": str(lead.get("rationale", "")) if lead else "",
            }

    claim_audit = json.loads(claim_audit_path.read_text(encoding="utf-8"))
    claim_flags: dict[str, list[dict[str, Any]]] = {}
    for entry in claim_audit.get("entries", []):
        verdict = str(entry.get("verdict", ""))
        if verdict != "correct":
            claim_flags.setdefault(str(entry["oracle_id"]), []).append(
                {
                    "audit_id": str(entry["audit_id"]),
                    "rater": str(entry["rater"]),
                    "verdict": verdict,
                    "interaction": str(entry.get("interaction", "")),
                    "reason": str(entry.get("reason", "")),
                }
            )

    rows: list[dict[str, Any]] = []
    band_counts_hol: Counter[str] = Counter()
    band_counts_ref: Counter[str] = Counter()
    context_counts: Counter[str] = Counter()
    mark_counts_ref: Counter[str] = Counter()
    mark_counts_hol: Counter[str] = Counter()
    n_adjudicated = 0
    n_in_deck = 0
    n_consistency_flagged = 0

    for oid in sorted(cards.keys()):
        rec = cards[oid]
        if oid not in block_meta:
            raise ValueError(f"oracle_id {oid} missing from frozen inputs {inputs_dir}")
        if oid not in raw_scores or set(raw_scores[oid]) != set(PANEL_RATERS):
            raise ValueError(f"oracle_id {oid} missing raw panel rater outputs in {rater_dir}")
        bm = block_meta[oid]
        dropped = list(rec.get("dropped_raters", []))
        active_raters = [r for r in PANEL_RATERS if r not in dropped]
        if not active_raters:
            raise ValueError(f"oracle_id {oid} has no active raters after adjudication")

        g_hol_raters = {r: round(raw_scores[oid][r]["G_hol"]) for r in PANEL_RATERS}
        active_hol = [float(raw_scores[oid][r]["G_hol"]) for r in active_raters]
        h_hol = float(statistics.median(active_hol))
        g_hol_span = float(max(active_hol) - min(active_hol))
        g_hol_span_pre = float(max(g_hol_raters.values()) - min(g_hol_raters.values()))
        g_hol_marke = span_mark(g_hol_span)

        kmed = {k: float(rec["kriterien_median"][k]) for k in CRITERIA}
        art = str(rec["art"])
        g_ref = float(rec["G_ref"])
        g_ref_pre = float(rec["G_ref_pre"])
        h_ref = int(rec["H"])
        g_nodbl = calc_g_nodbl(kmed, art)
        delta_hol_ref = round(h_hol - g_ref, 4)
        k_flag = abs(delta_hol_ref) > 12.0
        card_name = str(rec["card"])
        in_d = is_in_deck(card_name, deck_names)
        tags, ctx_mode = detect_subpackage_tags(
            bm["oracle_text"],
            art,
            kmed["K3"],
            h_hol,
            in_d,
            bm["roles"],
        )
        band_hol = score_band(h_hol)
        band_ref = score_band(float(h_ref))

        band_counts_hol[band_hol] += 1
        band_counts_ref[band_ref] += 1
        context_counts[ctx_mode] += 1
        mark_counts_ref[str(rec["marke"])] += 1
        mark_counts_hol[g_hol_marke] += 1
        if rec.get("adjudiziert"):
            n_adjudicated += 1
        if in_d:
            n_in_deck += 1
        if k_flag:
            n_consistency_flagged += 1

        row: dict[str, Any] = {
            "schema": SCHEMA_ROW,
            "version": DATASET_VERSION,
            "rubric": DATASET_RUBRIC,
            "commander": DATASET_COMMANDER,
            "bracket": DATASET_BRACKET,
            "oracle_id": oid,
            "card": card_name,
            "art": art,
            "mana_value": float(rec["mana_value"]),
            "mana_cost": bm["mana_cost"],
            "type_line": bm["type_line"],
            "main_role": bm["main_role"],
            "roles": bm["roles"],
            "game_changer": bool(bm["game_changer"]),
            "in_active_deck": in_d,
            "subpackage_tags": tags,
            "context_mode": ctx_mode,
            "primary_metric": "H_hol",
            "H_hol": h_hol,
            "band": band_hol,
            "G_hol_raters": g_hol_raters,
            "G_hol_span": g_hol_span,
            "G_hol_span_pre": g_hol_span_pre,
            "G_hol_marke": g_hol_marke,
            "N_risk": kmed["N_risk"],
            "n_risk_band": risk_band(kmed["N_risk"]),
            "H_ref": h_ref,
            "band_ref": band_ref,
            "G_ref": g_ref,
            "G_ref_pre": g_ref_pre,
            "G_raw": float(rec["G_raw"]),
            "G_nodbl": g_nodbl,
            "konsistenz_delta": delta_hol_ref,
            "konsistenz_flag_gt12": k_flag,
            "scores": kmed,
            "scores_pre": {k: float(rec["kriterien_median_pre"][k]) for k in CRITERIA},
            "rater_G_ref": {r: float(rec["rater_G_ref"][r]) for r in PANEL_RATERS},
            "rater_scores": {
                r: {k: round(raw_scores[oid][r][k]) for k in (*CRITERIA, "G_hol")}
                for r in PANEL_RATERS
            },
            "n_rater": int(rec["n_rater"]),
            "n_rater_pre": int(rec["n_rater_pre"]),
            "spannweite": float(rec["spannweite"]),
            "spannweite_pre": float(rec["spannweite_pre"]),
            "sd": float(rec["sd"]),
            "marke": str(rec["marke"]),
            "marke_pre": str(rec["marke_pre"]),
            "vetoes": list(rec.get("vetoes", [])),
            "adjudiziert": bool(rec.get("adjudiziert", False)),
            "dropped_raters": dropped,
            "adjudication_note": rec.get("adjudication_note"),
            "arbitration_review": arb_reviews.get(oid),
            "claim_audit_flags": claim_flags.get(oid, []),
            "schicht": str(rec["schicht"]),
            "confidence": str(rec["confidence"]),
            "uncertainty": str(rec.get("uncertainty", "")),
            "reason": str(rec["reason"]),
            "notes": {str(k): str(v) for k, v in rec["notes"].items()},
            "rule_claims": list(rec["rule_claims"]),
            "representative_rater": str(rec["representative_rater"]),
            "rater_tier": "large",
        }
        rows.append(row)

    out_jsonl.parent.mkdir(parents=True, exist_ok=True)
    jsonl_text = "\n".join(compact_json(r) for r in rows) + "\n"
    out_jsonl.write_text(jsonl_text, encoding="utf-8")
    jsonl_sha = sha256_file(out_jsonl)

    sources_sha: dict[str, str] = {
        "result_post_arbitration": sha256_file(result_path),
        "claim_audit_80": sha256_file(claim_audit_path),
        "active_deck": sha256_file(deck_path),
    }
    if pre_result_path is not None and pre_result_path.is_file():
        sources_sha["result_pre_arbitration"] = sha256_file(pre_result_path)
    if adjudications_path is not None and adjudications_path.is_file():
        sources_sha["adjudications"] = sha256_file(adjudications_path)
    if arbitration_decisions_path is not None and arbitration_decisions_path.is_file():
        sources_sha["arbitration_decisions"] = sha256_file(arbitration_decisions_path)

    meta_doc: dict[str, Any] = {
        "schema": SCHEMA_META,
        "version": DATASET_VERSION,
        "rubric": DATASET_RUBRIC,
        "commander": DATASET_COMMANDER,
        "bracket": DATASET_BRACKET,
        "number_contract_class": "URTEIL",
        "owner_decision_date": "2026-12-07",
        "owner_decision_ref": "docs/analysis-reports/rating_v4_1_festlegung_und_handover_20261207.md",
        "primary_display": {
            "metric": "H_hol",
            "step": 5,
            "bands": {
                "S": [90, 100],
                "A": [75, 89],
                "B": [60, 74],
                "C": [45, 59],
                "D": [25, 44],
                "F": [0, 24],
            },
            "calibration_note": (
                "Explorative Kalibrationsentscheidung per Owner-Go 2026-12-07: G_hol-Median "
                "(5er-Schritt nach strukturierter K1-K5+N_risk-Analyse) als primäre Anzeige "
                "zur Vermeidung der Doppelbestrafung (0,80*K3_neg + 0,18*N_risk); "
                "präregistriertes G_ref und entdoppeltes G_nodbl bleiben im Datensatz erhalten."
            ),
            "separate_risk_field": "N_risk",
        },
        "spread_floor": SPREAD_FLOOR,
        "noise_gate": NOISE_GATE,
        "noise_gate_note": (
            "Unterschiede unter 10 Punkten sind kein belastbarer Rangunterschied "
            "(gestützt auf reale Fremdfamilien-MAD 6,1-6,8 aus Pilot P-B R3, n=84)."
        ),
        "panel_classification": {
            "n_raters_nominal": 3,
            "tier": "high (3 unabhängige, chargengetrennte Instanzen)",
            "family_status": (
                "R1:1-58, R2:1-58, R3:1-23 = Familie A; R3:24-58 und Retest (n=93) wurden "
                "im Laufprotokoll als Familienwechsel deklariert, tatsächliche "
                "Familien-Unabhängigkeit bleibt nach Abgleich mit Pilot P-B R3 (MAD 3,01 vs. 6,35) UNKNOWN."
            ),
        },
        "n_cards": len(rows),
        "n_in_active_deck": n_in_deck,
        "n_adjudicated": n_adjudicated,
        "n_arbitration_reviewed": len(arb_reviews),
        "n_arbitration_manual_flagged": sum(
            1 for r in arb_reviews.values() if r["decision"] == "keep_manual_flagged"
        ),
        "n_consistency_flagged_gt12": n_consistency_flagged,
        "band_counts_H_hol": {b: band_counts_hol.get(b, 0) for b in ("S", "A", "B", "C", "D", "F")},
        "band_counts_H_ref": {b: band_counts_ref.get(b, 0) for b in ("S", "A", "B", "C", "D", "F")},
        "context_mode_counts": dict(sorted(context_counts.items())),
        "mark_counts_G_ref": dict(sorted(mark_counts_ref.items())),
        "mark_counts_G_hol": dict(sorted(mark_counts_hol.items())),
        "dataset_file": out_jsonl.name,
        "dataset_sha256": jsonl_sha,
        "sources_sha256": sources_sha,
        "archived_datasets_untouched": [
            "data/card_understanding/card_understanding_v2_1.jsonl",
            "data/research/chulane_rubric_v2_20261118/second_run_full_20261122/pooled.jsonl",
        ],
    }
    out_meta.write_text(pretty_json(meta_doc), encoding="utf-8")
    meta_sha = sha256_file(out_meta)

    if out_sums is not None:
        lines = [
            f"{jsonl_sha}  {out_jsonl.name}",
            f"{meta_sha}  {out_meta.name}",
        ]
        out_sums.write_text("\n".join(lines) + "\n", encoding="utf-8")

    return meta_doc


def main(argv: Sequence[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else "")
    ap.add_argument(
        "--result",
        type=Path,
        default=Path(
            "data/research/chulane_rubric_v4_20261204/final/fullrun/fullrun_arbitration/"
            "result_fullrun_post_arbitration.json"
        ),
    )
    ap.add_argument(
        "--pre-result",
        type=Path,
        default=Path(
            "data/research/chulane_rubric_v4_20261204/final/fullrun/fullrun_run/"
            "auswertung/result_fullrun.json"
        ),
    )
    ap.add_argument(
        "--adjudications",
        type=Path,
        default=Path(
            "data/research/chulane_rubric_v4_20261204/final/fullrun/fullrun_arbitration/"
            "adjudications_fullrun.json"
        ),
    )
    ap.add_argument(
        "--arbitration-decisions",
        type=Path,
        default=Path(
            "data/research/chulane_rubric_v4_20261204/final/fullrun/fullrun_arbitration/"
            "arbitration_decisions_draft.json"
        ),
    )
    ap.add_argument(
        "--inputs-dir",
        type=Path,
        default=Path("data/research/chulane_rubric_v4_20261204/final/fullrun/fullrun_inputs"),
    )
    ap.add_argument(
        "--rater-dir",
        type=Path,
        default=Path("data/research/chulane_rubric_v4_20261204/final/fullrun/fullrun_run/raterdir"),
    )
    ap.add_argument(
        "--claim-audit",
        type=Path,
        default=Path(
            "data/research/chulane_rubric_v4_20261204/final/fullrun/fullrun_run/"
            "auswertung/claim_audit_fullrun_80.json"
        ),
    )
    ap.add_argument("--deck", type=Path, default=Path("data/decks/chulane_current.txt"))
    ap.add_argument(
        "--out-jsonl",
        type=Path,
        default=Path("data/card_understanding/card_understanding_v4.jsonl"),
    )
    ap.add_argument(
        "--out-meta",
        type=Path,
        default=Path("data/card_understanding/card_understanding_v4.meta.json"),
    )
    ap.add_argument(
        "--out-sums",
        type=Path,
        default=Path("data/card_understanding/SHA256SUMS_v4"),
    )
    args = ap.parse_args(argv)
    meta = build_dataset(
        result_path=args.result,
        pre_result_path=args.pre_result,
        adjudications_path=args.adjudications,
        arbitration_decisions_path=args.arbitration_decisions,
        inputs_dir=args.inputs_dir,
        rater_dir=args.rater_dir,
        claim_audit_path=args.claim_audit,
        deck_path=args.deck,
        out_jsonl=args.out_jsonl,
        out_meta=args.out_meta,
        out_sums=args.out_sums,
    )
    print(
        f"built {meta['n_cards']} rows -> {args.out_jsonl} (sha256={meta['dataset_sha256'][:16]}…) | "
        f"adjudicated={meta['n_adjudicated']} | in_deck={meta['n_in_active_deck']} | "
        f"context={meta['context_mode_counts']}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
