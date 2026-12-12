#!/usr/bin/env python3
"""Vergleich eigene Blind-Bewertung vs. Lead-Werte -- NUR VORBEREITET.

NICHT AUSFUEHREN, bevor die eigene Bewertung fertig gemeldet ist.
Erzwingung im Code: ohne Attestierung (own_rating_complete=true,
lead_not_opened_before_completion=true, completed_at gesetzt,
own_file_sha256 == Hash der eigenen Datei) bricht das Skript ab,
bevor es die Lead-Datei auch nur oeffnet.

Prinzipien:
- Feld fuer Feld, Join auf (commander, oracle_id, bracket, pod_size);
  pod_size=None ist die podlose Bracket-Zelle. Verschachtelte
  pods.{pod5,pod6} (kanonische Wide-Datei) werden expandiert, damit
  keine Pod-Zelle verloren geht oder eine andere ueberschreibt:
  ein doppelter expandierter Schluessel ist ein Fehler (ValueError),
  kein stilles Ueberschreiben (Fresh-Eye P1, 2026-12-12).
- UNKNOWN/HOLD vs. RATED ist eine Status-Abweichung, niemals eine
  numerische Differenz mit 0. UNKNOWN vs. UNKNOWN = Uebereinstimmung
  im Status, kein Score-Vergleich.
- Jede Abweichung braucht eine Quelle, bevor sie als Befund zaehlt:
  ohne Eintrag in --adjudications (key+field -> source) bleibt sie
  UNRESOLVED_NO_SOURCE. Das Skript erfindet keine Begruendung und
  korrigiert keinen Score (keine Scorekorrekturen, kein Sieger).
- Lead-Format ist blind unbekannt: akzeptiert wird das kanonische
  Wide-Format des Validators plus flache Aliase (h/H/score/holistic,
  bracket-Feld im Long-Format). Das Mapping ist nach Entblindung zu
  bestaetigen, bevor Zahlen berichtet werden.
- Keine Poolung: Summen je Commander x Bracket x Feld; Gesamtwerte
  nur deskriptiv etikettiert.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import statistics
import sys
from collections import Counter
from pathlib import Path

BRACKETS = ("BR3", "BR4", "BR5")
NUMERIC_FIELDS = ("k1", "k2", "k3", "k4", "h", "holistic")
CATEGORICAL_FIELDS = ("status", "confidence", "reason_code", "pod_size")
ALIASES = {"H": "h", "H_r": "h", "score": "h", "holistic_score": "holistic",
           "K1": "k1", "K2": "k2", "K3": "k3", "K4": "k4"}


def load_jsonl(path: Path) -> list[dict]:
    out = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            out.append(json.loads(line))
    return out


CellKey = tuple[str, str, str, "int | None"]


def _put(cells: dict[CellKey, dict], key: CellKey, cell: dict) -> None:
    if key in cells:
        raise ValueError(
            f"Doppelte Zelle {key}: Expansion wuerde eine Zelle "
            "ueberschreiben/verlieren -- abgebrochen statt gepoolt")
    cells[key] = cell


def _pod_of(cell: dict, fallback: int | None = None) -> int | None:
    pod = cell.get("pod_size", fallback)
    return int(pod) if pod in (5, 6, "5", "6") else None


def normalize(rows: list[dict]) -> dict[CellKey, dict]:
    """-> {(commander, oracle_id, bracket, pod_size|None): cell}.

    Wide: Bracket-Zelle (podlos, pod_size=None bzw. ihr eigener Wert)
    plus expandierte pods.pod5/pod6. Reiner Pod-Container (TAM) ergibt
    genau die zwei Pod-Zellen, kein erfundenes Bracket-Urteil.
    Long: eine Zeile je (Bracket, Pod), pod_size bleibt erhalten.
    """
    cells: dict[CellKey, dict] = {}
    for row in rows:
        commander = str(row.get("commander", "")).upper()
        if commander.startswith("TAM"):
            commander = "TAM"
        oracle_id = str(row.get("oracle_id") or row.get("card_name") or "")
        if isinstance(row.get("brackets"), dict):
            for br, cell in row["brackets"].items():
                if not isinstance(cell, dict):
                    continue
                pods = cell.get("pods")
                if "status" in cell:
                    bracket_cell = {k: v for k, v in cell.items()
                                    if k != "pods"}
                    _put(cells, (commander, oracle_id, br,
                                 _pod_of(bracket_cell)), bracket_cell)
                if isinstance(pods, dict):
                    for pod in (5, 6):
                        sub = pods.get(f"pod{pod}")
                        if isinstance(sub, dict):
                            _put(cells, (commander, oracle_id, br, pod),
                                 dict(sub))
        else:  # Long-Format: eine Zeile je Bracket x Pod
            raw_br = row.get("bracket") or row.get("context") or ""
            br = next((b for b in BRACKETS if b in str(raw_br)),
                      f"BR{raw_br}" if str(raw_br) in ("3", "4", "5")
                      else str(raw_br))
            cell = {}
            for k, v in row.items():
                cell[ALIASES.get(k, k)] = v
            if "status" not in cell:
                cell["status"] = "RATED" if cell.get("h") is not None \
                    else "UNKNOWN"
            _put(cells, (commander, oracle_id, br, _pod_of(cell)), cell)
    return cells


def check_attestation(path: Path, own_path: Path) -> dict:
    att = json.loads(path.read_text(encoding="utf-8"))
    problems = []
    if att.get("own_rating_complete") is not True:
        problems.append("own_rating_complete != true")
    if att.get("lead_not_opened_before_completion") is not True:
        problems.append("lead_not_opened_before_completion != true")
    if not att.get("completed_at"):
        problems.append("completed_at fehlt")
    digest = hashlib.sha256(own_path.read_bytes()).hexdigest()
    if att.get("own_file_sha256") != digest:
        problems.append("own_file_sha256 passt nicht zur eigenen Datei "
                        "(Bewertung nach Attestierung veraendert?)")
    if problems:
        raise SystemExit("VERGLEICH GESPERRT: " + "; ".join(problems))
    return att


def compare(own_rows: list[dict], lead_rows: list[dict],
            adjudications: dict[str, dict] | None = None,
            tolerance: float = 0.51) -> dict:
    """Reine Funktion (synthetisch getestet). adjudications-Schluessel:
    'COMMANDER|oracle_id|BRx|<pod5|pod6|bracket>|field'
    -> {'source': str, 'note': str}."""
    adjudications = adjudications or {}
    own, lead = normalize(own_rows), normalize(lead_rows)
    deviations: list[dict] = []
    diffs: dict[tuple[str, str, str, str], list[float]] = {}
    status_pairs: Counter[tuple[str, str, str, str, str]] = Counter()
    only_own = sorted(set(own) - set(lead))
    only_lead = sorted(set(lead) - set(own))
    for key in sorted(set(own) & set(lead),
                      key=lambda k: (k[0], k[1], k[2], k[3] or 0)):
        commander, oracle_id, br, pod = key
        pod_label = f"pod{pod}" if pod else "bracket"
        o, l = own[key], lead[key]
        status_pairs[(commander, br, pod_label, str(o.get("status")),
                      str(l.get("status")))] += 1
        for field in CATEGORICAL_FIELDS + NUMERIC_FIELDS:
            if field not in o or field not in l:
                continue  # Feld auf einer Seite nicht erhoben: kein Delta
            ov, lv = o.get(field), l.get(field)
            if ov is None and lv is None:
                continue
            is_dev = False
            delta = None
            if field in NUMERIC_FIELDS:
                if ov is None or lv is None:
                    is_dev = True  # Status-/Fehlend-Abweichung, nie Delta 0
                else:
                    delta = float(ov) - float(lv)
                    diffs.setdefault((commander, br, pod_label, field),
                                     []).append(delta)
                    is_dev = abs(delta) > tolerance
            else:
                is_dev = ov != lv
            if is_dev:
                adj_key = f"{commander}|{oracle_id}|{br}|{pod_label}|{field}"
                adj = adjudications.get(adj_key) or {}
                source = str(adj.get("source") or "").strip()
                deviations.append({
                    "commander": commander, "oracle_id": oracle_id,
                    "bracket": br, "pod_size": pod, "field": field,
                    "own": ov, "lead": lv, "delta_own_minus_lead": delta,
                    "source": source or None,
                    "resolution": ("SOURCED" if source
                                   else "UNRESOLVED_NO_SOURCE"),
                    "note": adj.get("note"),
                })
    summary = {}
    for (commander, br, pod_label, field), ds in sorted(diffs.items()):
        summary[f"{commander}|{br}|{pod_label}|{field}"] = {
            "n_compared_numeric": len(ds),
            "mean_delta": round(statistics.fmean(ds), 4),
            "median_delta": statistics.median(ds),
            "mae": round(statistics.fmean([abs(d) for d in ds]), 4),
            "share_abs_delta_ge_15": round(
                sum(1 for d in ds if abs(d) >= 15) / len(ds), 6),
        }
    dev_counts = Counter((d["commander"], d["bracket"],
                          f"pod{d['pod_size']}" if d["pod_size"]
                          else "bracket",
                          d["field"], d["resolution"]) for d in deviations)
    return {
        "status": "DESCRIPTIVE_ONLY_NO_POOLING_NO_SCORE_CORRECTION",
        "cells_own": len(own), "cells_lead": len(lead),
        "cells_both": len(set(own) & set(lead)),
        "only_own": [list(k) for k in only_own],
        "only_lead": [list(k) for k in only_lead],
        "status_pairs": {f"{c}|{b}|{pod}|own={o}|lead={l}": n
                         for (c, b, pod, o, l), n
                         in sorted(status_pairs.items())},
        "numeric_summary_by_cell_field": summary,
        "deviation_counts": {f"{c}|{b}|{pod}|{f}|{r}": n
                             for (c, b, pod, f, r), n
                             in sorted(dev_counts.items())},
        "deviations": deviations,
        "unresolved_no_source": sum(
            1 for d in deviations
            if d["resolution"] == "UNRESOLVED_NO_SOURCE"),
        "note": ("Abweichung ohne Quelle ist kein Befund. UNKNOWN wird "
                 "nie als 0 diffed. Mapping des Lead-Formats nach "
                 "Entblindung bestaetigen."),
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--own", type=Path, required=True)
    ap.add_argument("--lead", type=Path, required=True,
                    help="Lead-Datei (erst nach Attestierung geoeffnet)")
    ap.add_argument("--attestation", type=Path, required=True)
    ap.add_argument("--adjudications", type=Path, default=None,
                    help="JSON: 'CMD|oracle_id|BRx|field' -> {source, note}")
    ap.add_argument("--tolerance", type=float, default=0.51)
    ap.add_argument("--out", type=Path, default=None)
    args = ap.parse_args(argv)
    check_attestation(args.attestation, args.own)  # sperrt vor Lead-Zugriff
    own_rows = load_jsonl(args.own)
    lead_rows = load_jsonl(args.lead)
    adjudications = (json.loads(args.adjudications.read_text(encoding="utf-8"))
                     if args.adjudications else {})
    result = compare(own_rows, lead_rows, adjudications, args.tolerance)
    text = json.dumps(result, indent=1, ensure_ascii=False)
    if args.out:
        args.out.write_text(text + "\n", encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
