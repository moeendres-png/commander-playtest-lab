#!/usr/bin/env python3
"""Phase 1 of the rating v4 work (Refs #2108): recompute the five findings the Owner handed over
(2026-12-04) from the committed artefacts of v2.1, without any new rating and without any usage
data. Every number in ``docs/analysis-reports/rating_v4_phase1_bestand_20261204.md`` comes from
this script (``p1_verify_claims.json``, byte-identical on a second run).

Inputs (all committed): ``chulane_rubric_v2_20261118/`` ``second_run_full_20261122/pooled.jsonl``,
``fullrun_ratings.jsonl`` (run F1), ``fulldrift_ratings.jsonl`` (49 retest cards), ``data/facts.jsonl``,
``audit/*.jsonl``, ``anchors.json``, ``pilot_ratings.jsonl``. Run 2 (R2) per-criterion values are
not stored for wave 2; they are recovered as ``2 * pooled - F1`` (the pooled value is the plain
mean of both runs) and checked against the wave-1 raw file where it exists.

No threshold is set or changed here; this script only measures.
"""

from __future__ import annotations

import json
import math
import random
import statistics
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[4]
V2 = ROOT / "data/research/chulane_rubric_v2_20261118"
OUT = Path(__file__).resolve().parents[1] / "p1_verify_claims.json"
sys.path.insert(0, str(ROOT / "scripts/analysis"))
import rating_v3_eval as ev3  # noqa: E402  (icc21_k reused, AGENTS.md section 9)

CRITERIA = ("E", "F", "T", "R", "K", "D")
SEED = 20261204
DRAWS = 2000


def jl(path: Path) -> list[dict[str, Any]]:
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]


def r(x: float | None, d: int = 3) -> float | None:
    return None if x is None or (isinstance(x, float) and math.isnan(x)) else round(x, d)


def pct(a: int, b: int) -> float:
    return round(100.0 * a / b, 1) if b else float("nan")


def wilson(k: int, n: int, z: float = 1.96) -> list[float]:
    if n == 0:
        return [float("nan"), float("nan")]
    p = k / n
    den = 1 + z * z / n
    c = (p + z * z / (2 * n)) / den
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return [round(100 * (c - h), 1), round(100 * (c + h), 1)]


def ranks(v: list[float]) -> list[float]:
    order = sorted(range(len(v)), key=lambda i: v[i])
    out = [0.0] * len(v)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and v[order[j + 1]] == v[order[i]]:
            j += 1
        for k in range(i, j + 1):
            out[order[k]] = (i + j) / 2 + 1
        i = j + 1
    return out


def pearson(a: list[float], b: list[float]) -> float:
    ma, mb = statistics.fmean(a), statistics.fmean(b)
    sa = math.sqrt(sum((x - ma) ** 2 for x in a))
    sb = math.sqrt(sum((x - mb) ** 2 for x in b))
    return sum((x - ma) * (y - mb) for x, y in zip(a, b, strict=True)) / (sa * sb)


def spearman(a: list[float], b: list[float]) -> float:
    return pearson(ranks(a), ranks(b))


def ols(x: list[list[float]], y: list[float]) -> tuple[list[float], float]:
    """Least squares with intercept; returns (coefficients incl. intercept first, R^2)."""
    p = len(x[0]) + 1
    a = [[0.0] * p for _ in range(p)]
    b = [0.0] * p
    for row, yy in zip(x, y, strict=True):
        v = [1.0, *row]
        for i in range(p):
            b[i] += v[i] * yy
            for j in range(p):
                a[i][j] += v[i] * v[j]
    for i in range(p):  # Gauss-Jordan
        piv = max(range(i, p), key=lambda k: abs(a[k][i]))
        a[i], a[piv], b[i], b[piv] = a[piv], a[i], b[piv], b[i]
        d = a[i][i]
        a[i] = [v / d for v in a[i]]
        b[i] /= d
        for k in range(p):
            if k != i:
                f = a[k][i]
                a[k] = [vk - f * vi for vk, vi in zip(a[k], a[i], strict=True)]
                b[k] -= f * b[i]
    pred = [b[0] + sum(c * v for c, v in zip(b[1:], row, strict=True)) for row in x]
    my = statistics.fmean(y)
    sst = sum((v - my) ** 2 for v in y)
    sse = sum((v - q) ** 2 for v, q in zip(y, pred, strict=True))
    return b, 1 - sse / sst


