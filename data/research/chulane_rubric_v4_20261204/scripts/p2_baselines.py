#!/usr/bin/env python3
"""Phase 2 of the rating v4 work (Refs #2108): baselines from the OLD runs (F1, R2) for the gates
that v4 adds to the v3 plan, measured BEFORE any v4 rating exists. The rule that sets a threshold is
the one of the v3 plan (section 0): better than the old runs under the same H definition on all
922 cards, and met by fewer than 5 % of pilot-shaped draws of the old runs (dry run).

H definition used here is the v3 formula with N = 100 - D as the stand-in for N:
H = 0.3 E + 0.3 F + 0.2 R + 0.1 T + 0.1 K - 0.2 N, bounded to 0..100 (weights set in the v3 plan,
derived from F1's OLS weights and rounded; not fitted here).

Output: ``p2_baselines.json`` (deterministic: seeded draws, byte-identical on a second run).
"""

from __future__ import annotations

import json
import math
import random
import statistics
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[4]
V2 = ROOT / "data/research/chulane_rubric_v2_20261118"
V3 = ROOT / "data/research/chulane_rubric_v3_20261123"
OUT = Path(__file__).resolve().parents[1] / "p2_baselines.json"
sys.path.insert(0, str(ROOT / "scripts/analysis"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import rating_v3_eval as ev3  # noqa: E402
from p1_verify_claims import jl, pearson, ranks  # noqa: E402

W = {"E": 0.3, "F": 0.3, "R": 0.2, "T": 0.1, "K": 0.1}
SEED = 20261204
DRAWS = 200


def hform(c: dict[str, float]) -> float:
    return min(100.0, max(0.0, sum(w * c[k] for k, w in W.items()) - 0.2 * (100 - c["D"])))


def metrics(a: list[float], b: list[float]) -> dict[str, float]:
    d = [y - x for x, y in zip(a, b, strict=True)]
    sd = statistics.pstdev(a + b)
    return {
        "icc21": ev3.icc21_k([[x, y] for x, y in zip(a, b, strict=True)]),
        "spearman": pearson(ranks(a), ranks(b)),
        "mean_abs": statistics.fmean(abs(v) for v in d),
        "mean_abs_over_sd": statistics.fmean(abs(v) for v in d) / sd,
        "share_ge15": sum(1 for v in d if abs(v) >= 15) / len(d),
        "share_ge25": sum(1 for v in d if abs(v) >= 25) / len(d),
        "bias": statistics.fmean(d),
    }


def pct(vals: list[float], q: float) -> float:
    s = sorted(vals)
    k = (len(s) - 1) * q
    lo, hi = math.floor(k), math.ceil(k)
    return s[lo] + (s[hi] - s[lo]) * (k - lo)


def main() -> None:
    pooled = {x["card"]: x for x in jl(V2 / "second_run_full_20261122/pooled.jsonl")}
    f1 = {x["card"]: x for x in jl(V2 / "fullrun_ratings.jsonl")}
    facts = {x["name"]: x for x in jl(V2 / "data/facts.jsonl")}
    anchors = json.loads((V2 / "anchors.json").read_text())
    anchor_names = {
        e["card"]
        for g in ("spell", "land")
        for rows in anchors[g].values()
        if isinstance(rows, list)
        for e in rows
    }
    unfair = {
        x["card"] for x in json.loads((V3 / "phaseA_unfair_cards.json").read_text())["karten"]
    }
    cards = sorted(pooled)
    crit = ("E", "F", "T", "R", "K", "D")
    c1 = {c: {k: float(f1[c]["scores"][k]) for k in crit} for c in cards}
    c2 = {
        c: {k: 2 * float(pooled[c]["teilkriterien_gepoolt"][k]) - c1[c][k] for k in crit}
        for c in cards
    }
    a = {c: hform(c1[c]) for c in cards}
    b = {c: hform(c2[c]) for c in cards}
    kind = {
        c: (
            "land"
            if facts[c]["is_land_front"]
            else "creature"
            if facts[c]["is_creature_front"]
            else "noncreature"
        )
        for c in cards
    }
    dfree = {c: float(pooled[c]["H_R2"]) - float(pooled[c]["H_F1"]) for c in cards}
    res: dict[str, Any] = {
        "schema": "rating-v4-p2-baselines-1",
        "seed": SEED,
        "draws": DRAWS,
        "h_definition": "v3 formula, N = 100 - D",
    }
    res["all_922_formula_h"] = {
        k: round(v, 4) for k, v in metrics([a[c] for c in cards], [b[c] for c in cards]).items()
    }
    res["all_922_formula_h"]["sd_pooled"] = round(
        statistics.pstdev([a[c] for c in cards] + [b[c] for c in cards]), 3
    )
    non_anchor = [c for c in cards if c not in anchor_names]
    # pilot-shaped draw (v3 plan section 3, simplified quotas): 10 hard-to-judge, 40 hard (|d| >= 15 in free H),
    # 30 control (|d| < 5, no land: 15 creatures, 15 others), 10 lands
    rng = random.Random(SEED)
    draws = []
    for _ in range(DRAWS):
        used: set[str] = set()

        def take(pool: list[str], n: int, used: set[str] = used) -> list[str]:
            pool = [c for c in pool if c not in used]
            got = rng.sample(sorted(pool), n)
            used.update(got)
            return got

        s_unfair = take([c for c in non_anchor if c in unfair], 10)
        s_hard = take([c for c in non_anchor if abs(dfree[c]) >= 15], 40)
        s_ctrl = take(
            [c for c in non_anchor if abs(dfree[c]) < 5 and kind[c] == "creature"], 15
        ) + take([c for c in non_anchor if abs(dfree[c]) < 5 and kind[c] == "noncreature"], 15)
        s_land = take([c for c in non_anchor if kind[c] == "land"], 10)
        sel = s_unfair + s_hard + s_ctrl + s_land
        draws.append(metrics([a[c] for c in sel], [b[c] for c in sel]))
    res["pilot_shaped_draws"] = {
        k: {
            "p05": round(pct([d[k] for d in draws], 0.05), 4),
            "median": round(pct([d[k] for d in draws], 0.5), 4),
            "p95": round(pct([d[k] for d in draws], 0.95), 4),
        }
        for k in draws[0]
    }
    cand = {
        "icc21": [0.80, 0.83, 0.85, 0.87, 0.90],
        "spearman": [0.88, 0.90, 0.92, 0.93, 0.94],
        "share_ge15": [0.04, 0.05, 0.06, 0.08, 0.10, 0.12, 0.15],
        "share_ge25": [0.01, 0.02, 0.03],
    }
    out = {}
    for k, ts in cand.items():
        vals = [d[k] for d in draws]
        out[k] = {
            f"{t}": round(
                sum(1 for v in vals if (v >= t if k in ("icc21", "spearman") else v <= t))
                / len(vals),
                3,
            )
            for t in ts
        }
    res["share_of_old_pilot_shaped_draws_meeting_threshold"] = out
    # random-sample (not pilot-shaped) baseline: 100 random non-anchor cards, 200 draws
    rnd = []
    for _ in range(DRAWS):
        sel = rng.sample(sorted(non_anchor), 100)
        rnd.append(metrics([a[c] for c in sel], [b[c] for c in sel]))
    res["random_100_draws"] = {
        k: {
            "p05": round(pct([d[k] for d in rnd], 0.05), 4),
            "median": round(pct([d[k] for d in rnd], 0.5), 4),
            "p95": round(pct([d[k] for d in rnd], 0.95), 4),
        }
        for k in rnd[0]
    }
    OUT.write_text(json.dumps(res, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(res, indent=1, sort_keys=True))


if __name__ == "__main__":
    main()
