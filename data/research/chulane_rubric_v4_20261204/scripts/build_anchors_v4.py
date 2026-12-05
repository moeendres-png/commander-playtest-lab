#!/usr/bin/env python3
"""Anchor set v4 for the Chulane card rating (Refs #2108).

Builds ``anchors_v4.json`` and ``anchors_v4.md`` (the anchor block of the guide) from committed v2
data only, by the procedure the plans fix in advance (``docs/analysis-reports/rating_v4_plan_20261204.md``
section 4 item 6 and E1; ``docs/analysis-reports/rating_v3_plan_20261123.md`` section I2, steps 1 to 12).
This script changes no rule of that procedure.

  python3 build_anchors_v4.py            # writes both files next to this scripts folder
  python3 build_anchors_v4.py --check    # rebuilds in memory and compares with the files on disk

What differs from the v2 tables (``chulane_rubric_v2_20261118/anchors.json``):

1. The H tables (spell and land) are dropped: the fixed v1 H anchors are retired (plan E1). The six
   cards that stood only in an H table lose their anchor role.
2. D becomes N with N = 100 - D for every old D row (spell and land). Values and kinds carry over.
3. The E F T R K rows of the old anchors stay unchanged.
4. New mid-scale consensus anchors for the levels 30, 40, 60, 70 (50 only if a table has no 50
   anchor) per criterion E F T R K, and for N (only spells with pooled H >= 28):
     stage 1: cards with a G1 rating where F1, R2 and G1 on the criterion lie at most 5 apart and
              their median is exactly the level;
     stage 2: only for cells empty after stage 1: cards with F1 = R2 = level;
     draw:    one card per cell with one ``random.Random(20261128)`` over the name-sorted candidate
              list, preferring cards not yet chosen for another cell; cells in the order
              c in E F T R K N, level ascending. An empty cell stays empty and is listed.
   Only spells get new anchors. The anchor value is the level.

Inputs (all committed): v2 ``anchors.json``, ``fullrun_ratings.jsonl`` (run F1, raw scores),
``second_run_full_20261122/pooled.jsonl`` (mean of F1 and R2; R2 = 2 * pooled - F1, exact because
the pooled value is the plain mean of two integers), ``audit/independent_rater_ratings.jsonl`` (G1),
``data/facts.jsonl`` (``is_land_front``), v3 ``facts_v2.jsonl`` (Oracle text for the short function
texts) and ``phaseA_scripts/v3_baselines.py`` (the candidate functions of the plan, reused).
"""

from __future__ import annotations

import argparse
import functools
import importlib.util
import json
import random
import sys
from pathlib import Path
from typing import Any, NamedTuple

ROOT = Path(__file__).resolve().parents[4]
V2 = ROOT / "data/research/chulane_rubric_v2_20261118"
V3 = ROOT / "data/research/chulane_rubric_v3_20261123"
OUT = Path(__file__).resolve().parents[1]

SCHEMA = "rating-v4-anchors-1"
SEED = 20261128
CRITERIA = ("E", "F", "T", "R", "K", "N")
CRIT5 = "EFTRK"
LEVELS = (30, 40, 50, 60, 70)
N_LEVELS = (30, 40, 60, 70)
NEW_KIND = "v4_consensus"
EXPECTED_OLD_CARDS = 40  # v3 plan I2 "Ankersatz v3": 46 old anchor cards minus 6 only-H cards
MAX_NEW_CRITERION = 18
MAX_NEW_N = 3
MAX_ANCHOR_CARDS = 61
MAX_WHY_WORDS = 20
BANNED_WORDS = ("staple", "popular", "played in", "best-in", "most decks")
GROUPS = ("spell", "land")
GROUP_CRITERIA = {"spell": CRITERIA, "land": ("E", "F", "R", "N")}

NAMES = {
    "E": "E efficiency",
    "F": "F Chulane synergy",
    "T": "T table impact",
    "R": "R reliability",
    "K": "K engine and combo potential",
    "N": "N cost and risk (0 = no notable cost)",
}
SOURCE_LABEL = {
    "v1_consensus": "v1 mean",
    "v2_proposal": "proposal",
    NEW_KIND: "consensus",
}

