#!/usr/bin/env python3
"""The one-time defect scan of the anchor set (plan v4 section 5, Refs #2108).

One fresh instance reads the full guide (every anchor) and the card blocks of the 61 anchor cards and
flags a row only when one literal sentence of the guide and one literal sentence of the card block
contradict its value. This script does the two mechanical parts and decides nothing else:

``build``     writes a rater-style folder with an unguessable name (the guide WITHOUT strikes, the filled
              instructions, ``scan_input.jsonl`` with the anchor values and card blocks of every anchor
              card in oracle_id order) and prints the start prompt with the SHA-256 of every file.
``evaluate``  checks the instance's output: one line per card, each flagged row must be one of the
              card's rows (criterion and value as in ``anchors_v4.json``) and both quotes must stand
              literally in the card block and in the guide (whitespace runs counted as one space, at
              least ``MIN_QUOTE`` characters). Cards with a verified defect are ``flagged``; the first
              ``MAX_STRUCK_ANCHORS`` of them in oracle_id order are ``struck``, the rest are reported and
              stay. A deviation of a rater from an anchor value is never a defect. Cards without a valid
              line are reported as ``unscanned``: there is one attempt per card, no retry.

The strike rule (oracle_id order, at most three) is fixed here and in Nachtrag 1 before the scan runs.

Usage:
  python3 scripts/analysis/rating_v4_anchor_scan.py build --repo . --scan-root DIR
  python3 scripts/analysis/rating_v4_anchor_scan.py evaluate --scan-input FILE --guide FILE \\
      --output FILE --strikes-out FILE
"""

from __future__ import annotations

import argparse
import hashlib
import json
import secrets
import sys
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))

import rating_v4_eval as ev
import rating_v4_inputs as bi

SCHEMA_STRIKES = "rating-v4-anchor-strikes-1"
MIN_QUOTE = 12
MAX_NOTE = 250
V4_REL = bi.V4_REL
INSTRUCTIONS_REL = V4_REL / "anchor_scan_instructions_v4.md"
SCAN_GUIDE = "GUIDE_v4.md"
SCAN_INSTRUCTIONS = "scan_instructions.md"
SCAN_INPUT = "scan_input.jsonl"
SCAN_OUTPUT = "scan_output.jsonl"
PLACEHOLDER_DIR = "<SCAN_DIR>"
START_PROMPT = "Read <SCAN_DIR>/scan_instructions.md and follow it."
CRITERIA = tuple(ev.v3.LINE_ORDER[:6])  # E, F, T, R, K, N


def _norm(text: str) -> str:
    return " ".join(text.split())


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def scan_input_lines(anchors: Mapping[str, Any], blocks: Mapping[str, str]) -> list[dict[str, Any]]:
    """One record per anchor card, in oracle_id order, with the anchor values and the card block."""
    rows = []
    for name, entry in anchors["rows"].items():
        oid = entry["oracle_id"]
        if oid not in blocks:
            raise ValueError(f"anchor {name}: no card block")
        rows.append(
            {
                "oracle_id": oid,
                "card": name,
                "kind": entry["kind"],
                "rows": {c: entry["rows"][c] for c in CRITERIA if c in entry["rows"]},
                "card_block": blocks[oid],
            }
        )
    rows.sort(key=lambda r: r["oracle_id"])
    if not rows:
        raise ValueError("the anchor set is empty")
    return [{"seq": i, **r} for i, r in enumerate(rows, 1)]


def _lines_text(records: Sequence[Mapping[str, Any]]) -> str:
    return "\n".join(json.dumps(r, ensure_ascii=False, sort_keys=True) for r in records) + "\n"


# ---------------------------------------------------------------- evaluate


