#!/usr/bin/env python3
# ruff: noqa -- provenance script pinned as delivered in manifest-v2c.json; not production code, absolute local input paths are part of the record
# fmt: off
import json, glob, hashlib, collections, sys
OUT = "/home/hatch/workspace/projects/bewertung-v2-korrektur-2026-12-12"
BASE = "/home/hatch/workspace/projects/bewertung-v2-run-2026-12-12"
cards = {}
for p in glob.glob(BASE + "/compact/*.json"):
    d = json.load(open(p))
    for c in d["cards"]:
        cards[(d["deck"], c["oracle_id"])] = c
errs, rows = [], []
for deck, expect in [("tam", 1649), ("chulane", 6329)]:
    rs = [json.loads(l) for l in open(f"{OUT}/reports/{deck}-provisional-v2c-4to8p.jsonl")]
    rows += rs
    if len(rs) != expect: errs.append(f"{deck} rows {len(rs)}!={expect}")
    if len({r['oracle_id'] for r in rs}) != expect: errs.append(f"{deck} dup oracle_id")
for r in rows:
    c = cards.get((r["deck"], r["oracle_id"]))
    if not c: errs.append(f"no card {r['deck']} {r['name']}"); continue
    if c["oracle_digest"] != r["oracle_digest"]: errs.append(f"digest {r['name']}")
    if r["status"] != "RATED" or r["H"] is None: errs.append(f"not rated {r['name']}")
    if r["H"] % 5 or not (0 <= r["H"] <= 100): errs.append(f"H raster {r['name']}")
    if r["H"] != max(0, min(100, r["H_base"] + r["delta_semantic"] + r["delta_table_context"])):
        errs.append(f"H delta math {r['name']}")
    comp = r["components"] or {}
    for k in ["K1", "K2", "K4"]:
        if comp.get(k) is None or comp[k] % 5 or not (0 <= comp[k] <= 100): errs.append(f"{r['name']} {k}")
    if comp.get("K3") is None or comp["K3"] % 5 or not (-40 <= comp["K3"] <= 40): errs.append(f"{r['name']} K3")
    if not r["table_sensitivity"] or "four" not in r["table_sensitivity"] or "eight" not in r["table_sensitivity"]:
        errs.append(f"table_sensitivity {r['name']}")
    if "4TO8P" not in r["model_id"]: errs.append(f"model_id {r['name']}")
    hay = " ".join([c["name"], c.get("mana_cost") or "", c["type_line"]] +
                   [f.get("oracle_text") or "" for f in c["faces"]] +
                   [f.get("type_line") or "" for f in c["faces"]])
    for cl in r["rule_claims"] or []:
        if cl.get("quote", "") not in hay: errs.append(f"claim not literal {r['name']}: {cl.get('quote')}")
    if r["H"] == 0 and "KNOWN_DEAD_NO_LEGAL_TARGET_NOT_UNKNOWN" not in r["flags"]:
        errs.append(f"H=0 without known-dead flag {r['name']}")
waves = glob.glob(f"{OUT}/waves/*.jsonl")
wave_rows = sum(sum(1 for _ in open(p)) for p in waves)
if len(waves) != 333: errs.append(f"waves {len(waves)}!=333")
if wave_rows != 7978: errs.append(f"wave rows {wave_rows}!=7978")
for line in open(f"{OUT}/reports/MANIFEST.sha256"):
    h, p = line.split()
    if hashlib.sha256(open(f"{OUT}/{p}", "rb").read()).hexdigest() != h:
        errs.append(f"manifest sha {p}")
print(json.dumps({"rows": len(rows), "waves": len(waves), "wave_rows": wave_rows,
                  "errors": errs[:50], "error_count": len(errs)}, indent=1, ensure_ascii=False))
sys.exit(1 if errs else 0)
# fmt: on
