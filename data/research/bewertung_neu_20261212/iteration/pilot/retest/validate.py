#!/usr/bin/env python3
"""Validate intra-family intra-family retest outputs vs blind packets (no sealed read)."""
import json, math, hashlib
from pathlib import Path
BASE = Path(__file__).resolve().parent.parent
ROLES = {"tam": {"land/fixing","ramp","walker_value","loyalty_engine","activation_support","advantage","interaction","protection_recovery","finisher","other"},
         "chulane": {"land/fixing","ramp","advantage","landfall","creature_replay","protection_recovery","interaction","finisher","other"}}
KEYS = {"packet_id","oracle_id","oracle_digest","status","primary_role","secondary_role","reason","notes","rule_claims","confidence","uncertainty","components","holistic","risk","table_sensitivity"}
def r5(x): return int(math.floor(x/5+0.5)*5)
errors=[]; counts={}
for deck in ("tam","chulane"):
    for w in range(1,7):
        pid=f"{deck}-pilot-wave-{w:02d}"
        pkt=json.loads((BASE/"blind"/f"{pid}.json").read_text())
        rows=[json.loads(l) for l in (BASE/"retest"/"raw"/f"{pid}.jsonl").read_text().splitlines()]
        counts[pid]=len(rows)
        if len(rows)!=20: errors.append(f"{pid} count {len(rows)}")
        for c,r in zip(pkt["cards"],rows):
            if set(r)!=KEYS: errors.append(f"{pid} keys {set(r)^KEYS}")
            if r["packet_id"]!=pid or r["oracle_id"]!=c["oracle_id"] or r["oracle_digest"]!=c["oracle_digest"]:
                errors.append(f"{pid} id/digest mismatch {c['name']}")
            hay=" ".join([c.get("mana_cost") or "",c["type_line"]]+[f["oracle_text"]+" "+f["type_line"]+" "+(f.get("mana_cost") or "") for f in c["faces"]])
            for rc in r["rule_claims"]:
                if rc["quote"] not in hay: errors.append(f"{pid} quote not substring {c['name']}: {rc['quote']!r}")
            if r["status"]=="HOLD_RULES":
                if r["components"] is not None or r["holistic"] is not None: errors.append(f"{pid} HOLD non-null {c['name']}")
                continue
            if r["primary_role"] not in ROLES[deck]: errors.append(f"{pid} role {r['primary_role']}")
            if r["secondary_role"] is not None and r["secondary_role"] not in ROLES[deck]: errors.append(f"{pid} sec role")
            k=r["components"]
            if set(k)!={"K1","K2","K3","K4"}: errors.append(f"{pid} comp keys")
            for kk in ("K1","K2","K4"):
                if k[kk]%5 or not 0<=k[kk]<=100: errors.append(f"{pid} {kk} raster {c['name']}")
            if k["K3"]%5 or not -40<=k["K3"]<=40: errors.append(f"{pid} K3 raster {c['name']}")
            h=r5(.50*k["K1"]+.25*k["K2"]+.25*k["K4"]+.25*k["K3"]) if deck=="tam" else r5(.45*k["K1"]+.25*k["K2"]+.30*k["K4"]+.375*k["K3"])
            if h!=r["holistic"]: errors.append(f"{pid} formula {c['name']} {h}!={r['holistic']}")
    for w in range(1,4):
        pid=f"{deck}-pairs-{w:02d}"
        pkt=json.loads((BASE/"blind"/f"{pid}.json").read_text())
        rows=[json.loads(l) for l in (BASE/"retest"/"raw"/f"{pid}.jsonl").read_text().splitlines()]
        counts[pid]=len(rows)
        if len(rows)!=20: errors.append(f"{pid} count")
        for p,r in zip(pkt["pairs"],rows):
            if set(r)!={"packet_id","pair_id","winner","confidence","reason"}: errors.append(f"{pid} keys")
            if r["pair_id"]!=p["pair_id"] or r["winner"] not in "AB" and r["winner"]!="tie": errors.append(f"{pid} pair/winner")
            if r["confidence"] not in ("high","medium","low"): errors.append(f"{pid} conf")
print(json.dumps({"ok":not errors,"errors":errors,"counts":counts},ensure_ascii=False,indent=1))
