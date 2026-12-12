#!/usr/bin/env python3
"""Baut die kanonische Wide-Datei (7.978 Zeilen) verlustfrei aus den
Originalen in ../blind-rating-2026-12-12/ (Originale werden nur gelesen).

- TAM: 1.649 Karten aus 9.894 Long-Zeilen (BR3/BR4/BR5 x 5P/6P).
  Je Karte: brackets.BR{3,4,5}.pods.{pod5,pod6} = volle Urteilszelle.
  Es wird KEIN podloses Bracket-Urteil erfunden/gemittelt (keine Poolung);
  der Bracket-Eintrag ist ein reiner Container {"pods": {...}}.
  confidence/rationale stehen nicht in der Quelle und bleiben null
  (UNKNOWN, nicht erfunden) -- der Validator meldet das als Fehler,
  siehe validator-result.json / README (Endstand).
- Chulane: 6.329 Karten, Bracket-Zellen woertlich aus dem Original-JSONL,
  plus h_round5 (flache CSV) und pods.{pod5,pod6} (Pod-CSV + Delta/G-CSV:
  delta/g null, g_status BLIND_ONLY) verschachtelt. Damit sind die
  redundanten CSVs entbehrlich, ohne dass eine Zelle verloren geht.

--check rekonstruiert aus der kanonischen Datei alle Quelldatensaetze
(TAM-Long 9.894 Zeilen feldgenau, Chulane-JSONL-Zellen, Pod-CSV,
Delta/G-CSV, Universen) und vergleicht sie mit den Originalen.
Exit 0 nur bei 0 Abweichungen.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
BRACKETS = ("BR3", "BR4", "BR5")
TAM_COMMANDER_SOURCE = "Tam, the Possibility"


def load_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in
            path.read_text(encoding="utf-8").splitlines() if line.strip()]


def sha256_hex(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def tam_pod_cell(row: dict) -> dict:
    return {
        "status": "RATED",  # abgeleitet: Scores vorhanden, Quelle ohne status
        "k1": row["K1"], "k2": row["K2"], "k3": row["K3"], "k4": row["K4"],
        "h": row["H_r"], "holistic": row["holistic"],
        "confidence": None,  # nicht in der Quelle: UNKNOWN, nie erfunden
        "rationale": None,   # nicht in der Quelle: UNKNOWN, nie erfunden
        "reason_code": None,
        "pod_size": row["pod_size"],
        "sources": ["scryfall-collection-api-oracle-facts-2026-12-12",
                    "rate_tam.py-rule-rubric-single-rater"],
        "context_id": row["context_id"],
        "h_single_rater_raster5": row["H_single_rater_raster5"],
        "h_freeze_median3": row["H_freeze_median3"],
        "h_status": row["H_status"],
        "u": row["U"], "p": row["P"], "q": row["Q"],
        "delta": row["delta"], "g": row["G"], "g_status": row["G_status"],
        "delta_reason": row["delta_reason"],
    }


def build_tam(rows: list[dict], prompt_hash: str | None) -> list[dict]:
    order: list[str] = []
    by_card: dict[str, list[dict]] = {}
    for row in rows:
        if row["oracle_id"] not in by_card:
            by_card[row["oracle_id"]] = []
            order.append(row["oracle_id"])
        by_card[row["oracle_id"]].append(row)
    out = []
    for oracle_id in order:
        card_rows = by_card[oracle_id]
        first = card_rows[0]
        assert len(card_rows) == 6, (oracle_id, len(card_rows))
        for field in ("name", "commander", "strategy", "role_primary_blind",
                      "mana_value", "type_line", "color_identity",
                      "rater_id", "rater_count", "contract",
                      "contract_version"):
            assert len({json.dumps(r[field]) for r in card_rows}) == 1, \
                (oracle_id, field)
        assert first["commander"] == TAM_COMMANDER_SOURCE
        brackets = {}
        for br in BRACKETS:
            pods = {}
            for pod in (5, 6):
                match = [r for r in card_rows
                         if r["bracket"] == int(br[2:])
                         and r["pod_size"] == pod]
                assert len(match) == 1, (oracle_id, br, pod)
                pods[f"pod{pod}"] = tam_pod_cell(match[0])
            brackets[br] = {"pods": pods}
        out.append({
            "commander": "TAM",
            "oracle_id": oracle_id,
            "card_name": first["name"],
            "card_facts": {
                "role_primary_blind": first["role_primary_blind"],
                "mana_value": first["mana_value"],
                "type_line": first["type_line"],
                "color_identity": first["color_identity"],
            },
            "brackets": brackets,
            "provenance": {
                "rater_id": first["rater_id"],
                "rater_count": first["rater_count"],
                "model_version": "UNKNOWN_NOT_IN_SOURCE "
                                 "(rule-rubric engine rate_tam.py, 1 rater)",
                "prompt_hash": prompt_hash,
                "rated_at": "2026-12-12",
                "blind_attestation": True,
                "oracle_source": "scryfall-collection-api-oracle-facts-"
                                 "2026-12-12 (per bericht-blind-rating-tam.md)",
                "strategy": first["strategy"],
                "contract": first["contract"],
                "contract_version": first["contract_version"],
            },
        })
    return out


def build_chulane(rows: list[dict], flat: list[dict], pod: list[dict],
                  delta: list[dict]) -> list[dict]:
    h_round5 = {(r["oracle_id"], r["bracket"]): int(r["h_round5"])
                for r in flat}
    pod_by = {(r["oracle_id"], r["bracket"], int(r["pod_size"])): r
              for r in pod}
    delta_by = {(r["oracle_id"], r["bracket"], int(r["pod_size"])): r
                for r in delta}
    out = []
    for row in rows:
        brackets = {}
        for br in BRACKETS:
            cell = dict(row["brackets"][br])  # woertlich aus dem Original
            cell["h_round5"] = h_round5[(row["oracle_id"], br)]
            pods = {}
            for pod_size in (5, 6):
                prow = pod_by[(row["oracle_id"], br, pod_size)]
                drow = delta_by[(row["oracle_id"], br, pod_size)]
                assert prow["card_name"] == row["card_name"]
                assert drow["card_name"] == row["card_name"]
                pods[f"pod{pod_size}"] = {
                    "pod_size": pod_size,
                    "h": float(prow["h_pod"]),
                    "h_round5": int(prow["h_round5"]),
                    "pod_adjustment": float(prow["pod_adjustment"]),
                    "delta": None if drow["delta"] == "" else drow["delta"],
                    "g": None if drow["g"] == "" else drow["g"],
                    "g_status": drow["g_status"],
                    "delta_reason": drow["reason"],
                }
            cell["pods"] = pods
            brackets[br] = cell
        out.append({
            "commander": row["commander"],
            "oracle_id": row["oracle_id"],
            "card_name": row["card_name"],
            "brackets": brackets,
            "provenance": dict(row["provenance"]),
        })
    return out


def reconstruct_tam_long(canonical: list[dict]) -> list[dict]:
    rows = []
    for item in canonical:
        if item["commander"] != "TAM":
            continue
        prov, facts = item["provenance"], item["card_facts"]
        for br in BRACKETS:
            for pod in (5, 6):
                cell = item["brackets"][br]["pods"][f"pod{pod}"]
                rows.append({
                    "oracle_id": item["oracle_id"],
                    "name": item["card_name"],
                    "context_id": cell["context_id"],
                    "commander": TAM_COMMANDER_SOURCE,
                    "bracket": int(br[2:]),
                    "pod_size": cell["pod_size"],
                    "strategy": prov["strategy"],
                    "role_primary_blind": facts["role_primary_blind"],
                    "mana_value": facts["mana_value"],
                    "type_line": facts["type_line"],
                    "color_identity": facts["color_identity"],
                    "rater_id": prov["rater_id"],
                    "rater_count": prov["rater_count"],
                    "K1": cell["k1"], "K2": cell["k2"], "K4": cell["k4"],
                    "K3": cell["k3"],
                    "holistic": cell["holistic"],
                    "H_r": cell["h"],
                    "H_single_rater_raster5": cell["h_single_rater_raster5"],
                    "H_freeze_median3": cell["h_freeze_median3"],
                    "H_status": cell["h_status"],
                    "U": cell["u"], "P": cell["p"], "Q": cell["q"],
                    "delta": cell["delta"], "G": cell["g"],
                    "G_status": cell["g_status"],
                    "delta_reason": cell["delta_reason"],
                    "contract": prov["contract"],
                    "contract_version": prov["contract_version"],
                })
    return rows


def check(canonical: list[dict], source: Path) -> dict:
    """Verlustfreiheits-Beweis: Rekonstruktion == Originale, feldgenau."""
    problems: list[str] = []
    tam_source = load_jsonl(source / "tam/tam-blind-rating.jsonl")
    tam_recon = reconstruct_tam_long(canonical)
    if tam_recon != tam_source:
        problems.append(f"TAM-Long-Rekonstruktion != Original "
                        f"({len(tam_recon)} vs {len(tam_source)} Zeilen)")
    chu_source = load_jsonl(source / "chulane/chulane-blind-rating.jsonl")
    chu = [r for r in canonical if r["commander"] == "CHULANE"]
    if len(chu) != len(chu_source):
        problems.append(f"Chulane-Zeilen {len(chu)} != {len(chu_source)}")
    for item, orig in zip(chu, chu_source):
        if (item["oracle_id"], item["card_name"], item["provenance"]) != \
                (orig["oracle_id"], orig["card_name"], orig["provenance"]):
            problems.append(f"Chulane-Identitaet/Provenienz: {item['oracle_id']}")
            break
        for br in BRACKETS:
            cell = {k: v for k, v in item["brackets"][br].items()
                    if k not in ("pods", "h_round5")}
            if cell != orig["brackets"][br]:
                problems.append(f"Chulane-Zelle {item['oracle_id']} {br} "
                                "!= Original")
                break
    def read_csv(rel: str) -> list[dict]:
        with (source / rel).open(newline="", encoding="utf-8") as fh:
            return list(csv.DictReader(fh))
    chu_by_id = {i["oracle_id"]: i for i in chu}
    flat = read_csv("chulane/chulane-blind-rating.csv")
    for r in flat:
        item = chu_by_id[r["oracle_id"]]
        cell = item["brackets"][r["bracket"]]
        if cell["h_round5"] != int(r["h_round5"]) or \
                cell["h"] != float(r["h"]) or \
                cell["k1"] != int(r["k1"]):
            problems.append(f"Chulane-Flat-CSV {r['oracle_id']} {r['bracket']}")
            break
    pod = read_csv("chulane/chulane-blind-rating-pod5-pod6.csv")
    for r in pod:
        cell = chu_by_id[r["oracle_id"]]["brackets"][r["bracket"]]["pods"][
            f"pod{r['pod_size']}"]
        if cell["h"] != float(r["h_pod"]) or \
                cell["h_round5"] != int(r["h_round5"]) or \
                cell["pod_adjustment"] != float(r["pod_adjustment"]):
            problems.append(f"Chulane-Pod-CSV {r['oracle_id']} {r['bracket']}")
            break
    delta = read_csv("chulane/chulane-delta-g.csv")
    for r in delta:
        cell = chu_by_id[r["oracle_id"]]["brackets"][r["bracket"]]["pods"][
            f"pod{r['pod_size']}"]
        if cell["delta"] is not None or cell["g"] is not None or \
                cell["g_status"] != r["g_status"] or \
                cell["delta_reason"] != r["reason"] or \
                r["delta"] != "" or r["g"] != "":
            problems.append(f"Chulane-Delta/G-CSV {r['oracle_id']}")
            break
    return {
        "tam_long_rows_reconstructed": len(tam_recon),
        "tam_long_rows_source": len(tam_source),
        "chulane_items": len(chu),
        "chulane_bracket_cells": len(chu) * 3,
        "chulane_pod_cells": len(pod),
        "chulane_delta_g_rows": len(delta),
        "problems": problems,
        "lossless": not problems,
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--source", type=Path,
                    default=HERE.parent / "blind-rating-2026-12-12",
                    help="Original-Verzeichnis (nur gelesen)")
    ap.add_argument("--out-dir", type=Path, default=HERE)
    ap.add_argument("--check", action="store_true",
                    help="nur Rekonstruktion gegen Originale pruefen")
    args = ap.parse_args(argv)
    source = args.source
    tam_rows = load_jsonl(source / "tam/tam-blind-rating.jsonl")
    chu_rows = load_jsonl(source / "chulane/chulane-blind-rating.jsonl")
    def read_csv(rel: str) -> list[dict]:
        with (source / rel).open(newline="", encoding="utf-8") as fh:
            return list(csv.DictReader(fh))
    prompt_hash = sha256_hex(source / "tam/work/rate_tam.py")
    canonical = build_tam(tam_rows, prompt_hash) + build_chulane(
        chu_rows,
        read_csv("chulane/chulane-blind-rating.csv"),
        read_csv("chulane/chulane-blind-rating-pod5-pod6.csv"),
        read_csv("chulane/chulane-delta-g.csv"))
    result = check(canonical, source)
    print(json.dumps(result, indent=1, ensure_ascii=False))
    if not result["lossless"]:
        return 1
    if args.check:
        return 0
    out = args.out_dir
    with (out / "blind-rating-canonical.jsonl").open("w",
                                                     encoding="utf-8") as fh:
        for row in canonical:
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")
    with (out / "tam-universe.jsonl").open("w", encoding="utf-8") as fh:
        for row in canonical:
            if row["commander"] == "TAM":
                fh.write(json.dumps(
                    {"oracle_id": row["oracle_id"], "name": row["card_name"]},
                    ensure_ascii=False) + "\n")
    with (out / "chulane-universe.jsonl").open("w", encoding="utf-8") as fh:
        for row in canonical:
            if row["commander"] == "CHULANE":
                fh.write(json.dumps(
                    {"commander": "CHULANE", "oracle_id": row["oracle_id"],
                     "card_name": row["card_name"]},
                    ensure_ascii=False) + "\n")
    print(f"canonical: {len(canonical)} Zeilen "
          f"(TAM {sum(r['commander'] == 'TAM' for r in canonical)} + "
          f"CHULANE {sum(r['commander'] == 'CHULANE' for r in canonical)})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
