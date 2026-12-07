"""Archived pilot cross-check scratch script (P-A vs P-B G4 and family splits).

Preserved from rating-v4/final-pilot-run for provenance; reformatted and neutralized
for AGENTS.md section 12 hygiene and CI ruff checks (not sealed in any SHA256SUMS).
"""

from __future__ import annotations

import glob
import json
import re
from pathlib import Path

import numpy as np

BASE = Path(__file__).resolve().parents[2]


def gref(scores: dict[str, float], art: str, mv: float) -> float:
    if art == "land":
        core = 0.30 * scores["K1"] + 0.30 * scores["K2"] + 0.15 * scores["K4"] + 0.25 * scores["K5"]
    else:
        core = 0.30 * scores["K1"] + 0.25 * scores["K2"] + 0.20 * scores["K4"] + 0.25 * scores["K5"]
    k3 = scores["K3"]
    delta = 0.45 * k3 if k3 >= 0 else 0.80 * k3
    val = min(100.0, max(0.0, core + delta - 0.18 * scores["N_risk"]))
    if k3 <= -30 or scores["K1"] == 0:
        val = min(val, 15.0)
    elif art == "kreatur" and scores["K1"] <= 20 and k3 <= 0:
        val = min(val, 25.0 if mv <= 2 else 30.0)
    return val


def load(phase: str) -> dict[str, dict[str, dict[str, float]]]:
    ratings: dict[str, dict[str, dict[str, float]]] = {}
    pattern = str(BASE / f"pilot/pilot_{phase}_run/raterdir/output_pilot_{phase}_R*_*.jsonl")
    for fpath in glob.glob(pattern):
        match = re.search(r"_(R\d)_", fpath)
        if match is None:
            continue
        rater = match.group(1)
        with Path(fpath).open(encoding="utf-8") as handle:
            for line in handle:
                obj = json.loads(line)
                ratings.setdefault(rater, {})[obj["oracle_id"]] = obj["scores"]
    return ratings


def panel(
    ratings: dict[str, dict[str, dict[str, float]]],
    raters: list[str],
    oid: str,
    manifest: dict[str, dict[str, object]],
) -> float:
    med = {
        k: float(np.median([ratings[r][oid][k] for r in raters]))
        for k in ("K1", "K2", "K3", "K4", "K5", "N_risk")
    }
    return gref(med, str(manifest[oid]["art"]), float(manifest[oid]["mana_value"]))  # type: ignore[arg-type]


def icc(matrix: list[tuple[float, ...]] | list[list[float]]) -> float:
    arr = np.array(matrix)
    n_items, n_raters = arr.shape
    grand_mean = arr.mean()
    msr = n_raters * ((arr.mean(1) - grand_mean) ** 2).sum() / (n_items - 1)
    msc = n_items * ((arr.mean(0) - grand_mean) ** 2).sum() / (n_raters - 1)
    mse = ((arr - arr.mean(1, keepdims=True) - arr.mean(0, keepdims=True) + grand_mean) ** 2).sum()
    mse /= (n_items - 1) * (n_raters - 1)
    return float((msr - mse) / (msr + (n_raters - 1) * mse + n_raters * (msc - mse) / n_items))


def main() -> None:
    with (BASE / "pilot/pilot_b_inputs/manifest_pilot_b.json").open(encoding="utf-8") as fh:
        mb = json.load(fh)["karten"]
    with (BASE / "pilot/pilot_a_inputs/manifest_pilot_a.json").open(encoding="utf-8") as fh:
        ma = json.load(fh)["karten"]
    ra, rb = load("a"), load("b")
    ids = [i for i in mb if i in ma and not ma[i]["anker"]]
    print("n shared non-anchor", len(ids), {r: len(v) for r, v in rb.items()})
    for name, raters in (("R1-R3", ["R1", "R2", "R3"]), ("ohne R3", ["R1", "R2"])):
        vals_a = [panel(ra, raters, i, ma) for i in ids]
        vals_b = [panel(rb, raters, i, mb) for i in ids]
        diff = np.array(vals_b) - np.array(vals_a)
        print(
            name,
            "ICC",
            round(icc(list(zip(vals_a, vals_b, strict=True))), 4),
            "jump15",
            (abs(diff) >= 15).mean(),
            "shift",
            round(float(diff.mean()), 3),
            "MAD",
            round(float(abs(diff).mean()), 3),
        )
    # Cross-family agreement on P-B: R3 (family B) vs mean R1,R2 (family A), per-rater G_ref.
    per_rater = {r: [gref(rb[r][i], mb[i]["art"], mb[i]["mana_value"]) for i in ids] for r in rb}
    print("P-B per-rater means", {r: round(float(np.mean(v)), 2) for r, v in per_rater.items()})
    print(
        "ICC3 raters P-B",
        round(icc(list(zip(per_rater["R1"], per_rater["R2"], per_rater["R3"], strict=True))), 4),
    )
    for r_a, r_b in (("R1", "R2"), ("R1", "R3"), ("R2", "R3")):
        diff = np.array(per_rater[r_a]) - np.array(per_rater[r_b])
        print(
            r_a,
            r_b,
            "MAD",
            round(float(abs(diff).mean()), 2),
            "jump15",
            (abs(diff) >= 15).mean(),
            "bias",
            round(float(diff.mean()), 2),
            "corr",
            round(float(np.corrcoef(per_rater[r_a], per_rater[r_b])[0, 1]), 4),
        )


if __name__ == "__main__":
    main()
