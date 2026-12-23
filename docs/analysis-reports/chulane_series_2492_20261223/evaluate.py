"""Pair spread of the series from games.jsonl: python evaluate.py (repository root on PYTHONPATH=src)."""

import json
import statistics
from pathlib import Path

from commander_lab.studio.paired_comparison import cluster_difference_stats

COUNTED_SEEDS = range(61000, 61045)  # the 180 pairs of the result; later games were started ahead

rows = [
    json.loads(line)
    for line in Path(__file__).with_name("games.jsonl").read_text("utf-8").splitlines()
]
games = {}
for row in rows:
    arm, seed, seat = row["game_id"].split("-")[2:]
    games[arm, int(seed[1:]), int(seat[1:])] = row


def credit(row: dict, seat: int) -> float:
    winners = row["winner_seats"]
    return 1 / len(winners) if seat in winners else 0.0


pairs, identical = [], 0
for (arm, seed, seat), base in games.items():
    if arm == "base" and seed in COUNTED_SEEDS:
        variant = games["variant", seed, seat]
        pairs.append((seed, credit(variant, seat) - credit(base, seat)))
        identical += base["transcript_sha256"] == variant["transcript_sha256"]
values = [value for _, value in pairs]
sd = statistics.stdev(values)
_, _, se = cluster_difference_stats(pairs)
print("pairs", len(values), "seeds", len({seed for seed, _ in pairs}), "identical", identical)
print("sd_pair", round(sd, 4), "deff", round(se**2 / (sd**2 / len(values)), 3))
