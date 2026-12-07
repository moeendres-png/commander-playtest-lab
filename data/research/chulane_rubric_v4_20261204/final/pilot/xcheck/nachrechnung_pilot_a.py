"""Archived pilot A cross-check scratch script.

Preserved from rating-v4/final-pilot-run for provenance; reformatted for CI ruff
checks without changing calculation logic (not sealed in any SHA256SUMS).
"""

from __future__ import annotations

import collections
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


def _rank(values: np.ndarray) -> np.ndarray:
    order = np.argsort(values, kind="mergesort")
    ranks = np.empty(len(values))
    xs = np.asarray(values)
    sorted_vals = xs[order]
    idx = 0
    while idx < len(values):
        end = idx
        while end + 1 < len(values) and sorted_vals[end + 1] == sorted_vals[idx]:
            end += 1
        ranks[order[idx : end + 1]] = (idx + end) / 2
        idx = end + 1
    return ranks


def spearmanr(vec_a: np.ndarray, vec_b: np.ndarray) -> tuple[float]:
    return (float(np.corrcoef(_rank(vec_a), _rank(vec_b))[0, 1]),)


def nrm(text: str) -> str:
    cleaned = (
        text.replace("\u2014", "-")
        .replace("\u2013", "-")
        .replace("\u2019", "'")
        .replace("\u2018", "'")
        .replace("\u201c", '"')
        .replace("\u201d", '"')
    )
    return re.sub(r"\s+", " ", cleaned).strip().casefold()


