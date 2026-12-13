"""Read-only, source-separated role evidence for the 2026-12-13 research snapshot."""

import argparse
import csv
import hashlib
import json
import sqlite3
import sys
import zipfile
from collections import Counter
from dataclasses import dataclass, field
from itertools import groupby
from pathlib import Path

from commander_lab.studio.builder import bound_to
from commander_lab.studio.store import COUNTED_SECTIONS

DATA = Path(__file__).resolve().parents[2] / "data/research"
BRACKETS = (3, 4, 5)
SOURCES = ("archidekt", "edhrec")


@dataclass
class Cohort:
    total: int = 0
    counts: Counter[str] = field(default_factory=Counter)

    def add(self, cards):
        self.total += 1
        self.counts.update(set(cards))

    def fraction(self, key):
        if not self.total:
            return "UNKNOWN"
        return f"{self.counts[key]}/{self.total}"


def tam(decks):
    groups = {b: Cohort() for b in BRACKETS}
    seen = set()
    for deck in decks:
        bracket = deck["bracket_reported"]
        if deck["valid"] is not True or bracket not in groups:
            continue
        cards = deck["cards"]
        if (
            deck["commander_category_cards"] != ["Tam, the Possibility"]
            or sum(c["quantity"] for c in cards) != 100
            or not deck["fingerprint"]
            or deck["fingerprint"] in seen
        ):
            raise ValueError("Inconsistent TAM reference or duplicate")
        seen.add(deck["fingerprint"])
        groups[bracket].add(c["name"] for c in cards)
    return groups


def chulane(db):
    groups = {(source, b): Cohort() for source in SOURCES for b in BRACKETS}
    bound, args = bound_to("corpus_deck", "d.deck_id", ["Chulane, Teller of Tales"])
    sections = ",".join("?" for _ in COUNTED_SECTIONS)
    rows = db.execute(
        f"""SELECT d.platform, c.cohort, d.deck_id, x.oracle_id
        FROM corpus_deck d JOIN corpus_cohort c USING(deck_id)
        JOIN corpus_deck_card x USING(deck_id)
        WHERE d.duplicate_of IS NULL {bound} AND x.section IN ({sections})
        AND c.cohort IN ('bracket:3','bracket:4','bracket:5')
        ORDER BY d.platform,c.cohort,d.deck_id""",
        [*args, *COUNTED_SECTIONS],
    )

    for (platform, label, _deck), cards in groupby(rows, lambda row: row[:3]):
        if platform not in SOURCES:
            continue
        ids = {card[3] for card in cards}
        if all(ids):
            groups[platform, int(label[-1])].add(ids)
    return groups


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database", type=Path)
    args = parser.parse_args()
    archive = DATA / "tam-chulane-judgments-20261213/research-judgments.zip"
    if (
        hashlib.sha256(archive.read_bytes()).hexdigest()
        != "b1f5c36c5f30e7c6c1b15b73e456e532edd26c2c967d99ba977352d7a74b5499"
    ):
        raise ValueError("Unexpected judgment snapshot")
    with zipfile.ZipFile(archive) as z:
        records = [
            json.loads(line)
            for deck in ("tam", "chulane")
            for line in z.read(deck + ".jsonl").splitlines()
        ]
    decks = [
        deck
        for i in range(1, 11)
        for deck in json.loads(
            (DATA / f"tam_evidence_20261211/tam_archidekt_decks_{i}.json").read_bytes()
        )["decks"]
    ]
    tam_groups = tam(decks)
    db = sqlite3.connect(args.database.resolve().as_uri() + "?mode=ro", uri=True)
    try:
        corpora = chulane(db)
    finally:
        db.close()
    out = csv.writer(sys.stdout)
    out.writerow(["deck", "job", "name", "oracle_id", "source", "match", "B3", "B4", "B5"])
    for row in sorted(records, key=lambda r: (r["deck"], r["role"], r["name"])):
        deck = row["deck"]
        prefix = [deck, row["role"], row["name"], row["oracle_id"]]
        if deck == "tam":
            # Never infer absence from a split-card spelling or a face alias.
            out.writerow(
                [
                    *prefix,
                    "archidekt",
                    "exact printed name",
                    *[
                        tam_groups[b].fraction(row["name"]) if len(row["faces"]) == 1 else "UNKNOWN"
                        for b in BRACKETS
                    ],
                ]
            )
        else:
            for source in SOURCES:
                out.writerow(
                    [
                        *prefix,
                        source,
                        "Oracle ID",
                        *[corpora[source, b].fraction(row["oracle_id"]) for b in BRACKETS],
                    ]
                )


if __name__ == "__main__":
    main()
