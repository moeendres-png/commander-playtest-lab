"""Validate sealed Option A v2 results, without exporting public ballots.

Usage: python ...py ZIP V1_MANIFEST V2_MANIFEST PACKET SEALED_JSONL SHA256
Print aggregate counts only. Unresolved rows always require an individual review.
"""

import json
import sys
from pathlib import Path

from option_a_split import check, digest, parse, selection

V2_SHA = "16b2f96edf841624b41efb54ba653d7e9e82e1af80e7a369043ba1a7c697ea95"


def classify(row, card, h1):
    check(
        type(row) is dict and set(row) == {"ref", "h", "reason", "oracle_quote", "limits"},
        "reading keys",
    )
    h = row["h"]
    check(type(h) is int and 0 <= h <= 100 and h % 5 == 0, "score")
    for key in ("reason", "limits", "oracle_quote"):
        check(type(row[key]) is str and bool(row[key].strip()), key)
    quote = row["oracle_quote"]
    texts = [face.get("oracle_text", "") for face in card.get("faces", [card])]
    matched = (
        len(quote.strip()) >= 13
        and any(quote in t for t in texts)
        and any(x.isalnum() for x in quote)
    )
    return "quote_fail" if not matched else ("agree" if abs(h - h1) <= 10 else "open")


def review(batch, picks, packet, readings, receipt):
    check(digest(packet) == batch["input_sha256"], "packet hash")
    check(digest(readings) == receipt, "output hash")
    data = parse(packet)
    check(batch["batch"] == data["batch"], "packet label")
    refs = [r["ref"] for r in data["cards"]]
    check(len(refs) == len(set(refs)) == batch["count"], "packet rows")
    check(all(r in picks and r.startswith(batch["deck"] + ":") for r in refs), "packet refs")
    check(digest("".join(i + "\n" for i in refs).encode()) == batch["refs_sha256"], "ordered refs")
    rows = [parse(s) for s in readings.splitlines()]
    check(len(rows) == len(refs), "count")
    decisions = {}
    for inp, out in zip(data["cards"], rows, strict=True):
        ref = inp["ref"]
        check(type(out) is dict and out.get("ref") == ref, "order or ref")
        check(inp["card"]["name"] == picks[ref]["name"], "name")
        decisions[ref] = classify(out, inp["card"], picks[ref]["h_working"])
    return decisions


def audit(zpath, mpath, vm_path, ppath, rpath, receipt):
    _, picks = selection(zpath, mpath)
    m_bytes = vm_path.read_bytes()
    check(digest(m_bytes) == V2_SHA, "v2 manifest")
    packet = ppath.read_bytes()
    found = [b for b in parse(m_bytes)["batches"] if b["input_sha256"] == digest(packet)]
    check(len(found) == 1, "packet not registered")
    batch = found[0]
    decisions = review(batch, picks, packet, rpath.read_bytes(), receipt)
    status = list(decisions.values())
    print(
        json.dumps(
            {
                "batch": batch["batch"],
                "count": len(status),
                "agree": status.count("agree"),
                "individual_review": status.count("open"),
                "invalid_quote": status.count("quote_fail"),
                "qualification": "NOT_RUN",
                "blindness": "UNKNOWN",
                "semantic_review": "NOT_RUN",
            }
        )
    )
    return decisions


if __name__ == "__main__":
    audit(*map(Path, sys.argv[1:6]), sys.argv[6])