def main() -> None:
    with (BASE / "pilot/pilot_a_inputs/manifest_pilot_a.json").open(encoding="utf-8") as fh:
        man = json.load(fh)
    with (BASE / "anchors_v4_final.json").open(encoding="utf-8") as fh:
        anch = {a["oracle_id"]: a for a in json.load(fh)["anchors"]}
    cards = man["karten"]
    print("card meta sample", next(iter(cards.items())))

    inp: dict[str, dict[str, str]] = {}
    for fpath in glob.glob(str(BASE / "pilot/pilot_a_inputs/input_pilot_a_R*_*.jsonl")):
        with Path(fpath).open(encoding="utf-8") as fh:
            for line in fh:
                rec = json.loads(line)
                inp[rec["oracle_id"]] = rec
    print(list(inp[next(iter(inp))].keys()))

    ratings: dict[str, dict[str, dict[str, object]]] = {}
    for fpath in sorted(
        glob.glob(str(BASE / "pilot/pilot_a_run/raterdir/output_pilot_a_R*_*.jsonl"))
    ):
        match = re.search(r"_(R\d)_(\d+)", fpath)
        if match is None:
            continue
        rater = match.group(1)
        with Path(fpath).open(encoding="utf-8") as fh:
            for line in fh:
                obj = json.loads(line)
                ratings.setdefault(rater, {})[obj["oracle_id"]] = obj
    print({r: len(v) for r, v in ratings.items()})

    ids = list(cards)
    if not all(i in ratings[r] for r in ratings for i in ids):
        raise ValueError("missing pilot A rating rows")
    per_rater = {
        r: {
            i: gref(ratings[r][i]["scores"], cards[i]["art"], cards[i]["mana_value"])  # type: ignore[arg-type]
            for i in ids
        }
        for r in ratings
    }
    non = [i for i in ids if not cards[i]["anker"]]
    an = [i for i in ids if cards[i]["anker"]]
    print(len(non), len(an))

    med = {
        i: {
            k: float(np.median([ratings[r][i]["scores"][k] for r in ratings]))  # type: ignore[index]
            for k in ("K1", "K2", "K3", "K4", "K5", "N_risk")
        }
        for i in ids
    }
    pooled = {i: gref(med[i], cards[i]["art"], cards[i]["mana_value"]) for i in ids}
    vals = np.array([pooled[i] for i in non])
    print("G1 SD", vals.std(ddof=1), "max", vals.max(), "min", vals.min())
    print("SD all100", np.std([pooled[i] for i in ids], ddof=1))

    matrix = np.array([[per_rater[r][i] for r in ("R1", "R2", "R3")] for i in non])
    n_items, n_raters = matrix.shape
    grand_mean = matrix.mean()
    msr = n_raters * ((matrix.mean(1) - grand_mean) ** 2).sum() / (n_items - 1)
    msc = n_items * ((matrix.mean(0) - grand_mean) ** 2).sum() / (n_raters - 1)
    sse = (
        (matrix - matrix.mean(1, keepdims=True) - matrix.mean(0, keepdims=True) + grand_mean) ** 2
    ).sum()
    mse = sse / ((n_items - 1) * (n_raters - 1))
    icc_val = (msr - mse) / (msr + (n_raters - 1) * mse + n_raters * (msc - mse) / n_items)
    print("ICC21", icc_val, "rater means", matrix.mean(0))

    for col_a, col_b in ((0, 1), (0, 2), (1, 2)):
        diff = np.abs(matrix[:, col_a] - matrix[:, col_b])
        print(
            "pair",
            col_a,
            col_b,
            "rho",
            spearmanr(matrix[:, col_a], matrix[:, col_b])[0],
            "jump>=15",
            (diff >= 15).mean(),
            ">=.75SD",
            (diff >= 0.75 * vals.std(ddof=1)).mean(),
            "MAD",
            diff.mean(),
        )

    err = [
        (
            abs(pooled[i] - anch[i]["target_G_ref"]),
            anch[i]["card"],
            pooled[i],
            anch[i]["target_G_ref"],
        )
        for i in an
    ]
    print("G6 MAE", np.mean([e[0] for e in err]), "max", max(err))
    for item in sorted(err, reverse=True)[:6]:
        print(item)
    for r in ratings:
        print(
            r, "anchor MAE", np.mean([abs(per_rater[r][i] - anch[i]["target_G_ref"]) for i in an])
        )
    for crit in ("K1", "K2", "K3", "K4", "K5", "N_risk"):
        print(
            crit,
            "anchor crit MAE",
            np.mean([abs(med[i][crit] - anch[i]["target_scores"][crit]) for i in an]),
            "exact-match share",
            np.mean([med[i][crit] == anch[i]["target_scores"][crit] for i in an]),
        )
    for art in ("kreatur", "nicht_kreatur", "land"):
        xs = [pooled[i] for i in non if cards[i]["art"] == art]
        print(art, len(xs), np.mean(xs))

    tot = ok = 0
    for r in ratings:
        for i in ids:
            txt = inp[i]["card_block"]
            for claim in ratings[r][i].get("rule_claims", []):  # type: ignore[attr-defined]
                quote = str(claim["quote"])
                tot += 1
                ok += int(
                    (quote in txt) or (quote.replace("\u2019", "'") in txt.replace("\u2019", "'"))
                )
    print("quotes", ok, tot, ok / tot)
    print("schichten", collections.Counter(cards[i]["schicht"] for i in non))

    guide = nrm((BASE / "GUIDE_v4_final.md").read_text(encoding="utf-8"))
    tot = ok = 0
    bad = []
    for r in ratings:
        for i in ids:
            txt_nrm = nrm(inp[i]["card_block"])
            for claim in ratings[r][i].get("rule_claims", []):  # type: ignore[attr-defined]
                quote_nrm = nrm(str(claim["quote"]))
                tot += 1
                if quote_nrm in txt_nrm or quote_nrm in guide or quote_nrm.strip(". ") in txt_nrm:
                    ok += 1
                else:
                    bad.append((r, cards[i]["card"], str(claim["quote"])[:100], claim.get("basis")))
    print("norm quotes", ok, tot, ok / tot)
    for item in bad[:12]:
        print(item)
    print(
        collections.Counter(
            claim.get("basis")
            for r in ratings
            for i in ids
            for claim in ratings[r][i].get("rule_claims", [])  # type: ignore[attr-defined]
        )
    )


if __name__ == "__main__":
    main()
