#!/usr/bin/env python3
"""Blind arbitration (Schiedslauf) tooling for Chulane Rating v4 Final.

Refs #2108. Procedure fixed in Plan v4 section 6.3 and Plan-Nachtrag 4 section 3:
every card with ``spannweite_pre >= 15`` (plus the documented extension cards from the
80-claim audit) goes, anonymised (ratings 1, 2, 3 without rater identity), in groups of at
most 10 to a fresh blind instance. The instance only checks, per rating, whether an
objective error exists (text misread, rule error against card text / shown ruling,
criterion applied against the guide wording) and must quote verbatim. A panel value changes
only for such a proven error; taste differences never change a value.

Sub-commands
------------
``prepare``   build the frozen arbitration inputs + manifest (new files only).
``stage``     copy one group into an opaque isolated directory and write the exact prompt.
``validate``  strict schema + verbatim-quote validation of the arbiter outputs.
``decide``    deterministic decision proposal per card (needs ``validate`` to pass) and, once
              the lead confirmations are present, the adjudications file for
              ``rating_v4_final_eval.py --adjudications``.

Pure standard library, deterministic, neutral (no model, vendor or personal names).
Frozen inputs/outputs are only read, never written.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import re
import secrets
import shutil
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

SCHEMA_MANIFEST = "rating-v4-arbitration-manifest-1"
SCHEMA_OUTPUT = "rating-v4-arbitration-output-1"
SCHEMA_DECISIONS = "rating-v4-arbitration-decisions-1"
SEED = 20261209
GROUP_MAX = 10
SPAN_THRESHOLD = 15.0
EXTENSION_CARDS: tuple[str, ...] = ("Refute", "Spirit Mantle")
PANEL_RATERS: tuple[str, ...] = ("R1", "R2", "R3")
SCORE_KEYS: tuple[str, ...] = ("K1", "K2", "K3", "K4", "K5", "N_risk", "G_hol")
CRITERIA: tuple[str, ...] = ("K1", "K2", "K3", "K4", "K5", "N_risk", "G_hol")
ERROR_TYPES: tuple[str, ...] = ("none", "text_misread", "rule_error", "criterion_misapplied")
SOURCES: tuple[str, ...] = ("card_text", "ruling_shown", "guide")
DISPUTE_KINDS: tuple[str, ...] = ("taste", "objective_error", "mixed")

DEFAULT_BASE = Path("data/research/chulane_rubric_v4_20261204/final")
GUIDE_NAME = "GUIDE_v4_final.md"
SCHEMA_NAME = "arbitration_schema_v4_final.json"
INSTRUCTIONS_NAME = "arbiter_instructions_v4_final.md"


# --------------------------------------------------------------------------- helpers
def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    return sha256_bytes(path.read_bytes())


def dumps(obj: object) -> str:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def dumps_pretty(obj: object) -> str:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, indent=1) + "\n"


def norm_quote(s: str) -> str:
    """Same normalisation as the frozen evaluator's verbatim-quote check."""
    s = (
        s.replace("\u2014", "-")
        .replace("\u2013", "-")
        .replace("\u2019", "'")
        .replace("\u2018", "'")
    )
    s = s.replace("\u201c", '"').replace("\u201d", '"')
    return re.sub(r"\s+", " ", s).strip().casefold()


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            out.append(json.loads(line))
    return out


def paths(base: Path) -> dict[str, Path]:
    full = base / "fullrun"
    return {
        "manifest": full / "fullrun_inputs" / "manifest_fullrun.json",
        "inputs": full / "fullrun_inputs",
        "raterdir": full / "fullrun_run" / "raterdir",
        "result": full / "fullrun_run" / "auswertung" / "result_fullrun.json",
        "guide": base / GUIDE_NAME,
        "arb": full / "fullrun_arbitration",
    }


# --------------------------------------------------------------------------- prepare
def select_cards(
    result: Mapping[str, Any], manifest: Mapping[str, Any]
) -> list[tuple[str, str, str]]:
    """Return [(oracle_id, card, selection)] for span>=15 cards plus the extension cards."""
    chosen: dict[str, str] = {}
    for oid, rec in result["cards"].items():
        if float(rec["spannweite_pre"]) >= SPAN_THRESHOLD - 1e-9:
            chosen[oid] = f"spannweite_pre>={int(SPAN_THRESHOLD)}"
    if sorted(chosen) != sorted(result["disputed_oracle_ids"]):
        raise SystemExit("disputed set mismatch between cards and disputed_oracle_ids")
    for name in EXTENSION_CARDS:
        hits = [oid for oid, info in manifest["karten"].items() if info["card"] == name]
        if len(hits) != 1:
            raise SystemExit(f"extension card {name!r}: expected exactly 1 hit, got {len(hits)}")
        chosen.setdefault(hits[0], "claim_audit_extension")
    return [(oid, result["cards"][oid]["card"], sel) for oid, sel in chosen.items()]


