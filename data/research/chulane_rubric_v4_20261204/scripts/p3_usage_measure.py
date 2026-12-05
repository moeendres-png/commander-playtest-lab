"""Pin the usage measure for gate S7 (rating v4 plan, E6) before any v4 run.

Definition (fixed here, not after a result):
- file: data/research/chulane_decklist_inclusion_20261112.csv (SHA-256 in the output)
- rows: source == "edhrec" and bracket == "3"; value: column ``share`` (float)
- name matching: Unicode NFKC, casefold, whitespace collapsed; a card matches on its full name or on
  its front face (text before " // "); a pool card with several matching rows takes the maximum share
- a pool card without a matching row has usage 0.0 (missing = 0)
- pool: the 922 cards of ``second_run_full_20261122/pooled.jsonl`` (all committed v2.1 cards)

The script writes coverage for the pinned definition and, for transparency, for two looser variants
(never used by the gate), plus a SHA-256 over the sorted names of covered pool cards.
"""

from __future__ import annotations

import csv
import hashlib
import json
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
CSV_PATH = ROOT / "data/research/chulane_decklist_inclusion_20261112.csv"
POOL = ROOT / "data/research/chulane_rubric_v2_20261118/second_run_full_20261122/pooled.jsonl"
OUT = Path(__file__).resolve().parents[1] / "p3_usage_measure.json"


def norm(name: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", name).casefold().split())


def keys(name: str) -> set[str]:
    full = norm(name)
    return {full, norm(name.split(" // ")[0])}


def usage_table(rows: list[dict[str, str]]) -> dict[str, float]:
    table: dict[str, float] = {}
    for row in rows:
        share = float(row["share"])
        for key in keys(row["card_name"]):
            table[key] = max(table.get(key, 0.0), share)
    return table


def covered(pool: list[str], table: dict[str, float]) -> list[str]:
    return sorted(c for c in pool if any(k in table for k in keys(c)))


def main() -> None:
    raw = CSV_PATH.read_bytes()
    rows = list(csv.DictReader(raw.decode("utf-8").splitlines()))
    pool = sorted(json.loads(x)["card"] for x in POOL.read_text("utf-8").splitlines() if x.strip())
    variants = {
        "pinned_edhrec_bracket3": [
            r for r in rows if r["source"] == "edhrec" and r["bracket"] == "3"
        ],
        "looser_bracket3_any_source": [r for r in rows if r["bracket"] == "3"],
        "looser_all_rows": rows,
    }
    res: dict[str, object] = {
        "schema": "rating-v4-p3-usage-measure-1",
        "csv_sha256": hashlib.sha256(raw).hexdigest(),
        "csv_rows": len(rows),
        "pool_cards": len(pool),
        "definition": "source=edhrec, bracket=3, share, NFKC casefold, full or front-face name, max, missing=0",
    }
    for label, subset in variants.items():
        cov = covered(pool, usage_table(subset))
        res[label] = {
            "rows": len(subset),
            "pool_cards_covered": len(cov),
            "covered_names_sha256": hashlib.sha256("\n".join(cov).encode("utf-8")).hexdigest(),
        }
    OUT.write_text(json.dumps(res, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(res, indent=1, sort_keys=True))


if __name__ == "__main__":
    main()
