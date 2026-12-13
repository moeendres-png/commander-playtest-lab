"""Ingest one blind second-reading batch and classify agree/open (Refs #2108).

Usage: rating_v4_option_a_ingest.py BATCH READER_OUTPUT_JSONL READER_INPUT_JSON
Writes data/research/tam-chulane-option-a-20261213/second_readings/BATCH.jsonl and prints counts.
Rule (README.md, pre-registered): |H1-X2|<=10 agree, >=15 open; invalid quote -> open.
"""
from __future__ import annotations

import hashlib
import json
import sys
import zipfile

D = "data/research/tam-chulane-option-a-20261213"
ZIP = "data/research/tam-chulane-judgments-20261213/research-judgments.zip"


def texts(card: dict) -> list[str]:
    t = [card.get("oracle_text", "")]
    t += [f.get("oracle_text", "") for f in card.get("faces", [])]
    return t


def main(batch: str, out_path: str, in_path: str) -> None:
    man = json.load(open(f"{D}/priority_manifest.json"))
    refs = next(b["cards"] for b in man["batches"] if b["batch"] == batch)
    inp = json.load(open(in_path))
    if hashlib.sha256(open(in_path, "rb").read()).hexdigest() != man["blind_inputs"]["sha256"][batch]:
        raise SystemExit("input hash mismatch")
    cards = {c["ref"]: c for c in inp["cards"]}
    z = zipfile.ZipFile(ZIP)
    h1 = {}
    for deck in ("tam", "chulane"):
        for l in z.read(f"{deck}.jsonl").decode().splitlines():
            r = json.loads(l)
            h1[f"{deck}:{r['oracle_id']}"] = r["h_working"]
    rows = [json.loads(l) for l in open(out_path) if l.strip()]
    got = {r["ref"]: r for r in rows}
    if len(got) != len(rows) or set(got) != set(refs):
        raise SystemExit(f"ref mismatch: missing={sorted(set(refs)-set(got))} extra={sorted(set(got)-set(refs))}")
    res, counts = [], {"agree": 0, "open": 0, "quote_fail": 0}
    for ref in refs:
        r = got[ref]
        h2 = r["h"]
        assert isinstance(h2, int) and h2 % 5 == 0 and 0 <= h2 <= 100, ref
        qok = any(r["oracle_quote"] and r["oracle_quote"] in t for t in texts(cards[ref]["card"]))
        delta = h2 - h1[ref]
        status = "agree" if qok and abs(delta) <= 10 else "open"
        counts[status] += 1
        counts["quote_fail"] += not qok
        res.append({"ref": ref, "deck": ref.split(":")[0], "name": cards[ref]["card"]["name"], "h1": h1[ref],
                    "x2": h2, "delta": delta, "status": status, "quote_check": "PASS" if qok else "FAIL",
                    "x2_reason": r["reason"], "x2_oracle_quote": r["oracle_quote"], "x2_limits": r["limits"]})
    import os
    os.makedirs(f"{D}/second_readings", exist_ok=True)
    with open(f"{D}/second_readings/{batch}.jsonl", "w") as f:
        for x in res:
            f.write(json.dumps(x, ensure_ascii=False, separators=(",", ":")) + "\n")
    print(batch, len(res), json.dumps(counts))
    for x in res:
        if x["status"] == "open":
            print(f"  OPEN {x['ref']} {x['name']} h1={x['h1']} x2={x['x2']} q={x['quote_check']}")


if __name__ == "__main__":
    main(*sys.argv[1:])
