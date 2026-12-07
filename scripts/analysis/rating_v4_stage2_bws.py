#!/usr/bin/env python3
"""Stage-2 & Stage-3 deterministic tooling for Chulane Rating v4.1 (4-layer architecture).

Refs #2108. Implements:
- ``prepare-bws``: builds frozen role-internal PRePair Best-Worst-Scaling (4-card tuples)
  for the cut shortlist (G_ref >= 55 U G_hol >= 55 U active deck), WITHOUT leaking numeric
  scores into prompts (notes-only PRePair grounding, position-balanced slots 1..4).
- ``stage-bws``: copies one role bucket's BWS tuples into an isolated opaque directory.
- ``validate-bws``: strict schema, ordering, uniqueness, and reference-blindness check.
- ``fit-bws``: Bayesian MAP Bradley-Terry MLE (MM algorithm) + BWS score + bootstrap 95% CI
  + split-half reliability across passes.
- ``prepare-context``: builds frozen sub-package context add-on inputs for cards marked
  ``paket_abhaengig`` (e.g. Clue/Investigate/Artifact-Token package in chulane_current.txt).
- ``validate-context``: strict validation of context add-on outputs.
- ``prepare-owner-sheet``: builds the blind 36-card + 24-pair Owner mini-calibration sheet
  (Markdown + separate hidden key JSON; ~15-20 min human grounding).
- ``score-owner-sheet``: evaluates a filled Owner mini-calibration Markdown sheet against
  the hidden key JSON (plus optional Stage-2 BWS, context add-on, and archived v2.1 baselines)
  without modifying frozen datasets or ratings.

Pure Python standard library, deterministic, neutral (no model, vendor, or personal names).
"""

from __future__ import annotations

import argparse
import collections
import hashlib
import json
import math
import random
import re
import secrets
import statistics
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

SCHEMA_BWS_MANIFEST = "rating-v4-stage2-bws-manifest-1"
SCHEMA_BWS_OUTPUT = "rating-v4-stage2-bws-output-1"
SCHEMA_BWS_FIT = "rating-v4-stage2-bws-fit-1"
SCHEMA_CTX_MANIFEST = "rating-v4-stage2-context-manifest-1"
SCHEMA_CTX_OUTPUT = "rating-v4-stage2-context-output-1"
SCHEMA_OWNER_ANSWER = "rating-v4-stage3-owner-key-1"
SCHEMA_OWNER_SCORE = "rating-v4-stage3-owner-score-1"

BAND_ORDINAL: dict[str, int] = {"F": 0, "D": 1, "C": 2, "B": 3, "A": 4, "S": 5}
BAND_MIDPOINT: dict[str, float] = {
    "F": 12.0,
    "D": 35.0,
    "C": 52.0,
    "B": 67.0,
    "A": 82.0,
    "S": 95.0,
}
NOISE_GATE_POINTS = 10.0

SEED_BWS = 20261210
SEED_OWNER = 20261211
SHORTLIST_THRESHOLD = 55.0

# Consolidate fine-grained tagger roles into natural Commander deckbuilding slot buckets.
ROLE_BUCKET_MAP: dict[str, str] = {
    "removal": "removal",
    "bounce": "bounce_engine",
    "counterspell": "counterspell",
    "board_wipe": "board_wipe",
    "protection": "protection",
    "land_ramp": "land_ramp",
    "ramp": "land_ramp",
    "mana_dork": "mana_dork",
    "mana_rock": "mana_rock",
    "mana_fixing": "land_ramp",
    "card_advantage": "card_advantage",
    "card_draw": "card_advantage",
    "card_selection": "card_advantage",
    "cantrip": "card_advantage",
    "tutor": "card_advantage",
    "token_production": "payoff_token",
    "finisher": "payoff_token",
    "copy": "utility_flex",
    "hate": "utility_flex",
    "graveyard_hate": "utility_flex",
    "recursion": "utility_flex",
    "none": "utility_flex",
}

REF_LEAK_RE = re.compile(
    r"\bedhrec\b|\bplay ?rate\b|\bstaple\b|\bpopular|\btier ?list\b|"
    r"\bG_ref\b|\bG_hol\b|\bH_hol\b|\bH_ref\b|\bprevious rating\b|\bv2\.1\b",
    re.IGNORECASE,
)


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    return sha256_bytes(path.read_bytes())


def compact_json(obj: object) -> str:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def pretty_json(obj: object) -> str:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, indent=2) + "\n"


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    return [json.loads(ln) for ln in path.read_text(encoding="utf-8").splitlines() if ln.strip()]


def assign_bucket(row: Mapping[str, Any]) -> str:
    """Assign each card to its primary Commander deckbuilding slot bucket."""
    if row["art"] == "land":
        return "lands"
    roles = set(row.get("roles", []))
    mr = str(row.get("main_role", "none"))
    if "board_wipe" in roles or mr == "board_wipe":
        return "board_wipe"
    if row["card"] in {"Shrieking Drake", "Whitemane Lion", "Kor Skyfisher", "Fleetfoot Panther"}:
        return "bounce_engine"
    return ROLE_BUCKET_MAP.get(mr, "utility_flex")


