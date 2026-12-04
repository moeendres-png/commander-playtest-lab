#!/usr/bin/env python3
"""Phase 2 (Refs #2108): how often does a GOOD process fail the v4 pilot gates by sampling noise alone?

Synthetic pilot without any quality defect: 90 non-anchor cards, true value + rater noise, no drift,
no rater offset (offset variants listed separately). Gates simulated here (the new ones; S3, S5, S6
keep their false-alarm rates from the v3 plan, section 3, and are combined by independence):

  S1   ICC(2,1) between A, B, C >= 0.87 and lower 95 % bound >= 0.80 (bootstrap, 200 draws here)
  S2a  mean over the 3 rater pairs of the share |dH| >= 15 is <= 5 %
  S2b  mean pairwise Spearman >= 0.87 and smallest pairwise Spearman >= 0.83
  R1   panel-median retest: ICC(2,1) >= 0.94 and share |d| >= 15 <= 3 % (90 cards, 3 raters again)

Noise model for one rating: true + persistent rater x card part (repeats between test and retest) +
transient part (fresh at every rating). Total noise SD = SD_total * sqrt(1 - ICC); the transient SD is
set to 3.5 (R2 retest, SD/sqrt(2) = 3.93 on the free H; the formula averages criteria, so slightly
lower) and the rest is persistent. Deterministic (numpy default_rng, fixed seeds).
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np

OUT = Path(__file__).resolve().parents[1] / "p2_power.json"
N, REPS, BOOT = 90, 1000, 200
SD_TOTAL = 16.0
TRANSIENT = 3.5


def icc21(x: np.ndarray) -> float:
    n, k = x.shape
    g = x.mean()
    msr = k * ((x.mean(1) - g) ** 2).sum() / (n - 1)
    msc = n * ((x.mean(0) - g) ** 2).sum() / (k - 1)
    sse = ((x - x.mean(1, keepdims=True) - x.mean(0, keepdims=True) + g) ** 2).sum()
    mse = sse / ((n - 1) * (k - 1))
    return float((msr - mse) / (msr + (k - 1) * mse + k * (msc - mse) / n))


def rank(v: np.ndarray) -> np.ndarray:
    return v.argsort().argsort().astype(float)


def sim(icc_true: float, offset_sd: float, seed: int) -> dict[str, float]:
    rng = np.random.default_rng(seed)
    sd_noise = SD_TOTAL * np.sqrt(1 - icc_true)
    sd_persist = np.sqrt(max(sd_noise**2 - TRANSIENT**2, 0.0))
    sd_true = SD_TOTAL * np.sqrt(icc_true)
    out = {"S1": 0, "S2a": 0, "S2b": 0, "R1": 0, "ALL4": 0}
    offsets = np.array([0.0, offset_sd * SD_TOTAL, -offset_sd * SD_TOTAL])
    for _ in range(REPS):
        t = rng.normal(33, sd_true, N)
        persist = rng.normal(0, sd_persist, (N, 3))
        r1 = np.clip(t[:, None] + persist + rng.normal(0, TRANSIENT, (N, 3)) + offsets, 0, 100)
        r2 = np.clip(t[:, None] + persist + rng.normal(0, TRANSIENT, (N, 3)) + offsets, 0, 100)
        point = icc21(r1)
        boots = [icc21(r1[rng.integers(0, N, N)]) for _ in range(BOOT)]
        s1 = point >= 0.87 and np.percentile(boots, 2.5) >= 0.80
        pairs = [(0, 1), (0, 2), (1, 2)]
        share = np.mean([(np.abs(r1[:, a] - r1[:, b]) >= 15).mean() for a, b in pairs])
        s2a = share <= 0.05
        sps = [np.corrcoef(rank(r1[:, a]), rank(r1[:, b]))[0, 1] for a, b in pairs]
        s2b = float(np.mean(sps)) >= 0.87 and min(sps) >= 0.83
        m1, m2 = np.median(r1, 1), np.median(r2, 1)
        r1ok = icc21(np.c_[m1, m2]) >= 0.94 and (np.abs(m1 - m2) >= 15).mean() <= 0.03
        for k, v in (("S1", s1), ("S2a", s2a), ("S2b", s2b), ("R1", r1ok)):
            out[k] += int(not v)
        out["ALL4"] += int(not (s1 and s2a and s2b and r1ok))
    return {k: round(v / REPS, 3) for k, v in out.items()}


def main() -> None:
    res = {
        "schema": "rating-v4-p2-power-1",
        "n_cards": N,
        "reps": REPS,
        "boot": BOOT,
        "sd_total": SD_TOTAL,
        "transient_sd": TRANSIENT,
        "note": "values are the share of simulated good pilots that FAIL the gate; ALL4 = fail at least one of the four",
    }
    for icc in (0.87, 0.90, 0.93, 0.95):
        for off in (0.0, 0.1):
            res[f"icc_{icc}_offset_{off}"] = sim(
                icc, off, seed=20261204 + int(icc * 100) + int(off * 100)
            )
    OUT.write_text(json.dumps(res, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(res, indent=1, sort_keys=True))


if __name__ == "__main__":
    main()