def split_groups(oids: Sequence[str], rng: random.Random) -> list[list[str]]:
    order = list(oids)
    rng.shuffle(order)
    n_groups = -(-len(order) // GROUP_MAX)
    base, extra = divmod(len(order), n_groups)
    groups: list[list[str]] = []
    pos = 0
    for g in range(n_groups):
        size = base + (1 if g < extra else 0)
        groups.append(order[pos : pos + size])
        pos += size
    return groups


def card_block_of(manifest: Mapping[str, Any], inputs_dir: Path, oid: str) -> str:
    blocks: set[str] = set()
    for rater in PANEL_RATERS:
        for ch in manifest["chargen_je_rater"][rater]:
            if oid in ch["reihenfolge"]:
                for obj in read_jsonl(inputs_dir / ch["eingabe"]):
                    if obj["oracle_id"] == oid:
                        blocks.add(str(obj["card_block"]))
    if len(blocks) != 1:
        raise SystemExit(f"card_block for {oid} not unique across raters ({len(blocks)})")
    return blocks.pop()


def load_ratings(
    manifest: Mapping[str, Any], raterdir: Path
) -> dict[tuple[str, str], dict[str, Any]]:
    data: dict[tuple[str, str], dict[str, Any]] = {}
    for rater in PANEL_RATERS:
        for ch in manifest["chargen_je_rater"][rater]:
            fname = f"output_{manifest['phase']}_{rater}_{ch['k']}.jsonl"
            for obj in read_jsonl(raterdir / fname):
                data[(rater, obj["oracle_id"])] = obj
    return data


def cmd_prepare(args: argparse.Namespace) -> int:
    p = paths(args.base)
    out_dir: Path = args.out or p["arb"] / "arbitration_inputs"
    if out_dir.exists() and any(out_dir.iterdir()):
        raise SystemExit(
            f"refusing to write into non-empty {out_dir} (frozen files are never rewritten)"
        )
    manifest = json.loads(p["manifest"].read_text(encoding="utf-8"))
    result = json.loads(p["result"].read_text(encoding="utf-8"))
    ratings = load_ratings(manifest, p["raterdir"])
    selected = select_cards(result, manifest)
    rng = random.Random(SEED)
    groups = split_groups(sorted(oid for oid, _, _ in selected), rng)
    meta = {oid: (card, sel) for oid, card, sel in selected}

    out_dir.mkdir(parents=True, exist_ok=True)
    for name in (GUIDE_NAME,):
        shutil.copyfile(p["guide"], out_dir / name)
    manifest_out: dict[str, Any] = {
        "schema": SCHEMA_MANIFEST,
        "seed": SEED,
        "source_result_sha256": sha256_file(p["result"]),
        "source_manifest_sha256": sha256_file(p["manifest"]),
        "guide_sha256": sha256_file(p["guide"]),
        "group_max": GROUP_MAX,
        "groups": [],
        "cards": {},
    }
    for gi, group in enumerate(groups, start=1):
        lines: list[str] = []
        for seq, oid in enumerate(group, start=1):
            slots = list(PANEL_RATERS)
            rng.shuffle(slots)
            slot_to_rater = {str(i + 1): r for i, r in enumerate(slots)}
            rating_objs = []
            for i, rater in enumerate(slots, start=1):
                rec = ratings[(rater, oid)]
                rating_objs.append(
                    {
                        "rating": i,
                        "reason": rec["reason"],
                        "confidence": rec["confidence"],
                        "uncertainty": rec["uncertainty"],
                        "rule_claims": rec["rule_claims"],
                        "pattern_check": rec["pattern_check"],
                        "notes": rec["notes"],
                        "scores": rec["scores"],
                    }
                )
            lines.append(
                dumps(
                    {
                        "seq": seq,
                        "oracle_id": oid,
                        "card_block": card_block_of(manifest, p["inputs"], oid),
                        "ratings": rating_objs,
                    }
                )
            )
            card_rec = result["cards"][oid]
            manifest_out["cards"][oid] = {
                "card": meta[oid][0],
                "selection": meta[oid][1],
                "group": gi,
                "seq": seq,
                "slot_to_rater": slot_to_rater,
                "rater_G_ref_pre": card_rec["rater_G_ref"],
                "G_ref_pre": card_rec["G_ref_pre"],
                "H_pre": card_rec["H"],
                "spannweite_pre": card_rec["spannweite_pre"],
                "marke_pre": card_rec["marke_pre"],
            }
        fname = f"arbitration_input_G{gi}.jsonl"
        (out_dir / fname).write_text("\n".join(lines) + "\n", encoding="utf-8")
        manifest_out["groups"].append(
            {
                "group": gi,
                "file": fname,
                "n_cards": len(group),
                "oracle_ids": group,
                "sha256": sha256_file(out_dir / fname),
            }
        )
    (out_dir / "manifest_arbitration.json").write_text(dumps_pretty(manifest_out), encoding="utf-8")
    print(f"prepared {len(selected)} cards in {len(groups)} groups -> {out_dir}")
    return 0


# --------------------------------------------------------------------------- stage
def cmd_stage(args: argparse.Namespace) -> int:
    base: Path = args.base
    arb = paths(base)["arb"]
    inputs = arb / "arbitration_inputs"
    manifest = json.loads((inputs / "manifest_arbitration.json").read_text(encoding="utf-8"))
    group = next(g for g in manifest["groups"] if int(g["group"]) == args.group)
    if sha256_file(inputs / group["file"]) != group["sha256"]:
        raise SystemExit("frozen arbitration input hash mismatch")
    hexdir = args.root / secrets.token_hex(8)
    hexdir.mkdir(parents=True, exist_ok=False)
    shutil.copyfile(inputs / GUIDE_NAME, hexdir / GUIDE_NAME)
    shutil.copyfile(arb / SCHEMA_NAME, hexdir / SCHEMA_NAME)
    shutil.copyfile(inputs / group["file"], hexdir / "input.jsonl")
    tpl = (arb / INSTRUCTIONS_NAME).read_text(encoding="utf-8")
    prompt = tpl.replace("<RATER_DIR>", str(hexdir)).replace("<C>", str(group["n_cards"]))
    (hexdir / "prompt.txt").write_text(prompt, encoding="utf-8")
    print(
        dumps(
            {
                "group": args.group,
                "dir": str(hexdir),
                "n_cards": group["n_cards"],
                "prompt_sha256": sha256_bytes(prompt.encode("utf-8")),
                "input_sha256": group["sha256"],
            }
        )
    )
    return 0


# --------------------------------------------------------------------------- validate
def _is_str(v: object) -> bool:
    return isinstance(v, str)


def validate_record(obj: object, prefix: str) -> list[str]:
    errs: list[str] = []
    if not isinstance(obj, dict):
        return [f"{prefix}: not an object"]
    required = {"oracle_id", "verdicts", "dispute_kind", "summary"}
    if set(obj) != required:
        return [f"{prefix}: keys {sorted(obj)} != {sorted(required)}"]
    if not _is_str(obj["oracle_id"]):
        errs.append(f"{prefix}: oracle_id not a string")
    if obj["dispute_kind"] not in DISPUTE_KINDS:
        errs.append(f"{prefix}: invalid dispute_kind")
    if not _is_str(obj["summary"]) or not (1 <= len(obj["summary"]) <= 400):
        errs.append(f"{prefix}: invalid summary")
    verdicts = obj["verdicts"]
    if not isinstance(verdicts, list) or len(verdicts) != 3:
        return [*errs, f"{prefix}: verdicts must be a list of exactly 3"]
    vkeys = {
        "rating",
        "error_found",
        "error_type",
        "affects_criteria",
        "source",
        "source_quote",
        "rating_quote",
        "explanation",
    }
    for i, v in enumerate(verdicts, start=1):
        vp = f"{prefix}:verdict{i}"
        if not isinstance(v, dict) or set(v) != vkeys:
            errs.append(f"{vp}: bad keys")
            continue
        if v["rating"] != i or isinstance(v["rating"], bool):
            errs.append(f"{vp}: rating must be {i}")
        if not isinstance(v["error_found"], bool):
            errs.append(f"{vp}: error_found not bool")
            continue
        if v["error_type"] not in ERROR_TYPES:
            errs.append(f"{vp}: invalid error_type")
        ac = v["affects_criteria"]
        if (
            not isinstance(ac, list)
            or any(c not in CRITERIA for c in ac)
            or len(set(ac)) != len(ac)
        ):
            errs.append(f"{vp}: invalid affects_criteria")
        for key in ("source_quote", "rating_quote", "explanation"):
            if not _is_str(v[key]):
                errs.append(f"{vp}: {key} not a string")
        if v["source"] not in (*SOURCES, ""):
            errs.append(f"{vp}: invalid source")
        if len(str(v["explanation"])) > 500:
            errs.append(f"{vp}: explanation too long")
        if v["error_found"]:
            if v["error_type"] == "none":
                errs.append(f"{vp}: error_found with error_type none")
            if not v["source_quote"] or not v["rating_quote"] or v["source"] == "":
                errs.append(f"{vp}: error_found requires source, source_quote and rating_quote")
            if not v["explanation"]:
                errs.append(f"{vp}: error_found requires an explanation")
        else:
            if v["error_type"] != "none" or v["affects_criteria"]:
                errs.append(f"{vp}: no error but type/criteria set")
    return errs


def rating_text(rating: Mapping[str, Any]) -> str:
    parts = [str(rating["reason"]), str(rating["uncertainty"])]
    parts.extend(str(v) for v in rating["notes"].values())
    for rc in rating["rule_claims"]:
        parts.extend([str(rc["claim"]), str(rc["interaction"]), str(rc["quote"])])
    for pc in rating["pattern_check"]:
        parts.append(str(pc.get("why", "")))
    return "\n".join(parts)


def validate_outputs(
    inputs_dir: Path, outputs: Mapping[int, Path]
) -> tuple[dict[str, dict[str, Any]], list[str]]:
    """Schema + verbatim checks. Returns ({oracle_id: record+checks}, errors)."""
    manifest = json.loads((inputs_dir / "manifest_arbitration.json").read_text(encoding="utf-8"))
    guide_norm = norm_quote((inputs_dir / GUIDE_NAME).read_text(encoding="utf-8"))
    errors: list[str] = []
    records: dict[str, dict[str, Any]] = {}
    for group in manifest["groups"]:
        gi = int(group["group"])
        if gi not in outputs:
            errors.append(f"group {gi}: output missing")
            continue
        in_lines = read_jsonl(inputs_dir / group["file"])
        out_lines = read_jsonl(outputs[gi])
        if len(out_lines) != len(in_lines):
            errors.append(f"G{gi}: line count {len(out_lines)} != {len(in_lines)}")
        for pos, (inp, out) in enumerate(zip(in_lines, out_lines, strict=False)):
            prefix = f"G{gi}:{pos + 1}"
            errs = validate_record(out, prefix)
            if errs:
                errors.extend(errs)
                continue
            if out["oracle_id"] != inp["oracle_id"]:
                errors.append(f"{prefix}: oracle_id order mismatch")
                continue
            block_norm = norm_quote(inp["card_block"])
            checks: list[dict[str, Any]] = []
            for v, rating in zip(out["verdicts"], inp["ratings"], strict=True):
                chk = {"source_quote_verbatim": None, "rating_quote_verbatim": None}
                if v["error_found"]:
                    haystack = guide_norm if v["source"] == "guide" else block_norm
                    chk["source_quote_verbatim"] = norm_quote(v["source_quote"]) in haystack
                    chk["rating_quote_verbatim"] = norm_quote(v["rating_quote"]) in norm_quote(
                        rating_text(rating)
                    )
                checks.append(chk)
            records[out["oracle_id"]] = {"output": out, "checks": checks}
    return records, errors


def cmd_validate(args: argparse.Namespace) -> int:
    arb = paths(args.base)["arb"]
    inputs = arb / "arbitration_inputs"
    outs = {
        int(m.group(1)): f
        for f in (arb / "arbitration_run").glob("arbitration_output_G*.jsonl")
        if (m := re.search(r"_G(\d+)\.jsonl$", f.name))
    }
    records, errors = validate_outputs(inputs, outs)
    n_flag = sum(1 for r in records.values() for v in r["output"]["verdicts"] if v["error_found"])
    bad_quotes = [
        (oid, i + 1)
        for oid, r in records.items()
        for i, c in enumerate(r["checks"])
        if c["source_quote_verbatim"] is False or c["rating_quote_verbatim"] is False
    ]
    print(f"cards={len(records)} schema_errors={len(errors)} flagged_ratings={n_flag}")
    print(f"non_verbatim_quotes={bad_quotes}")
    for e in errors:
        print("ERR", e)
    return 1 if errors else 0


# --------------------------------------------------------------------------- decide
def propose(record: Mapping[str, Any]) -> dict[str, Any]:
    """Deterministic proposal for one card; the lead confirms or overrules in the decisions file."""
    out = record["output"]
    flagged: list[int] = []
    for i, (v, chk) in enumerate(zip(out["verdicts"], record["checks"], strict=True), start=1):
        if (
            v["error_found"]
            and v["affects_criteria"]
            and chk["source_quote_verbatim"]
            and chk["rating_quote_verbatim"]
        ):
            flagged.append(i)
    if len(flagged) == 1:
        return {"proposal": "drop", "slot": flagged[0], "flagged_slots": flagged}
    if len(flagged) == 0:
        return {"proposal": "keep", "slot": None, "flagged_slots": flagged}
    return {"proposal": "manual", "slot": None, "flagged_slots": flagged}


def cmd_decide(args: argparse.Namespace) -> int:
    arb = paths(args.base)["arb"]
    inputs = arb / "arbitration_inputs"
    run = arb / "arbitration_run"
    manifest = json.loads((inputs / "manifest_arbitration.json").read_text(encoding="utf-8"))
    outs = {
        int(m.group(1)): f
        for f in run.glob("arbitration_output_G*.jsonl")
        if (m := re.search(r"_G(\d+)\.jsonl$", f.name))
    }
    records, errors = validate_outputs(inputs, outs)
    if errors:
        for e in errors:
            print("ERR", e)
        return 1
    confirm_path = arb / "lead_confirmations.json"
    confirmations: dict[str, Any] = (
        json.loads(confirm_path.read_text(encoding="utf-8")) if confirm_path.is_file() else {}
    )
    cards: dict[str, Any] = {}
    adjudications: dict[str, Any] = {}
    for oid, info in manifest["cards"].items():
        rec = records[oid]
        prop = propose(rec)
        conf = confirmations.get(oid)
        final = conf["decision"] if conf else None
        slot = conf.get("slot") if conf else None
        cards[oid] = {
            "card": info["card"],
            "selection": info["selection"],
            "rater_G_ref_pre": info["rater_G_ref_pre"],
            "G_ref_pre": info["G_ref_pre"],
            "H_pre": info["H_pre"],
            "spannweite_pre": info["spannweite_pre"],
            "marke_pre": info["marke_pre"],
            "slot_to_rater": info["slot_to_rater"],
            "arbiter": rec["output"],
            "quote_checks": rec["checks"],
            "proposal": prop,
            "lead": conf,
        }
        if final == "drop":
            rater = info["slot_to_rater"][str(slot)]
            adjudications[oid] = {
                "drop_raters": [rater],
                "rationale": str(conf["rationale"]),
            }
    doc = {
        "schema": SCHEMA_DECISIONS,
        "seed": manifest["seed"],
        "n_cards": len(cards),
        "n_pending_lead_confirmation": sum(1 for c in cards.values() if c["lead"] is None),
        "cards": cards,
    }
    (arb / "arbitration_decisions_draft.json").write_text(dumps_pretty(doc), encoding="utf-8")
    if not doc["n_pending_lead_confirmation"]:
        (arb / "adjudications_fullrun.json").write_text(
            dumps_pretty(adjudications), encoding="utf-8"
        )
    counts: dict[str, int] = {}
    for c in cards.values():
        counts[c["proposal"]["proposal"]] = counts.get(c["proposal"]["proposal"], 0) + 1
    print(f"proposals={counts} pending_lead={doc['n_pending_lead_confirmation']}")
    return 0


# --------------------------------------------------------------------------- main
def main(argv: Sequence[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else "")
    ap.add_argument("--base", type=Path, default=DEFAULT_BASE)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sp = sub.add_parser("prepare")
    sp.add_argument("--out", type=Path, default=None)
    sp.set_defaults(func=cmd_prepare)
    ss = sub.add_parser("stage")
    ss.add_argument("--group", type=int, required=True)
    ss.add_argument("--root", type=Path, default=Path("/tmp/v4_final_arbitration"))
    ss.set_defaults(func=cmd_stage)
    sv = sub.add_parser("validate")
    sv.set_defaults(func=cmd_validate)
    sd = sub.add_parser("decide")
    sd.set_defaults(func=cmd_decide)
    args = ap.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    sys.exit(main())