def _check_defect(
    defect: object, record: Mapping[str, Any], guide_norm: str, block_norm: str
) -> tuple[dict[str, Any] | None, str | None]:
    if not isinstance(defect, dict):
        return None, "defect is not an object"
    crit, value = defect.get("criterion"), defect.get("value")
    if (
        not isinstance(crit, str)
        or crit not in record["rows"]
        or type(value) is not int
        or value != record["rows"][crit]
    ):
        return None, f"criterion/value {crit!r}/{value!r} is no row of this card"
    note = defect.get("contradiction")
    if not isinstance(note, str) or not note.strip() or len(note) > MAX_NOTE:
        return None, f"contradiction text missing or longer than {MAX_NOTE} characters"
    for key, haystack, label in (
        ("card_quote", block_norm, "the card block"),
        ("guide_quote", guide_norm, "the guide"),
    ):
        quote = defect.get(key)
        if not isinstance(quote, str) or len(_norm(quote)) < MIN_QUOTE:
            return None, f"{key} missing or shorter than {MIN_QUOTE} characters"
        if _norm(quote) not in haystack:
            return None, f"{key} is not literal text of {label}"
    return {
        "criterion": crit,
        "value": value,
        "card_quote": defect["card_quote"],
        "guide_quote": defect["guide_quote"],
        "contradiction": note,
    }, None


def evaluate(
    records: Sequence[Mapping[str, Any]], guide_text: str, output_text: str
) -> dict[str, Any]:
    """Pure check of one scan output against its input records and guide."""
    by_id = {r["oracle_id"]: r for r in records}
    guide_norm = _norm(guide_text)
    parsed: dict[str, list[dict[str, Any]]] = {}
    bad_lines: list[str] = []
    for n, line in enumerate(output_text.splitlines(), 1):
        if not line.strip():
            bad_lines.append(f"line {n}: blank line")
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError:
            bad_lines.append(f"line {n}: not JSON")
            continue
        oid = obj.get("oracle_id") if isinstance(obj, dict) else None
        if not isinstance(oid, str) or oid not in by_id:
            bad_lines.append(f"line {n}: unknown oracle_id")
            continue
        parsed.setdefault(oid, []).append(obj)
    flagged: list[dict[str, Any]] = []
    rejected: list[dict[str, Any]] = []
    unscanned: list[str] = []
    ok_cards: list[str] = []
    for oid in sorted(by_id):
        rec = by_id[oid]
        objs = parsed.get(oid, [])
        if len(objs) != 1:
            unscanned.append(rec["card"])
            if objs:
                bad_lines.append(f"{rec['card']}: {len(objs)} lines for one card")
            continue
        obj = objs[0]
        verdict, defects = obj.get("verdict"), obj.get("defects")
        if verdict == "ok" and defects is None:
            ok_cards.append(rec["card"])
            continue
        if verdict != "defect" or not isinstance(defects, list) or not defects:
            unscanned.append(rec["card"])
            bad_lines.append(f"{rec['card']}: verdict/defects do not match the format")
            continue
        block_norm = _norm(rec["card_block"])
        good = []
        for d in defects:
            checked, why = _check_defect(d, rec, guide_norm, block_norm)
            if checked is None:
                rejected.append({"card": rec["card"], "oracle_id": oid, "reason": why})
            else:
                good.append(checked)
        if good:
            flagged.append({"card": rec["card"], "oracle_id": oid, "defects": good})
    struck = [f["card"] for f in flagged[: ev.MAX_STRUCK_ANCHORS]]
    return {
        "n_cards": len(records),
        "n_ok": len(ok_cards),
        "flagged": flagged,
        "struck": struck,
        "reported_not_struck": [f["card"] for f in flagged[ev.MAX_STRUCK_ANCHORS :]],
        "rejected_defects": rejected,
        "unscanned": sorted(unscanned),
        "bad_lines": bad_lines,
    }


def strikes_file(result: Mapping[str, Any], hashes: Mapping[str, str]) -> str:
    """The committed record; ``struck`` is what ``build_guide_v4`` and the inputs builder read."""
    doc = {
        "schema": SCHEMA_STRIKES,
        "rule": "valid flagged cards in oracle_id order, at most "
        f"{ev.MAX_STRUCK_ANCHORS} struck, the rest reported and kept (plan v4 section 5)",
        "sha256": dict(sorted(hashes.items())),
        **{k: result[k] for k in sorted(result)},
    }
    return json.dumps(doc, sort_keys=True, ensure_ascii=False, indent=1) + "\n"