def build_bws_tuples(
    ordered_oids: Sequence[str],
    *,
    reps_per_card: int = 4,
    seed: int = SEED_BWS,
    pass_id: int = 1,
) -> list[list[str]]:
    """Construct connected, position-balanced 4-card BWS tuples (or pairs if m < 4).

    Mixes close neighbors (high local cut-line precision) with medium/long-range bridges
    (guaranteed connected Bradley-Terry graph) and rotates positions 1..4 symmetrically.
    """
    m = len(ordered_oids)
    if m < 2:
        return []
    rng = random.Random(seed + 1009 * pass_id)
    if m < 4:
        pairs: list[list[str]] = []
        for i in range(m):
            for j in range(i + 1, m):
                pair = [ordered_oids[i], ordered_oids[j]]
                if pass_id % 2 == 0:
                    pair.reverse()
                pairs.append(pair)
        rng.shuffle(pairs)
        return pairs

    # Target ~reps_per_card appearances per card: n_tuples = ceil(m * reps / 4).
    # Build cyclic strided 4-tuples combining local neighbors (+1, +2) and bridge (+m//4 or +m//3).
    n_tuples = max(m, math.ceil(m * reps_per_card / 4))
    seen: set[frozenset[str]] = set()
    tuples: list[list[str]] = []
    bridge1 = max(3, m // 4)
    bridge2 = max(4, m // 2 - 1) if m >= 10 else max(3, m // 3)
    stride_patterns = [
        (0, 1, 2, bridge1),
        (0, 1, 3, bridge2),
        (0, 2, 4, bridge1 + 1),
        (0, 1, 2, 3),
    ]
    if pass_id % 2 == 0:
        stride_patterns = [
            (0, 1, 3, max(4, m // 3)),
            (0, 2, max(3, m // 4), max(5, (2 * m) // 3)),
            (0, 1, 2, bridge2),
        ]

    # Deterministic base rotation so pass 1 and pass 2 cover distinct tuple neighborhoods.
    pos_counts = {oid: [0, 0, 0, 0] for oid in ordered_oids}
    app_counts = {oid: 0 for oid in ordered_oids}

    for idx in range(n_tuples):
        pat = stride_patterns[(idx // m) % len(stride_patterns)]
        start = idx % m
        cand_idxs = []
        for step in pat:
            ci = (start + step) % m
            while ci in cand_idxs:
                ci = (ci + 1) % m
            cand_idxs.append(ci)
        key = frozenset(ordered_oids[i] for i in cand_idxs)
        if key in seen:
            # Pick least-sampled 4 distinct cards that form a fresh tuple
            for _ in range(50):
                least = sorted(ordered_oids, key=lambda o: (app_counts[o], rng.random()))[:4]
                k2 = frozenset(least)
                if k2 not in seen:
                    key = k2
                    break
        seen.add(key)
        members = sorted(key)
        # Choose a permutation of the 4 cards minimizing slot position imbalance
        best_perm = members[:]
        best_cost = 10**9
        perms = [
            [0, 1, 2, 3],
            [1, 2, 3, 0],
            [2, 3, 0, 1],
            [3, 0, 1, 2],
            [0, 2, 1, 3],
            [2, 0, 3, 1],
            [1, 3, 0, 2],
            [3, 1, 2, 0],
            [0, 3, 2, 1],
            [3, 2, 1, 0],
            [1, 0, 3, 2],
            [2, 1, 0, 3],
        ]
        rng.shuffle(perms)
        for p in perms:
            cost = sum(pos_counts[members[p[slot]]][slot] for slot in range(4))
            if cost < best_cost:
                best_cost = cost
                best_perm = [members[p[slot]] for slot in range(4)]
        for slot, oid in enumerate(best_perm):
            pos_counts[oid][slot] += 1
            app_counts[oid] += 1
        tuples.append(best_perm)

    rng.shuffle(tuples)
    return tuples


def bws_to_pairs(items: Sequence[str], best_oid: str, worst_oid: str) -> list[tuple[str, str]]:
    """Extract exact implied pairwise wins (winner, loser) from a BWS response."""
    if best_oid == worst_oid:
        return []
    wins: list[tuple[str, str]] = [(best_oid, worst_oid)]
    middles = [o for o in items if o != best_oid and o != worst_oid]
    for mid in middles:
        wins.append((best_oid, mid))
        wins.append((mid, worst_oid))
    return wins


def fit_bradley_terry(
    oids: Sequence[str],
    pair_wins: Sequence[tuple[str, str]],
    *,
    prior: float = 0.25,
    max_iter: int = 500,
    tol: float = 1e-10,
) -> dict[str, float]:
    """Fit Bayesian MAP Bradley-Terry log-strengths (zero-mean) via MM algorithm.

    Adding symmetric pseudo-count ``prior`` against a virtual anchor of strength 1.0
    ensures a unique, strictly concave finite MLE even when an item wins or loses every comparison.
    """
    ids = list(oids)
    idx = {o: i for i, o in enumerate(ids)}
    n = len(ids)
    if n == 0:
        return {}
    if n == 1:
        return {ids[0]: 0.0}

    wins = [0.0] * n
    n_ij: dict[tuple[int, int], float] = collections.defaultdict(float)
    for w, loser in pair_wins:
        if w not in idx or loser not in idx or w == loser:
            continue
        iw, il = idx[w], idx[loser]
        wins[iw] += 1.0
        a, b = (iw, il) if iw < il else (il, iw)
        n_ij[(a, b)] += 1.0

    # Precompute adjacency list for fast MM updates
    adj: list[list[tuple[int, float]]] = [[] for _ in range(n)]
    for (a, b), cnt in n_ij.items():
        adj[a].append((b, cnt))
        adj[b].append((a, cnt))

    pi = [1.0] * n
    for _ in range(max_iter):
        new_pi = [1.0] * n
        for i in range(n):
            denom = (2.0 * prior) / (pi[i] + 1.0)
            for j, cnt in adj[i]:
                denom += cnt / (pi[i] + pi[j])
            new_pi[i] = (wins[i] + prior) / denom if denom > 0 else 1.0
        # Normalize geometric mean to 1.0 (sum of log-strengths = 0)
        mean_log = sum(math.log(x) for x in new_pi) / n
        scale = math.exp(-mean_log)
        new_pi = [x * scale for x in new_pi]
        diff = max(abs(math.log(new_pi[i]) - math.log(pi[i])) for i in range(n))
        pi = new_pi
        if diff < tol:
            break

    return {ids[i]: round(math.log(pi[i]), 6) for i in range(n)}


def anchor_theta_to_scale(
    theta: Mapping[str, float], ref_scores: Mapping[str, float]
) -> dict[str, float]:
    """Linearly map zero-mean BT log-strengths onto the bucket's reference score mean/SD (clipped 0..100)."""
    ids = list(theta.keys())
    if not ids:
        return {}
    if len(ids) == 1:
        return {ids[0]: round(float(ref_scores[ids[0]]), 2)}
    ts = [float(theta[o]) for o in ids]
    rs = [float(ref_scores[o]) for o in ids]
    mt, mr = statistics.fmean(ts), statistics.fmean(rs)
    st = statistics.pstdev(ts)
    sr = statistics.pstdev(rs)
    if st < 1e-12 or sr < 1e-12:
        return {o: round(mr, 2) for o in ids}
    return {o: round(max(0.0, min(100.0, mr + (theta[o] - mt) * (sr / st))), 2) for o in ids}


def _load_oracle_texts(inputs_dir: Path) -> dict[str, str]:
    out: dict[str, str] = {}
    for fp in sorted(inputs_dir.glob("input_fullrun_R1_*.jsonl")):
        for obj in read_jsonl(fp):
            oid = str(obj["oracle_id"])
            lines = str(obj["card_block"]).splitlines()
            ot: list[str] = []
            in_ot = False
            for ln in lines:
                if ln.startswith("Oracle text:"):
                    in_ot = True
                    continue
                if in_ot:
                    if ln.startswith("  "):
                        ot.append(ln.strip())
                    else:
                        in_ot = False
            out[oid] = " / ".join(ot) if ot else "(vanilla — no oracle text)"
    return out


def _card_prereasoning(row: Mapping[str, Any], oracle_text: str) -> dict[str, Any]:
    """Compact PRePair card payload: facts + pointwise notes ONLY (no numeric scores!)."""
    notes = row.get("notes", {})
    clean_notes = {k: str(notes[k]) for k in ("K1", "K2", "K3", "K4", "K5", "N_risk") if k in notes}
    return {
        "oracle_id": row["oracle_id"],
        "card": row["card"],
        "mana_cost": row.get("mana_cost", ""),
        "mana_value": row["mana_value"],
        "type_line": row.get("type_line", ""),
        "art": row["art"],
        "game_changer": row.get("game_changer", False),
        "oracle_text": oracle_text,
        "pointwise_notes": clean_notes,
        "context_mode": row.get("context_mode", "standalone"),
    }


# --------------------------------------------------------------------------- prepare-bws
def cmd_prepare_bws(args: argparse.Namespace) -> int:
    rows = read_jsonl(args.dataset)
    by_oid = {str(r["oracle_id"]): r for r in rows}
    oracle_texts = _load_oracle_texts(args.inputs_dir)
    out_dir: Path = args.out
    out_dir.mkdir(parents=True, exist_ok=True)

    shortlist = [
        r
        for r in rows
        if float(r["G_ref"]) >= args.threshold
        or float(r["H_hol"]) >= args.threshold
        or bool(r["in_active_deck"])
    ]
    buckets: dict[str, list[dict[str, Any]]] = collections.defaultdict(list)
    for r in shortlist:
        buckets[assign_bucket(r)].append(r)

    manifest: dict[str, Any] = {
        "schema": SCHEMA_BWS_MANIFEST,
        "seed": SEED_BWS,
        "threshold": args.threshold,
        "reps_per_card": args.reps,
        "passes": args.passes,
        "dataset_sha256": sha256_file(args.dataset),
        "n_shortlist": len(shortlist),
        "buckets": {},
    }

    total_tuples = 0
    for bname in sorted(buckets.keys()):
        brows = sorted(
            buckets[bname],
            key=lambda r: (-float(r["H_hol"]), -float(r["G_ref"]), str(r["oracle_id"])),
        )
        ordered_oids = [str(r["oracle_id"]) for r in brows]
        pass_files: list[dict[str, Any]] = []
        for p in range(1, args.passes + 1):
            tlist = build_bws_tuples(
                ordered_oids,
                reps_per_card=args.reps,
                seed=SEED_BWS + sum(ord(ch) for ch in bname) * 17,
                pass_id=p,
            )
            lines: list[str] = []
            for ti, member_oids in enumerate(tlist, start=1):
                tid = f"{bname}_P{p}_{ti:03d}"
                options = [
                    {"slot": s, **_card_prereasoning(by_oid[oid], oracle_texts[oid])}
                    for s, oid in enumerate(member_oids, start=1)
                ]
                lines.append(
                    compact_json(
                        {
                            "tuple_id": tid,
                            "bucket": bname,
                            "pass": p,
                            "k": len(options),
                            "options": options,
                        }
                    )
                )
            fname = f"bws_input_{bname}_P{p}.jsonl"
            fpath = out_dir / "inputs" / fname
            fpath.parent.mkdir(parents=True, exist_ok=True)
            fpath.write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")
            total_tuples += len(lines)
            pass_files.append(
                {
                    "pass": p,
                    "file": fname,
                    "n_tuples": len(lines),
                    "sha256": sha256_file(fpath),
                }
            )
        manifest["buckets"][bname] = {
            "n_cards": len(ordered_oids),
            "oracle_ids": ordered_oids,
            "cards": [by_oid[o]["card"] for o in ordered_oids],
            "passes": pass_files,
        }

    # Write reusable blind rater instructions for BWS tuples
    instructions = (
        "# Stage-2 Slot BWS Instructions (PRePair Best-Worst Scaling — Chulane, Bracket 3)\n\n"
        "You compare Magic: The Gathering cards **within the same functional deck slot** (`<BUCKET>`) "
        "for a tuned 4-player **Bracket 3** Commander deck led by **Chulane, Teller of Tales** "
        "(`{2}{G}{W}{U}`, 2/4 Vigilance; whenever you cast a creature spell, draw a card, then you may "
        "put a land card from your hand onto the battlefield; `{3},{T}`: return target creature you control "
        "to its owner's hand).\n\n"
        "Each line in `<INPUT_FILE>` gives **k** cards (usually 4; sometimes 2) with Oracle text and short "
        "pointwise notes (no numeric scores). For each tuple:\n"
        "- Choose `best_oracle_id`: the **single strongest** card for this `<BUCKET>` slot in a tuned 4P "
        "Bracket-3 Chulane deck.\n"
        "- Choose `worst_oracle_id`: the **single weakest** card for this `<BUCKET>` slot (must differ "
        "from `best_oracle_id`).\n"
        "- Add `tie_top` (bool) if top two are practically interchangeable, `tie_bottom` (bool) if bottom "
        "two are practically interchangeable, and a crisp `why` (<= 220 chars, concrete MTG function only).\n"
        "- **Hard blindness rules:** Never mention popularity, play rates, EDHREC, prices, tier lists, or "
        "numeric rating values. Never use shell/web/grep or read files outside `<RATER_DIR>`.\n"
        "- Write exactly `<N>` compact JSONL lines to `<OUTPUT_FILE>` in exact `tuple_id` order:\n"
        '  `{"tuple_id":"...","best_oracle_id":"...","worst_oracle_id":"...","tie_top":false,"tie_bottom":false,"why":"..."}`\n'
    )
    (out_dir / "bws_instructions.md").write_text(instructions, encoding="utf-8")
    manifest["instructions_sha256"] = sha256_file(out_dir / "bws_instructions.md")
    manifest["total_tuples"] = total_tuples
    (out_dir / "manifest_bws.json").write_text(pretty_json(manifest), encoding="utf-8")
    print(
        f"prepared Stage-2 BWS: {len(shortlist)} cards across {len(buckets)} role buckets, "
        f"{total_tuples} tuples ({args.passes} passes) -> {out_dir}"
    )
    return 0


def cmd_stage_bws(args: argparse.Namespace) -> int:
    base: Path = args.bws_dir
    manifest = json.loads((base / "manifest_bws.json").read_text(encoding="utf-8"))
    binfo = manifest["buckets"][args.bucket]
    pinfo = next(p for p in binfo["passes"] if int(p["pass"]) == args.pass_id)
    src = base / "inputs" / pinfo["file"]
    if sha256_file(src) != pinfo["sha256"]:
        raise SystemExit("frozen BWS input hash mismatch")
    hexdir = args.root / f"{args.bucket}_P{args.pass_id}_{secrets.token_hex(4)}"
    hexdir.mkdir(parents=True, exist_ok=False)
    dst_in = hexdir / "input.jsonl"
    dst_out = hexdir / "output.jsonl"
    dst_in.write_bytes(src.read_bytes())
    tpl = (base / "bws_instructions.md").read_text(encoding="utf-8")
    prompt = (
        tpl.replace("<BUCKET>", args.bucket)
        .replace("<RATER_DIR>", str(hexdir))
        .replace("<INPUT_FILE>", str(dst_in))
        .replace("<OUTPUT_FILE>", str(dst_out))
        .replace("<N>", str(pinfo["n_tuples"]))
    )
    (hexdir / "prompt.txt").write_text(prompt, encoding="utf-8")
    print(
        compact_json(
            {
                "bucket": args.bucket,
                "pass": args.pass_id,
                "dir": str(hexdir),
                "n_tuples": pinfo["n_tuples"],
                "input_sha256": pinfo["sha256"],
                "prompt_sha256": sha256_bytes(prompt.encode("utf-8")),
            }
        )
    )
    return 0


def validate_bws_file(input_path: Path, output_path: Path) -> list[str]:
    in_rows = read_jsonl(input_path)
    out_rows = read_jsonl(output_path)
    errs: list[str] = []
    if len(out_rows) != len(in_rows):
        errs.append(f"line count {len(out_rows)} != {len(in_rows)}")
    req = {"tuple_id", "best_oracle_id", "worst_oracle_id", "tie_top", "tie_bottom", "why"}
    for i, (inp, out) in enumerate(zip(in_rows, out_rows, strict=False), start=1):
        p = f"line {i}"
        if not isinstance(out, dict) or set(out) != req:
            errs.append(f"{p}: bad keys")
            continue
        if out["tuple_id"] != inp["tuple_id"]:
            errs.append(f"{p}: tuple_id mismatch {out['tuple_id']!r} != {inp['tuple_id']!r}")
        valid_oids = {str(o["oracle_id"]) for o in inp["options"]}
        b, w = out["best_oracle_id"], out["worst_oracle_id"]
        if b not in valid_oids:
            errs.append(f"{p}: best_oracle_id not in tuple")
        if w not in valid_oids:
            errs.append(f"{p}: worst_oracle_id not in tuple")
        if b == w:
            errs.append(f"{p}: best_oracle_id == worst_oracle_id")
        if not isinstance(out["tie_top"], bool) or not isinstance(out["tie_bottom"], bool):
            errs.append(f"{p}: tie flags must be bool")
        why = out["why"]
        if not isinstance(why, str) or not (1 <= len(why) <= 260):
            errs.append(f"{p}: invalid why length")
        elif REF_LEAK_RE.search(why):
            errs.append(f"{p}: blindness/reference hit in why: {why!r}")
    return errs


def cmd_validate_bws(args: argparse.Namespace) -> int:
    errs = validate_bws_file(args.input, args.output)
    print(f"errors={len(errs)}")
    for e in errs[:25]:
        print("ERR", e)
    return 1 if errs else 0


def cmd_fit_bws(args: argparse.Namespace) -> int:
    base: Path = args.bws_dir
    manifest = json.loads((base / "manifest_bws.json").read_text(encoding="utf-8"))
    ds_rows = {str(r["oracle_id"]): r for r in read_jsonl(args.dataset)}
    runs_dir = base / "runs"
    rng = random.Random(SEED_BWS + 77)
    out_buckets: dict[str, Any] = {}

    for bname, binfo in sorted(manifest["buckets"].items()):
        oids = list(binfo["oracle_ids"])
        tuple_records: list[tuple[list[str], str, str, int]] = []
        passes_present: list[int] = []
        for pinfo in binfo["passes"]:
            p = int(pinfo["pass"])
            out_f = runs_dir / f"bws_output_{bname}_P{p}.jsonl"
            if not out_f.is_file():
                continue
            in_f = base / "inputs" / pinfo["file"]
            errs = validate_bws_file(in_f, out_f)
            if errs:
                raise SystemExit(f"{out_f.name} failed validation: {errs[:3]}")
            passes_present.append(p)
            for inp, out in zip(read_jsonl(in_f), read_jsonl(out_f), strict=True):
                items = [str(o["oracle_id"]) for o in inp["options"]]
                tuple_records.append(
                    (items, str(out["best_oracle_id"]), str(out["worst_oracle_id"]), p)
                )
        if not tuple_records:
            continue

        all_pairs = [pair for items, b, w, _ in tuple_records for pair in bws_to_pairs(items, b, w)]
        theta = fit_bradley_terry(oids, all_pairs, prior=args.prior)
        ref_hol = {o: float(ds_rows[o]["H_hol"]) for o in oids}
        anchored = anchor_theta_to_scale(theta, ref_hol)

        # Counting BWS score = (best - worst) / appearances
        best_c: collections.Counter[str] = collections.Counter()
        worst_c: collections.Counter[str] = collections.Counter()
        app_c: collections.Counter[str] = collections.Counter()
        for items, b, w, _ in tuple_records:
            for o in items:
                app_c[o] += 1
            best_c[b] += 1
            worst_c[w] += 1

        # Bootstrap 95% CI on anchored score over tuples
        boot_vals: dict[str, list[float]] = {o: [] for o in oids}
        n_rec = len(tuple_records)
        for _ in range(args.boot):
            sample = [tuple_records[rng.randrange(n_rec)] for _ in range(n_rec)]
            spairs = [pair for items, b, w, _ in sample for pair in bws_to_pairs(items, b, w)]
            bt = fit_bradley_terry(oids, spairs, prior=args.prior, max_iter=150, tol=1e-6)
            anc = anchor_theta_to_scale(bt, ref_hol)
            for o in oids:
                boot_vals[o].append(anc[o])

        cards_out = []
        for rank, o in enumerate(sorted(oids, key=lambda x: (-theta[x], -ref_hol[x], x)), start=1):
            bv = sorted(boot_vals[o])
            lo = bv[int(0.025 * len(bv))] if bv else anchored[o]
            hi = bv[min(len(bv) - 1, int(0.975 * len(bv)))] if bv else anchored[o]
            app = app_c[o]
            cards_out.append(
                {
                    "slot_rank": rank,
                    "oracle_id": o,
                    "card": ds_rows[o]["card"],
                    "in_active_deck": bool(ds_rows[o]["in_active_deck"]),
                    "H_hol": ref_hol[o],
                    "G_ref": float(ds_rows[o]["G_ref"]),
                    "bt_theta": theta[o],
                    "bt_anchored": anchored[o],
                    "bt_ci95": [round(lo, 2), round(hi, 2)],
                    "bws_count_score": round((best_c[o] - worst_c[o]) / app, 4) if app else 0.0,
                    "best": best_c[o],
                    "worst": worst_c[o],
                    "appearances": app,
                }
            )
        split_half: float | None = None
        if len(passes_present) >= 2 and len(oids) >= 3:
            p_a, p_b = passes_present[0], passes_present[1]
            pairs_a = [
                pr for it, b, w, pid in tuple_records if pid == p_a for pr in bws_to_pairs(it, b, w)
            ]
            pairs_b = [
                pr for it, b, w, pid in tuple_records if pid == p_b for pr in bws_to_pairs(it, b, w)
            ]
            th_a = fit_bradley_terry(oids, pairs_a, prior=args.prior)
            th_b = fit_bradley_terry(oids, pairs_b, prior=args.prior)
            split_half = round(_spearman([th_a[o] for o in oids], [th_b[o] for o in oids]), 4)

        out_buckets[bname] = {
            "n_cards": len(oids),
            "passes_present": passes_present,
            "n_tuples": len(tuple_records),
            "n_implied_pairs": len(all_pairs),
            "split_half_spearman": split_half,
            "cards": cards_out,
        }

    doc = {
        "schema": SCHEMA_BWS_FIT,
        "prior": args.prior,
        "bootstrap_draws": args.boot,
        "n_buckets_fitted": len(out_buckets),
        "buckets": out_buckets,
    }
    args.out.write_text(pretty_json(doc), encoding="utf-8")

    # Studio overlay map keyed by oracle_id (read by card_understanding_v4.py)
    cards_map: dict[str, dict[str, Any]] = {}
    for bname, bdoc in out_buckets.items():
        nb = int(bdoc["n_cards"])
        for c in bdoc["cards"]:
            cards_map[str(c["oracle_id"])] = {
                "bucket": bname,
                "card": c["card"],
                "rank": int(c["slot_rank"]),
                "n_bucket": nb,
                "anchored_score": round(float(c["bt_anchored"]), 2),
                "theta": round(float(c["bt_theta"]), 4),
                "bt_ci95": list(c["bt_ci95"]),
                "bws_count_score": float(c["bws_count_score"]),
                "passes_present": list(bdoc["passes_present"]),
                "split_half_spearman": bdoc["split_half_spearman"],
            }
    summary_path = base / "bws_fits_summary.json"
    summary_doc = {
        "schema": "rating-v4-stage2-bws-summary-1",
        "n_buckets_fitted": len(out_buckets),
        "n_cards": len(cards_map),
        "source_file": args.out.name,
        "source_sha256": sha256_file(args.out),
        "cards": cards_map,
    }
    summary_path.write_text(pretty_json(summary_doc), encoding="utf-8")
    print(
        f"fitted {len(out_buckets)} buckets ({len(cards_map)} cards) -> {args.out} + {summary_path.name}"
    )
    return 0


def _avg_ranks(vals: Sequence[float]) -> list[float]:
    n = len(vals)
    order = sorted(range(n), key=lambda i: vals[i])
    ranks = [0.0] * n
    i = 0
    while i < n:
        j = i
        while j + 1 < n and vals[order[j + 1]] == vals[order[i]]:
            j += 1
        avg = (i + j) / 2.0 + 1.0
        for k in range(i, j + 1):
            ranks[order[k]] = avg
        i = j + 1
    return ranks


def _spearman(xs: Sequence[float], ys: Sequence[float]) -> float:
    rx, ry = _avg_ranks(xs), _avg_ranks(ys)
    mx, my = statistics.fmean(rx), statistics.fmean(ry)
    num = sum((a - mx) * (b - my) for a, b in zip(rx, ry, strict=True))
    dx = math.sqrt(sum((a - mx) ** 2 for a in rx))
    dy = math.sqrt(sum((b - my) ** 2 for b in ry))
    return num / (dx * dy) if dx > 0 and dy > 0 else 0.0


# --------------------------------------------------------------------------- prepare-context
def cmd_prepare_context(args: argparse.Namespace) -> int:
    rows = read_jsonl(args.dataset)
    oracle_texts = _load_oracle_texts(args.inputs_dir)
    out_dir: Path = args.out
    out_dir.mkdir(parents=True, exist_ok=True)

    # All cards in active deck with subpackage tags + pool cards marked paket_abhaengig & relevant
    deck_subpkg = [
        r
        for r in rows
        if r["in_active_deck"] and [t for t in r["subpackage_tags"] if t != "board_wipe_class"]
    ]
    selected = sorted(
        {
            r["oracle_id"]: r
            for r in rows
            if (
                r["context_mode"] == "paket_abhaengig"
                and (r["in_active_deck"] or float(r["H_hol"]) >= 25.0)
            )
            or (r["in_active_deck"] and "clue_investigate" in r["subpackage_tags"])
        }.values(),
        key=lambda r: (not r["in_active_deck"], -float(r["H_hol"]), r["card"]),
    )

    lines: list[str] = []
    for seq, r in enumerate(selected, start=1):
        lines.append(
            compact_json(
                {
                    "seq": seq,
                    "oracle_id": r["oracle_id"],
                    "card": r["card"],
                    "mana_cost": r["mana_cost"],
                    "mana_value": r["mana_value"],
                    "type_line": r["type_line"],
                    "art": r["art"],
                    "subpackage_tags": r["subpackage_tags"],
                    "in_active_deck": r["in_active_deck"],
                    "oracle_text": oracle_texts[str(r["oracle_id"])],
                }
            )
        )
    in_path = out_dir / "context_addon_input.jsonl"
    in_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    clue_names = sorted(
        r["card"] for r in deck_subpkg if "clue_investigate" in r["subpackage_tags"]
    )
    art_tok_names = sorted(
        r["card"] for r in deck_subpkg if "artifact_tokens" in r["subpackage_tags"]
    )
    instr = (
        "# Sub-Package Context Add-On Instructions (Clue / Artifact-Token Chulane, Bracket 3)\n\n"
        "You evaluate **<N>** Magic: The Gathering cards **specifically under the assumption** that "
        "this 4-player Bracket-3 **Chulane, Teller of Tales** deck actively runs its **Clue / Artifact-Token "
        "sub-package** (currently ~15-18 dedicated slots in the 99: repeatable Clue/Food/Treasure generators "
        f"such as `{len(clue_names)}` Clue/Investigate cards plus `{len(art_tok_names)}` Food/Treasure generators, "
        "alongside Chulane's creature-cast engine).\n\n"
        "Rate the card's **conditional value WITH that active sub-package online** (this sits alongside, "
        "never replaces, the standalone Chulane rating):\n"
        "- `H_ctx`: integer multiple of 5 in `0..100` (bands: S 90-100, A 75-89, B 60-74, C 45-59, D 25-44, F 0-24).\n"
        "- `K3_ctx`: integer multiple of 5 in `-40..+40` (conditional synergy with Chulane + Clue/Token package).\n"
        "- `depends_on_package`: one of `core_enabler`, `strong_payoff`, `moderate_boost`, `minimal_change`.\n"
        "- `confidence`: `high`, `medium`, or `low`.\n"
        "- `reason_ctx`: 1-2 concise factual sentences (<= 280 chars) describing how it functions with the package.\n"
        "- **Hard blindness rules:** Never mention popularity, play rates, EDHREC, prices, tier lists, or prior scores. "
        "Read only files in `<RATER_DIR>` and write exactly `<N>` compact JSONL lines to `<OUTPUT_FILE>` in input order.\n"
    )
    (out_dir / "context_instructions.md").write_text(instr, encoding="utf-8")
    manifest = {
        "schema": SCHEMA_CTX_MANIFEST,
        "dataset_sha256": sha256_file(args.dataset),
        "n_cards": len(selected),
        "n_in_active_deck": sum(1 for r in selected if r["in_active_deck"]),
        "input_file": in_path.name,
        "input_sha256": sha256_file(in_path),
        "instructions_sha256": sha256_file(out_dir / "context_instructions.md"),
        "active_deck_clue_enablers": clue_names,
        "cards": [r["card"] for r in selected],
    }
    (out_dir / "manifest_context.json").write_text(pretty_json(manifest), encoding="utf-8")
    print(
        f"prepared context add-on: {len(selected)} cards ({manifest['n_in_active_deck']} in deck) -> {out_dir}"
    )
    return 0


def validate_context_file(input_path: Path, output_path: Path) -> list[str]:
    in_rows = read_jsonl(input_path)
    out_rows = read_jsonl(output_path)
    errs: list[str] = []
    if len(out_rows) != len(in_rows):
        errs.append(f"line count {len(out_rows)} != {len(in_rows)}")
    req = {"oracle_id", "H_ctx", "K3_ctx", "depends_on_package", "confidence", "reason_ctx"}
    dep_enum = {"core_enabler", "strong_payoff", "moderate_boost", "minimal_change"}
    conf_enum = {"high", "medium", "low"}
    for i, (inp, out) in enumerate(zip(in_rows, out_rows, strict=False), start=1):
        p = f"line {i}"
        if not isinstance(out, dict) or set(out) != req:
            errs.append(f"{p}: bad keys")
            continue
        if out["oracle_id"] != inp["oracle_id"]:
            errs.append(f"{p}: oracle_id mismatch")
        hc, kc = out["H_ctx"], out["K3_ctx"]
        if isinstance(hc, bool) or not isinstance(hc, int) or not (0 <= hc <= 100) or hc % 5 != 0:
            errs.append(f"{p}: invalid H_ctx={hc!r}")
        if isinstance(kc, bool) or not isinstance(kc, int) or not (-40 <= kc <= 40) or kc % 5 != 0:
            errs.append(f"{p}: invalid K3_ctx={kc!r}")
        if out["depends_on_package"] not in dep_enum:
            errs.append(f"{p}: invalid depends_on_package")
        if out["confidence"] not in conf_enum:
            errs.append(f"{p}: invalid confidence")
        rc = out["reason_ctx"]
        if not isinstance(rc, str) or not (1 <= len(rc) <= 320):
            errs.append(f"{p}: invalid reason_ctx length")
        elif REF_LEAK_RE.search(rc):
            errs.append(f"{p}: reference leak in reason_ctx")
    return errs


def cmd_validate_context(args: argparse.Namespace) -> int:
    errs = validate_context_file(args.input, args.output)
    print(f"errors={len(errs)}")
    for e in errs[:25]:
        print("ERR", e)
    return 1 if errs else 0


def cmd_summarize_context(args: argparse.Namespace) -> int:
    ctx_dir: Path = args.ctx_dir
    in_path = ctx_dir / "context_addon_input.jsonl"
    runs_dir = ctx_dir / "runs"
    run_files = sorted(runs_dir.glob("context_output_P*.jsonl"))
    if not run_files:
        raise SystemExit(f"no context_output_P*.jsonl files in {runs_dir}")
    ds_rows = {str(r["oracle_id"]): r for r in read_jsonl(args.dataset)}
    in_rows = read_jsonl(in_path)
    per_oid: dict[str, list[dict[str, Any]]] = {str(r["oracle_id"]): [] for r in in_rows}
    sums: list[str] = [f"{sha256_file(in_path)}  context_addon_input.jsonl"]
    for rf in run_files:
        errs = validate_context_file(in_path, rf)
        if errs:
            raise SystemExit(f"{rf.name} failed validation: {errs[:5]}")
        sums.append(f"{sha256_file(rf)}  runs/{rf.name}")
        for rec in read_jsonl(rf):
            per_oid[str(rec["oracle_id"])].append(rec)
    (ctx_dir / "SHA256SUMS_context_runs").write_text("\n".join(sums) + "\n", encoding="utf-8")

    cards_map: dict[str, dict[str, Any]] = {}
    for inp in in_rows:
        oid = str(inp["oracle_id"])
        ds = ds_rows[oid]
        recs = per_oid[oid]
        h_vals = [int(r["H_ctx"]) for r in recs]
        k_vals = [int(r["K3_ctx"]) for r in recs]
        h_med = float(statistics.median(h_vals))
        k_med = float(statistics.median(k_vals))
        dep_counts = collections.Counter(str(r["depends_on_package"]) for r in recs)
        dep_top = sorted(dep_counts.items(), key=lambda kv: (-kv[1], kv[0]))[0][0]
        conf_counts = collections.Counter(str(r["confidence"]) for r in recs)
        conf_top = sorted(conf_counts.items(), key=lambda kv: (-kv[1], kv[0]))[0][0]
        h_std = float(ds["H_hol"])
        k_std = float(ds["scores"]["K3"])
        cards_map[oid] = {
            "oracle_id": oid,
            "card": ds["card"],
            "in_active_deck": bool(ds["in_active_deck"]),
            "subpackage_tags": list(ds["subpackage_tags"]),
            "H_hol_standalone": h_std,
            "G_ref_standalone": float(ds["G_ref"]),
            "K3_standalone": k_std,
            "H_ctx_median": h_med,
            "K3_ctx_median": k_med,
            "H_ctx_passes": h_vals,
            "K3_ctx_passes": k_vals,
            "H_ctx_span": max(h_vals) - min(h_vals),
            "delta_H_ctx_vs_standalone": round(h_med - h_std, 2),
            "delta_K3_ctx_vs_standalone": round(k_med - k_std, 2),
            "depends_on_package": dep_top,
            "confidence": conf_top,
            "n_passes": len(recs),
            "reasons": [str(r["reason_ctx"]) for r in recs],
        }
    out_doc = {
        "schema": "rating-v4-stage2-context-summary-1",
        "package": "Clue / Artifact-Token sub-package (chulane_current.txt, Bracket 3)",
        "note": "Conditional judgement WITH sub-package online; sits alongside, never replaces, standalone H_hol.",
        "n_cards": len(cards_map),
        "n_passes": len(run_files),
        "pass_files": [rf.name for rf in run_files],
        "cards": cards_map,
    }
    out_path = ctx_dir / "context_addon_summary.json"
    out_path.write_text(pretty_json(out_doc), encoding="utf-8")
    print(f"summarized {len(cards_map)} cards across {len(run_files)} passes -> {out_path}")
    return 0


# --------------------------------------------------------------------------- prepare-owner-sheet
def cmd_prepare_owner_sheet(args: argparse.Namespace) -> int:
    rows = read_jsonl(args.dataset)
    by_name = {str(r["card"]): r for r in rows}
    rng = random.Random(SEED_OWNER)

    picks: dict[str, tuple[str, dict[str, Any]]] = {}

    def add_pick(stratum: str, r: dict[str, Any]) -> bool:
        oid = str(r["oracle_id"])
        if oid in picks:
            return False
        picks[oid] = (stratum, r)
        return True

    # 1. 10 largest |G_hol - G_ref| divergences (tests formula choice directly!)
    for r in sorted(rows, key=lambda x: (-abs(float(x["konsistenz_delta"])), x["oracle_id"])):
        if sum(1 for s, _ in picks.values() if s == "formel_divergenz") >= 10:
            break
        if r["card"] in {
            "Farewell",
            "Fumigate",
            "Selvala, Explorer Returned",
            "Narset, Parter of Veils",
            "Preordain",
            "Tireless Provisioner",
            "Unsummon",
            "Winds of Rath",
            "Slash the Ranks",
            "Whitemane Lion",
            "Naturalize",
            "Kederekt Leviathan",
        }:
            add_pick("formel_divergenz", r)
    # Fill to 10 deterministically if fewer preferred cards matched
    for r in sorted(rows, key=lambda x: (-abs(float(x["konsistenz_delta"])), x["oracle_id"])):
        if sum(1 for s, _ in picks.values() if s == "formel_divergenz") >= 10:
            break
        add_pick("formel_divergenz", r)

    # 2. 6 active-deck Clue/Token sub-package cards
    for nm in [
        "Academy Manufactor",
        "Tangletrove Kelp",
        "Mechanized Production",
        "Adrix and Nev, Twincasters",
        "Tezzeret, Betrayer of Flesh",
        "Bennie Bracks, Zoologist",
    ]:
        if nm in by_name:
            add_pick("subpaket_deck", by_name[nm])

    # 3. 5 underplayed / cold-start gems
    for nm in [
        "Slip Out the Back",
        "Wash Away",
        "Teyo, Lightshield Expert",
        "Walking Atlas",
        "Pest Infestation",
    ]:
        if nm in by_name:
            add_pick("cold_start", by_name[nm])

    # 4. 5 sanity/trap controls across S/A/D/F
    for nm in [
        "Sol Ring",
        "Shrieking Drake",
        "Reliquary Tower",
        "Temple of the False God",
        "Storm Crow",
    ]:
        if nm in by_name:
            add_pick("kontrolle", by_name[nm])

    # 5. Fill up to 36 total with random cut-zone cards (ranks 45..180 by G_ref)
    ranked = sorted(rows, key=lambda x: (-float(x["G_ref"]), x["oracle_id"]))
    cut_pool = [r for r in ranked[44:180] if str(r["oracle_id"]) not in picks]
    rng.shuffle(cut_pool)
    for r in cut_pool:
        if len(picks) >= 36:
            break
        add_pick("cut_zone", r)

    card_list = list(picks.values())
    rng.shuffle(card_list)

    # Build 24 role-internal A-vs-B slot pairs (close in cut zone, randomized A/B order)
    shortlist = [
        r
        for r in rows
        if float(r["G_ref"]) >= 45.0 or float(r["H_hol"]) >= 45.0 or r["in_active_deck"]
    ]
    buckets: dict[str, list[dict[str, Any]]] = collections.defaultdict(list)
    for r in shortlist:
        buckets[assign_bucket(r)].append(r)

    target_buckets = [
        ("removal", 4),
        ("land_ramp", 4),
        ("card_advantage", 4),
        ("counterspell", 3),
        ("mana_dork", 2),
        ("mana_rock", 2),
        ("protection", 2),
        ("bounce_engine", 1),
        ("lands", 2),
    ]
    pair_rows: list[dict[str, Any]] = []
    for bname, count in target_buckets:
        brows = sorted(
            buckets.get(bname, []),
            key=lambda x: (-float(x["H_hol"]), -float(x["G_ref"]), x["oracle_id"]),
        )
        cands = []
        for i in range(len(brows) - 1):
            a, b = brows[i], brows[i + 1]
            if 0.0 <= abs(float(a["G_ref"]) - float(b["G_ref"])) <= 12.0:
                cands.append((a, b))
        rng.shuffle(cands)
        used: set[str] = set()
        picked = 0
        for a, b in cands:
            if a["oracle_id"] in used or b["oracle_id"] in used:
                continue
            if rng.random() < 0.5:
                a, b = b, a
            used.add(a["oracle_id"])
            used.add(b["oracle_id"])
            pair_rows.append({"bucket": bname, "a": a, "b": b})
            picked += 1
            if picked >= count:
                break
    rng.shuffle(pair_rows)

    md_lines = [
        "# Owner-Mini-Kalibrationsbogen - Chulane, Teller of Tales (Bracket 3, blind)",
        "",
        "- **Stand:** 2026-12-07 | `Refs #2108` | Zeitbedarf: ca. **15-20 Minuten**",
        f"- **Zweck (Schicht 3 - externe Erdung):** Kurzer blinder Abgleich deines echten MTG-Commander-Urteils gegen `G_hol`, `G_ref` und `G_nodbl` - **ohne** Vorab-Anzeige von Modellwerten (der Lösungsschlüssel liegt separat in `{args.out_key.name}`).",
        "- **Bänder:** `S` (90-100, Pflicht/Core), `A` (75-89, starker Stammplatz), `B` (60-74, guter Flex-Slot), `C` (45-59, Grenzfall/Cut-Linie), `D` (25-44, schwach/raus), `F` (0-24, unspielbar/Anti-Synergie).",
        "- *Hinweis:* Bei Sub-Paket-Karten (z. B. Clue/Token) kannst du gern zwei Bänder eintragen: z. B. `D / B (mit Clue-Paket)`.",
        "",
        f"## Teil 1 - {len(card_list)} Einzelkarten (Band `S/A/B/C/D/F` eintragen)",
        "",
        "| # | Karte | Kosten | Typ | Im akt. Deck | Dein Band (`S-F`) | Kurze Notiz (optional) |",
        "|---:|---|---|---|:---:|---|---|",
    ]
    key_cards = []
    for idx, (stratum, r) in enumerate(card_list, start=1):
        ind = "ja" if r["in_active_deck"] else "nein"
        md_lines.append(
            f"| {idx} | **{r['card']}** | `{r['mana_cost'] or 'Land'}` | {r['type_line']} | {ind} | | |"
        )
        key_cards.append(
            {
                "nr": idx,
                "oracle_id": r["oracle_id"],
                "card": r["card"],
                "stratum": stratum,
                "H_hol": r["H_hol"],
                "band_hol": r["band"],
                "G_ref": r["G_ref"],
                "H_ref": r["H_ref"],
                "G_nodbl": r["G_nodbl"],
                "N_risk": r["N_risk"],
                "K3": r["scores"]["K3"],
                "context_mode": r["context_mode"],
            }
        )

    md_lines.extend(
        [
            "",
            f"## Teil 2 — {len(pair_rows)} Rollen-Paarvergleiche (`A`, `B` oder `=` eintragen)",
            "",
            "Frage je Zeile: *„Welche Karte nimmst du für denselben Deck-Slot in einem getunten 4P-Bracket-3-Chulane-Deck eher rein?“*",
            "",
            "| # | Slot / Rolle | Karte A | Karte B | Wahl (`A` / `B` / `=`) |",
            "|---:|---|---|---|---:|",
        ]
    )
    key_pairs = []
    for idx, pr in enumerate(pair_rows, start=1):
        a, b = pr["a"], pr["b"]
        md_lines.append(
            f"| {idx} | `{pr['bucket']}` | **{a['card']}** (`{a['mana_cost'] or 'Land'}`) | **{b['card']}** (`{b['mana_cost'] or 'Land'}`) | |"
        )
        key_pairs.append(
            {
                "nr": idx,
                "bucket": pr["bucket"],
                "a_oracle_id": a["oracle_id"],
                "a_card": a["card"],
                "a_H_hol": a["H_hol"],
                "a_G_ref": a["G_ref"],
                "b_oracle_id": b["oracle_id"],
                "b_card": b["card"],
                "b_H_hol": b["H_hol"],
                "b_G_ref": b["G_ref"],
            }
        )

    args.out_md.parent.mkdir(parents=True, exist_ok=True)
    args.out_md.write_text("\n".join(md_lines) + "\n", encoding="utf-8")
    args.out_key.parent.mkdir(parents=True, exist_ok=True)
    key_doc = {
        "schema": SCHEMA_OWNER_ANSWER,
        "seed": SEED_OWNER,
        "dataset_sha256": sha256_file(args.dataset),
        "n_cards": len(key_cards),
        "n_pairs": len(key_pairs),
        "cards": key_cards,
        "pairs": key_pairs,
    }
    args.out_key.write_text(pretty_json(key_doc), encoding="utf-8")
    print(
        f"wrote blind owner sheet ({len(key_cards)} cards, {len(key_pairs)} pairs) -> {args.out_md}"
    )
    return 0


def _is_num(val: object) -> bool:
    return isinstance(val, int | float) and not isinstance(val, bool) and math.isfinite(float(val))


def score_to_band(val: float) -> str:
    eps = 1e-9
    if val >= 90.0 - eps:
        return "S"
    if val >= 75.0 - eps:
        return "A"
    if val >= 60.0 - eps:
        return "B"
    if val >= 45.0 - eps:
        return "C"
    if val >= 25.0 - eps:
        return "D"
    return "F"


_BAND_DUAL_RE = re.compile(
    r"^\s*([SABCDF])\s*(?:/\s*([SABCDF]))?(?:\s*\([^)]*\))?\s*$",
    re.IGNORECASE,
)


def parse_owner_sheet(
    md_text: str,
) -> tuple[dict[int, dict[str, Any]], dict[int, str], list[str]]:
    """Parse filled Markdown Owner mini-calibration sheet (fail-closed on bad cells)."""
    cards: dict[int, dict[str, Any]] = {}
    pairs: dict[int, str] = {}
    warnings: list[str] = []
    section: str | None = None
    for lineno, raw in enumerate(md_text.splitlines(), 1):
        line = raw.strip()
        if line.startswith("## Teil 1"):
            section = "cards"
            continue
        if line.startswith("## Teil 2"):
            section = "pairs"
            continue
        if section is None or not line.startswith("|") or not line.endswith("|"):
            continue
        cols = [c.strip() for c in line[1:-1].split("|")]
        if not cols or not cols[0].isdigit():
            continue
        nr = int(cols[0])
        if section == "cards":
            if len(cols) < 6:
                warnings.append(f"line {lineno}: Teil 1 row {nr} has fewer than 6 columns")
                continue
            card_name = cols[1].replace("**", "").strip()
            band_raw = cols[5].replace("`", "").replace("**", "").strip()
            note = cols[6].strip() if len(cols) >= 7 else ""
            if not band_raw:
                continue
            m = _BAND_DUAL_RE.match(band_raw)
            if not m:
                warnings.append(
                    f"line {lineno}: Teil 1 row {nr} ({card_name}) unrecognized band {band_raw!r}"
                )
                continue
            if nr in cards:
                warnings.append(f"line {lineno}: duplicate Teil 1 row {nr} ignored")
                continue
            b_main = m.group(1).upper()
            b_ctx = m.group(2).upper() if m.group(2) else None
            cards[nr] = {
                "nr": nr,
                "card": card_name,
                "band_standalone": b_main,
                "band_context": b_ctx,
                "note": note,
                "raw": band_raw,
            }
        elif section == "pairs":
            if len(cols) < 5:
                warnings.append(f"line {lineno}: Teil 2 row {nr} has fewer than 5 columns")
                continue
            choice_raw = cols[4].replace("`", "").replace("**", "").strip().upper()
            if not choice_raw:
                continue
            if choice_raw not in {"A", "B", "="}:
                warnings.append(
                    f"line {lineno}: Teil 2 row {nr} unrecognized choice {choice_raw!r}"
                )
                continue
            if nr in pairs:
                warnings.append(f"line {lineno}: duplicate Teil 2 row {nr} ignored")
                continue
            pairs[nr] = choice_raw
    return cards, pairs, warnings


def _load_v2_scores(v2_path: Path | None) -> dict[str, float]:
    if v2_path is None or not v2_path.is_file():
        return {}
    out: dict[str, float] = {}
    for row in read_jsonl(v2_path):
        oid = row.get("oracle_id")
        scores_obj = row.get("scores")
        val: object = scores_obj.get("H") if isinstance(scores_obj, Mapping) else None
        if isinstance(oid, str) and isinstance(val, int | float) and not isinstance(val, bool):
            fval = float(val)
            if math.isfinite(fval):
                out[oid] = fval
    return out


def _metric_card_stats(
    rows: Sequence[tuple[dict[str, Any], dict[str, Any], float]],
    *,
    owner_field: str = "band_standalone",
) -> dict[str, Any]:
    n = len(rows)
    if n == 0:
        return {
            "n": 0,
            "spearman_rho": None,
            "exact_band": 0,
            "within_1_band": 0,
            "mae_midpoint": None,
            "mean_signed_bias": None,
            "disagreements_ge_2_bands": [],
        }
    owner_ords = [float(BAND_ORDINAL[ans[owner_field]]) for _, ans, _ in rows]
    owner_mids = [BAND_MIDPOINT[ans[owner_field]] for _, ans, _ in rows]
    vals = [v for _, _, v in rows]
    exact = 0
    within1 = 0
    disagreements: list[dict[str, Any]] = []
    for krow, ans, v in rows:
        ob = ans[owner_field]
        mb = score_to_band(v)
        diff = BAND_ORDINAL[mb] - BAND_ORDINAL[ob]
        if diff == 0:
            exact += 1
        if abs(diff) <= 1:
            within1 += 1
        if abs(diff) >= 2:
            disagreements.append(
                {
                    "nr": krow["nr"],
                    "card": krow["card"],
                    "stratum": krow.get("stratum"),
                    "context_mode": krow.get("context_mode"),
                    "owner_band": ob,
                    "model_band": mb,
                    "model_value": round(v, 2),
                    "band_delta_model_minus_owner": diff,
                }
            )
    rho = round(_spearman(owner_ords, vals), 4) if n >= 3 else None
    mae = round(sum(abs(v - m) for v, m in zip(vals, owner_mids, strict=True)) / n, 2)
    bias = round(sum(v - m for v, m in zip(vals, owner_mids, strict=True)) / n, 2)
    disagreements.sort(key=lambda d: (-abs(d["band_delta_model_minus_owner"]), d["nr"]))
    return {
        "n": n,
        "spearman_rho": rho,
        "exact_band": exact,
        "exact_band_rate": round(exact / n, 4),
        "within_1_band": within1,
        "within_1_band_rate": round(within1 / n, 4),
        "mae_midpoint": mae,
        "mean_signed_bias": bias,
        "disagreements_ge_2_bands": disagreements,
    }


def _pair_agreement(
    entries: Sequence[tuple[dict[str, Any], str, float | None, float | None]],
    *,
    noise_gate: float = NOISE_GATE_POINTS,
) -> dict[str, Any]:
    decisive = 0
    non_tie = 0
    agree = 0
    model_ties = 0
    gate_n = 0
    gate_agree = 0
    flips: list[dict[str, Any]] = []
    for prow, choice, va, vb in entries:
        if choice == "=" or va is None or vb is None:
            continue
        decisive += 1
        delta = va - vb
        if abs(delta) < 1e-9:
            model_ties += 1
            continue
        non_tie += 1
        pred = "A" if delta > 0 else "B"
        ok = pred == choice
        if ok:
            agree += 1
        else:
            flips.append(
                {
                    "nr": prow["nr"],
                    "bucket": prow.get("bucket"),
                    "a_card": prow["a_card"],
                    "b_card": prow["b_card"],
                    "owner_choice": choice,
                    "model_choice": pred,
                    "a_value": round(va, 2),
                    "b_value": round(vb, 2),
                    "delta_abs": round(abs(delta), 2),
                }
            )
        if abs(delta) >= noise_gate:
            gate_n += 1
            if ok:
                gate_agree += 1
    return {
        "decisive_owner_pairs": decisive,
        "model_non_tie": non_tie,
        "model_ties": model_ties,
        "agree": agree,
        "accuracy_non_tie": round(agree / non_tie, 4) if non_tie else None,
        "accuracy_all_decisive": round(agree / decisive, 4) if decisive else None,
        "noise_gate_points": noise_gate,
        "noise_gate_n": gate_n,
        "noise_gate_agree": gate_agree,
        "noise_gate_accuracy": round(gate_agree / gate_n, 4) if gate_n else None,
        "disagreements": flips,
    }


def evaluate_owner_sheet(
    md_text: str,
    key_doc: Mapping[str, Any],
    *,
    bws_summary: Mapping[str, Any] | None = None,
    context_summary: Mapping[str, Any] | None = None,
    dataset_rows: Sequence[Mapping[str, Any]] | None = None,
    v2_scores: Mapping[str, float] | None = None,
) -> dict[str, Any]:
    """Compare filled Owner calibration responses against key and Stage-2 baselines."""
    if key_doc.get("schema") != SCHEMA_OWNER_ANSWER:
        raise ValueError(f"unexpected owner key schema: {key_doc.get('schema')!r}")
    ans_cards, ans_pairs, warnings = parse_owner_sheet(md_text)
    key_cards: list[dict[str, Any]] = list(key_doc["cards"])
    key_pairs: list[dict[str, Any]] = list(key_doc["pairs"])
    n_cards = len(key_cards)
    n_pairs = len(key_pairs)

    valid_card_nrs = {int(c["nr"]) for c in key_cards}
    valid_pair_nrs = {int(p["nr"]) for p in key_pairs}
    for nr in sorted(set(ans_cards) - valid_card_nrs):
        warnings.append(f"Teil 1 row {nr} not in hidden key")
    for nr in sorted(set(ans_pairs) - valid_pair_nrs):
        warnings.append(f"Teil 2 row {nr} not in hidden key")
    for krow in key_cards:
        nr = int(krow["nr"])
        ans = ans_cards.get(nr)
        if ans is not None and ans["card"].casefold() != str(krow["card"]).casefold():
            warnings.append(
                f"Teil 1 row {nr} card name mismatch: sheet={ans['card']!r} key={krow['card']!r}"
            )

    by_oid_dataset = {str(r["oracle_id"]): r for r in (dataset_rows or []) if r.get("oracle_id")}
    bws_cards: Mapping[str, Any] = (
        bws_summary.get("cards", {}) if isinstance(bws_summary, Mapping) else {}
    )
    ctx_cards: Mapping[str, Any] = (
        context_summary.get("cards", {}) if isinstance(context_summary, Mapping) else {}
    )
    v2_map = dict(v2_scores or {})

    card_metrics: dict[str, dict[str, Any]] = {}
    for mkey in ("H_hol", "G_ref", "G_nodbl"):
        matched: list[tuple[dict[str, Any], dict[str, Any], float]] = []
        for krow in key_cards:
            ans = ans_cards.get(int(krow["nr"]))
            if ans is None:
                continue
            val = krow.get(mkey)
            if _is_num(val):
                matched.append((krow, ans, float(val)))
        card_metrics[mkey] = _metric_card_stats(matched)

    if v2_map:
        v2_matched = [
            (krow, ans_cards[int(krow["nr"])], float(v2_map[krow["oracle_id"]]))
            for krow in key_cards
            if int(krow["nr"]) in ans_cards and krow["oracle_id"] in v2_map
        ]
        card_metrics["v2_1_archive"] = _metric_card_stats(v2_matched)

    # Dual-band sub-package comparison against Stage-2 Clue/Token context add-on.
    ctx_matched: list[tuple[dict[str, Any], dict[str, Any], float]] = []
    ctx_dir_n = 0
    ctx_dir_agree = 0
    for krow in key_cards:
        ans = ans_cards.get(int(krow["nr"]))
        if ans is None or not ans.get("band_context"):
            continue
        crow = ctx_cards.get(krow["oracle_id"])
        if not isinstance(crow, Mapping) or not _is_num(crow.get("H_ctx_median")):
            continue
        ctx_matched.append((krow, ans, float(crow["H_ctx_median"])))
        owner_delta = BAND_ORDINAL[ans["band_context"]] - BAND_ORDINAL[ans["band_standalone"]]
        raw_delta = crow.get("delta_H_ctx_vs_standalone")
        model_delta = float(raw_delta) if _is_num(raw_delta) else 0.0
        if owner_delta != 0 and abs(model_delta) >= 5.0:
            ctx_dir_n += 1
            if (owner_delta > 0) == (model_delta > 0):
                ctx_dir_agree += 1
    context_stats = _metric_card_stats(ctx_matched, owner_field="band_context")
    context_stats["delta_direction_n"] = ctx_dir_n
    context_stats["delta_direction_agree"] = ctx_dir_agree

    # Pairwise comparisons (Teil 2).
    owner_ties = sum(1 for prow in key_pairs if ans_pairs.get(int(prow["nr"])) == "=")
    pair_metrics: dict[str, dict[str, Any]] = {}
    for mkey, ak, bk in (("H_hol", "a_H_hol", "b_H_hol"), ("G_ref", "a_G_ref", "b_G_ref")):
        entries = [
            (
                prow,
                ans_pairs[int(prow["nr"])],
                float(prow[ak]) if _is_num(prow.get(ak)) else None,
                float(prow[bk]) if _is_num(prow.get(bk)) else None,
            )
            for prow in key_pairs
            if int(prow["nr"]) in ans_pairs
        ]
        pair_metrics[mkey] = _pair_agreement(entries)

    if by_oid_dataset:
        gn_entries = []
        for prow in key_pairs:
            nr = int(prow["nr"])
            if nr not in ans_pairs:
                continue
            ra = by_oid_dataset.get(prow["a_oracle_id"])
            rb = by_oid_dataset.get(prow["b_oracle_id"])
            va = float(ra["G_nodbl"]) if ra and _is_num(ra.get("G_nodbl")) else None
            vb = float(rb["G_nodbl"]) if rb and _is_num(rb.get("G_nodbl")) else None
            gn_entries.append((prow, ans_pairs[nr], va, vb))
        pair_metrics["G_nodbl"] = _pair_agreement(gn_entries)

    if bws_cards:
        bws_entries = []
        for prow in key_pairs:
            nr = int(prow["nr"])
            if nr not in ans_pairs:
                continue
            ba = bws_cards.get(prow["a_oracle_id"])
            bb = bws_cards.get(prow["b_oracle_id"])
            if (
                isinstance(ba, Mapping)
                and isinstance(bb, Mapping)
                and ba.get("bucket") == bb.get("bucket")
                and _is_num(ba.get("anchored_score"))
                and _is_num(bb.get("anchored_score"))
            ):
                bws_entries.append(
                    (
                        prow,
                        ans_pairs[nr],
                        float(ba["anchored_score"]),
                        float(bb["anchored_score"]),
                    )
                )
        pair_metrics["stage2_bws"] = _pair_agreement(bws_entries)

    answered_cards = sum(1 for c in key_cards if int(c["nr"]) in ans_cards)
    answered_pairs = sum(1 for p in key_pairs if int(p["nr"]) in ans_pairs)
    if answered_cards == 0 and answered_pairs == 0:
        status = "EMPTY"
    elif answered_cards == n_cards and answered_pairs == n_pairs:
        status = "COMPLETE"
    else:
        status = "PARTIAL"

    return {
        "schema": SCHEMA_OWNER_SCORE,
        "status": status,
        "dataset_sha256": key_doc.get("dataset_sha256"),
        "answered_cards": answered_cards,
        "total_cards": n_cards,
        "answered_pairs": answered_pairs,
        "total_pairs": n_pairs,
        "owner_pair_ties": owner_ties,
        "warnings": warnings,
        "card_metrics": card_metrics,
        "context_dual_band_metrics": context_stats,
        "pair_metrics": pair_metrics,
    }


def render_owner_score_markdown(report: Mapping[str, Any]) -> str:
    def fmt(v: Any, digits: int = 2) -> str:
        if v is None:
            return "UNKNOWN"
        if isinstance(v, float):
            return f"{v:.{digits}f}".replace(".", ",")
        return str(v)

    lines = [
        "# Auswertung Owner-Mini-Kalibration (Schicht 3, `MENSCH`)",
        "",
        f"- **Status:** `{report['status']}` | `Refs #2108`",
        f"- **Teil 1 (Einzelkarten):** `{report['answered_cards']} / {report['total_cards']}` beantwortet",
        f"- **Teil 2 (Slot-Paare):** `{report['answered_pairs']} / {report['total_pairs']}` beantwortet (`{report['owner_pair_ties']}` Unentschieden `=`)",
        f"- **Hinweise / Parse-Warnungen:** `{len(report['warnings'])}`",
        "",
        "## Teil 1 - Einzelkarten-Abgleich (Standalone-Band `S-F`)",
        "",
        "| Metrik | n | Spearman rho | Exaktes Band | <= 1 Band | MAE (Midpoint) | Bias (Modell - Owner) |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for name, st in report["card_metrics"].items():
        n = st["n"]
        ex = f"{st['exact_band']}/{n}" if n else "0/0"
        w1 = f"{st['within_1_band']}/{n}" if n else "0/0"
        lines.append(
            f"| `{name}` | {n} | {fmt(st['spearman_rho'], 4)} | {ex} | {w1} | "
            f"{fmt(st['mae_midpoint'], 2)} | {fmt(st['mean_signed_bias'], 2)} |"
        )
    ctx = report["context_dual_band_metrics"]
    if ctx["n"] > 0:
        lines.extend(
            [
                "",
                f"### Doppel-Bänder (Sub-Paket-Kontext vs. `H_ctx_median`, n = {ctx['n']})",
                f"- Spearman rho: `{fmt(ctx['spearman_rho'], 4)}` | Exakt: `{ctx['exact_band']}/{ctx['n']}` | <= 1 Band: `{ctx['within_1_band']}/{ctx['n']}` | MAE: `{fmt(ctx['mae_midpoint'], 2)}` | Richtungs-Treffer: `{ctx['delta_direction_agree']}/{ctx['delta_direction_n']}`",
            ]
        )
    lines.extend(
        [
            "",
            "## Teil 2 - Rollen-Paarvergleiche (entschiedene Owner-Wahlen `A`/`B`)",
            "",
            "| Metrik | Entschieden | Ohne Modell-Tie | Treffer | Quote (ohne Tie) | Quote >= Rauschgate (10 Pkt.) |",
            "|---|---:|---:|---:|---:|---:|",
        ]
    )
    for name, pm in report["pair_metrics"].items():
        gn = pm["noise_gate_n"]
        ga = pm["noise_gate_agree"]
        gtxt = f"{ga}/{gn} ({fmt(pm['noise_gate_accuracy'], 4)})" if gn else "0/0 (UNKNOWN)"
        lines.append(
            f"| `{name}` | {pm['decisive_owner_pairs']} | {pm['model_non_tie']} | "
            f"{pm['agree']}/{pm['model_non_tie']} | {fmt(pm['accuracy_non_tie'], 4)} | {gtxt} |"
        )
    if report["warnings"]:
        lines.extend(["", "## Parse-Warnungen"])
        for w in report["warnings"]:
            lines.append(f"- {w}")
    return "\n".join(lines) + "\n"


def cmd_score_owner_sheet(args: argparse.Namespace) -> int:
    md_text = args.sheet.read_text(encoding="utf-8")
    key_doc = json.loads(args.key.read_text(encoding="utf-8"))
    bws_summary = (
        json.loads(args.bws_summary.read_text(encoding="utf-8"))
        if args.bws_summary and args.bws_summary.is_file()
        else None
    )
    context_summary = (
        json.loads(args.context_summary.read_text(encoding="utf-8"))
        if args.context_summary and args.context_summary.is_file()
        else None
    )
    dataset_rows = read_jsonl(args.dataset) if args.dataset and args.dataset.is_file() else None
    v2_scores = _load_v2_scores(args.v2_dataset)
    report = evaluate_owner_sheet(
        md_text,
        key_doc,
        bws_summary=bws_summary,
        context_summary=context_summary,
        dataset_rows=dataset_rows,
        v2_scores=v2_scores,
    )
    if args.out_json is not None:
        args.out_json.parent.mkdir(parents=True, exist_ok=True)
        args.out_json.write_text(pretty_json(report), encoding="utf-8")
    if args.out_md is not None:
        args.out_md.parent.mkdir(parents=True, exist_ok=True)
        args.out_md.write_text(render_owner_score_markdown(report), encoding="utf-8")
    print(
        f"owner-sheet status={report['status']} "
        f"cards={report['answered_cards']}/{report['total_cards']} "
        f"pairs={report['answered_pairs']}/{report['total_pairs']} "
        f"warnings={len(report['warnings'])}"
    )
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else "")
    sub = ap.add_subparsers(dest="cmd", required=True)

    pb = sub.add_parser("prepare-bws")
    pb.add_argument(
        "--dataset", type=Path, default=Path("data/card_understanding/card_understanding_v4.jsonl")
    )
    pb.add_argument(
        "--inputs-dir",
        type=Path,
        default=Path("data/research/chulane_rubric_v4_20261204/final/fullrun/fullrun_inputs"),
    )
    pb.add_argument(
        "--out", type=Path, default=Path("data/research/chulane_rubric_v4_20261204/stage2_slot_bws")
    )
    pb.add_argument("--threshold", type=float, default=SHORTLIST_THRESHOLD)
    pb.add_argument("--reps", type=int, default=4)
    pb.add_argument("--passes", type=int, default=2)
    pb.set_defaults(func=cmd_prepare_bws)

    sb = sub.add_parser("stage-bws")
    sb.add_argument(
        "--bws-dir",
        type=Path,
        default=Path("data/research/chulane_rubric_v4_20261204/stage2_slot_bws"),
    )
    sb.add_argument("--bucket", required=True)
    sb.add_argument("--pass-id", type=int, required=True)
    sb.add_argument("--root", type=Path, default=Path("/tmp/v4_stage2_bws"))
    sb.set_defaults(func=cmd_stage_bws)

    vb = sub.add_parser("validate-bws")
    vb.add_argument("--input", type=Path, required=True)
    vb.add_argument("--output", type=Path, required=True)
    vb.set_defaults(func=cmd_validate_bws)

    fb = sub.add_parser("fit-bws")
    fb.add_argument(
        "--bws-dir",
        type=Path,
        default=Path("data/research/chulane_rubric_v4_20261204/stage2_slot_bws"),
    )
    fb.add_argument(
        "--dataset", type=Path, default=Path("data/card_understanding/card_understanding_v4.jsonl")
    )
    fb.add_argument(
        "--out",
        type=Path,
        default=Path(
            "data/research/chulane_rubric_v4_20261204/stage2_slot_bws/bws_fit_results.json"
        ),
    )
    fb.add_argument("--prior", type=float, default=0.25)
    fb.add_argument("--boot", type=int, default=500)
    fb.set_defaults(func=cmd_fit_bws)

    pc = sub.add_parser("prepare-context")
    pc.add_argument(
        "--dataset", type=Path, default=Path("data/card_understanding/card_understanding_v4.jsonl")
    )
    pc.add_argument(
        "--inputs-dir",
        type=Path,
        default=Path("data/research/chulane_rubric_v4_20261204/final/fullrun/fullrun_inputs"),
    )
    pc.add_argument(
        "--out",
        type=Path,
        default=Path("data/research/chulane_rubric_v4_20261204/stage2_context_addon"),
    )
    pc.set_defaults(func=cmd_prepare_context)

    vc = sub.add_parser("validate-context")
    vc.add_argument("--input", type=Path, required=True)
    vc.add_argument("--output", type=Path, required=True)
    vc.set_defaults(func=cmd_validate_context)

    sc = sub.add_parser("summarize-context")
    sc.add_argument(
        "--ctx-dir",
        type=Path,
        default=Path("data/research/chulane_rubric_v4_20261204/stage2_context_addon"),
    )
    sc.add_argument(
        "--dataset", type=Path, default=Path("data/card_understanding/card_understanding_v4.jsonl")
    )
    sc.set_defaults(func=cmd_summarize_context)

    po = sub.add_parser("prepare-owner-sheet")
    po.add_argument(
        "--dataset", type=Path, default=Path("data/card_understanding/card_understanding_v4.jsonl")
    )
    po.add_argument(
        "--out-md",
        type=Path,
        default=Path("docs/analysis-reports/chulane_owner_kalibration_20261207.md"),
    )
    po.add_argument(
        "--out-key",
        type=Path,
        default=Path(
            "data/research/chulane_rubric_v4_20261204/stage3_owner_kalibration_key_20261207.json"
        ),
    )
    po.set_defaults(func=cmd_prepare_owner_sheet)

    so = sub.add_parser("score-owner-sheet")
    so.add_argument(
        "--sheet",
        type=Path,
        default=Path("docs/analysis-reports/chulane_owner_kalibration_20261207.md"),
    )
    so.add_argument(
        "--key",
        type=Path,
        default=Path(
            "data/research/chulane_rubric_v4_20261204/stage3_owner_kalibration_key_20261207.json"
        ),
    )
    so.add_argument(
        "--bws-summary",
        type=Path,
        default=Path(
            "data/research/chulane_rubric_v4_20261204/stage2_slot_bws/bws_fits_summary.json"
        ),
    )
    so.add_argument(
        "--context-summary",
        type=Path,
        default=Path(
            "data/research/chulane_rubric_v4_20261204/stage2_context_addon/context_addon_summary.json"
        ),
    )
    so.add_argument(
        "--dataset",
        type=Path,
        default=Path("data/card_understanding/card_understanding_v4.jsonl"),
    )
    so.add_argument(
        "--v2-dataset",
        type=Path,
        default=Path("data/card_understanding/card_understanding_v2_1.jsonl"),
    )
    so.add_argument("--out-json", type=Path, default=None)
    so.add_argument("--out-md", type=Path, default=None)
    so.set_defaults(func=cmd_score_owner_sheet)

    args = ap.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    sys.exit(main())
