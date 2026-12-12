#!/usr/bin/env python3
"""Strict validator for one diagnostic session return envelope.

Checks envelope/provenance binding to dispatch-queue-57.json, isolation,
times (G_hol lock, Retest 24h), and exact row field sets per kind.
It never scores, repairs, or converts types. Exit 0 = PASS, 1 = REJECT.

Row formats follow bewertungsmodell-v2-preflight-2026-12-12/04-return-format.
Edges rows have no frozen format in the basis: only task_id presence is
checked and EDGES_SCHEMA_OPEN is reported (not a full format PASS).
"""
import argparse, json, re, sys
from datetime import datetime, timezone
from pathlib import Path

PROV_FIELDS = {"session_key","session_id","rater_id","family","packet_id",
    "packet_sha256","model_name_as_displayed","model_version_as_displayed",
    "effort_as_displayed","memory_mode","started_utc","ended_utc",
    "isolation_attested","isolation_breach","breach_note","web_used"}
CARD_FIELDS = {"model_id","oracle_id","oracle_digest","status","primary_role",
    "secondary_role","reason","notes","claims","confidence","uncertainty",
    "components","holistic","risk","table_sensitivity"}
PAIR_FIELDS = {"task_id","choice","reason","claims"}
MECH_FIELDS = {"task_id","status","answer","reason","claims"}
GHOL_FIELDS = {"oracle_id","holistic","primary_role","reason","confidence","uncertainty"}

def parse_utc(s):
    if not isinstance(s, str) or not s.endswith("Z"):
        return None
    try:
        return datetime.fromisoformat(s.replace("Z", "+00:00")).astimezone(timezone.utc)
    except ValueError:
        return None

def is_num(x): return isinstance(x, (int, float)) and not isinstance(x, bool)

def check_claims(claims, errs, where):
    if not isinstance(claims, list):
        errs.append(f"{where}: claims not a list"); return
    for c in claims:
        if not isinstance(c, dict) or set(c) != {"claim_id","text","evidence"}:
            errs.append(f"{where}: claim fields != claim_id/text/evidence"); continue
        ev = c["evidence"]
        if not isinstance(ev, dict):
            errs.append(f"{where}: evidence not an object"); continue
        ok_a = set(ev) == {"source_id","face_id","field","span"}
        ok_b = set(ev) == {"fact_id","span"}
        if not (ok_a or ok_b):
            errs.append(f"{where}: evidence form invalid {sorted(ev)}"); continue
        if not isinstance(ev["span"], str) or len(ev["span"]) < 8:
            errs.append(f"{where}: claim span < 8 chars")

def check_card_row(r, deck, errs, i):
    w = f"row{i}"
    if set(r) != CARD_FIELDS:
        errs.append(f"{w}: fields {sorted(set(r)^CARD_FIELDS)} differ"); return
    if r["status"] not in ("RATED","HOLD_RULES","HOLD_FACTS","EXCLUDED"):
        errs.append(f"{w}: bad status {r['status']!r}"); return
    if not isinstance(r["components"], dict) or set(r["components"]) != {"K1","K2","K3","K4"}:
        errs.append(f"{w}: components != K1..K4"); return
    if not isinstance(r["notes"], dict) or set(r["notes"]) != {"K1","K2","K3","K4"}:
        errs.append(f"{w}: notes != K1..K4")
    check_claims(r["claims"], errs, w)
    if r["status"] == "RATED":
        for k in ("K1","K2","K4"):
            v = r["components"][k]
            if not is_num(v) or v % 5 or not 0 <= v <= 100:
                errs.append(f"{w}: {k} not multiple of 5 in [0,100]")
        v = r["components"]["K3"]
        if not is_num(v) or not -40 <= v <= 40:
            errs.append(f"{w}: K3 not in [-40,40]")
        h = r["holistic"]
        if not is_num(h) or h % 5 or not 0 <= h <= 100:
            errs.append(f"{w}: holistic not multiple of 5 in [0,100]")
        if not r["claims"]:
            errs.append(f"{w}: RATED without claims")
    else:
        if any(v is not None for v in r["components"].values()) or r["holistic"] is not None:
            errs.append(f"{w}: non-RATED with non-null scores")
        if r["confidence"] != "low":
            errs.append(f"{w}: non-RATED confidence != low")
    if deck == "tam":
        if r["risk"] is not None or r["table_sensitivity"] is not None:
            errs.append(f"{w}: TAM risk/table_sensitivity must be null")
    else:
        if not isinstance(r["risk"], dict) or set(r["risk"]) != {"severity","reason"}:
            errs.append(f"{w}: Chulane risk != severity/reason")
        if not isinstance(r["table_sensitivity"], dict) or set(r["table_sensitivity"]) != {"six","eight"}:
            errs.append(f"{w}: Chulane table_sensitivity != six/eight")

