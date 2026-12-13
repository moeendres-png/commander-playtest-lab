#!/usr/bin/env python3
"""Zweistufiger Draw-Builder, AUSSCHLIESSLICH synthetisch (Lane B, D01).

Verweigert jeden nicht-synthetischen Pool (synthetic != True oder IDs
ohne SYN-Praefix) — damit ist ein echter Draw mit diesem Modul
unmoeglich; kein echter Seed wird gelesen. Stage 1 nur bei 6/6
verifizierten Evidence-Receipts (draw_guard) + Seed-Commitment-Bindung;
Stage 2 nur mit Stage-1-Receipt + gebundenem Preflight-PASS (Evaluator-
Ergebnis, gleicher Freeze-Hash, gate_pass true, stage preflight) +
erneutem Guard. Outputs atomar & einmalig (Overwrite = Stopp),
deckuebergreifend disjunkt, Reserve geordnet, Ersatz nur aus Reserve.
Rater-Pakete enthalten keine Labels/Seed (Leak-Check).
"""
from __future__ import annotations
import hashlib, hmac, json, os, pathlib
from draw_guard import draw_guard

STRATA = ("land", "typical", "complex", "other")
DECKS = ("tam", "chulane")

class DrawBlocked(Exception): pass

def _sha(b): return hashlib.sha256(b).hexdigest()
def _order(seed, ids):
    return sorted(ids, key=lambda i: hmac.new(seed.encode(), i.encode(),
                                               hashlib.sha256).hexdigest())

def _check_pool(pool):
    if not isinstance(pool, dict) or pool.get("synthetic") is not True:
        raise DrawBlocked("POOL_NOT_SYNTHETIC:real draw refused")
    rows = pool.get("rows")
    if not isinstance(rows, list) or not rows:
        raise DrawBlocked("POOL_EMPTY")
    seen = set()
    for r in rows:
        if not isinstance(r, dict) or set(r) != {"oracle_id", "deck",
                "stratum", "eligible", "anchor_label"}:
            raise DrawBlocked(f"POOL_ROW_KEYS:{r}")
        if not str(r["oracle_id"]).startswith("SYN-"):
            raise DrawBlocked(f"POOL_NON_SYNTHETIC_ID:{r['oracle_id']}")
        if r["deck"] not in DECKS or r["stratum"] not in STRATA \
                or type(r["eligible"]) is not bool \
                or r["anchor_label"] not in (None, "weak", "strong"):
            raise DrawBlocked(f"POOL_ROW_BAD:{r['oracle_id']}")
        if r["oracle_id"] in seen:
            raise DrawBlocked(f"POOL_DUPLICATE:{r['oracle_id']}")
        seen.add(r["oracle_id"])
    return rows

def _guard_or_block(evidence_manifest, freeze_manifest):
    errs = draw_guard(evidence_manifest, freeze_manifest)
    if errs:
        raise DrawBlocked("DRAW_GUARD_BLOCKED:" + ";".join(errs))

def _check_commitment(seed, commitment):
    if not isinstance(seed, str) or not seed.startswith("SYNTHETIC-SEED-"):
        raise DrawBlocked("SEED_NOT_SYNTHETIC:real seed refused")
    if _sha(seed.encode()) != commitment:
        raise DrawBlocked("SEED_COMMITMENT_MISMATCH")