# ---------------------------------------------------------------- build


def _new_folder(root: Path, token_hex: Callable[[int], str]) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    for _ in range(10):
        folder = root / token_hex(8)
        if not folder.exists():
            folder.mkdir()
            return folder.resolve()
    raise RuntimeError("no free folder name")


def build(
    *,
    repo: Path,
    scan_root: Path,
    cards: bi.CardData | None = None,
    guide_renderer: Callable[..., str] | None = None,
    anchors: Mapping[str, Any] | None = None,
    instructions: Path | None = None,
    token_hex: Callable[[int], str] = secrets.token_hex,
) -> dict[str, Any]:
    if (repo / V4_REL / "anchor_strikes_v4.json").exists():
        raise ValueError("a strike file exists: the scan runs once, before any strike")
    cards = cards or bi.load_card_data(repo)
    render = guide_renderer or bi.load_guide_kit(repo).render
    anchors = anchors or json.loads((repo / bi.ANCHORS_REL).read_text(encoding="utf-8"))
    template = (instructions or repo / INSTRUCTIONS_REL).read_text(encoding="utf-8")
    if PLACEHOLDER_DIR not in template:
        raise ValueError(f"instructions template has no {PLACEHOLDER_DIR} placeholder")
    records = scan_input_lines(anchors, cards.blocks)
    guide = render((), ())  # every anchor, no strike: the file does not exist yet
    folder = _new_folder(scan_root, token_hex)
    text = template.replace(PLACEHOLDER_DIR, str(folder)).replace("<C>", str(len(records)))
    files = {
        SCAN_GUIDE: guide,
        SCAN_INSTRUCTIONS: text,
        SCAN_INPUT: _lines_text(records),
    }
    for name, content in files.items():
        (folder / name).write_bytes(content.encode("utf-8"))
    prompt = START_PROMPT.replace(PLACEHOLDER_DIR, str(folder))
    return {
        "folder": str(folder),
        "start_prompt": prompt,
        "start_prompt_sha256": sha256_bytes(prompt.encode("utf-8")),
        "n_cards": len(records),
        "sha256": {n: sha256_bytes(c.encode("utf-8")) for n, c in sorted(files.items())},
        "template_sha256": sha256_bytes(template.encode("utf-8")),
    }


def main(argv: Sequence[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build")
    b.add_argument("--repo", type=Path, default=Path("."))
    b.add_argument("--scan-root", type=Path, required=True)
    e = sub.add_parser("evaluate")
    e.add_argument("--scan-input", type=Path, required=True)
    e.add_argument("--guide", type=Path, required=True)
    e.add_argument("--output", type=Path, required=True)
    e.add_argument("--strikes-out", type=Path, required=True)
    args = ap.parse_args(list(argv) if argv is not None else None)
    if args.cmd == "build":
        out = build(repo=args.repo.resolve(), scan_root=args.scan_root)
        print(json.dumps(out, indent=1, sort_keys=True))
        return 0
    records = [
        json.loads(line)
        for line in args.scan_input.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    guide_bytes = args.guide.read_bytes()
    out_bytes = args.output.read_bytes()
    result = evaluate(records, guide_bytes.decode("utf-8"), out_bytes.decode("utf-8"))
    hashes = {
        "scan_input": sha256_bytes(args.scan_input.read_bytes()),
        "guide": sha256_bytes(guide_bytes),
        "output": sha256_bytes(out_bytes),
    }
    args.strikes_out.write_bytes(strikes_file(result, hashes).encode("utf-8"))
    print(
        f"cards {result['n_cards']}, ok {result['n_ok']}, flagged {len(result['flagged'])}, "
        f"struck {result['struck']}, unscanned {len(result['unscanned'])}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
