#!/usr/bin/env python3
"""Validator fuer die eigene Blind-Bewertung TAM + Chulane (CCER-V3).

Kanonisches Format: eine JSONL-Zeile je (commander, oracle_id) = Item.
Vollstaendigkeit: TAM 1.649 + Chulane 6.329 = 7.978 Items.
Jedes Item traegt genau die Bracket-Bewertungen BR3, BR4, BR5
(23.934 Bracket-Zellen). BR1/BR2 sind verboten (OUT_OF_PILOT_SCOPE).

UNKNOWN-Regeln (bindend, phase-b-b5-scope-amendment.md §4):
- status UNKNOWN/HOLD  => alle Scores null (nie 0), Grundcode Pflicht.
- status RATED         => K1/K2/K4 0..100, K3 -40..+40, holistic
  ganzzahlig 0..100 (kein 5er-Raster), confidence, Begruendung Pflicht.
- H wird nachgerechnet: clip(0,100, 0.45*K1+0.25*K2+0.30*K4+0.30*K3)
  (Methodenfreeze v3 §4.1, Einzel-Rater-H_r; kein Median aus <3 Ratern
  wird hier behauptet).
- Fehlend ist null, niemals 0. Keine Poolung heilt eine Zelle.
- Blindheit: keine Usage-/Preis-/Besitz-/Lead-/Delta-Felder, keine
  verbotenen Verweise in der Begruendung (Deny-Scan).

Ohne --universe prueft der Validator nur Zaehler/Eindeutigkeit; ob es
die *richtigen* 7.978 Karten sind, bleibt dann UNKNOWN (ausgewiesen).
Mit --universe (blind-sicher: nur commander/oracle_id/card_name, TAM
auch nur oracle_id+name; mehrfach angebbar) wird die Item-Menge exakt
gegen das Universum geprueft.

Push-Paket-Erweiterung (2026-12-12, Fresh-Eye P1): Bracket-Eintrag
darf ein reiner Pod-Container {"pods": {"pod5": Zelle, "pod6": Zelle}}
sein (TAM: kein podloses Bracket-Urteil vorhanden, keines wird
erfunden/gemittelt) oder eine Bracket-Zelle mit zusaetzlichen
pods.{pod5,pod6} (Chulane: Pod-Adjustierungszellen). Pod-Zellen werden
voll validiert; Zellen-Summary getrennt je Commander x Bracket und
je Commander x Bracket x Pod, keine Poolung. delta/g/u/p/q/
h_freeze_median3 muessen null sein (BLIND_ONLY, Freeze-H null bei
1 Rater); ein gesetzter Wert ist ein Fehler, kein stiller Transfer.
confidence/rationale bleiben fuer RATED Pflicht: fehlen sie in der
Quelle (TAM), meldet der Validator das als Fehler statt zu heilen.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import statistics
import sys
from collections import Counter
from pathlib import Path

EXPECTED = {"TAM": 1649, "CHULANE": 6329}
EXPECTED_TOTAL = 7978
BRACKETS = ("BR3", "BR4", "BR5")
STATUSES = ("RATED", "UNKNOWN", "HOLD")
CONFIDENCES = ("high", "medium", "low")
UNKNOWN_REASONS = (
    "INSUFFICIENT_EVIDENCE", "ORACLE_TEXT_UNAVAILABLE", "RULES_UNCLEAR",
    "CONTEXT_UNDEFINED", "FRAME_NOT_BUILT", "OTHER_WITH_NOTE",
)
HOLD_REASONS = ("BLINDNESS_INCIDENT", "RATER_FAILURE", "PROVENANCE_GAP",
                "OTHER_WITH_NOTE")
TOP_FIELDS = {"commander", "oracle_id", "card_name", "brackets",
              "provenance", "card_facts"}
CARD_FACT_FIELDS = {"role_primary_blind", "mana_value", "type_line",
                    "color_identity"}
BRACKET_FIELDS = {"status", "k1", "k2", "k3", "k4", "h", "holistic",
                  "confidence", "rationale", "reason_code", "pod_size",
                  "sources", "pods", "h_round5", "context_id",
                  "h_single_rater_raster5", "h_freeze_median3", "h_status",
                  "u", "p", "q", "delta", "g", "g_status", "delta_reason"}
POD_ADJUSTMENT_FIELDS = {"pod_size", "h", "h_round5", "pod_adjustment",
                         "delta", "g", "g_status", "delta_reason"}
NULL_ONLY_FIELDS = ("u", "p", "q", "delta", "g", "h_freeze_median3")
PROVENANCE_FIELDS = {"rater_id", "model_version", "prompt_hash", "rated_at",
                     "blind_attestation", "oracle_source", "rater_count",
                     "strategy", "contract", "contract_version"}
FORBIDDEN_FIELD_SUBSTRINGS = ("usage", "price", "preis", "ownership",
                              "besitz", "lead_", "delta", "edhrec",
                              "inclusion", "winrate", "win_rate", "simulation")
FORBIDDEN_RATIONALE_TERMS = ("edhrec", "inclusion rate", "usage", "preis",
                             "price", "lead-wert", "leadwert", "pr #2335",
                             "2335", "winrate", "win rate", "besitz")


def clip(lo: float, hi: float, x: float) -> float:
    return max(lo, min(hi, x))


def compute_h(k1: float, k2: float, k3: float, k4: float) -> float:
    return clip(0.0, 100.0, 0.45 * k1 + 0.25 * k2 + 0.30 * k4 + 0.30 * k3)


def _is_num(x: object) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool) \
        and math.isfinite(float(x))


class Report:
    def __init__(self) -> None:
        self.errors: list[str] = []
        self.warnings: list[str] = []

    def err(self, msg: str) -> None:
        self.errors.append(msg)

    def warn(self, msg: str) -> None:
        self.warnings.append(msg)


# delta/delta_reason sind als deklarierte Null-Statusfelder erlaubt
# (Wert wird in validate_bracket als null geprueft); jedes andere
# delta*-Feld bleibt verboten.
FORBIDDEN_FIELD_WHITELIST = {"delta", "delta_reason"}


def _check_forbidden_fields(obj: object, path: str, rep: Report) -> None:
    if isinstance(obj, dict):
        for key, val in obj.items():
            low = str(key).lower()
            if low not in FORBIDDEN_FIELD_WHITELIST and \
                    any(s in low for s in FORBIDDEN_FIELD_SUBSTRINGS):
                rep.err(f"{path}: verbotenes Blindheits-Feld '{key}'")
            _check_forbidden_fields(val, f"{path}.{key}", rep)
    elif isinstance(obj, list):
        for i, val in enumerate(obj):
            _check_forbidden_fields(val, f"{path}[{i}]", rep)


def _check_null_only(cell: dict, where: str, rep: Report) -> None:
    for field in NULL_ONLY_FIELDS:
        if field in cell and cell[field] is not None:
            rep.err(f"{where}: {field}={cell[field]!r} gesetzt "
                    "(blind ist delta/g/u/p/q/Freeze-H null, nie Wert/0)")
    if cell.get("g_status") not in (None, "BLIND_ONLY"):
        rep.err(f"{where}: g_status {cell.get('g_status')!r} != BLIND_ONLY "
                "bei delta/g null")


def validate_pod_adjustment(cell: object, where: str, pod: int,
                            rep: Report) -> None:
    """Chulane-Pod-Zelle: nur h-Adjustierung, keine eigenen K-Werte."""
    if not isinstance(cell, dict):
        rep.err(f"{where}: Pod-Zelle ist kein Objekt")
        return
    extra = set(cell) - POD_ADJUSTMENT_FIELDS
    if extra:
        rep.err(f"{where}: unbekannte Pod-Felder {sorted(extra)}")
    if cell.get("pod_size") != pod:
        rep.err(f"{where}: pod_size {cell.get('pod_size')!r} != {pod}")
    h = cell.get("h")
    if not _is_num(h) or not (0 <= float(h) <= 100):
        rep.err(f"{where}: Pod-h {h!r} fehlt/ausserhalb [0,100]")
    if not _is_num(cell.get("pod_adjustment")):
        rep.err(f"{where}: pod_adjustment fehlt/keine Zahl")
    _check_null_only(cell, where, rep)


def validate_pods(cell: dict, where: str, rep: Report) -> None:
    pods = cell.get("pods")
    if not isinstance(pods, dict) or set(pods) != {"pod5", "pod6"}:
        rep.err(f"{where}: pods muss genau pod5+pod6 enthalten "
                "(keine Pod-Zelle darf fehlen/verloren gehen)")
        return
    for pod in (5, 6):
        sub = pods[f"pod{pod}"]
        sub_where = f"{where}.pods.pod{pod}"
        if isinstance(sub, dict) and "status" in sub:
            validate_bracket(sub, sub_where, rep)
            if sub.get("pod_size") != pod:
                rep.err(f"{sub_where}: pod_size {sub.get('pod_size')!r} "
                        f"!= {pod} (Container-Schluessel)")
        else:
            validate_pod_adjustment(sub, sub_where, pod, rep)
            if _is_num(cell.get("h")) and isinstance(sub, dict) and \
                    _is_num(sub.get("h")) and \
                    _is_num(sub.get("pod_adjustment")):
                expected = clip(0.0, 100.0, float(cell["h"]) +
                                float(sub["pod_adjustment"]))
                if abs(float(sub["h"]) - expected) > 1e-6:
                    rep.err(f"{sub_where}: h={sub['h']} != "
                            f"clip(Bracket-h+Adjustierung)={expected}")


def validate_bracket(cell: object, where: str, rep: Report) -> None:
    if not isinstance(cell, dict):
        rep.err(f"{where}: Bracket-Zelle ist kein Objekt")
        return
    extra = set(cell) - BRACKET_FIELDS
    if extra:
        rep.err(f"{where}: unbekannte Felder {sorted(extra)}")
    _check_null_only(cell, where, rep)
    if "pods" in cell:
        validate_pods(cell, where, rep)
        if "status" not in cell:
            if set(cell) != {"pods"}:
                rep.err(f"{where}: Pod-Container darf nur 'pods' tragen "
                        "(kein erfundenes podloses Bracket-Urteil)")
            return
    status = cell.get("status")
    if status not in STATUSES:
        rep.err(f"{where}: status {status!r} nicht in {STATUSES}")
        return
    pod = cell.get("pod_size")
    if pod is not None and pod not in (5, 6):
        rep.err(f"{where}: pod_size {pod!r} nicht in (5, 6, null); "
                "4P/7P/8P sind UNKNOWN, kein stiller Transfer")
    if pod is None and status == "RATED" and "pods" not in cell:
        rep.warn(f"{where}: RATED ohne pod_size (Kontext UNKNOWN, "
                 "kein 5P-/6P-Claim lizenziert)")
    if pod is None and status == "RATED" and "pods" in cell:
        rep.warn(f"{where}: Bracket-Urteil ohne pod_size (Pod-Urteile "
                 "getrennt in pods.pod5/pod6; Bracket-Zelle selbst "
                 "lizenziert keinen 5P-/6P-Claim)")
    scores = {k: cell.get(k) for k in ("k1", "k2", "k3", "k4", "h", "holistic")}
    if status in ("UNKNOWN", "HOLD"):
        for k, v in scores.items():
            if v is not None:
                rep.err(f"{where}: status {status} aber {k}={v!r} "
                        "(UNKNOWN ist null, nie 0/Wert)")
        if cell.get("confidence") is not None:
            rep.err(f"{where}: status {status} aber confidence gesetzt")
        allowed = UNKNOWN_REASONS if status == "UNKNOWN" else HOLD_REASONS
        if cell.get("reason_code") not in allowed:
            rep.err(f"{where}: reason_code {cell.get('reason_code')!r} "
                    f"nicht in {allowed}")
        if cell.get("reason_code") == "OTHER_WITH_NOTE" and \
                not str(cell.get("rationale") or "").strip():
            rep.err(f"{where}: OTHER_WITH_NOTE ohne Begruendungsnotiz")
        return
    # RATED
    if cell.get("reason_code") is not None:
        rep.err(f"{where}: RATED mit reason_code (widerspruechlich)")
    ranges = {"k1": (0, 100), "k2": (0, 100), "k4": (0, 100),
              "k3": (-40, 40), "h": (0, 100), "holistic": (0, 100)}
    for k, (lo, hi) in ranges.items():
        v = scores[k]
        if not _is_num(v):
            rep.err(f"{where}: RATED aber {k}={v!r} (fehlend=null ist "
                    "UNKNOWN, kein RATED mit Luecke; keine Imputation)")
        elif not (lo <= float(v) <= hi):
            rep.err(f"{where}: {k}={v} ausserhalb [{lo},{hi}]")
    hol = scores["holistic"]
    if _is_num(hol) and float(hol) != int(float(hol)):
        rep.err(f"{where}: holistic {hol} nicht ganzzahlig")
    if all(_is_num(scores[k]) for k in ("k1", "k2", "k3", "k4", "h")):
        expected_h = compute_h(float(scores["k1"]), float(scores["k2"]),
                               float(scores["k3"]), float(scores["k4"]))
        if abs(float(scores["h"]) - expected_h) > 0.51:
            rep.err(f"{where}: h={scores['h']} != nachgerechnet "
                    f"{expected_h:.2f} (Toleranz 0.51 fuer Rundung)")
    if cell.get("confidence") not in CONFIDENCES:
        rep.err(f"{where}: confidence {cell.get('confidence')!r} "
                f"nicht in {CONFIDENCES}")
    rationale = str(cell.get("rationale") or "").strip()
    if len(rationale) < 10:
        rep.err(f"{where}: Begruendung fehlt/zu kurz (<10 Zeichen)")
    low = rationale.lower()
    for term in FORBIDDEN_RATIONALE_TERMS:
        if term in low:
            rep.err(f"{where}: Begruendung verweist auf Verbotenes "
                    f"('{term}') = Blindheitsvorfall/HOLD")
    sources = cell.get("sources")
    if sources is not None and (not isinstance(sources, list)
                                or not all(isinstance(s, str) and s.strip()
                                           for s in sources)):
        rep.err(f"{where}: sources muss Liste nicht-leerer Strings sein")


def validate_rows(rows: list[object],
                  universe: list[dict] | None = None,
                  expected: dict[str, int] | None = None) -> dict:
    """expected nur fuer synthetische Tests skalierbar; Default = 7.978."""
    exp = expected or EXPECTED
    rep = Report()
    seen: set[tuple[str, str]] = set()
    seen_names: set[tuple[str, str]] = set()
    counts: Counter[str] = Counter()
    cell_counts: Counter[tuple[str, str, str]] = Counter()
    h_values: dict[tuple[str, str], list[float]] = {}
    pod_counts: Counter[tuple[str, str, int, str]] = Counter()
    pod_h_values: dict[tuple[str, str, int], list[float]] = {}
    for idx, row in enumerate(rows):
        where = f"Zeile {idx + 1}"
        if not isinstance(row, dict):
            rep.err(f"{where}: kein JSON-Objekt")
            continue
        _check_forbidden_fields(row, where, rep)
        extra = set(row) - TOP_FIELDS
        if extra:
            rep.err(f"{where}: unbekannte Top-Felder {sorted(extra)}")
        commander = row.get("commander")
        if commander not in exp:
            rep.err(f"{where}: commander {commander!r} nicht in {sorted(exp)}")
            continue
        oracle_id = row.get("oracle_id")
        card_name = row.get("card_name")
        if not isinstance(oracle_id, str) or not oracle_id.strip():
            rep.err(f"{where}: oracle_id fehlt/leer")
            continue
        if not isinstance(card_name, str) or not card_name.strip():
            rep.err(f"{where}: card_name fehlt/leer")
        key = (commander, oracle_id.strip())
        if key in seen:
            rep.err(f"{where}: Duplikat (commander, oracle_id)={key}")
        seen.add(key)
        name_key = (commander, str(card_name).strip().casefold())
        if name_key in seen_names:
            rep.err(f"{where}: Duplikat Kartenname je Commander {name_key}")
        seen_names.add(name_key)
        counts[commander] += 1
        brackets = row.get("brackets")
        if not isinstance(brackets, dict):
            rep.err(f"{where}: brackets fehlt/kein Objekt")
            continue
        if set(brackets) != set(BRACKETS):
            rep.err(f"{where}: brackets {sorted(brackets)} != "
                    f"{list(BRACKETS)} (BR1/BR2 verboten, keine Zelle "
                    "darf fehlen oder durch Nachbarzelle geheilt werden)")
        facts = row.get("card_facts")
        if facts is not None and (not isinstance(facts, dict) or
                                  set(facts) - CARD_FACT_FIELDS):
            rep.err(f"{where}: card_facts nur {sorted(CARD_FACT_FIELDS)}")
        for br in BRACKETS:
            if br not in brackets:
                continue
            cell = brackets[br]
            validate_bracket(cell, f"{where} {key} {br}", rep)
            if not isinstance(cell, dict):
                continue
            # Bracket-Zaehlung: Container (nur pods) zaehlt als RATED nur
            # wenn beide Pod-Zellen RATED sind (abgeleitet, kein Mittel);
            # Bracket-h gibt es dann nicht (mean bleibt null, Pod-Mittel
            # getrennt in pod_cells).
            status = cell.get("status")
            if status is None and isinstance(cell.get("pods"), dict):
                pod_statuses = [c.get("status") for c in
                                cell["pods"].values()
                                if isinstance(c, dict)]
                status = ("RATED" if pod_statuses == ["RATED", "RATED"]
                          else "UNKNOWN")
            if status in STATUSES:
                cell_counts[(commander, br, status)] += 1
                if status == "RATED" and _is_num(cell.get("h")):
                    h_values.setdefault((commander, br), []).append(
                        float(cell["h"]))
            pods = cell.get("pods")
            if isinstance(pods, dict):
                for pod in (5, 6):
                    sub = pods.get(f"pod{pod}")
                    if not isinstance(sub, dict):
                        continue
                    sub_status = sub.get("status", "RATED"
                                         if _is_num(sub.get("h"))
                                         else "UNKNOWN")
                    if sub_status in STATUSES:
                        pod_counts[(commander, br, pod, sub_status)] += 1
                        if sub_status == "RATED" and _is_num(sub.get("h")):
                            pod_h_values.setdefault(
                                (commander, br, pod), []).append(
                                float(sub["h"]))
        prov = row.get("provenance")
        if not isinstance(prov, dict):
            rep.err(f"{where}: provenance fehlt (ohne Provenienz zaehlt "
                    "keine Bewertung)")
        else:
            extra_p = set(prov) - PROVENANCE_FIELDS
            if extra_p:
                rep.err(f"{where}: unbekannte provenance-Felder "
                        f"{sorted(extra_p)}")
            for f in ("rater_id", "model_version", "rated_at", "oracle_source"):
                if not str(prov.get(f) or "").strip():
                    rep.err(f"{where}: provenance.{f} fehlt/leer")
            rc = prov.get("rater_count")
            if rc is not None and (not isinstance(rc, int)
                                   or isinstance(rc, bool) or rc < 1):
                rep.err(f"{where}: provenance.rater_count {rc!r} "
                        "keine positive Ganzzahl")
            if prov.get("blind_attestation") is not True:
                rep.err(f"{where}: provenance.blind_attestation != true "
                        "(Lead-Werte vor Fertigstellung nicht gesehen)")
    for commander, want in exp.items():
        got = counts.get(commander, 0)
        if got != want:
            rep.err(f"Vollstaendigkeit {commander}: {got} != {want}")
    total = sum(counts.values())
    if total != sum(exp.values()):
        rep.err(f"Vollstaendigkeit gesamt: {total} != {sum(exp.values())}")
    identity_status = "UNKNOWN_NO_UNIVERSE"
    if universe is not None:
        def uni_key(u: dict) -> tuple[str, str]:
            # TAM-Universum darf nur oracle_id+name tragen.
            commander = u.get("commander") or (
                "TAM" if set(u) == {"oracle_id", "name"} else None)
            return (commander, str(u.get("oracle_id", "")).strip())
        uni_keys = {uni_key(u) for u in universe}
        for u in universe:
            _check_forbidden_fields(u, "universe", rep)
            if set(u) - {"commander", "oracle_id", "card_name", "name"}:
                rep.err("universe: nur commander/oracle_id/card_name "
                        "(TAM: oracle_id/name) erlaubt "
                        "(blind-sicher, keine Scores)")
                break
        missing = uni_keys - seen
        surplus = seen - uni_keys
        if missing:
            rep.err(f"Universum: {len(missing)} Items fehlen, z. B. "
                    f"{sorted(missing)[:5]}")
        if surplus:
            rep.err(f"Universum: {len(surplus)} Items zu viel/fremd, z. B. "
                    f"{sorted(surplus)[:5]}")
        identity_status = "EXACT" if not missing and not surplus else "MISMATCH"
    cells = {}
    for commander in exp:
        for br in BRACKETS:
            rated = cell_counts.get((commander, br, "RATED"), 0)
            unk = cell_counts.get((commander, br, "UNKNOWN"), 0)
            hold = cell_counts.get((commander, br, "HOLD"), 0)
            denom = rated + unk + hold
            hs = h_values.get((commander, br), [])
            cells[f"{commander}|{br}"] = {
                "rated": rated, "unknown": unk, "hold": hold,
                "denominator": denom,
                "missing_share": (round((unk + hold) / denom, 6)
                                  if denom else None),
                "hold_over_5pct_missing": bool(
                    denom and (unk + hold) / denom > 0.05),
                "mean_h_rated_only": (round(statistics.fmean(hs), 4)
                                      if hs else None),
                "median_h_rated_only": (statistics.median(hs) if hs else None),
            }
    pod_cells = {}
    for commander in exp:
        for br in BRACKETS:
            for pod in (5, 6):
                rated = pod_counts.get((commander, br, pod, "RATED"), 0)
                unk = pod_counts.get((commander, br, pod, "UNKNOWN"), 0)
                hold = pod_counts.get((commander, br, pod, "HOLD"), 0)
                if not (rated or unk or hold):
                    continue
                hs = pod_h_values.get((commander, br, pod), [])
                pod_cells[f"{commander}|{br}|pod{pod}"] = {
                    "rated": rated, "unknown": unk, "hold": hold,
                    "denominator": rated + unk + hold,
                    "mean_h_rated_only": (round(statistics.fmean(hs), 4)
                                          if hs else None),
                    "median_h_rated_only": (statistics.median(hs)
                                            if hs else None),
                }
    return {
        "valid": not rep.errors,
        "error_count": len(rep.errors),
        "warning_count": len(rep.warnings),
        "errors": rep.errors,
        "warnings": rep.warnings,
        "counts": dict(counts),
        "total": total,
        "expected": exp,
        "expected_total": sum(exp.values()),
        "bracket_cells_expected": sum(exp.values()) * len(BRACKETS),
        "identity_status": identity_status,
        "cells": cells,
        "pod_cells": pod_cells,
        "note": ("Zellen getrennt berichtet, keine Poolung; "
                 "mean/median nur ueber RATED, UNKNOWN nie als 0."),
    }


def load_jsonl(path: Path) -> list[object]:
    rows: list[object] = []
    for lineno, line in enumerate(path.read_text(encoding="utf-8")
                                  .splitlines(), 1):
        if not line.strip():
            continue
        try:
            rows.append(json.loads(line))
        except json.JSONDecodeError as exc:
            raise ValueError(f"{path}:{lineno}: ungueltiges JSON: {exc}") \
                from exc
    return rows


def summarize(result: dict) -> dict:
    """Gruppiert Fehler/Warnungen nach Muster (Zeile/Item entfernt)."""
    import re
    def group(messages: list[str]) -> list[dict]:
        counts: Counter[str] = Counter()
        examples: dict[str, str] = {}
        for msg in messages:
            pattern = re.sub(r"Zeile \d+ \('[^']+', '[^']+'\)",
                             "Zeile N (Item)", msg)
            pattern = re.sub(r"Zeile \d+", "Zeile N", pattern)
            counts[pattern] += 1
            examples.setdefault(pattern, msg)
        return [{"pattern": pat, "count": n, "example": examples[pat]}
                for pat, n in sorted(counts.items())]
    out = {k: v for k, v in result.items()
           if k not in ("errors", "warnings")}
    out["error_groups"] = group(result["errors"])
    out["warning_groups"] = group(result["warnings"])
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("rating", type=Path, help="eigene Blind-Bewertung JSONL")
    ap.add_argument("--universe", type=Path, action="append", default=None,
                    help="blind-sicheres Universum JSONL "
                         "(commander/oracle_id/card_name; TAM auch nur "
                         "oracle_id+name); mehrfach angebbar")
    ap.add_argument("--attestation-out", type=Path, default=None,
                    help="bei VALID: Fertigstellungs-Attestierung schreiben "
                         "(Voraussetzung fuer compare_lead.py)")
    ap.add_argument("--summary", action="store_true",
                    help="Fehler/Warnungen gruppiert statt vollstaendig "
                         "(fuer die 7.978-Zeilen-Datei)")
    args = ap.parse_args(argv)
    rows = load_jsonl(args.rating)
    universe = None
    if args.universe:
        universe = []
        for path in args.universe:
            universe.extend(load_jsonl(path))
    result = validate_rows(rows, universe)  # type: ignore[arg-type]
    if args.summary:
        result = summarize(result)
    print(json.dumps(result, indent=1, ensure_ascii=False))
    if result["valid"] and args.attestation_out:
        digest = hashlib.sha256(args.rating.read_bytes()).hexdigest()
        args.attestation_out.write_text(json.dumps({
            "own_rating_complete": True,
            "own_file": str(args.rating),
            "own_file_sha256": digest,
            "items": result["total"],
            "identity_status": result["identity_status"],
            "lead_not_opened_before_completion": True,
            "note": ("completed_at vom Rater/Parent einzutragen; "
                     "compare_lead.py prueft Hash + Flags."),
            "completed_at": None,
        }, indent=1) + "\n", encoding="utf-8")
    return 0 if result["valid"] else 1


if __name__ == "__main__":
    sys.exit(main())