def boot(items: list[Any], fn: Any, draws: int = DRAWS) -> list[float | None]:
    rng = random.Random(SEED)
    vals = [fn(rng.choices(items, k=len(items))) for _ in range(draws)]
    return ev3.interval(vals)


def diff_stats(d: list[float]) -> dict[str, Any]:
    ad = [abs(v) for v in d]
    n = len(d)
    big = sum(1 for v in ad if v >= 15)
    return {
        "n": n,
        "mean_abs": r(statistics.fmean(ad), 2),
        "median_abs": statistics.median(ad),
        "max_abs": max(ad),
        "share_ge15": pct(big, n),
        "n_ge15": big,
        "share_ge15_wilson95": wilson(big, n),
        "bias_mean": r(statistics.fmean(d), 2),
        "bias_ci95": boot(d, lambda s: statistics.fmean(s)),
        "sd": r(statistics.stdev(d), 2),
    }


def main() -> None:
    pooled = {x["card"]: x for x in jl(V2 / "second_run_full_20261122/pooled.jsonl")}
    f1 = {x["card"]: x for x in jl(V2 / "fullrun_ratings.jsonl")}
    facts = {x["name"]: x for x in jl(V2 / "data/facts.jsonl")}
    drift = {x["card"]: x for x in jl(V2 / "fulldrift_ratings.jsonl")}
    cards = sorted(pooled)
    assert len(cards) == 922 and set(cards) == set(f1), "pool mismatch"
    res: dict[str, Any] = {
        "schema": "rating-v4-p1-verify-1",
        "seed": SEED,
        "draws": DRAWS,
        "n_cards": len(cards),
    }

    # ---------------------------------------------------------------- finding 1: run comparison
    h1 = [float(pooled[c]["H_F1"]) for c in cards]
    h2 = [float(pooled[c]["H_R2"]) for c in cards]
    d = [b - a for a, b in zip(h1, h2, strict=True)]
    rows = [[a, b] for a, b in zip(h1, h2, strict=True)]
    f1_ok = all(pooled[c]["H_F1"] == f1[c]["scores"]["H"] for c in cards)
    res["f1_vs_r2"] = {
        **diff_stats(d),
        "h_f1_equals_fullrun": f1_ok,
        "icc21": r(ev3.icc21_k(rows)),
        "icc21_ci95": [r(v) for v in ev3.boot_ci(rows, ev3.icc21_k, DRAWS)],
        "spearman": r(spearman(h1, h2)),
        "mean_f1": r(statistics.fmean(h1), 2),
        "mean_r2": r(statistics.fmean(h2), 2),
        "sd_f1": r(statistics.stdev(h1), 2),
        "sd_r2": r(statistics.stdev(h2), 2),
    }
    waves: dict[str, list[float]] = defaultdict(list)
    for c, dd in zip(cards, d, strict=True):
        waves[str(pooled[c]["quelle_R2"]).split(":")[0]].append(dd)
    res["f1_vs_r2_by_r2_wave"] = {k: diff_stats(v) for k, v in sorted(waves.items())}
    # drift test as published (49 cards, F1 vs F2, same guide, same rater tier)
    dc = sorted(drift)
    dd = [float(drift[c]["scores"]["H"]) - float(f1[c]["scores"]["H"]) for c in dc]
    res["drift_f1_vs_f2"] = {
        **diff_stats(dd),
        "icc21": r(ev3.icc21_k([[f1[c]["scores"]["H"], drift[c]["scores"]["H"]] for c in dc])),
        "r2_minus_f1_on_same_49": diff_stats(
            [float(pooled[c]["H_R2"]) - float(pooled[c]["H_F1"]) for c in dc]
        ),
    }

    # ---------------------------------------------------------------- finding 2: scale position and card kind
    hp = [float(pooled[c]["H_pooled"]) for c in cards]
    bins = [(0, 10), (10, 30), (30, 45), (45, 65), (65, 101)]
    by_bin = {}
    for lo, hi in bins:
        idx = [i for i, v in enumerate(hp) if lo <= v < hi]
        by_bin[f"{lo}-{min(hi, 100)}"] = (
            diff_stats([d[i] for i in idx]) if len(idx) > 2 else {"n": len(idx)}
        )
    mid = [i for i, v in enumerate(hp) if 30 <= v <= 65]
    res["by_pooled_h_bin"] = by_bin
    res["mid_30_65_pooled"] = diff_stats([d[i] for i in mid])
    # alternative binning on the F1 value alone (shows the regression-to-the-mean artefact)
    mid_f1 = [i for i, v in enumerate(h1) if 30 <= v <= 65]
    res["mid_30_65_by_f1_alone"] = diff_stats([d[i] for i in mid_f1])
    kind = {}
    for c in cards:
        fc = facts[c]
        kind[c] = (
            "land"
            if fc["is_land_front"]
            else ("creature" if fc["is_creature_front"] else "noncreature")
        )
    res["by_kind"] = {
        k: diff_stats([dd_ for c, dd_ in zip(cards, d, strict=True) if kind[c] == k])
        for k in ("land", "creature", "noncreature")
    }
    res["by_kind"]["spell_all"] = diff_stats(
        [dd_ for c, dd_ in zip(cards, d, strict=True) if kind[c] != "land"]
    )
    res["by_kind_bias_creature_minus_noncreature"] = r(
        statistics.fmean([dd_ for c, dd_ in zip(cards, d, strict=True) if kind[c] == "creature"])
        - statistics.fmean(
            [dd_ for c, dd_ in zip(cards, d, strict=True) if kind[c] == "noncreature"]
        ),
        2,
    )
    res["h_floor"] = {
        "share_h_pooled_le10": pct(sum(1 for v in hp if v <= 10), len(hp)),
        "n_both_runs_le10": sum(1 for a, b in zip(h1, h2, strict=True) if a <= 10 and b <= 10),
    }

    # ---------------------------------------------------------------- finding 4: H explained by the criteria
    x1 = [[float(f1[c]["scores"][k]) for k in CRITERIA] for c in cards]
    coef, r2_f1 = ols(x1, h1)
    # R2 criteria recovered: 2 * pooled - F1 (check on the wave-1 raw file)
    r2c = {
        c: {
            k: 2 * float(pooled[c]["teilkriterien_gepoolt"][k]) - float(f1[c]["scores"][k])
            for k in CRITERIA
        }
        for c in cards
    }
    raw1 = []
    for p in sorted((V2 / "second_run_20261122").glob("rr_output_*.jsonl")):
        raw1 += jl(p)
    chk = [
        (abs(r2c[x["card"]][k] - float(x["scores"][k])))
        for x in raw1
        if x["card"] in r2c
        for k in CRITERIA
    ]
    x2 = [[r2c[c][k] for k in CRITERIA] for c in cards]
    coef2, r2_r2 = ols(x2, h2)
    xe = [[float(f1[c]["scores"][k]) for k in ("E", "F", "R")] for c in cards]
    _, r2_efr = ols(xe, h1)
    # 5-fold cross-validated R^2 for F1
    rng = random.Random(SEED)
    idx = list(range(len(cards)))
    rng.shuffle(idx)
    folds = [idx[i::5] for i in range(5)]
    sse = sst = 0.0
    my = statistics.fmean(h1)
    for f in folds:
        tr = [i for i in idx if i not in set(f)]
        b, _ = ols([x1[i] for i in tr], [h1[i] for i in tr])
        for i in f:
            p = b[0] + sum(cf * v for cf, v in zip(b[1:], x1[i], strict=True))
            sse += (h1[i] - p) ** 2
            sst += (h1[i] - my) ** 2
    mean_crit_f1 = [statistics.fmean(row) for row in x1]
    res["h_from_criteria"] = {
        "r2_f1_ols_E_F_T_R_K_D": r(r2_f1, 4),
        "weights_f1": {k: r(v, 3) for k, v in zip(("intercept", *CRITERIA), coef, strict=True)},
        "r2_r2_reconstructed": r(r2_r2, 4),
        "weights_r2_reconstructed": {
            k: r(v, 3) for k, v in zip(("intercept", *CRITERIA), coef2, strict=True)
        },
        "r2_f1_only_E_F_R": r(r2_efr, 4),
        "r2_f1_5fold_cv": r(1 - sse / sst, 4),
        "h_minus_criteria_mean_f1": r(
            statistics.fmean([a - b for a, b in zip(h1, mean_crit_f1, strict=True)]), 2
        ),
        "wave1_reconstruction_max_abs_error": max(chk) if chk else None,
        "wave1_reconstruction_n": len(chk),
    }
    dcrit = [[x2[i][j] - x1[i][j] for j in range(len(CRITERIA))] for i in range(len(cards))]
    _, r2_d = ols(dcrit, d)
    res["h_from_criteria"]["r2_of_run_difference_on_criteria_differences"] = r(r2_d, 4)
    res["h_from_criteria"]["mean_criteria_shift_r2_minus_f1"] = {
        k: r(statistics.fmean([row[j] for row in dcrit]), 2) for j, k in enumerate(CRITERIA)
    }

    # per-criterion agreement between the runs (R2 criteria recovered as above)
    res["criteria_f1_vs_r2"] = {
        k: {
            "icc21": r(ev3.icc21_k([[x1[i][j], x2[i][j]] for i in range(len(cards))])),
            "mean_abs_diff": r(
                statistics.fmean([abs(x2[i][j] - x1[i][j]) for i in range(len(cards))]), 2
            ),
            "share_ge15": pct(
                sum(1 for i in range(len(cards)) if abs(x2[i][j] - x1[i][j]) >= 15), len(cards)
            ),
        }
        for j, k in enumerate(CRITERIA)
    }
    # is the part of H that the criteria do not explain reproducible between runs?
    res1 = [
        a - (coef[0] + sum(cf * v for cf, v in zip(coef[1:], row, strict=True)))
        for a, row in zip(h1, x1, strict=True)
    ]
    res2 = [
        a - (coef2[0] + sum(cf * v for cf, v in zip(coef2[1:], row, strict=True)))
        for a, row in zip(h2, x2, strict=True)
    ]
    res["h_from_criteria"]["residual_h_corr_between_runs"] = r(pearson(res1, res2), 3)
    res["h_from_criteria"]["residual_h_sd_f1"] = r(statistics.pstdev(res1), 2)
    res["h_from_criteria"]["residual_h_sd_r2"] = r(statistics.pstdev(res2), 2)
    # H predicted from the criteria of one run, compared with H of the other run (cross-run transfer)
    pr1 = [coef[0] + sum(cf * v for cf, v in zip(coef[1:], row, strict=True)) for row in x1]
    pr2 = [coef[0] + sum(cf * v for cf, v in zip(coef[1:], row, strict=True)) for row in x2]
    res["h_from_criteria"]["icc21_f1_formula_vs_r2_formula_same_weights"] = r(
        ev3.icc21_k([[a, b] for a, b in zip(pr1, pr2, strict=True)])
    )
    res["h_from_criteria"]["icc21_free_h"] = res["f1_vs_r2"]["icc21"]

    # cross-family check on the 70 cards of the independent rater G1 (a second model family, v2 audit)
    g1 = {x["card"]: x for x in jl(V2 / "audit/independent_rater_ratings.jsonl")}
    gc = sorted(c for c in g1 if c in f1)
    cf = {c: i for i, c in enumerate(cards)}
    gx = [[float(g1[c]["scores"][k]) for k in CRITERIA] for c in gc]
    gh = [float(g1[c]["scores"]["H"]) for c in gc]
    gres = [
        a - (coef[0] + sum(w * v for w, v in zip(coef[1:], row, strict=True)))
        for a, row in zip(gh, gx, strict=True)
    ]
    fres = [res1[cf[c]] for c in gc]
    rres = [res2[cf[c]] for c in gc]

    def form(row: list[float]) -> float:
        return coef[0] + sum(w * v for w, v in zip(coef[1:], row, strict=True))

    res["cross_family_g1_70"] = {
        "n": len(gc),
        "free_h_icc21_g1_vs_f1": r(ev3.icc21_k([[gh[i], h1[cf[c]]] for i, c in enumerate(gc)])),
        "free_h_icc21_g1_vs_r2": r(ev3.icc21_k([[gh[i], h2[cf[c]]] for i, c in enumerate(gc)])),
        "free_h_icc21_f1_vs_r2_same_cards": r(ev3.icc21_k([[h1[cf[c]], h2[cf[c]]] for c in gc])),
        "formula_h_icc21_g1_vs_f1": r(
            ev3.icc21_k([[form(gx[i]), form(x1[cf[c]])] for i, c in enumerate(gc)])
        ),
        "formula_h_icc21_g1_vs_r2": r(
            ev3.icc21_k([[form(gx[i]), form(x2[cf[c]])] for i, c in enumerate(gc)])
        ),
        "formula_h_icc21_f1_vs_r2_same_cards": r(
            ev3.icc21_k([[form(x1[cf[c]]), form(x2[cf[c]])] for c in gc])
        ),
        "residual_h_corr_g1_vs_f1": r(pearson(gres, fres), 3),
        "residual_h_corr_g1_vs_r2": r(pearson(gres, rres), 3),
        "residual_h_corr_f1_vs_r2_same_cards": r(pearson(fres, rres), 3),
        "mean_h_g1_minus_f1": r(statistics.fmean([gh[i] - h1[cf[c]] for i, c in enumerate(gc)]), 2),
        "mean_h_g1_minus_r2": r(statistics.fmean([gh[i] - h2[cf[c]] for i, c in enumerate(gc)]), 2),
        "share_ge15_g1_vs_f1": pct(
            sum(1 for i, c in enumerate(gc) if abs(gh[i] - h1[cf[c]]) >= 15), len(gc)
        ),
        "share_ge15_g1_vs_r2": pct(
            sum(1 for i, c in enumerate(gc) if abs(gh[i] - h2[cf[c]]) >= 15), len(gc)
        ),
        "share_ge15_f1_vs_r2_same_cards": pct(
            sum(1 for c in gc if abs(h1[cf[c]] - h2[cf[c]]) >= 15), len(gc)
        ),
    }

    # ---------------------------------------------------------------- finding 3: audit biases, v2.2 over-correction
    flagged = jl(V2 / "audit/audit_A_flagged.jsonl")
    high = [x for x in flagged if x["kind"] == "H zu hoch"]
    both = sum(
        1
        for x in high
        if pooled[x["card"]]["H_F1"] > x["proposed_H_high"]
        and pooled[x["card"]]["H_R2"] > x["proposed_H_high"]
    )
    f1_only = sum(
        1
        for x in high
        if pooled[x["card"]]["H_F1"] > x["proposed_H_high"]
        and not pooled[x["card"]]["H_R2"] > x["proposed_H_high"]
    )
    r2_only = sum(
        1
        for x in high
        if pooled[x["card"]]["H_R2"] > x["proposed_H_high"]
        and not pooled[x["card"]]["H_F1"] > x["proposed_H_high"]
    )
    r2_in = sum(
        1 for x in high if x["proposed_H_low"] <= pooled[x["card"]]["H_R2"] <= x["proposed_H_high"]
    )
    res["audit_flagged_too_high"] = {
        "n": len(high),
        "f1_above_reviewer_range_and_r2_above": both,
        "f1_above_only": f1_only,
        "r2_above_only": r2_only,
        "r2_inside_reviewer_range": r2_in,
        "mean_f1_minus_range_high": r(
            statistics.fmean([pooled[x["card"]]["H_F1"] - x["proposed_H_high"] for x in high]), 1
        ),
        "mean_r2_minus_range_high": r(
            statistics.fmean([pooled[x["card"]]["H_R2"] - x["proposed_H_high"] for x in high]), 1
        ),
        "note": "the reviewer range is itself a model judgement, not ground truth",
    }
    v22 = jl(V2 / "audit/guide_v22_test_ratings.jsonl")
    flag_names = set(json.loads((V2 / "audit/guide_v22_test_sample.json").read_text())["flagged"])
    ctrl = [x for x in v22 if x["card"] not in flag_names]
    fl = [x for x in v22 if x["card"] in flag_names]
    cd_f1 = [float(x["scores"]["H"]) - float(pooled[x["card"]]["H_F1"]) for x in ctrl]
    cd_r2 = [float(pooled[x["card"]]["H_R2"]) - float(pooled[x["card"]]["H_F1"]) for x in ctrl]
    cd_pool = [float(x["scores"]["H"]) - float(pooled[x["card"]]["H_pooled"]) for x in ctrl]
    res["v22_controls"] = {
        "n_controls": len(ctrl),
        "v22_minus_f1": diff_stats(cd_f1),
        "r2_minus_f1_same_cards": diff_stats(cd_r2),
        "v22_minus_h_pooled": diff_stats(cd_pool),
        "note": "fair baseline for 'natural' variation of one fresh run is R2 minus F1 on the same cards, not the 49-card same-condition retest",
    }
    lo_hi = {x["card"]: (x["proposed_H_low"], x["proposed_H_high"]) for x in flagged}
    inside = sum(
        1
        for x in fl
        if x["card"] in lo_hi and lo_hi[x["card"]][0] <= x["scores"]["H"] <= lo_hi[x["card"]][1]
    )
    res["v22_flagged_inside_reviewer_range"] = {"n": len(fl), "inside": inside}

    # ---------------------------------------------------------------- finding 5: anchors
    anchors = json.loads((V2 / "anchors.json").read_text())
    fixed_h: dict[str, float] = {}
    for grp in ("spell", "land"):
        for e in anchors[grp].get("H", []):
            if "fixed" in e["kind"]:
                fixed_h[e["card"]] = float(e["value"])
    present = {c: v for c, v in fixed_h.items() if c in f1}
    pil = jl(V2 / "pilot_ratings.jsonl")
    per_anchor = {}
    for c, v in sorted(present.items()):
        large = [
            x["scores"]["H"]
            for x in pil
            if x["card"] == c and x.get("rater_tier") == "large" and not x.get("retest")
        ]
        per_anchor[c] = {
            "fixed_h": v,
            "f1_full": f1[c]["scores"]["H"],
            "r2": pooled[c]["H_R2"],
            "pilot_large_mean": r(statistics.fmean(large), 1) if large else None,
        }

    def mae(key: str) -> float | None:
        vals = [abs(a[key] - a["fixed_h"]) for a in per_anchor.values() if a[key] is not None]
        return r(statistics.fmean(vals), 2) if vals else None

    errs = sorted(
        (
            (abs(a["pilot_large_mean"] - a["fixed_h"]), c)
            for c, a in per_anchor.items()
            if a["pilot_large_mean"] is not None
        ),
        reverse=True,
    )
    top3 = sum(e for e, _ in errs[:3])
    t_rows = [x for x in pil if x["rater"] in ("T1", "T2") and x["card"] in fixed_h]
    by_t: dict[str, list[float]] = defaultdict(list)
    for x in t_rows:
        by_t[x["card"]].append(float(x["scores"]["H"]))
    t_err = {c: abs(statistics.fmean(v) - fixed_h[c]) for c, v in by_t.items()}
    s_rows = [
        x
        for x in pil
        if x["rater"] in ("S1", "S2") and not x.get("retest") and x["card"] in fixed_h
    ]
    by_s: dict[str, list[float]] = defaultdict(list)
    for x in s_rows:
        by_s[x["card"]].append(float(x["scores"]["H"]))
    s_err = {c: abs(statistics.fmean(v) - fixed_h[c]) for c, v in by_s.items()}

    def top3_split(err: dict[str, float]) -> dict[str, object]:
        ranked = sorted(err.items(), key=lambda kv: kv[1], reverse=True)
        total = sum(e for _, e in ranked)
        return {
            "top3": [c for c, _ in ranked[:3]],
            "top3_share_of_total_error": r(sum(e for _, e in ranked[:3]) / total, 3),
            "mae_without_top3": r(statistics.fmean([e for _, e in ranked[3:]]), 2),
        }

    res["anchors_h_fixed_v1"] = {
        "split_T1_T2": top3_split(t_err),
        "split_S1_S2": top3_split(s_err),
        "mae_v21_T1_T2_rater_mean": r(statistics.fmean(list(t_err.values())), 2),
        "n_anchors_v21_T": len(t_err),
        "mae_v2_S1_S2_rater_mean": r(statistics.fmean(list(s_err.values())), 2),
        "n_anchors_in_pool": len(present),
        "per_anchor": per_anchor,
        "mae_pilot_large_mean": mae("pilot_large_mean"),
        "mae_f1_full": mae("f1_full"),
        "mae_r2": mae("r2"),
        "top3_by_pilot_error": [c for _, c in errs[:3]],
        "top3_share_of_total_error_pilot": r(top3 / sum(e for e, _ in errs), 3) if errs else None,
        "mae_without_top3_pilot": r(statistics.fmean([e for e, _ in errs[3:]]), 2)
        if len(errs) > 3
        else None,
    }
    OUT.write_text(
        json.dumps(res, indent=1, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print(json.dumps(res, indent=1, sort_keys=True, ensure_ascii=False))


if __name__ == "__main__":
    main()
