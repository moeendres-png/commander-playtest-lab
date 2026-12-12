#!/usr/bin/env python3
"""CCER Phase B, Lane B3: power planning (analytic reference values).

All numbers are planning arithmetic under explicitly stated
assumptions -- no pilot ratings exist, nothing here is a measurement.
The binding freeze power simulation (generative scenarios with the
B0-B2 delta distribution) remains NOT_RUN; this module provides the
closed-form reference tables and the exact binomial gate arithmetic
that the simulation must reproduce in its limiting cases.

Primary criterion (per commander/context, holdout):
    MAE improvement M = mean(d_i), d_i = |H_i - R_i| - |G_i - R_i|,
    PASS iff M >= 1.0 AND lower 95% bootstrap bound L > 0.
Normal approximation L ~ M - 1.96 * sigma / sqrt(n_eff), sigma = sd(d).
"""

from __future__ import annotations

import argparse
import json
import math
from math import comb
from statistics import NormalDist

_N = NormalDist()


def mae_power(n_eff: int, mu: float, sigma: float) -> float:
    """P(M >= 1.0 and L > 0) under the normal approximation."""
    if n_eff <= 0 or sigma <= 0:
        raise ValueError("n_eff and sigma must be positive")
    se = sigma / math.sqrt(n_eff)
    threshold = max(1.0, 1.96 * se)
    return 1.0 - _N.cdf((threshold - mu) / se)


def required_n(
    mu: float, sigma: float, target: float = 0.80, cap: int = 100_000
) -> int | None:
    """Smallest effective n reaching `target` power, or None.

    At mu == 1.0 exactly no n reaches 80%: the point threshold alone
    caps power at ~50%.  That is a property of the criterion."""
    for n in range(5, cap + 1):
        if mae_power(n, mu, sigma) >= target:
            return n
    return None


def binom_ge(n: int, k: int, p: float) -> float:
    return sum(comb(n, i) * p**i * (1 - p) ** (n - i) for i in range(k, n + 1))


def binom_le(n: int, k: int, p: float) -> float:
    return sum(comb(n, i) * p**i * (1 - p) ** (n - i) for i in range(k + 1))


def icc_ci_bonett(rho: float, n: int, k: int = 3) -> tuple[float, float]:
    """Approximate 95% CI for ICC(2,1)-type rho (Bonett variance).

    Planning approximation only; the frozen analysis uses the
    Shrout-Fleiss / bootstrap interval from the B4 contract."""
    var = 2 * (1 - rho) ** 2 * (1 + (k - 1) * rho) ** 2 / (k * (k - 1) * (n - 1))
    se = math.sqrt(var)
    return rho - 1.96 * se, rho + 1.96 * se


def detection_probability(trials: int, q: float) -> float:
    """P(at least one event) -- e.g. rule controls catching a material
    error that occurs with probability q per judgment."""
    return 1.0 - (1.0 - q) ** trials


def tables() -> dict:
    out: dict = {
        "mae_power": {},
        "required_n_80": {},
        "icc_ci": {},
        "retest_gate": {},
        "pairs_sign": {},
        "rule_detection": {},
        "share_ge15_gate": {},
    }
    for n in (36, 48, 60, 90, 120):
        out["mae_power"][str(n)] = {
            f"mu={mu},sigma={sigma}": round(mae_power(n, mu, sigma), 3)
            for mu in (0.0, 0.5, 1.0, 1.25, 1.5, 2.0)
            for sigma in (2, 3, 4)
        }
    for mu in (1.0, 1.1, 1.25, 1.5, 2.0):
        for sigma in (2, 3, 4, 5):
            out["required_n_80"][f"mu={mu},sigma={sigma}"] = required_n(mu, sigma)
    for n in (24, 48, 120):
        for rho in (0.70, 0.80, 0.85, 0.90):
            lo, hi = icc_ci_bonett(rho, n)
            out["icc_ci"][f"n={n},rho={rho}"] = [round(lo, 3), round(hi, 3)]
    for p in (0.70, 0.80, 0.85, 0.90, 0.95):
        out["retest_gate"][str(p)] = {
            "per_rater_10_of_12": round(binom_ge(12, 10, p), 3),
            "pooled_30_of_36": round(binom_ge(36, 30, p), 3),
        }
    # 60 pairs: one-sided sign-test critical value at alpha=0.05 is 37
    # (P(X>=37|p=0.5)=0.046); power against true concordance p.
    out["pairs_sign"]["critical_k_alpha05"] = next(
        k for k in range(31, 61) if binom_ge(60, k, 0.5) <= 0.05
    )
    for p in (0.50, 0.55, 0.60, 0.65, 0.70):
        out["pairs_sign"][str(p)] = round(binom_ge(60, 37, p), 3)
    for q in (0.005, 0.01, 0.02, 0.05):
        out["rule_detection"][str(q)] = {
            "24_items_1_rater": round(detection_probability(24, q), 3),
            "24_items_3_raters": round(detection_probability(72, q), 3),
        }
    # Gate: share of pairwise |diff| >= 15 at most 20%; n=120 items,
    # 3 raters -> 360 pairs, pass iff count <= 72 (independence approx).
    for p in (0.10, 0.15, 0.20, 0.25):
        out["share_ge15_gate"][str(p)] = round(binom_le(360, 72, p), 3)
    return out


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.parse_args()
    print(json.dumps(tables(), indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
