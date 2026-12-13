"""Reproduce the deck-separated Option A research inputs (Refs #2108).

Offline only: python ...py ZIP V1_MANIFEST ORACLE_GZ EMPTY_DIRECTORY
Keep reader input in private scratch. Only the v2 manifest is public.
"""

import gzip
import hashlib
import json
import sys
import zipfile
from pathlib import Path

ZIP_SHA = "b1f5c36c5f30e7c6c1b15b73e456e532edd26c2c967d99ba977352d7a74b5499"
SOURCE_SHA = "e859b6af5e03d46539f0635d718cfdc6716ce03c8cef7f7d32454de8f36c680d"
MANIFEST_SHA = "b4375abfc6497a0d3f374f28b6e012e78021d76bc247ec4c01b002315052f552"
SIZES = {"tam": (58, 57), "chulane": (45, 45, 45, 44)}
LEADS = {
    "tam": "c92c7744-0c92-4a36-9ada-4ffca812009e",
    "chulane": "ebf7ce9b-9e5e-4557-9e28-76556997f0ee",
}
PLAN = {
    "tam": "Five-color planeswalker plan: develop mana, deploy and protect walkers, grow loyalty, rebuild and finish.",
    "chulane": "Bant creature spells, ramp, landfall and card advantage. No forced infinite-loop win plan; finite synergies are welcome.",
}
ANCHORS = (
    "0-10 negligible or counterproductive; 15-25 niche; 30-40 plausible but unreliable; "
    "45-55 playable with a substantial tradeoff; 60-70 reliable contribution; "
    "75-85 efficient impact with limited setup; 90-100 exceptional under pressure. "
    "Integer multiple of 5. No assumed sacrifice engine, opponent cooperation or free combat connection."
)
FACT_KEYS = (
    "name",
    "mana_cost",
    "cmc",
    "type_line",
    "oracle_text",
    "power",
    "toughness",
    "loyalty",
    "defense",
    "color_identity",
    "keywords",
    "produced_mana",
)


def digest(b):
    return hashlib.sha256(b).hexdigest()


def encode(x):
    return (json.dumps(x, ensure_ascii=False, indent=1) + "\n").encode()


def check(ok, why):
    if not ok:
        raise ValueError(why)


def strict(pairs):
    out = {}
    for k, v in pairs:
        check(k not in out, "duplicate JSON key")
        out[k] = v
    return out


def parse(b):
    return json.loads(b, object_pairs_hook=strict)


def project(c):
    obj = {k: c[k] for k in FACT_KEYS if k in c}
    if "card_faces" in c:
        obj["faces"] = [project(x) for x in c["card_faces"]]
    return obj


def selection(zpath, mpath):
    check(digest(zpath.read_bytes()) == ZIP_SHA, "source ZIP")
    raw = mpath.read_bytes()
    check(digest(raw) == MANIFEST_SHA, "v1 manifest")
    m = parse(raw)
    picks = {}
    with zipfile.ZipFile(zpath) as z:
        for deck in SIZES:
            rows = [parse(line) for line in z.read(deck + ".jsonl").splitlines()]
            check(len(rows) == len({r["oracle_id"] for r in rows}), "duplicate source ID")
            for r in rows:
                if r["review"] == "single" and (
                    r["h_working"] >= 80
                    or (r["seat_check"] == "screen_direct" and r["h_working"] >= 70)
                ):
                    picks[deck + ":" + r["oracle_id"]] = r
    check(
        sorted(picks) == [c["deck"] + ":" + c["oracle_id"] for c in m["cards"]], "roster mismatch"
    )
    check(
        digest("".join(i + "\n" for i in sorted(picks)).encode()) == m["ids_sha256"],
        "roster digest",
    )
    return m, picks


def build(zpath, mpath, gzpath, dest):
    m, picks = selection(zpath, mpath)
    check(digest(gzpath.read_bytes()) == SOURCE_SHA, "snapshot")
    need = {c["oracle_id"] for c in m["cards"]} | set(LEADS.values())
    src = {}
    with gzip.open(gzpath) as file:
        for line in file:
            c = json.loads(line)
            oid = c.get("oracle_id")
            if oid in need:
                check(oid not in src, "duplicate snapshot ID")
                src[oid] = project(c)
    check(set(src) == need, "missing snapshot ID")
    check(all(src[row["oracle_id"]]["name"] == row["name"] for row in m["cards"]), "source name")
    check(not dest.exists() or not any(dest.iterdir()), "output directory must be empty")
    dest.mkdir(mode=0o700, parents=True, exist_ok=True)
    results = []
    for old in m["batches"]:
        items = [
            {"ref": r, "deck": r.split(":")[0], "card": src[r.split(":")[1]]} for r in old["cards"]
        ]
        ctx = {
            d: {
                "commander": src[oid],
                "deck_plan": (
                    "Planeswalker strategy led by Tam, the Possibility (five colors)."
                    if d == "tam"
                    else "Creature-spell value strategy led by Chulane, Teller of Tales (Bant: G/W/U)."
                ),
                "players": 6,
                "bracket": "B3",
            }
            for d, oid in LEADS.items()
        }
        old_packet = {
            "batch": old["batch"],
            "scale": ANCHORS,
            "commander_context": ctx,
            "cards": items,
        }
        check(
            digest(encode(old_packet)) == m["blind_inputs"]["sha256"][old["batch"]],
            "v1 source repro",
        )
    for deck, sizes in SIZES.items():
        refs = sorted(
            (r for r in picks if r.startswith(deck + ":")),
            key=lambda ref: digest(("option-a-20261213|" + ref.replace(":", "|")).encode()),
        )
        check(len(refs) == sum(sizes), "deck count")
        i = 0
        for n, size in enumerate(sizes, 1):
            batch = ("tam" if deck == "tam" else "chu") + "_b" + str(n)
            group = refs[i : i + size]
            i += size
            cards = [{"ref": r, "card": src[r.split(":")[1]]} for r in group]
            ctx = {
                "commander": src[LEADS[deck]],
                "deck_plan": PLAN[deck],
                "players": 6,
                "bracket": "B3",
            }
            packet = {"batch": batch, "scale": ANCHORS, "commander_context": ctx, "cards": cards}
            data = encode(packet)
            (dest / (batch + ".json")).write_bytes(data)
            results.append(
                {
                    "batch": batch,
                    "deck": deck,
                    "count": size,
                    "input_sha256": digest(data),
                    "refs_sha256": digest("".join(r + "\n" for r in group).encode()),
                }
            )
    result = {
        "schema": "option_a_priority_deck_split/v2",
        "refs": "#2108",
        "base_commit": m["base_commit"],
        "source_zip_sha256": ZIP_SHA,
        "v1_manifest_sha256": MANIFEST_SHA,
        "oracle_snapshot": m["oracle_snapshot"],
        "rule": m["rule"],
        "ids_sha256": m["ids_sha256"],
        "counts": m["counts"],
        "single_denominator": m["single_denominator"],
        "order": "Within each deck, ascending SHA-256 of UTF-8 option-a-20261213|deck|oracle_id. refs_sha256 hashes deck:oracle_id followed by LF in batch order.",
        "batches": results,
        "status": "INPUTS_ONLY_NOT_RATED",
    }
    (dest / "priority_manifest_v2.json").write_bytes(encode(result))
    print(digest(encode(result)), json.dumps(results))


if __name__ == "__main__":
    build(*map(Path, sys.argv[1:]))
