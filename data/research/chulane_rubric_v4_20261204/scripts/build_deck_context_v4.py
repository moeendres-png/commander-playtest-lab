#!/usr/bin/env python3
"""Deck and mana-base context paragraph of the guide v4 (plan v4 section 4 no. 7, Refs #2108).

The reference list is the recorded 100-card baseline ``data/decks/chulane_current.txt``. Only COUNTS
leave this script: no card name, no list of names, nothing from which a single card could be read.
The paragraph tells a rater how full a slot typically is (saturation, model section 1 no. 3) and what
the mana base looks like. Role counts use the primary role label of the facts (a tagger label that can
be wrong, stated in the paragraph).

Outputs (deterministic, byte-identical on every run, no time stamps):

  deck_context_v4.json   the counts, the source file SHA-256 and the paragraph SHA-256
  deck_context_v4.md     the paragraph (inserted verbatim into the guide by build_guide_v4.py)

Usage (repository root):

  python3 data/research/chulane_rubric_v4_20261204/scripts/build_deck_context_v4.py [--check]
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[4]
V4 = ROOT / "data/research/chulane_rubric_v4_20261204"
DECK = ROOT / "data/research/chulane_rubric_v4_20261204/chulane_baseline_20261031.txt"
FACTS = ROOT / "data/research/chulane_rubric_v3_20261123/facts_v2.jsonl"
OUT_JSON = V4 / "deck_context_v4.json"
OUT_MD = V4 / "deck_context_v4.md"

COMMANDER = "Chulane, Teller of Tales"
BASICS = {"Forest": "G", "Island": "U", "Plains": "W"}
COLOURS = ("W", "U", "G")
# Primary-role labels folded into the groups the paragraph names; every other label is "other".
ROLE_GROUPS: Mapping[str, tuple[str, ...]] = {
    "mana (land search, creatures and artifacts that make mana)": (
        "land_ramp",
        "mana_dork",
        "mana_rock",
        "ramp",
        "cost_reduction",
    ),
    "card advantage and draw": ("card_advantage", "card_draw"),
    "removal and bounce": ("removal", "bounce"),
    "counterspells": ("counterspell",),
    "board wipes": ("board_wipe",),
    "protection": ("protection",),
    "token makers": ("token_production",),
}
MV_BUCKETS = ("1 or less", "2", "3", "4", "5", "6 or more")


def read_deck(path: Path) -> list[tuple[int, str]]:
    """``N name`` lines (a ``Commander``/``Deck`` header or a blank line is skipped)."""
    out: list[tuple[int, str]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        m = re.match(r"^(\d+)\s+(.+?)\s*$", line)
        if m:
            out.append((int(m.group(1)), m.group(2)))
    return out


def read_facts(path: Path) -> dict[str, dict[str, Any]]:
    """Facts by full name and by front-face name (a ``//`` card is listed by its front face)."""
    by: dict[str, dict[str, Any]] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        by[row["name"]] = row
        by.setdefault(row["name"].split(" // ")[0], row)
    return by


def mv_bucket(mana_value: float) -> str:
    v = int(mana_value)
    return MV_BUCKETS[0] if v <= 1 else (MV_BUCKETS[5] if v >= 6 else MV_BUCKETS[v - 1])


def counts(
    deck: Sequence[tuple[int, str]], facts: Mapping[str, Mapping[str, Any]]
) -> dict[str, Any]:
    """The counts of the 99 cards besides the commander. Unknown names are an error, never a guess."""
    basic = 0
    colours: Counter[str] = Counter()
    nonbasic = 0
    fetch = 0
    nonland: list[Mapping[str, Any]] = []
    total = 0
    for n, name in deck:
        if name == COMMANDER:
            continue
        total += n
        if name in BASICS:
            basic += n
            colours[BASICS[name]] += n
            continue
        row = facts.get(name)
        if row is None:
            raise ValueError(f"reference list names a card without facts: {name!r}")
        if row["is_land_front"]:
            nonbasic += n
            made = {c for c in COLOURS if c in str(row["produced_mana"])}
            for c in made:
                colours[c] += n
            text = " ".join(str(f.get("oracle_text", "")) for f in row.get("faces", []))
            if "search your library for a basic land" in text.lower():
                fetch += n  # the Oracle text says it fetches a basic land
        else:
            nonland.extend([row] * n)
    types: Counter[str] = Counter(str(r["type_group"]) for r in nonland)
    buckets: Counter[str] = Counter(mv_bucket(float(r["mana_value"])) for r in nonland)
    roles: Counter[str] = Counter()
    folded = {label: g for g, labels in ROLE_GROUPS.items() for label in labels}
    for r in nonland:
        roles[folded.get(str(r["primary_role"]), "other")] += 1
    return {
        "cards_besides_commander": total,
        "lands": basic + nonbasic,
        "basic_lands": basic,
        "nonbasic_lands": nonbasic,
        "lands_that_fetch_a_basic": fetch,
        "lands_making_colour": {c: colours[c] for c in COLOURS},
        "nonland_cards": len(nonland),
        "creatures": types["Creature"],
        "nonland_types": {k: types[k] for k in sorted(types) if k != "Creature"},
        "mana_value_of_nonland": {b: buckets[b] for b in MV_BUCKETS},
        "role_groups": {g: roles[g] for g in ROLE_GROUPS} | {"other": roles["other"]},
    }


def paragraph(c: Mapping[str, Any]) -> str:
    lc = c["lands_making_colour"]
    types = ", ".join(f"{n} {t.lower()}" for t, n in c["nonland_types"].items() if n)
    mv = ", ".join(f"{n} at {b}" for b, n in c["mana_value_of_nonland"].items())
    roles = "; ".join(f"{n} {g}" for g, n in c["role_groups"].items() if n)
    return (
        "## The deck around the card (counts only)\n\n"
        f"A tuned list for this commander has {c['cards_besides_commander']} cards besides the commander: "
        f"{c['lands']} lands and {c['nonland_cards']} other cards. The other cards are "
        f"{c['creatures']} creatures and {c['nonland_cards'] - c['creatures']} non-creature cards ({types}). "
        f"By mana value: {mv}. "
        f"Primary role labels of those {c['nonland_cards']} cards (labels from a tagger, they can be wrong; "
        f"one label per card): {roles}. "
        "So a slot of any one job is a small number of cards: a card competes with the other cards "
        "that do its job, and the tenth card of a job adds less than the first.\n\n"
        f"The mana base has {c['basic_lands']} basic lands and {c['nonbasic_lands']} other lands. "
        f"Lands that make mana of each colour of the deck: white {lc['W']}, blue {lc['U']}, green {lc['G']}; "
        f"{c['lands_that_fetch_a_basic']} lands make no mana themselves and fetch a basic land. "
        "Three colours, no colour much more than half the lands: double-coloured costs and costs in "
        "all three colours are a real strain on this mana base.\n"
    )


def build() -> tuple[bytes, bytes]:
    deck, facts = read_deck(DECK), read_facts(FACTS)
    c = counts(deck, facts)
    text = paragraph(c)
    doc = {
        "schema": "rating-v4-deck-context-1",
        "counts": c,
        "source_deck_sha256": hashlib.sha256(DECK.read_bytes()).hexdigest(),
        "source_facts_sha256": hashlib.sha256(FACTS.read_bytes()).hexdigest(),
        "paragraph_sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(),
    }
    return (json.dumps(doc, indent=1, sort_keys=True) + "\n").encode("utf-8"), text.encode("utf-8")


def main(argv: Iterable[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--check", action="store_true", help="fail if the committed files differ")
    args = ap.parse_args(list(argv) if argv is not None else None)
    js, md = build()
    if args.check:
        if OUT_JSON.read_bytes() != js or OUT_MD.read_bytes() != md:
            print("deck context files are out of date", file=sys.stderr)
            return 1
        print("deck context files are up to date")
        return 0
    OUT_JSON.write_bytes(js)
    OUT_MD.write_bytes(md)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
