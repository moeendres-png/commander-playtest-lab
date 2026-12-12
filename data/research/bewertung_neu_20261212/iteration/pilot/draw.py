#!/usr/bin/env python3
"""Deterministic stratified pilot + pairwise draw from bewertung-neu reports.

Blind packets contain card facts only (from input/). All old values
(H, role, band, components) live exclusively in sealed/draw-receipt.json.
Re-running this script must reproduce byte-identical outputs.
"""
import hashlib, json, math
from collections import Counter, defaultdict
from pathlib import Path

SEED = "bewertung-iteration-2026-12-12-pilot-v1"
SRC = Path.home() / "workspace/projects/bewertung-neu-2026-12-12"
OUT = Path(__file__).resolve().parent
DECKS = ["tam", "chulane"]
PILOT_N = 120
PAIRS_PER_DISTANCE = {5: 20, 10: 20, 15: 20}  # 60 pairs/deck

def h(*parts):
    return hashlib.sha256("|".join([SEED, *map(str, parts)]).encode()).hexdigest()

def band(v):  # bands as published in bewertung-neu README (verified vs counts)
    return "S" if v >= 90 else "A" if v >= 75 else "B" if v >= 60 else \
           "C" if v >= 45 else "D" if v >= 25 else "F"

def sha_file(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

def dump(obj, path):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=1, sort_keys=True) + "\n")

# ---- load sources -------------------------------------------------------
cards = {}
for f in sorted((SRC / "input").glob("*.json")):
    d = json.loads(f.read_text())
    for c in d["cards"]:
        cards[(d["deck"], c["oracle_id"])] = c

receipt = {"seed": SEED, "source_dir": str(SRC),
           "source_sha256": {}, "decks": {},
           "warning": "SEALED: contains old H/role/band. Never give to raters."}
for deck in DECKS:
    receipt["source_sha256"][f"reports/{deck}-raw-neu.jsonl"] = \
        sha_file(SRC / f"reports/{deck}-raw-neu.jsonl")

validation = {"checks": {}, "ok": True}
def check(name, cond, detail=""):
    validation["checks"][name] = {"pass": bool(cond), "detail": detail}
    validation["ok"] &= bool(cond)

