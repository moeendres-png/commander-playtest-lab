#!/usr/bin/env python3
"""Harness-Check fuer die eigene Blind-Bewertung (synthetisch + optional
eigene Datei). Prueft: (1) Validator an einem synthetischen Mini-
Universum inkl. H-Nachrechnung, (2) B4-Harness-Funktionen (ICC,
Agreement, Retest) an Known-Answer-Beispielen, (3) falls --rating
gegeben: Validator + Zellen-Summary der eigenen Datei (keine Lead-
Werte, keine Poolung, >5 % fehlend je Zelle = HOLD-Flag).

Alle synthetischen Zahlen belegen nur die Verkettung, nie echte
Bewertungen oder Gates. Pilot NOT_RUN, Produktion BLOCKED.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
# Push-Paket: B4-Harness liegt paketlokal in b4-harness/ (Kopie, Hash
# in quellen-sha256.txt); Fallback ist das Arbeitsverzeichnis-Layout.
sys.path.insert(0, str(Path(__file__).resolve().parent / "b4-harness"))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "b4-harness"))

import blind_rating_validator as v  # noqa: E402
import harness as b4  # noqa: E402


def synthetic_row(commander: str, i: int) -> dict:
    cell = {"status": "RATED", "k1": 50 + i, "k2": 50, "k3": 0, "k4": 50,
            "h": v.compute_h(50 + i, 50, 0, 50), "holistic": 50 + i,
            "confidence": "medium",
            "rationale": "Synthetische Begruendung aus Regelfakten.",
            "reason_code": None, "pod_size": 6, "sources": ["synthetic"]}
    unknown = {"status": "UNKNOWN", "k1": None, "k2": None, "k3": None,
               "k4": None, "h": None, "holistic": None, "confidence": None,
               "rationale": None, "reason_code": "FRAME_NOT_BUILT",
               "pod_size": None, "sources": None}
    return {"commander": commander, "oracle_id": f"syn-{commander}-{i}",
            "card_name": f"Synthetic {commander} {i}",
            "brackets": {"BR3": dict(cell), "BR4": dict(cell),
                         "BR5": dict(unknown)},
            "provenance": {"rater_id": "synthetic", "model_version": "syn",
                           "prompt_hash": "syn", "rated_at": "2026-12-12",
                           "blind_attestation": True,
                           "oracle_source": "synthetic"}}


def run() -> dict:
    rows = [synthetic_row("TAM", i) for i in range(4)] + \
           [synthetic_row("CHULANE", i) for i in range(6)]
    universe = [{"commander": r["commander"], "oracle_id": r["oracle_id"],
                 "card_name": r["card_name"]} for r in rows]
    val = v.validate_rows(rows, universe, expected={"TAM": 4, "CHULANE": 6})
    # B4 Known-Answer: perfekte Uebereinstimmung => ICC 1, Differenzen 0.
    matrix = [[float(10 * i)] * 3 for i in range(1, 13)]
    icc = b4.icc_2_1(matrix)
    agree = b4.agreement_gates_from_matrix(matrix, planned_rows=12, k=3)
    retest = b4.retest_gates(
        [(float(10 * i), float(10 * i), 48.0) for i in range(1, 13)],
        planned=12)
    return {
        "synthetic_validator_valid": val["valid"],
        "synthetic_validator_errors": val["errors"],
        "synthetic_cells": val["cells"],
        "b4_icc_perfect_agreement": icc,
        "b4_agreement_status": str(getattr(agree, "status", agree)),
        "b4_retest_status": str(getattr(retest, "status", retest)),
        "expected_real_universe": {"TAM": 1649, "CHULANE": 6329,
                                   "total": 7978, "bracket_cells": 23934},
        "note": "SYNTHETIC: Verkettung belegt, kein Gate, kein Claim.",
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--rating", type=Path, default=None,
                    help="eigene Blind-Bewertung (optional)")
    ap.add_argument("--universe", type=Path, default=None)
    args = ap.parse_args(argv)
    result = run()
    if args.rating:
        rows = v.load_jsonl(args.rating)
        universe = v.load_jsonl(args.universe) if args.universe else None
        result["own_rating_validation"] = v.validate_rows(
            rows, universe)  # type: ignore[arg-type]
    print(json.dumps(result, indent=1, ensure_ascii=False, default=str))
    ok = result["synthetic_validator_valid"] and \
        result["b4_icc_perfect_agreement"] == 1.0
    if args.rating:
        ok = ok and result["own_rating_validation"]["valid"]
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