# Old D rows keep their text; only one text is reworded so that it states the cost (N), not the
# absence of a cost class. Key: (group, card).
N_WHY_REWORD = {
    (
        "land",
        "Prairie Stream",
    ): "small risk of entering tapped early; the lowest cost among the land anchors",
}

# Short function descriptions of the new anchors, derived only from the Oracle text in
# facts_v2.jsonl (what the card does and costs). At most 20 words; no usage statements.
NEW_WHY: dict[str, str] = {
    "Aerial Extortionist": "5 mana 4/3 flier; ETB or combat hit exiles a nonland permanent, its owner may still cast it",
    "Arcane Denial": "2 mana instant: counter target spell; next upkeep its controller may draw up to two cards and you draw one",
    "Arcanis the Omnipotent": "6 mana 3/4: {T} draws three cards; {2}{U}{U} returns it to hand",
    "Cat Collector": "3 mana 3/2: makes a Food on entering and a 1/1 Cat on its first life gain each turn",
    "Celestial Purge": "2 mana instant: exile target black or red permanent",
    "Faerie Mastermind": "2 mana 2/1 flash flier: draws when an opponent draws a second card; {3}{U}: each player draws",
    "Flitterwing Nuisance": "1 mana 2/2 flier with a -1/-1 counter; removing it can draw when a creature connects",
    "Fumigate": "5 mana sorcery: destroys all creatures and gains 1 life per creature destroyed",
    "Nadir Kraken": "3 mana 2/3: whenever you draw, pay {1} to grow it and make a 1/1 Tentacle",
    "Omni-Changeling": "5 mana 0/0 with convoke and changeling; may enter as a copy of any creature",
    "Potioner's Trove": "3 mana rock: {T} for one mana of any color; {T} for 2 life after an instant or sorcery",
    "Preordain": "1 mana sorcery: scry 2, then draw a card",
    "Prismatic Undercurrents": "4 mana enchantment: fetches basic lands to hand, up to the colors you control; one extra land drop per turn",
    "Relic of Legends": "3 mana rock: {T} for one mana of any color; tap a legendary creature for one more",
    "Runeclaw Bear": "2 mana vanilla 2/2 creature with no abilities",
    "Sleep": "4 mana sorcery: taps all of one player's creatures, which stay tapped through their next untap step",
    "Steel Hellkite": "6 mana 5/5 flier: {2} gives +1/+0; {X} destroys nonland permanents of mana value X after combat damage",
    "Summit Sentinel": "2 mana 1/3 creature that draws a card when it dies",
    "Tel-Jilad Defiance": "2 mana instant: target creature gains protection from artifacts until end of turn; draw a card",
    "Tethermage's Advantage": "1 mana instant: target creature gets +2/+2 and reach until end of turn, then untaps",
    "Wilt-Leaf Liege": "4 mana 4/4 hybrid green-white creature: your other green and white creatures get +1/+1",
}


class AnchorError(ValueError):
    """The anchor set violates one of the pre-registered checks."""


class Inputs(NamedTuple):
    pairs: list[dict]
    g1: list[dict]
    anchors_v2: dict
    anchor_names: set[str]
    oracle: dict[str, str]  # card name -> Oracle text of all faces


def _jl(path: Path) -> list[dict]:
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]