def validate(env, entry, packet_sha, main_lock_utc=None, retest_not_before=None):
    errs, warns = [], []
    if not isinstance(env, dict) or set(env) != {"provenance","rows"}:
        return ["envelope fields != provenance/rows"], warns
    p, rows = env["provenance"], env["rows"]
    if not isinstance(p, dict) or set(p) != PROV_FIELDS:
        return [f"provenance fields differ: {sorted(set(p)^PROV_FIELDS) if isinstance(p,dict) else type(p)}"], warns
    if p["session_key"] != entry["session_key"]: errs.append("session_key mismatch vs queue")
    if p["rater_id"] != entry["slot"]: errs.append("rater_id != slot")
    if p["family"] != entry["family"]: errs.append("family mismatch vs queue")
    if not re.fullmatch(r"[0-9a-f]{64}", str(p["packet_sha256"])): errs.append("packet_sha256 not 64-hex")
    elif packet_sha and p["packet_sha256"] != packet_sha: errs.append("packet_sha256 != dispatched packet")
    for f in ("session_id","packet_id","model_name_as_displayed",
              "model_version_as_displayed","effort_as_displayed"):
        if not isinstance(p[f], str) or not p[f]: errs.append(f"{f} empty/not string")
    if p["isolation_attested"] is not True: errs.append("isolation_attested != true")
    if p["web_used"] is not False: errs.append("web_used != false")
    if entry["slot"] == "A":
        if p["memory_mode"] != "fresh_subagent": errs.append("slot A memory_mode != fresh_subagent")
    elif p["memory_mode"] not in ("temporary_chat","memory_off"):
        warns.append("FAMILY_EVIDENCE_MISSING: B/C memory_mode not temporary_chat/memory_off; family does not count for G1")
    start, end = parse_utc(p["started_utc"]), parse_utc(p["ended_utc"])
    if start is None or end is None: errs.append("started/ended_utc not ISO-8601 UTC (Z)")
    elif end < start: errs.append("ended_utc < started_utc")
    if entry["kind"] == "ghol" and main_lock_utc and start and start < parse_utc(main_lock_utc):
        errs.append("G_hol started before main-run lock")
    if entry["kind"] == "retest" and retest_not_before and start and start < parse_utc(retest_not_before):
        errs.append("Retest started before 24h boundary")
    if not isinstance(rows, list):
        errs.append("rows not a list"); return errs, warns
    if p["isolation_breach"] is True:
        if rows: errs.append("isolation_breach with non-empty rows")
        if not isinstance(p["breach_note"], str) or not p["breach_note"]:
            errs.append("isolation_breach without breach_note")
        warns.append("LEAKAGE_CASE: counts against gates, no replacement dispatch to same slot with same cards")
        return errs, warns
    if p["isolation_breach"] is not False: errs.append("isolation_breach not boolean")
    if p["breach_note"] is not None: errs.append("breach_note must be null without breach")
    if len(rows) != entry["n_items"]:
        errs.append(f"row count {len(rows)} != n_items {entry['n_items']}")
    for i, r in enumerate(rows):
        if not isinstance(r, dict):
            errs.append(f"row{i}: not an object"); continue
        kind = entry["kind"]
        if kind in ("cards","retest"): check_card_row(r, entry["deck"], errs, i)
        elif kind == "pairs":
            if set(r) != PAIR_FIELDS: errs.append(f"row{i}: pair fields differ")
            elif r["choice"] not in ("A","B","TIE","CONTEXT","UNKNOWN"): errs.append(f"row{i}: bad choice")
            else:
                check_claims(r["claims"], errs, f"row{i}")
                if r["choice"] == "CONTEXT" and not r["reason"]: errs.append(f"row{i}: CONTEXT without condition in reason")
        elif kind == "mechanics":
            if set(r) != MECH_FIELDS: errs.append(f"row{i}: mechanics fields differ")
            elif r["status"] not in ("ANSWER","HOLD"): errs.append(f"row{i}: bad mechanics status")
            else:
                check_claims(r["claims"], errs, f"row{i}")
                if r["status"] == "HOLD" and r["answer"] is not None: errs.append(f"row{i}: HOLD with answer")
                if r["status"] == "ANSWER" and not isinstance(r["answer"], dict): errs.append(f"row{i}: ANSWER answer not object")
        elif kind == "ghol":
            if set(r) != GHOL_FIELDS: errs.append(f"row{i}: ghol fields differ (components forbidden)")
            else:
                h = r["holistic"]
                if h is not None and (not is_num(h) or h % 5 or not 0 <= h <= 100):
                    errs.append(f"row{i}: ghol holistic not multiple of 5 in [0,100] or null")
                if h is None and not r["reason"]: errs.append(f"row{i}: ghol null without reason")
        elif kind == "edges":
            warns.append("EDGES_SCHEMA_OPEN: no frozen edges row format in basis; only task_id checked")
            if "task_id" not in r: errs.append(f"row{i}: edges row without task_id")
    return errs, sorted(set(warns))

