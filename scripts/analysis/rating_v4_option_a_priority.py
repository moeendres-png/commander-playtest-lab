"""Option-A priority set and blind second-reading batches (Refs #2108).

Deterministic. Subcommands:
  manifest  ZIP OUT_JSON                 -> priority manifest (IDs, rule, counts, SHA-256, batches)
  inputs    MANIFEST ORACLE_JSONL_GZ DIR -> blind reader inputs (card facts + commander context only)

Blind inputs carry no working H, reason, role, seat_check, usage, prices or ownership.
They contain Oracle text and are therefore not committed; they are regenerated from the
pinned Scryfall oracle_cards snapshot named in the manifest.
"""
from __future__ import annotations

import gzip
import hashlib
import json
import sys
import zipfile

RULE = "review=='single' and (h_working>=80 or (seat_check=='screen_direct' and h_working>=70))"
BATCH_SIZES = [58, 57, 45, 45, 45, 44]
EXPECTED = {"tam": 115, "chulane": 179}
COMMANDERS = {"tam": "c92c7744-0c92-4a36-9ada-4ffca812009e", "chulane": "ebf7ce9b-9e5e-4557-9e28-76556997f0ee"}
DECK_PLAN = {
    "tam": "Planeswalker strategy led by Tam, the Possibility (five colors).",
    "chulane": "Creature-spell value strategy led by Chulane, Teller of Tales (Bant: G/W/U).",
}
ANCHORS = ("0-10 negligible or counterproductive; 15-25 niche; 30-40 plausible but unreliable; "
           "45-55 playable with a substantial tradeoff; 60-70 reliable contribution; "
           "75-85 efficient impact with limited setup; 90-100 exceptional under pressure. "
           "Integer multiple of 5. No assumed sacrifice engine, opponent cooperation or free combat connection.")
FACT_KEYS = ("name", "mana_cost", "cmc", "type_line", "oracle_text", "power", "toughness", "loyalty",
             "defense", "color_identity", "keywords", "produced_mana")


def sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def select(zip_path: str) -> tuple[dict, list[dict]]:
    z = zipfile.ZipFile(zip_path)
    man = json.loads(z.read("manifest.json"))
    for name, meta in man["files"].items():
        data = z.read(name)
        if sha(data) != meta["sha256"] or len(data) != meta["bytes"]:
            raise SystemExit(f"integrity mismatch: {name}")
    picked = []
    for deck in ("tam", "chulane"):
        rows = [json.loads(l) for l in z.read(f"{deck}.jsonl").decode().splitlines()]
        s = [r for r in rows if r["review"] == "single" and (
            r["h_working"] >= 80 or (r["seat_check"] == "screen_direct" and r["h_working"] >= 70))]
        if len(s) != EXPECTED[deck]:
            raise SystemExit(f"{deck}: {len(s)} != {EXPECTED[deck]}")
        picked += [{"deck": deck, "oracle_id": r["oracle_id"], "name": r["name"]} for r in s]
    return man, picked


def cmd_manifest(zip_path: str, out: str) -> None:
    man, picked = select(zip_path)
    key = lambda c: sha(f"option-a-20261213|{c['deck']}|{c['oracle_id']}".encode())
    order = sorted(picked, key=key)
    batches, i = [], 0
    for n, size in enumerate(BATCH_SIZES, 1):
        part = order[i:i + size]
        i += size
        batches.append({"batch": f"B{n}", "size": size,
                        "counts": {d: sum(c["deck"] == d for c in part) for d in EXPECTED},
                        "cards": [f"{c['deck']}:{c['oracle_id']}" for c in part]})
    assert i == len(order) == 294
    ids = "".join(f"{c['deck']}:{c['oracle_id']}\n" for c in sorted(picked, key=lambda c: (c["deck"], c["oracle_id"])))
    doc = {
        "schema": "option_a_priority_manifest/v1",
        "refs": "#2108",
        "source_zip": {"path": "data/research/tam-chulane-judgments-20261213/research-judgments.zip",
                       "sha256": sha(open(zip_path, "rb").read()),
                       "inner_manifest_judgments_sha256": {d: man["decks"][d]["judgments_sha256"] for d in EXPECTED}},
        "rule": RULE,
        "counts": {**{d: sum(c["deck"] == d for c in picked) for d in EXPECTED}, "total": len(picked)},
        "single_denominator": {d: man["decks"][d]["review_counts"]["single"] for d in EXPECTED},
        "ids_sha256": sha(ids.encode()),
        "ids_sha256_rule": "sha256 over 'deck:oracle_id\\n' sorted by (deck, oracle_id)",
        "batch_order_rule": "sort by sha256('option-a-20261213|deck|oracle_id'), slice 58/57/45/45/45/44",
        "cards": sorted(picked, key=lambda c: (c["deck"], c["oracle_id"])),
        "batches": batches,
    }
    with open(out, "w") as f:
        json.dump(doc, f, indent=1, ensure_ascii=False)
        f.write("\n")
    print(json.dumps(doc["counts"]), doc["ids_sha256"])


def cmd_inputs(manifest: str, oracle_gz: str, out_dir: str) -> None:
    doc = json.load(open(manifest))
    need = {c["oracle_id"] for c in doc["cards"]} | set(COMMANDERS.values())
    cards = {}
    for line in gzip.open(oracle_gz, "rt"):
        c = json.loads(line)
        if c.get("oracle_id") in need:
            cards[c["oracle_id"]] = c

    def facts(c: dict) -> dict:
        f = {k: c[k] for k in FACT_KEYS if k in c}
        if "card_faces" in c:
            f["faces"] = [{k: x[k] for k in FACT_KEYS if k in x} for x in c["card_faces"]]
        return f

    missing = need - cards.keys()
    if missing:
        raise SystemExit(f"missing in snapshot: {sorted(missing)}")
    ctx = {d: {"commander": facts(cards[o]), "deck_plan": DECK_PLAN[d], "players": 6, "bracket": "B3"}
           for d, o in COMMANDERS.items()}
    for b in doc["batches"]:
        items = []
        for ref in b["cards"]:
            deck, oid = ref.split(":")
            items.append({"ref": ref, "deck": deck, "card": facts(cards[oid])})
        payload = {"batch": b["batch"], "scale": ANCHORS, "commander_context": ctx, "cards": items}
        data = (json.dumps(payload, indent=1, ensure_ascii=False) + "\n").encode()
        open(f"{out_dir}/{b['batch']}_input.json", "wb").write(data)
        print(b["batch"], len(items), sha(data))


if __name__ == "__main__":
    {"manifest": cmd_manifest, "inputs": cmd_inputs}[sys.argv[1]](*sys.argv[2:])
