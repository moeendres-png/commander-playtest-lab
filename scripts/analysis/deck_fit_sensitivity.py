"""Sensitivity grid for the Deck Fit Score research prototype.

Reads applied JSONL rows (components with raw values + provenance) and
recomputes delta under parameter variations WITHOUT renormalizing missing
families. Reports coverage, delta distribution, top-k stability and pair
reversals vs the baseline. Aggregates only; no card-level publication.
"""

from __future__ import annotations

import itertools
import json
import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from external_evidence import BRACKET_WEIGHTS, WEIGHTS, usage_raw


def _delta(
    row,
    *,
    cap=4.0,
    weight_scale=1.0,
    context_scale=1.0,
    drop_family=None,
    usage_min_n=None,
    usage_shrinkage=None,
    bracket_weights=None,
):
    bw = BRACKET_WEIGHTS if bracket_weights is None else bracket_weights
    fam_num, fam_den = {}, {}
    for key, c in row["components"].items():
        fam = key.split(":")[0]
        if fam == drop_family:
            continue
        w_b = bw.get(c.get("cohort", "B3"), 0.0)
        if w_b == 0.0:
            continue
        raw = c.get("raw")
        if (
            fam == "U"
            and (usage_min_n is not None or usage_shrinkage is not None)
            and c.get("n") is not None
            and c.get("p_role") is not None
        ):
            r = usage_raw(
                c["n_with"],
                c["n"],
                c["p_role"],
                min_n=usage_min_n or 100,
                shrinkage=usage_shrinkage or 50.0,
            )
            raw = r["raw"]
        if raw is None or not (-1.0 <= raw <= 1.0):
            continue
        if not (0.0 <= c.get("reliability_factor", 1.0) <= 1.0):
            continue
        if c.get("context_factor", 1.0) not in (0.0, 0.25, 0.5, 1.0):
            continue
        fam_num[fam] = fam_num.get(fam, 0.0) + w_b * (
            raw
            * c.get("reliability_factor", 1.0)
            * min(1.0, c.get("context_factor", 1.0) * context_scale)
        )
        fam_den[fam] = fam_den.get(fam, 0.0) + w_b
    total = sum(
        WEIGHTS[fam] * weight_scale * fam_num[fam] / fam_den[fam]
        for fam in fam_num
        if fam_den[fam] > 0
    )
    return max(-cap, min(cap, total))


def _stats(rows, deltas, base_deltas):
    order = sorted(range(len(rows)), key=lambda i: -(rows[i]["H"] + deltas[i]))
    base_order = sorted(range(len(rows)), key=lambda i: -(rows[i]["H"] + base_deltas[i]))
    top100 = len(set(order[:100]) & set(base_order[:100]))

    def g(i, ds):
        return max(0.0, min(100.0, rows[i]["H"] + ds[i]))

    reversals = sum(
        1
        for i, j in itertools.combinations(range(min(len(rows), 400)), 2)
        if (g(i, base_deltas) - g(j, base_deltas)) * (g(i, deltas) - g(j, deltas)) < 0
    )
    return {
        "delta_nonzero": sum(1 for d in deltas if d != 0),
        "delta_mean": round(statistics.mean(deltas), 4) if deltas else 0,
        "delta_max": round(max(deltas), 4) if deltas else 0,
        "delta_min": round(min(deltas), 4) if deltas else 0,
        "top100_overlap_vs_baseline": top100,
        "pair_reversals_first400": reversals,
    }


def sensitivity(rows):
    base = [_delta(r) for r in rows]
    grid = {"baseline": _stats(rows, base, base)}
    for cap in (0.0, 2.0, 4.0, 4.5):
        grid[f"cap_{cap}"] = _stats(rows, [_delta(r, cap=cap) for r in rows], base)
    for shrink in (25.0, 50.0, 100.0):
        grid[f"usage_shrinkage_{shrink:g}"] = _stats(
            rows, [_delta(r, usage_shrinkage=shrink) for r in rows], base
        )
    for min_n in (100, 200, 400):
        grid[f"usage_min_n_{min_n}"] = _stats(
            rows, [_delta(r, usage_min_n=min_n) for r in rows], base
        )
    for ctx in (0.0, 0.5, 1.0, 2.0):
        grid[f"context_scale_{ctx}"] = _stats(
            rows, [_delta(r, context_scale=ctx) for r in rows], base
        )
    for scale in (0.8, 1.2):
        grid[f"weights_x{scale}"] = _stats(
            rows, [_delta(r, weight_scale=scale) for r in rows], base
        )
    grid["bracket_weights_equal"] = _stats(
        rows,
        [_delta(r, bracket_weights={"B2": 0.0, "B3": 1.0, "B4": 1.0, "B5": 1.0}) for r in rows],
        base,
    )
    grid["bracket_b3_only"] = _stats(
        rows,
        [_delta(r, bracket_weights={"B2": 0.0, "B3": 1.0, "B4": 0.0, "B5": 0.0}) for r in rows],
        base,
    )
    for fam in ("U", "P", "Q"):
        grid[f"leave_out_{fam}"] = _stats(rows, [_delta(r, drop_family=fam) for r in rows], base)
    grid["_note"] = (
        "Performance min-n 200/400/769 not varied on real rows: "
        "no matched-winrate data present (P descriptive only)."
    )
    return grid


if __name__ == "__main__":
    out = {}
    for path in sys.argv[1:]:
        rows = [json.loads(line) for line in Path(path).read_text().splitlines() if line.strip()]
        out[Path(path).stem] = sensitivity(rows)
    print(json.dumps(out, indent=2))