def self_test():
    queue = {"sessions": [
        {"session_key":"tam-preflight-cards-B","slot":"B","family":"OpenAI","kind":"cards","deck":"tam","n_items":1},
        {"session_key":"tam-preflight-ghol-B","slot":"B","family":"OpenAI","kind":"ghol","deck":"tam","n_items":1},
        {"session_key":"tam-pilot-retest-A","slot":"A","family":"Anthropic","kind":"retest","deck":"tam","n_items":1}]}
    sha = "a"*64
    def prov(key, slot, fam, mem, start="2026-12-12T10:00:00Z", end="2026-12-12T10:20:00Z"):
        return {"session_key":key,"session_id":"SYNTH-1","rater_id":slot,"family":fam,
          "packet_id":"SYNTH-PKT","packet_sha256":sha,"model_name_as_displayed":"unknown",
          "model_version_as_displayed":"unknown","effort_as_displayed":"unknown",
          "memory_mode":mem,"started_utc":start,"ended_utc":end,
          "isolation_attested":True,"isolation_breach":False,"breach_note":None,"web_used":False}
    card = {"model_id":"SYNTH","oracle_id":"synth-1","oracle_digest":"x","status":"RATED",
      "primary_role":"synth","secondary_role":None,"reason":"synth",
      "notes":{"K1":"","K2":"","K3":"","K4":""},
      "claims":[{"claim_id":"c1","text":"synth","evidence":{"fact_id":"f1","span":"synthetic span"}}],
      "confidence":"medium","uncertainty":"synth",
      "components":{"K1":50,"K2":50,"K3":0,"K4":50},"holistic":50,
      "risk":None,"table_sensitivity":None}
    cases = []
    e = queue["sessions"][0]
    cases.append(("valid cards PASS", validate({"provenance":prov(e["session_key"],"B","OpenAI","temporary_chat"),"rows":[card]}, e, sha)[0] == []))
    bad = dict(card); bad["extra"] = 1
    cases.append(("extra field REJECT", bool(validate({"provenance":prov(e["session_key"],"B","OpenAI","temporary_chat"),"rows":[bad]}, e, sha)[0])))
    cases.append(("wrong family REJECT", bool(validate({"provenance":prov(e["session_key"],"B","Google","temporary_chat"),"rows":[card]}, e, sha)[0])))
    cases.append(("count mismatch REJECT", bool(validate({"provenance":prov(e["session_key"],"B","OpenAI","temporary_chat"),"rows":[]}, e, sha)[0])))
    g = queue["sessions"][1]
    grow = {"oracle_id":"synth-1","holistic":50,"primary_role":"synth","reason":"s","confidence":"medium","uncertainty":"s","components":{"K1":50}}
    cases.append(("ghol components REJECT", bool(validate({"provenance":prov(g["session_key"],"B","OpenAI","memory_off"),"rows":[grow]}, g, sha)[0])))
    cases.append(("ghol before lock REJECT", bool(validate({"provenance":prov(g["session_key"],"B","OpenAI","memory_off"),"rows":[{k:v for k,v in grow.items() if k!="components"}]}, g, sha, main_lock_utc="2026-12-12T11:00:00Z")[0])))
    r = queue["sessions"][2]
    cases.append(("retest <24h REJECT", bool(validate({"provenance":prov(r["session_key"],"A","Anthropic","fresh_subagent"),"rows":[card]}, r, sha, retest_not_before="2026-12-13T10:00:00Z")[0])))
    bp = prov(e["session_key"],"B","OpenAI","temporary_chat"); bp["isolation_breach"]=True; bp["breach_note"]="synth breach"
    errs, warns = validate({"provenance":bp,"rows":[]}, e, sha)
    cases.append(("breach empty rows PASS+LEAKAGE warn", errs == [] and any("LEAKAGE" in w for w in warns)))
    cases.append(("breach with rows REJECT", bool(validate({"provenance":bp,"rows":[card]}, e, sha)[0])))
    _, warns = validate({"provenance":prov(e["session_key"],"B","OpenAI","unknown"),"rows":[card]}, e, sha)
    cases.append(("B memory unknown warns FAMILY_EVIDENCE_MISSING", any("FAMILY_EVIDENCE_MISSING" in w for w in warns)))
    ok = all(v for _, v in cases)
    for name, v in cases: print(("PASS " if v else "FAIL ") + name)
    print(f"self-test: {sum(v for _,v in cases)}/{len(cases)}")
    return 0 if ok else 1

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--queue"); ap.add_argument("--session-key")
    ap.add_argument("--packet-sha256"); ap.add_argument("--file")
    ap.add_argument("--main-lock-utc"); ap.add_argument("--retest-not-before-utc")
    ap.add_argument("--self-test", action="store_true")
    args = ap.parse_args()
    if args.self_test: return self_test()
    if not (args.queue and args.session_key and args.file):
        ap.error("--queue, --session-key and --file required (or --self-test)")
    queue = json.loads(Path(args.queue).read_text(encoding="utf-8"))
    entry = next((s for s in queue["sessions"] if s["session_key"] == args.session_key), None)
    if entry is None:
        print(f"REJECT unknown session_key {args.session_key}"); return 1
    try:
        env = json.loads(Path(args.file).read_text(encoding="utf-8"))
    except Exception as exc:
        print(f"REJECT unparsable return file: {exc}"); return 1
    errs, warns = validate(env, entry, args.packet_sha256, args.main_lock_utc, args.retest_not_before_utc)
    for w in warns: print("WARN " + w)
    if errs:
        for e in errs: print("REJECT " + e)
        return 1
    print(f"PASS {args.session_key} rows={len(env['rows'])}")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
