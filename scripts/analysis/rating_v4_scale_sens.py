"""Scale sensitivity of H_v4 for one pilot stage (Refs #2108): report only, no gate.

Runs the evaluation through the round wrapper (same arguments as ``rating_v4_round_eval.py``,
including its output options, which this script does not change) and reads, from the evaluator's own
placement, the spread of H_v4 and of the free H per rater over the non-anchor cards with three valid
raters, and the share of large jumps when the jump threshold of 15 points is rescaled by the ratio
of the two spreads. Nothing here changes a gate, a threshold or the evaluator."""

from __future__ import annotations

import argparse
import json
import statistics
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))

import rating_v4_round_eval as rw

# Use the exact evaluator instance that the round wrapper invokes.
ev = rw.ev

JUMP = 15.0


def _spread(values: list[float]) -> dict[str, float]:
    return {
        "pop": round(statistics.pstdev(values), 2),
        "sample": round(statistics.stdev(values), 2),
    }


def sensitivity(plc: dict[str, Any]) -> dict[str, Any]:
    cards = [o for o in plc["plain"] if plc["agg"][o]["n_rater"] == 3]
    hv = {r: [float(plc["rh"][o][r]) for o in cards] for r in ev.PANEL}
    hf = {r: [float(plc["placed"][o]["gueltig"][r]["werte"]["H"]) for o in cards] for r in ev.PANEL}
    pairs: dict[str, Any] = {}
    for a, b in ev.RATER_PAIRS:
        sd_v = statistics.mean([statistics.pstdev(hv[a]), statistics.pstdev(hv[b])])
        sd_f = statistics.mean([statistics.pstdev(hf[a]), statistics.pstdev(hf[b])])
        thr = JUMP * sd_v / sd_f
        diffs = [abs(x - y) for x, y in zip(hv[a], hv[b], strict=True)]
        big = sum(ev.ge(d, JUMP) for d in diffs)
        big_adj = sum(d >= thr for d in diffs)
        pairs[f"{a}-{b}"] = {
            "schwelle_skaliert": round(thr, 1), "grosse_spruenge_15": big,
            "grosse_spruenge_skaliert": big_adj, "n": len(diffs),
            "anteil_15": round(big / len(diffs), 3), "anteil_skaliert": round(big_adj / len(diffs), 3),
        }  # fmt: skip
    return {
        "n_karten": len(cards), "schaetzer": "pop = Grundgesamtheit, sample = Stichprobe",
        "sd_h_v4": {r: _spread(hv[r]) for r in ev.PANEL},
        "sd_h_frei": {r: _spread(hf[r]) for r in ev.PANEL},
        "paare": pairs,
        "mittel_anteil_skaliert": round(statistics.mean(p["anteil_skaliert"] for p in pairs.values()), 3),
        "hinweis": "nur berichtet, kein Gate, vorab nicht festgelegt",
    }  # fmt: skip


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--sens-out", type=Path, required=True)
    args, rest = ap.parse_known_args(argv)
    captured: list[dict[str, Any]] = []
    original = ev.place

    def spy(st: Any, core: Any) -> dict[str, Any]:
        out = original(st, core)
        captured.append(out)
        return out

    ev.place = spy
    try:
        code = rw.main(rest)
    finally:
        ev.place = original
    if code != 0 or not captured:
        return code or 2
    args.sens_out.write_text(
        json.dumps(sensitivity(captured[0]), indent=1, sort_keys=True, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