@functools.cache
def _load_baselines() -> Any:
    """The v3 baseline script (needs numpy), loaded only where the candidate lists are computed."""
    path = V3 / "phaseA_scripts/v3_baselines.py"
    spec = importlib.util.spec_from_file_location("v3_baselines_for_v4_anchors", path)
    if spec is None or spec.loader is None:
        raise AnchorError(f"cannot load {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def load_inputs() -> Inputs:
    anchors_v2 = json.loads((V2 / "anchors.json").read_text(encoding="utf-8"))
    anchor_names = {r["card"] for t in GROUPS for rows in anchors_v2[t].values() for r in rows}
    pooled = _jl(V2 / "second_run_full_20261122/pooled.jsonl")
    f1 = {r["oracle_id"]: r for r in _jl(V2 / "fullrun_ratings.jsonl")}
    facts = {r["oracle_id"]: r for r in _jl(V2 / "data/facts.jsonl")}
    pairs = []
    for p in sorted(pooled, key=lambda x: x["oracle_id"]):
        oid = p["oracle_id"]
        a = f1[oid]
        row = {
            "oracle_id": oid,
            "card": p["card"],
            "is_anchor": p["card"] in anchor_names,
            "is_land": bool(facts[oid]["is_land_front"]),
        }
        pooled_crit = dict(p["teilkriterien_gepoolt"])
        pooled_crit["H"] = p["H_pooled"]
        for k in ("E", "F", "T", "R", "K", "D", "H"):
            first = a["scores"][k]
            second = 2 * pooled_crit[k] - first
            if second != int(second):
                raise AnchorError(f"{p['card']} {k}: R2 value {second} is not an integer")
            row[f"F1_{k}"] = first
            row[f"R2_{k}"] = int(second)
        if row["F1_H"] != p["H_F1"] or row["R2_H"] != p["H_R2"]:
            raise AnchorError(f"{p['card']}: H of the two runs does not match the pooled file")
        row["d_H"] = row["R2_H"] - row["F1_H"]
        pairs.append(row)
    g1 = _jl(V2 / "audit/independent_rater_ratings.jsonl")
    oracle = {}
    for r in _jl(V3 / "facts_v2.jsonl"):
        oracle[r["name"]] = " // ".join(f["oracle_text"] for f in r["faces"])
    return Inputs(pairs, g1, anchors_v2, anchor_names, oracle)


def candidate_report(inputs: Inputs) -> dict:
    """The plan's candidate lists (stage 1) and counts (stage 2), for spells without old anchors."""
    return _load_baselines().anchor_candidates(inputs.pairs, inputs.g1, inputs.anchor_names)


def _stage2_names(inputs: Inputs, crit: str, level: int) -> list[str]:
    """Stage 2 candidates: F1 = R2 = level on the criterion (N: 100 - D, pooled H >= 28)."""
    names = []
    for p in inputs.pairs:
        if p["card"] in inputs.anchor_names or p["is_land"]:
            continue
        if crit == "N":
            if (p["F1_H"] + p["R2_H"]) / 2 < 28:
                continue
            if p["F1_D"] == p["R2_D"] and 100 - p["F1_D"] == level:
                names.append(p["card"])
        elif p[f"F1_{crit}"] == p[f"R2_{crit}"] == level:
            names.append(p["card"])
    return sorted(names)


def select_cells(inputs: Inputs) -> list[dict]:
    """The pre-registered draw. One rng and one 'chosen' set run through all cells in order."""
    report = candidate_report(inputs)
    stage1 = report["stufe1_F1_R2_G1_hoechstens_5_auseinander"]
    stage1_n = report["N_mittelstufen"]["stufe1"]
    rng = random.Random(SEED)
    chosen: set[str] = set()
    cells = []
    for crit in CRITERIA:
        if crit == "N":
            levels = N_LEVELS
        else:
            has_50 = any(r["value"] == 50 for r in inputs.anchors_v2["spell"][crit])
            levels = tuple(lv for lv in LEVELS if lv != 50 or not has_50)
        for level in levels:
            lst = stage1_n[str(level)] if crit == "N" else stage1[crit][str(level)]
            cands, stage = sorted(lst), 1
            if not cands:
                cands, stage = _stage2_names(inputs, crit, level), 2
            if not cands:
                cells.append(
                    {
                        "criterion": crit,
                        "level": level,
                        "stage": None,
                        "card": None,
                        "candidates": 0,
                    }
                )
                continue
            fresh = [c for c in cands if c not in chosen]
            card = rng.choice(fresh or cands)
            chosen.add(card)
            cells.append(
                {
                    "criterion": crit,
                    "level": level,
                    "stage": stage,
                    "card": card,
                    "candidates": len(cands),
                }
            )
    return cells


def _row(card: str, value: int, kind: str, why: str) -> dict:
    return {"card": card, "value": value, "kind": kind, "why": why}


def build(inputs: Inputs | None = None) -> dict:
    inputs = inputs or load_inputs()
    spell: dict[str, list[dict]] = {c: [] for c in CRITERIA}
    land: dict[str, list[dict]] = {c: [] for c in GROUP_CRITERIA["land"]}
    tables = {"spell": spell, "land": land}
    for group in GROUPS:
        for crit, rows in inputs.anchors_v2[group].items():
            if crit == "H":
                continue  # E1: the fixed v1 H anchors are retired
            for r in rows:
                if crit == "D":
                    why = N_WHY_REWORD.get((group, r["card"]), r["why"])
                    tables[group]["N"].append(_row(r["card"], 100 - r["value"], r["kind"], why))
                else:
                    tables[group][crit].append(dict(r))
    cells = select_cells(inputs)
    missing = sorted({c["card"] for c in cells if c["card"] and c["card"] not in NEW_WHY})
    if missing:
        raise AnchorError(f"no short function text (NEW_WHY) for: {missing}")
    for cell in cells:
        if cell["card"]:
            spell[cell["criterion"]].append(
                _row(cell["card"], cell["level"], NEW_KIND, NEW_WHY[cell["card"]])
            )
    for group in GROUPS:
        for crit in tables[group]:
            tables[group][crit].sort(key=lambda r: r["value"])  # stable: old order, new last
    pool = {p["card"]: p["oracle_id"] for p in inputs.pairs}
    rows: dict[str, dict] = {}
    for group in GROUPS:
        for crit, trs in tables[group].items():
            for r in trs:
                entry = rows.setdefault(
                    r["card"], {"oracle_id": pool[r["card"]], "kind": group, "rows": {}}
                )
                entry["rows"][crit] = r["value"]
    old_cards = {
        r["card"] for g in GROUPS for rs in tables[g].values() for r in rs if r["kind"] != NEW_KIND
    }
    only_h = sorted(
        {r["card"] for g in GROUPS for r in inputs.anchors_v2[g]["H"]}
        - {
            r["card"]
            for g in GROUPS
            for c, rs in inputs.anchors_v2[g].items()
            if c != "H"
            for r in rs
        }
    )
    counts = {
        "anchor_cards": len(rows),
        "spell_cards": sum(1 for e in rows.values() if e["kind"] == "spell"),
        "land_cards": sum(1 for e in rows.values() if e["kind"] == "land"),
        "old_cards": len(old_cards),
        "new_cards": len(set(rows) - old_cards),
        "new_criterion": sum(1 for c in cells if c["criterion"] in CRIT5 and c["card"]),
        "new_n": sum(1 for c in cells if c["criterion"] == "N" and c["card"]),
        "empty_cells": [f"{c['criterion']}{c['level']}" for c in cells if not c["card"]],
        "retired_only_h_cards": only_h,
    }
    out = {
        "schema": SCHEMA,
        "seed": SEED,
        "criteria": list(CRITERIA),
        "spell": spell,
        "land": land,
        "rows": rows,
        "cells": cells,
        "counts": counts,
    }
    check_anchor_set(out, set(pool))
    return out


def check_anchor_set(anchors: dict, pool_names: set[str]) -> None:
    """Raise AnchorError (a ValueError) when a pre-registered check fails."""
    if anchors.get("schema") != SCHEMA:
        raise AnchorError(f"schema is not {SCHEMA}")
    problems: list[str] = []
    from_tables: dict[str, dict[str, int]] = {}
    group_of: dict[str, set[str]] = {}
    for group in GROUPS:
        table = anchors.get(group, {})
        if "H" in table or "D" in table:
            raise AnchorError(f"{group}: an H or D table is not allowed in v4 (only E F T R K N)")
        if set(table) - set(GROUP_CRITERIA[group]):
            raise AnchorError(
                f"{group}: unknown criterion tables {sorted(set(table) - set(GROUP_CRITERIA[group]))}"
            )
        for crit, rows in table.items():
            seen: set[str] = set()
            for r in rows:
                card = r["card"]
                if card not in pool_names:
                    problems.append(f"{group}/{crit}: {card} is not in the pool")
                if not isinstance(r["value"], int) or r["value"] % 5 or not 0 <= r["value"] <= 100:
                    problems.append(
                        f"{group}/{crit}: {card} value {r['value']} is not a multiple of 5 in 0..100"
                    )
                if card in seen:
                    problems.append(f"{group}/{crit}: {card} twice in one criterion table")
                seen.add(card)
                low = str(r["why"]).lower()
                if any(w in low for w in BANNED_WORDS):
                    problems.append(f"{group}/{crit}: {card} why text uses a usage word")
                if r["kind"] == NEW_KIND:
                    if group != "spell":
                        problems.append(f"{group}/{crit}: {card} new anchors are spells only")
                    if not 1 <= len(str(r["why"]).split()) <= MAX_WHY_WORDS:
                        problems.append(
                            f"{group}/{crit}: {card} why text is not 1..{MAX_WHY_WORDS} words"
                        )
                from_tables.setdefault(card, {})[crit] = r["value"]
                group_of.setdefault(card, set()).add(group)
    rows = anchors.get("rows", {})
    if set(rows) != set(from_tables):
        problems.append("rows: the card set differs from the tables")
    for card, entry in rows.items():
        if entry.get("rows") != from_tables.get(card) or group_of.get(card) != {entry.get("kind")}:
            problems.append(f"rows: {card} disagrees with the tables")
    if any(len(g) > 1 for g in group_of.values()):
        problems.append("a card is in both the spell and the land tables")
    new_cards = {
        r["card"]
        for g in GROUPS
        for rs in anchors.get(g, {}).values()
        for r in rs
        if r["kind"] == NEW_KIND
    }
    old_cards = set(from_tables) - new_cards
    if len(from_tables) > MAX_ANCHOR_CARDS:
        problems.append(f"{len(from_tables)} anchor cards, at most {MAX_ANCHOR_CARDS}")
    if len(old_cards) != EXPECTED_OLD_CARDS and len(from_tables) <= MAX_ANCHOR_CARDS:
        problems.append(f"{len(old_cards)} old anchor cards, expected {EXPECTED_OLD_CARDS}")
    cells = anchors.get("cells", [])
    new_c = sum(1 for c in cells if c["criterion"] in CRIT5 and c["card"])
    new_n = sum(1 for c in cells if c["criterion"] == "N" and c["card"])
    if new_c > MAX_NEW_CRITERION or new_n > MAX_NEW_N:
        problems.append(
            f"new anchors {new_c} E-K / {new_n} N, at most {MAX_NEW_CRITERION} / {MAX_NEW_N}"
        )
    if problems:
        raise AnchorError("; ".join(problems))


def render_json(anchors: dict) -> str:
    return json.dumps(anchors, indent=1, sort_keys=True, ensure_ascii=False) + "\n"


def _block(table: dict[str, list[dict]], heading: str) -> list[str]:
    out = [f"#### {heading}"]
    for crit in CRITERIA:
        rows = table.get(crit)
        if not rows:
            continue
        out.append(f"\n**{NAMES[crit]}**\n\n| value | anchor cards (source) |\n|---|---|")
        levels: dict[int, list[dict]] = {}
        for r in rows:
            levels.setdefault(r["value"], []).append(r)
        for value in sorted(levels):
            cells = "; ".join(
                f"{r['card']} (v1 fixed)"
                if r["kind"] == "v1_fixed"
                else f"{r['card']} ({SOURCE_LABEL[r['kind']]}): {r['why']}"
                for r in levels[value]
            )
            out.append(f"| {value} | {cells} |")
    return out


def render_md(anchors: dict) -> str:
    lines = _block(anchors["spell"], "Spells")
    lines += ["", *_block(anchors["land"], "Lands (judge a land as a land)")]
    empty = anchors["counts"]["empty_cells"]
    if empty:
        text = ", ".join(f"{e[0]} {e[1:]}" for e in empty)
        lines += ["", f"No anchor exists for these levels (no candidate card): {text}."]
    return "\n".join(lines) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument(
        "--check", action="store_true", help="compare with the files on disk, write nothing"
    )
    args = ap.parse_args()
    anchors = build()
    files = {
        OUT / "anchors_v4.json": render_json(anchors),
        OUT / "anchors_v4.md": render_md(anchors),
    }
    if args.check:
        bad = [
            p.name
            for p, text in files.items()
            if not p.exists() or p.read_text(encoding="utf-8") != text
        ]
        print("differs: " + ", ".join(bad) if bad else "anchors_v4 files are up to date")
        return 1 if bad else 0
    for path, text in files.items():
        path.write_text(text, encoding="utf-8")
    print(json.dumps(anchors["counts"], indent=1, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