for deck in DECKS:
    rows = [json.loads(l) for l in
            (SRC / f"reports/{deck}-raw-neu.jsonl").read_text().splitlines()]
    rated = [r for r in rows if r["status"] == "RATED"]
    for r in rated:
        r["_band"] = band(r["holistic"])
    cells = defaultdict(list)
    for r in rated:
        cells[(r["primary_role"], r["_band"])].append(r)

    # ---- allocation: 1 per non-empty cell + remainder proportional to
    # cell size (largest remainder, cap = cell size, lex tie-break) ----
    alloc = {k: 1 for k in cells}
    remaining = PILOT_N - len(cells)
    assert remaining >= 0
    while remaining > 0:
        eligible = [k for k in cells if alloc[k] < len(cells[k])]
        total = sum(len(cells[k]) for k in eligible)
        quotas = {k: remaining * len(cells[k]) / total for k in eligible}
        give = {k: min(int(math.floor(quotas[k])), len(cells[k]) - alloc[k])
                for k in eligible}
        leftover = remaining - sum(give.values())
        order = sorted(eligible,
                       key=lambda k: (-(quotas[k] - math.floor(quotas[k])), k))
        for k in order:
            if leftover == 0:
                break
            if alloc[k] + give[k] < len(cells[k]):
                give[k] += 1
                leftover -= 1
        for k in eligible:
            alloc[k] += give[k]
        remaining = leftover  # >0 only if caps bound; loop redistributes
    assert sum(alloc.values()) == PILOT_N

    # ---- deterministic within-cell draw: hash rank ----------------------
    pilot = []
    for k in sorted(cells):
        ranked = sorted(cells[k], key=lambda r: h(deck, "pilot", r["oracle_id"]))
        pilot.extend(ranked[:alloc[k]])
    assert len({r["oracle_id"] for r in pilot}) == PILOT_N
    pilot_ids = {r["oracle_id"] for r in pilot}
    # shuffle presentation order so strata are not visible
    pilot_presented = sorted(pilot, key=lambda r: h(deck, "present", r["oracle_id"]))

    # ---- pairs: same role, exact |dH|, disjoint, disjoint from pilot ---
    pool = [r for r in rated if r["oracle_id"] not in pilot_ids]
    by_role = defaultdict(list)
    for r in pool:
        by_role[r["primary_role"]].append(r)
    used, pairs = set(), []
    for dist in (15, 10, 5):  # hardest first
        cand = []
        for role, rs in by_role.items():
            for i, a in enumerate(rs):
                for b in rs[i + 1:]:
                    if abs(a["holistic"] - b["holistic"]) == dist:
                        lo, hi = sorted([a["oracle_id"], b["oracle_id"]])
                        cand.append((h(deck, "pair", dist, lo, hi), role, a, b))
        cand.sort(key=lambda t: t[0])
        role_cap = math.ceil(PAIRS_PER_DISTANCE[dist] / len(by_role)) + 2
        chosen, role_count = [], Counter()
        for cap in (role_cap, 10**9):  # relax cap only if needed
            for _, role, a, b in cand:
                if len(chosen) >= PAIRS_PER_DISTANCE[dist]:
                    break
                if a["oracle_id"] in used or b["oracle_id"] in used:
                    continue
                if role_count[role] >= cap:
                    continue
                if any(a["oracle_id"] in (x["a"], x["b"]) or
                       b["oracle_id"] in (x["a"], x["b"]) for x in chosen):
                    continue
                flip = int(h(deck, "side", a["oracle_id"], b["oracle_id"])[:2], 16) % 2
                first, second = (b, a) if flip else (a, b)
                chosen.append({"role": role, "distance": dist,
                               "a": first["oracle_id"], "b": second["oracle_id"],
                               "h_a": first["holistic"], "h_b": second["holistic"],
                               "higher": "A" if first["holistic"] > second["holistic"] else "B"})
                role_count[role] += 1
            if len(chosen) >= PAIRS_PER_DISTANCE[dist]:
                break
        assert len(chosen) == PAIRS_PER_DISTANCE[dist], (deck, dist, len(chosen))
        for p in chosen:
            used.update([p["a"], p["b"]])
        pairs.extend(chosen)
    assert len(pairs) == 60 and len(used) == 120 and not (used & pilot_ids)
    pairs_presented = sorted(pairs, key=lambda p: h(deck, "pairpresent", p["a"], p["b"]))

    # ---- blind packets (card facts only) --------------------------------
    packet_hashes = {}
    for w in range(6):
        chunk = pilot_presented[w * 20:(w + 1) * 20]
        pkt = {"packet_id": f"{deck}-pilot-wave-{w+1:02d}", "deck": deck,
               "task": "blind_rating", "instructions": "RATER_PILOT.md",
               "cards": [cards[(deck, r["oracle_id"])] for r in chunk]}
        p = OUT / "blind" / f"{pkt['packet_id']}.json"
        dump(pkt, p); packet_hashes[p.name] = sha_file(p)
    for w in range(3):
        chunk = pairs_presented[w * 20:(w + 1) * 20]
        pkt = {"packet_id": f"{deck}-pairs-{w+1:02d}", "deck": deck,
               "task": "pairwise", "instructions": "RATER_PILOT.md",
               "pairs": [{"pair_id": f"{deck}-pair-{w*20+i+1:03d}",
                          "card_a": cards[(deck, p["a"])],
                          "card_b": cards[(deck, p["b"])]}
                         for i, p in enumerate(chunk)]}
        p = OUT / "blind" / f"{pkt['packet_id']}.json"
        dump(pkt, p); packet_hashes[p.name] = sha_file(p)

    # pair_id -> sealed truth (presentation order)
    sealed_pairs = [dict(p, pair_id=f"{deck}-pair-{i+1:03d}")
                    for i, p in enumerate(pairs_presented)]
    receipt["decks"][deck] = {
        "rated_population": len(rated),
        "allocation": {f"{role}|{b}": {"cell_n": len(cells[(role, b)]),
                                        "drawn": alloc[(role, b)]}
                       for role, b in sorted(cells)},
        "pilot": [{"oracle_id": r["oracle_id"], "name": cards[(deck, r["oracle_id"])]["name"],
                   "primary_role": r["primary_role"], "band": r["_band"],
                   "H": r["holistic"],
                   "draw_rank_hash": h(deck, "pilot", r["oracle_id"])}
                  for r in sorted(pilot, key=lambda r: r["oracle_id"])],
        "pairs": sealed_pairs,
        "packet_sha256": packet_hashes,
    }
    check(f"{deck}_pilot_120_unique", len(pilot_ids) == 120)
    check(f"{deck}_pairs_60_20each",
          Counter(p["distance"] for p in pairs) == {5: 20, 10: 20, 15: 20})
    check(f"{deck}_pairs_disjoint_from_pilot_and_each_other",
          len(used) == 120 and not (used & pilot_ids))
    check(f"{deck}_all_cells_covered",
          all(alloc[k] >= 1 for k in cells), f"{len(cells)} non-empty cells")
    check(f"{deck}_pair_same_role_exact_distance",
          all(abs(p["h_a"] - p["h_b"]) == p["distance"] for p in pairs))

# ---- blind integrity: no old-value keys anywhere in blind/ --------------
FORBIDDEN = {"holistic", "components", "primary_role", "secondary_role",
             "band", "H", "G", "delta", "reason", "notes", "risk",
             "confidence", "distance", "higher", "evidence", "usage", "price"}
def keys_of(o):
    if isinstance(o, dict):
        return set(o) | set().union(*[keys_of(v) for v in o.values()], set())
    if isinstance(o, list):
        return set().union(*[keys_of(v) for v in o], set())
    return set()
bad = {}
for f in sorted((OUT / "blind").glob("*.json")):
    found = keys_of(json.loads(f.read_text())) & FORBIDDEN
    if found:
        bad[f.name] = sorted(found)
check("blind_packets_no_old_value_keys", not bad, json.dumps(bad))

dump(receipt, OUT / "sealed" / "draw-receipt.json")
validation["receipt_sha256"] = sha_file(OUT / "sealed" / "draw-receipt.json")
dump(validation, OUT / "validation.json")
print(json.dumps(validation, indent=1))
for deck in DECKS:
    d = receipt["decks"][deck]
    print(deck, "pilot band", Counter(x["band"] for x in d["pilot"]),
          "role", Counter(x["primary_role"] for x in d["pilot"]))
    print(deck, "pair roles", Counter(p["role"] for p in d["pairs"]),
          "higher A/B", Counter(p["higher"] for p in d["pairs"]))
