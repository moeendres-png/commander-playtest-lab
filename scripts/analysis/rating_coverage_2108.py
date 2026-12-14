"""Research inventory only, Refs #2108. No ballots, private output, or production."""

from __future__ import annotations

import gzip
import hashlib
import io
import json
import sys
import zipfile
from collections import Counter
from pathlib import Path

PINS = (
    "b1f5c36c5f30e7c6c1b15b73e456e532edd26c2c967d99ba977352d7a74b5499",
    "10d35c07c8e1f9ab9155769a1f40db0e20e8e6c8eef0dfd813d4355aaf78ca5b",
    "0ed2c297d2cfcc94d9695e35690d5bbc582600cdc614b3d557ebc6707e114609",
    "e859b6af5e03d46539f0635d718cfdc6716ce03c8cef7f7d32454de8f36c680d",
    "715cb3c5208870e0a6010a8ce1541b0103dce2ca712ec5e1f47f68b94a42fe53",
)
JOIN = "d58a00ea41dda214ba56c2e0ec6230ae1fffc46dbaa022a9ba8f6df4c5e0069a"
VERSION = "rc2+option-a-partial-v2:6p-b3"
LEADS = {
    "tam": "c92c7744-0c92-4a36-9ada-4ffca812009e",
    "chulane": "ebf7ce9b-9e5e-4557-9e28-76556997f0ee",
}


def require(ok):
    if not ok:
        raise ValueError("STOP: source or provenance mismatch")


def digest(data):
    return hashlib.sha256(data).hexdigest()


def index(lines):
    out = {}
    for line in lines:
        x = json.loads(line)
        key = (x["deck"], x["oracle_id"])
        require(key not in out and key[0] in LEADS and key[1] != LEADS[key[0]])
        out[key] = line
    return out


def eligibility(row, card, lead, paper):
    if not card:
        return "missing_source"
    if card["name"] != row["name"]:
        return "name_conflict"
    faces = card.get("card_faces", [card])
    if [f["name"] for f in faces] != row["faces"]:
        return "face_conflict"
    if card["legalities"].get("commander") != "legal":
        return "legality_check"
    if paper != "ja":
        return "paper_check"
    if not set(card["color_identity"]) <= set(lead["color_identity"]):
        return "colour_conflict"
    if not all(f.get("type_line") for f in faces):
        return "type_missing"
    if not all(isinstance(f.get("oracle_text"), str) for f in faces):
        return "no_rules_text"
    if not any((f.get("oracle_text") or "").strip() for f in faces):
        if not (
            card["layout"] == "normal"
            and "Creature" in card["type_line"]
            and card.get("oracle_text") == ""
            and card.get("power")
            and card.get("toughness")
            and card.get("mana_cost")
            and card.get("keywords") == []
        ):
            return "no_rules_text"
        return "vanilla"
    if "paper" not in card["games"]:
        return "paper_via_supplement"
    return "matched"


def route(row, source):
    if row.get("status") == "HOLD":
        require(row["h_working"] is None and row["review"] == "single")
        return "hold"
    require(row.get("status", "RESOLVED") == "RESOLVED" and row["review"] in ("single", "reviewed"))
    n = row["h_working"]
    if n is None:
        return "missing"
    require(type(n) is int and n in range(0, 101, 5))
    if source not in ("matched", "vanilla", "paper_via_supplement"):
        return "check_facts"
    if not all(isinstance(row.get(k), str) and row[k].strip() for k in ("role", "reason")):
        return "check_support"
    return "retain_reviewed" if row["review"] == "reviewed" else "retain_single"


def paper_source(card, paper):
    if card and "paper" in card.get("games", []):
        return "oracle"
    return "supplement_only" if paper == "ja" else "unknown"


def ledger(paths):
    verified = []
    for path, pin in zip(paths, PINS, strict=True):
        raw = path.read_bytes()
        require(digest(raw) == pin)
        verified.append(raw)
    root, prior, delta, facts, supplement = verified
    paper = {}
    snapshot = json.loads(supplement)
    for d in LEADS:
        for record in snapshot[d]:
            k = (d, record["oracle_id"])
            require(k not in paper)
            paper[k] = record["paper_printing"]
    with zipfile.ZipFile(io.BytesIO(root)) as z:
        base = {}
        for deck in LEADS:
            src = index(z.read(deck + ".jsonl").splitlines(keepends=True))
            require(all(k[0] == deck for k in src))
            base.update(src)
    original, changed = (index(p.splitlines(keepends=True)) for p in (prior, delta))
    require(changed.keys() <= original.keys() <= base.keys())
    overlay = original | changed
    require(digest(b"".join(overlay.values())) == JOIN)
    ids = {key[1] for key in base}
    targets = ids | set(LEADS.values())
    require(len(ids) == 6687 and len(base) == 7309)
    found = {}
    with gzip.open(io.BytesIO(facts)) as f:
        for line in f:
            record = json.loads(line)
            oid = record.get("oracle_id")
            if oid in targets:
                require(oid not in found)
                found[oid] = record
    entries = {}
    for key, raw in sorted(base.items()):
        deck, oid = key
        x = json.loads(raw)
        revision = "rc2"
        if key in overlay:
            replacement = json.loads(overlay[key])
            require(x["name"] == replacement["name"] and x["review"] == "single")
            x.update(replacement)
            revision = "v2" if key in changed else "v1"
        state = eligibility(x, found.get(oid), found[LEADS[deck]], paper.get(key))
        action = route(x, state)
        entries[deck, oid, VERSION] = (
            revision,
            "land" if x["land_lane"] else "nonland",
            x["review"],
            state,
            action,
            action == "retain_reviewed",
            paper_source(found.get(oid), paper.get(key)),
        )
    return entries


def report(entries):
    counts = Counter((k[0], *v[1:5]) for k, v in entries.items())
    data = json.dumps(list(entries.items()), separators=(",", ":")).encode()
    return {
        "version": VERSION,
        "input_sha256": PINS,
        "replay_sha256": JOIN,
        "ledger_digest": digest(data),
        "supplement_only": dict(
            Counter(k[0] for k, v in entries.items() if v[-1] == "supplement_only")
        ),
        "source": dict(Counter(v[0] for v in entries.values())),
        "counts": {"/".join(k): n for k, n in sorted(counts.items())},
    }


if __name__ == "__main__":
    print(json.dumps(report(ledger(list(map(Path, sys.argv[1:])))), indent=2))