def _atomic_write_once(path, obj):
    path = pathlib.Path(path)
    if path.exists():
        raise DrawBlocked(f"OUTPUT_EXISTS_ONCE_ONLY:{path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    data = (json.dumps(obj, indent=2, sort_keys=True) + "\n").encode()
    with open(tmp, "xb") as fh: fh.write(data); fh.flush(); os.fsync(fh.fileno())
    os.link(tmp, path); tmp.unlink()  # link fails if target appeared
    return _sha(data)

def _draw(rows, seed, deck, per_stratum, reserved, anchor=False):
    picked, reserve = [], []
    for stratum in STRATA:
        cand = [r["oracle_id"] for r in rows if r["deck"] == deck
                and r["stratum"] == stratum and r["eligible"]
                and r["oracle_id"] not in reserved
                and (r["anchor_label"] is None if not anchor else True)]
        ordered = _order(seed + deck + stratum, cand)
        if len(ordered) < per_stratum:
            raise DrawBlocked(f"POOL_TOO_SMALL:{deck}:{stratum}:{len(ordered)}")
        picked += ordered[:per_stratum]
        reserve += ordered[per_stratum:2*per_stratum]  # bounded reserve
        reserved.update(ordered[:2*per_stratum])
    return picked, reserve

def build_stage1(pool, seed, seed_commitment, evidence_manifest,
                 freeze_manifest, out_path):
    rows = _check_pool(pool)
    _guard_or_block(evidence_manifest, freeze_manifest)
    _check_commitment(seed, seed_commitment)
    freeze_sha = _sha(pathlib.Path(freeze_manifest).read_bytes())
    reserved, decks = set(), {}
    for deck in DECKS:
        picked, reserve = _draw(rows, seed, deck, 3, reserved)
        decks[deck] = {"preflight_cards": picked, "reserve": reserve}
    receipt = {"schema": "DRAW_STAGE1_RECEIPT_SYNTHETIC", "synthetic": True,
               "stage": "preflight", "freeze_manifest_sha256": freeze_sha,
               "seed_commitment_sha256": seed_commitment, "decks": decks,
               "rater_packet_ids": {d: sorted(v["preflight_cards"])
                                    for d, v in decks.items()}}
    _leak_check(receipt, seed)
    receipt["receipt_sha256"] = _atomic_write_once(out_path, receipt)
    return receipt

def build_stage2(pool, seed, seed_commitment, evidence_manifest,
                 freeze_manifest, stage1_receipt_path,
                 preflight_result_path, out_path):
    rows = _check_pool(pool)
    _guard_or_block(evidence_manifest, freeze_manifest)
    _check_commitment(seed, seed_commitment)
    freeze_sha = _sha(pathlib.Path(freeze_manifest).read_bytes())
    s1_bytes = pathlib.Path(stage1_receipt_path).read_bytes()
    s1 = json.loads(s1_bytes)
    if s1.get("schema") != "DRAW_STAGE1_RECEIPT_SYNTHETIC" \
            or s1.get("freeze_manifest_sha256") != freeze_sha \
            or s1.get("seed_commitment_sha256") != seed_commitment:
        raise DrawBlocked("STAGE1_RECEIPT_BINDING_MISMATCH")
    pf = json.loads(pathlib.Path(preflight_result_path).read_bytes())
    if pf.get("stage") != "preflight" or pf.get("gate_pass") is not True \
            or pf.get("freeze_manifest_sha256") != freeze_sha or pf.get("issues"):
        raise DrawBlocked("PREFLIGHT_PASS_MISSING_OR_UNBOUND")
    reserved = {i for d in s1["decks"].values()
                for i in d["preflight_cards"] + d["reserve"]}
    decks = {}
    for deck in DECKS:
        picked, reserve = _draw(rows, seed, deck, 12, reserved)
        anchors = {}
        for label in ("weak", "strong"):
            cand = [r["oracle_id"] for r in rows if r["deck"] == deck
                    and r["eligible"] and r["anchor_label"] == label
                    and r["oracle_id"] not in reserved]
            ordered = _order(seed + deck + "anchor" + label, cand)
            if len(ordered) < 6:
                raise DrawBlocked(f"ANCHOR_POOL_TOO_SMALL:{deck}:{label}")
            anchors[label] = ordered[:6]; reserved.update(ordered[:6])
        retest = _order(seed + deck + "retest", picked)[:12]
        decks[deck] = {"pilot_cards": picked, "anchors": anchors,
                       "retest_cards": retest, "reserve": reserve}
    receipt = {"schema": "DRAW_STAGE2_RECEIPT_SYNTHETIC", "synthetic": True,
               "stage": "pilot", "freeze_manifest_sha256": freeze_sha,
               "seed_commitment_sha256": seed_commitment,
               "stage1_receipt_sha256": _sha(s1_bytes),
               "preflight_result_sha256": _sha(
                   pathlib.Path(preflight_result_path).read_bytes()),
               "decks": decks,
               "rater_packet_ids": {d: sorted(v["pilot_cards"] +
                    v["anchors"]["weak"] + v["anchors"]["strong"])
                    for d, v in decks.items()}}
    _leak_check(receipt, seed)
    receipt["receipt_sha256"] = _atomic_write_once(out_path, receipt)
    return receipt

def _leak_check(receipt, seed):
    blob = json.dumps(receipt["rater_packet_ids"])
    if seed in blob or "weak" in blob or "strong" in blob \
            or "anchor" in blob:
        raise DrawBlocked("LEAK_IN_RATER_PACKET")

def replace_from_reserve(receipt, deck, out_id):
    """Ersatz nur naechste Reserve-ID; fremde IDs werden abgelehnt."""
    d = receipt["decks"][deck]
    key = "preflight_cards" if receipt["stage"] == "preflight" else "pilot_cards"
    if out_id not in d[key]:
        raise DrawBlocked(f"REPLACE_ID_NOT_DRAWN:{out_id}")
    if not d["reserve"]:
        raise DrawBlocked("REPLACE_RESERVE_EMPTY")
    new = d["reserve"].pop(0)
    d[key][d[key].index(out_id)] = new
    return new
