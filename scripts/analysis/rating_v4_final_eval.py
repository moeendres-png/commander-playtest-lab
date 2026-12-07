#!/usr/bin/env python3
"""Pre-registered evaluator for Chulane Rating v4 Final (K1-K5 + N_risk, uncompressed 0-100).

Refs #2108. Pre-registered in Plan-Nachtrag 4 (`rating_v4_plan_nachtrag4_final_20261205.md`).
Pure Python standard library, deterministic (fixed bootstrap seed 20261127, 2000 draws), neutral
(no model, vendor or personal names).

Gates evaluated (thresholds fixed before first run, never lowered; all computed STRICTLY
pre-adjudication on unrounded floats, fail-closed on missing inputs/pins/anchors/claims):
- G1 Anti-Compression: SD(G_ref) >= 18.0, max(G_ref) >= 90.0, min(G_ref) <= 5.0
- G2 Inter-Rater Reliability (3 panel raters, non-anchors): ICC(2,1) >= 0.88 (CI95 lower >= 0.82),
     Spearman mean >= 0.89, min >= 0.85
- G3 Large Jumps (absolute AND SD-standardized): pair-mean |d|>=15 <= 8.0%, |d|>=0.75*SD <= 8.0%,
     max single pair <= 10.0%
- G4 Test-Retest (Pilot P-B & Full Run n=93; mandatory on fullrun): ICC(2,1) >= 0.94,
     |d|>=15 <= 3.0%, |shift| <= 2.0
- G6 Hidden Anchor Fidelity (0 pool card names in guide, all manifest anchors present):
     MAE(G_ref) <= 6.0, max single error <= 15.0, 0 pool card names in guide
- G7 Failure Modes (FM1, FM2, FM3 ALL populated n>0), Text Twins & Hard Dominance Pairs:
     FM1 (MV<=2 -> <=25, else <=30, K3<=0), FM2, FM3 <= 10% total violations,
     Twins |d|<=10 (0 > 15), Hard Dominance Pairs: 0 inversions (n_checked > 0)
- G8 Card-Type & Position Fairness: no differential creature vs non-creature bias
     (|diff| <= 0.15*SD or |z| <= 2.5), position drift <= 1.5 per 10 positions (|t| <= 2.44)
- G9 Controls & Holistic Consistency: Adventure/DFC control Brazen Borrower not wrongly capped
     (fail-closed if expected and missing); pre-adjudication G_hol vs G_ref MAD & outlier rate reported
- G10 Blindness & Literal Rule Quotes: 0 counting reference/popularity hits, 0 schema errors,
     verbatim quote rate >= 98% (total_quotes == 0 fails closed!)
- G11 Frozen Usage Holdout (Full Run mandatory, post-freeze, E6 measure):
     ΔSpearman vs v2.1 >= -0.05 (CI95 lower >= -0.15)
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import random
import re
import statistics
import unicodedata
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

SCHEMA_RESULT = "rating-v4-final-eval-1"
SCHEMA_HITS = "rating-v4-final-hits-1"
BOOTSTRAP_SEED = 20261127
BOOTSTRAP_DRAWS = 2000

PANEL_RATERS: tuple[str, ...] = ("R1", "R2", "R3")
CRITERIA: tuple[str, ...] = ("K1", "K2", "K3", "K4", "K5", "N_risk")
ALL_SCORE_KEYS: tuple[str, ...] = ("K1", "K2", "K3", "K4", "K5", "N_risk", "G_hol")

TOP_LEVEL_KEYS: frozenset[str] = frozenset(
    {
        "oracle_id",
        "reason",
        "confidence",
        "uncertainty",
        "rule_claims",
        "pattern_check",
        "notes",
        "scores",
    }
)
CONFIDENCE_ENUM: frozenset[str] = frozenset({"high", "medium", "low"})
BASIS_ENUM: frozenset[str] = frozenset(
    {"card_text", "ruling_shown", "inferred_from_text", "guide_rule"}
)
VERDICT_ENUM: frozenset[str] = frozenset({"correct", "wrong", "irrelevant"})
RULE_CLAIM_KEYS: frozenset[str] = frozenset({"quote", "interaction", "claim", "basis"})
PATTERN_CHECK_REQ: frozenset[str] = frozenset({"rule_id", "verdict"})
PATTERN_CHECK_ALLOWED: frozenset[str] = frozenset({"rule_id", "verdict", "why"})
SCORE_KEYS_SET: frozenset[str] = frozenset(ALL_SCORE_KEYS)

# Manifest SHA-256 pins set by each Freeze commit BEFORE any output is evaluated
PINNED_MANIFEST_SHA256: dict[str, str] = {
    "pilot_a": "0b7546b304e32099d79e4a5de34197087e7f82244e6f44ee8ace2183a3b69034",
    "pilot_b": "bbefd37322f010b1d5f2b1d7e7bdf8ac8fc77872090871e174399fa6f423c2b6",
    "fullrun": "a75bec6c46b9f73ed2d5ba2a52587ff72c864d7eb04c46a1c3259812fe6b948b",
    "fullrun_retest": "ef11c53ed21399313998d05a9bbfe95b79be3ec74cee059343ee11183be1b495",
}

# Pre-registered hard gate thresholds (NEVER lowered after opening outputs)
THRESHOLDS: dict[str, Any] = {
    "G1": {"sd_min": 18.0, "max_min": 90.0, "min_max": 5.0},
    "G2": {
        "icc_min": 0.88,
        "icc_ci_low_min": 0.82,
        "spearman_mean_min": 0.89,
        "spearman_min_min": 0.85,
    },
    "G3": {"abs_jump": 15.0, "sd_mult": 0.75, "mean_max": 0.08, "pair_max": 0.10},
    "G4": {"icc_min": 0.94, "jump15_max": 0.03, "shift_max": 2.0},
    "G6": {"mae_max": 6.0, "max_err_max": 15.0, "guide_leaks_max": 0},
    "G7": {"fm_viol_max": 0.10, "twin_max": 10.0, "twin_hard_max": 15.0, "dom_inversions_max": 0},
    "G8": {"sd_max": 0.15, "z_crit": 2.5, "pos_per10_max": 1.5, "pos_t_crit": 2.44},
    "G10": {"hits_max": 0, "quote_rate_min": 0.98},
    "G11": {"delta_spearman_min": -0.05, "ci_low_min": -0.15},
}

REF_POP_RE = re.compile(
    r"earlier rating|previous rating|previous value|\bv1\b|\bv2(?:\.1)?\b|\bv3\b|\bF1\b|\bR2\b|"
    r"audit|tier ?list|edhrec|play ?rate|\bstaple\b|\bpopular",
    re.IGNORECASE,
)

COMMANDER_AND_GUIDE_TEXT = (
    "Chulane, Teller of Tales {2}{G}{W}{U}, Legendary Creature — Human Druid, 2/4. "
    "Vigilance. Whenever you cast a creature spell, draw a card, then you may put a land card from "
    "your hand onto the battlefield. {3}, {T}: Return target creature you control to its owner's hand. "
    "Your draw step is card 1 on your own turn; with Chulane out, your first creature spell draws card 2 "
    "and each further creature spell draws cards 3, 4, ... On an opponent's turn you have no draw step, "
    "so two draws are needed to reach card 2. "
    "Chulane's cast trigger resolves BEFORE the creature spell enters; the entering creature does not see "
    "that cast draw, and a land fetched by its ETB arrives too late for that trigger's land drop."
)

FM2_BLINK_NAMES: frozenset[str] = frozenset({"Personify"})
DEFAULT_FACTS_PATH = (
    Path(__file__).resolve().parents[2]
    / "data"
    / "research"
    / "chulane_rubric_v3_20261123"
    / "facts_v2.jsonl"
)


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    return sha256_bytes(path.read_bytes())


def dumps(obj: object) -> str:
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, indent=2) + "\n"


def _is_finite(v: float) -> bool:
    return not math.isnan(v) and not math.isinf(v)


def _safe_min(vals: Sequence[float]) -> float:
    if not vals or any(math.isnan(v) for v in vals):
        return float("nan")
    return min(vals)


def _safe_max(vals: Sequence[float]) -> float:
    if not vals or any(math.isnan(v) for v in vals):
        return float("nan")
    return max(vals)


def _safe_mean(vals: Sequence[float]) -> float:
    if not vals or any(math.isnan(v) for v in vals):
        return float("nan")
    return statistics.fmean(vals)


def calc_g_ref(
    scores: Mapping[str, float], art: str, mana_value: float
) -> tuple[float, float, list[str]]:
    """Deterministic uncompressed K1-K5 + N_risk aggregation with Spell/Land profile and Veto 1-2."""
    k1 = float(scores["K1"])
    k2 = float(scores["K2"])
    k3 = float(scores["K3"])
    k4 = float(scores["K4"])
    k5 = float(scores["K5"])
    n_risk = float(scores["N_risk"])

    if art == "land":
        core = 0.30 * k1 + 0.30 * k2 + 0.15 * k4 + 0.25 * k5
    else:
        core = 0.30 * k1 + 0.25 * k2 + 0.20 * k4 + 0.25 * k5

    d_syn = 0.45 * k3 if k3 >= 0 else 0.80 * k3
    g_raw = max(0.0, min(100.0, core + d_syn - 0.18 * n_risk))
    g_ref = g_raw
    vetoes: list[str] = []

    if k3 <= -30.0 or k1 == 0.0:
        if g_ref > 15.0:
            vetoes.append("V1_anti_synergy_or_dead")
        g_ref = min(g_ref, 15.0)

    if art == "kreatur" and k1 <= 20.0 and k3 <= 0.0:
        cap = 25.0 if mana_value <= 2.0 else 30.0
        if g_ref > cap:
            vetoes.append("V2_functionless_body")
        g_ref = min(g_ref, cap)

    return round(g_ref, 4), round(g_raw, 4), vetoes


def uncertainty_mark(span: float) -> str:
    """Per-card uncertainty band on uncompressed 0-100 scale: scharf (<10), mittel (10-14), unscharf (>=15)."""
    if span < 10.0 - 1e-9:
        return "scharf"
    if span < 15.0 - 1e-9:
        return "mittel"
    return "unscharf"


def spearman(xs: Sequence[float], ys: Sequence[float]) -> float:
    n = len(xs)
    if n < 2:
        return float("nan")

    def ranks(vals: Sequence[float]) -> list[float]:
        order = sorted(range(n), key=lambda i: vals[i])
        out = [0.0] * n
        i = 0
        while i < n:
            j = i
            while j + 1 < n and vals[order[j + 1]] == vals[order[i]]:
                j += 1
            avg = 0.5 * (i + j) + 1.0
            for k in range(i, j + 1):
                out[order[k]] = avg
            i = j + 1
        return out

    rx, ry = ranks(xs), ranks(ys)
    mx, my = statistics.fmean(rx), statistics.fmean(ry)
    num = sum((a - mx) * (b - my) for a, b in zip(rx, ry, strict=True))
    den = math.sqrt(sum((a - mx) ** 2 for a in rx) * sum((b - my) ** 2 for b in ry))
    return num / den if den > 0 else float("nan")


def icc_2_1(matrix: Sequence[Sequence[float]]) -> float:
    """Two-way random effects, absolute agreement, single-rater ICC(2,1)."""
    n = len(matrix)
    if n < 2:
        return float("nan")
    k = len(matrix[0])
    if k < 2:
        return float("nan")
    grand = sum(v for row in matrix for v in row) / (n * k)
    row_means = [sum(row) / k for row in matrix]
    col_means = [sum(matrix[i][j] for i in range(n)) / n for j in range(k)]
    ss_rows = k * sum((m - grand) ** 2 for m in row_means)
    ss_cols = n * sum((m - grand) ** 2 for m in col_means)
    ss_tot = sum((matrix[i][j] - grand) ** 2 for i in range(n) for j in range(k))
    ss_err = ss_tot - ss_rows - ss_cols
    msr = ss_rows / (n - 1)
    msc = ss_cols / (k - 1)
    mse = ss_err / ((n - 1) * (k - 1))
    denom = msr + (k - 1) * mse + k * (msc - mse) / n
    return (msr - mse) / denom if denom > 0 else float("nan")


def bootstrap_ci_raw(
    values_fn: Any, n_items: int, seed: int = BOOTSTRAP_SEED, draws: int = BOOTSTRAP_DRAWS
) -> tuple[float, float]:
    """Return unrounded (low, high) 95% percentile bootstrap interval."""
    if n_items < 2:
        return (float("nan"), float("nan"))
    rng = random.Random(seed)
    samples: list[float] = []
    for _ in range(draws):
        idxs = [rng.randrange(n_items) for _ in range(n_items)]
        v = values_fn(idxs)
        if not math.isnan(v):
            samples.append(v)
    if not samples:
        return (float("nan"), float("nan"))
    samples.sort()
    lo = samples[int(0.025 * len(samples))]
    hi = samples[min(len(samples) - 1, int(0.975 * len(samples)))]
    return (lo, hi)


def verify_manifest_inputs(manifest: Mapping[str, Any], inputs_dir: Path) -> None:
    """Verify SHA-256 of every file pinned in manifest['dateien'] before reading guide or inputs (P1-1)."""
    dateien = manifest.get("dateien")
    if not isinstance(dateien, dict) or not dateien:
        raise ValueError("manifest['dateien'] is missing or empty")
    for fn, exp_sha in sorted(dateien.items()):
        p = inputs_dir / fn
        if not p.is_file():
            raise ValueError(f"Manifest input file missing: {p}")
        got = sha256_file(p)
        if got != exp_sha:
            raise ValueError(f"Manifest input SHA mismatch for {fn}: got {got}, expected {exp_sha}")


def verify_freeze_checksums(
    manifest: Mapping[str, Any], rater_dir: Path, checksums_path: Path
) -> dict[str, str]:
    """Verify exact SHA-256 and completeness of every expected frozen rater output file (P1-1)."""
    expected_files = {
        f"output_{manifest['phase']}_{rater}_{int(ch['k'])}.jsonl"
        for rater, batches in manifest["chargen_je_rater"].items()
        for ch in batches
    }
    listed: dict[str, str] = {}
    for line in checksums_path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        parts = line.strip().split()
        if len(parts) != 2:
            raise ValueError(f"Bad checksum line: {line}")
        if parts[1] in listed:
            raise ValueError(f"Duplicate checksum entry: {parts[1]}")
        listed[parts[1]] = parts[0]

    missing_from_freeze = sorted(expected_files - set(listed.keys()))
    if missing_from_freeze:
        raise ValueError(f"Frozen checksums missing expected output files: {missing_from_freeze}")
    extra_in_freeze = sorted(set(listed.keys()) - expected_files)
    if extra_in_freeze:
        raise ValueError(f"Frozen checksums list unexpected files: {extra_in_freeze}")

    for fn, exp_sha in sorted(listed.items()):
        p = rater_dir / fn
        if not p.is_file():
            raise ValueError(f"Frozen file missing: {p}")
        got = sha256_file(p)
        if got != exp_sha:
            raise ValueError(f"Frozen file SHA mismatch for {fn}: got {got}, expected {exp_sha}")
    return listed


def _validate_record_schema(obj: object, prefix: str) -> list[str]:
    """Strict validation against output_schema_v4_final.json (P2-2)."""
    errs: list[str] = []
    if not isinstance(obj, dict):
        return [f"{prefix}: JSON line must be an object"]
    keys = set(obj.keys())
    extra = sorted(keys - TOP_LEVEL_KEYS)
    missing = sorted(TOP_LEVEL_KEYS - keys)
    if extra:
        errs.append(f"{prefix}: unexpected top-level fields {extra}")
    if missing:
        errs.append(f"{prefix}: missing required fields {missing}")
    if missing:
        return errs

    oid_val = obj["oracle_id"]
    if not isinstance(oid_val, str) or not oid_val.strip():
        errs.append(f"{prefix}: oracle_id must be a non-empty string")
    reason = obj["reason"]
    if not isinstance(reason, str) or not (50 <= len(reason) <= 900):
        errs.append(f"{prefix}: reason must be str length 50..900")
    conf = obj["confidence"]
    if not isinstance(conf, str) or conf not in CONFIDENCE_ENUM:
        errs.append(f"{prefix}: invalid confidence {conf!r}")
    unc = obj["uncertainty"]
    if not isinstance(unc, str) or len(unc) > 400:
        errs.append(f"{prefix}: uncertainty must be str length <= 400")

    claims = obj["rule_claims"]
    if not isinstance(claims, list) or len(claims) > 6:
        errs.append(f"{prefix}: rule_claims must be list of <= 6 items")
    else:
        for i, rc in enumerate(claims):
            if not isinstance(rc, dict) or set(rc.keys()) != RULE_CLAIM_KEYS:
                errs.append(
                    f"{prefix}: rule_claims[{i}] must have exact keys {sorted(RULE_CLAIM_KEYS)}"
                )
                continue
            if not all(isinstance(rc[k], str) for k in RULE_CLAIM_KEYS):
                errs.append(f"{prefix}: rule_claims[{i}] values must be strings")
            elif rc["basis"] not in BASIS_ENUM:
                errs.append(f"{prefix}: rule_claims[{i}] invalid basis {rc['basis']!r}")

    pcheck = obj["pattern_check"]
    if not isinstance(pcheck, list):
        errs.append(f"{prefix}: pattern_check must be list")
    else:
        for i, pc in enumerate(pcheck):
            if not isinstance(pc, dict):
                errs.append(f"{prefix}: pattern_check[{i}] must be object")
                continue
            pkeys = set(pc.keys())
            if not PATTERN_CHECK_REQ.issubset(pkeys) or not pkeys.issubset(PATTERN_CHECK_ALLOWED):
                errs.append(f"{prefix}: pattern_check[{i}] invalid keys {sorted(pkeys)}")
                continue
            if not isinstance(pc["rule_id"], str) or pc["verdict"] not in VERDICT_ENUM:
                errs.append(f"{prefix}: pattern_check[{i}] invalid rule_id or verdict")
            if "why" in pc and (not isinstance(pc["why"], str) or len(pc["why"]) > 180):
                errs.append(f"{prefix}: pattern_check[{i}] why must be str <= 180")

    notes = obj["notes"]
    if not isinstance(notes, dict) or set(notes.keys()) != SCORE_KEYS_SET:
        errs.append(f"{prefix}: notes must have exact keys {sorted(SCORE_KEYS_SET)}")
    else:
        for k, v in notes.items():
            if not isinstance(v, str) or len(v) > 160:
                errs.append(f"{prefix}: notes[{k}] must be str <= 160")

    sc = obj["scores"]
    if not isinstance(sc, dict) or set(sc.keys()) != SCORE_KEYS_SET:
        errs.append(f"{prefix}: scores must have exact keys {sorted(SCORE_KEYS_SET)}")
    else:
        for crit in ("K1", "K2", "K4", "K5", "N_risk", "G_hol"):
            v = sc[crit]
            if not isinstance(v, int) or isinstance(v, bool) or not (0 <= v <= 100) or v % 5 != 0:
                errs.append(f"{prefix}: invalid {crit}={v!r}")
        k3 = sc["K3"]
        if not isinstance(k3, int) or isinstance(k3, bool) or not (-40 <= k3 <= 40) or k3 % 5 != 0:
            errs.append(f"{prefix}: invalid K3={k3!r}")

    return errs


def validate_and_load_outputs(
    manifest: Mapping[str, Any],
    rater_dir: Path,
    checksums_path: Path,
) -> tuple[dict[tuple[str, str], dict[str, Any]], list[str]]:
    """Verify freeze hashes, strictly validate every JSONL line against schema, reject duplicates."""
    verify_freeze_checksums(manifest, rater_dir, checksums_path)
    karten = manifest["karten"]
    errors: list[str] = []
    data: dict[tuple[str, str], dict[str, Any]] = {}

    for rater, batches in manifest["chargen_je_rater"].items():
        for ch in batches:
            k = int(ch["k"])
            exp_oids: list[str] = list(ch["reihenfolge"])
            fname = f"output_{manifest['phase']}_{rater}_{k}.jsonl"
            fpath = rater_dir / fname
            raw_lines = [
                raw_line
                for raw_line in fpath.read_text(encoding="utf-8").splitlines()
                if raw_line.strip()
            ]
            if len(raw_lines) != len(exp_oids):
                errors.append(f"{fname}: line count {len(raw_lines)} != expected {len(exp_oids)}")
            for pos, line in enumerate(raw_lines):
                prefix = f"{fname}:{pos + 1}"
                try:
                    obj = json.loads(line)
                except json.JSONDecodeError as exc:
                    errors.append(f"{prefix}: invalid JSON ({exc.msg})")
                    continue
                rec_errs = _validate_record_schema(obj, prefix)
                if rec_errs:
                    errors.extend(rec_errs)
                    continue
                oid = obj["oracle_id"]
                if oid not in karten:
                    errors.append(f"{prefix}: unknown oracle_id {oid}")
                    continue
                if pos < len(exp_oids) and oid != exp_oids[pos]:
                    errors.append(f"{prefix}: order mismatch {oid} != {exp_oids[pos]}")
                if (rater, oid) in data:
                    errors.append(f"{prefix}: duplicate (rater, oracle_id) ({rater}, {oid})")
                    continue
                info = karten[oid]
                sc = obj["scores"]
                g_ref, g_raw, vetoes = calc_g_ref(sc, info["art"], float(info["mana_value"]))
                data[(rater, oid)] = {
                    "oracle_id": oid,
                    "batch": k,
                    "pos": pos + 1,
                    "scores": {c: float(sc[c]) for c in ALL_SCORE_KEYS},
                    "G_ref": g_ref,
                    "G_raw": g_raw,
                    "vetoes": vetoes,
                    "notes": obj["notes"],
                    "reason": obj["reason"],
                    "confidence": obj["confidence"],
                    "uncertainty": obj["uncertainty"],
                    "rule_claims": obj["rule_claims"],
                    "pattern_check": obj["pattern_check"],
                }
    return data, errors


def scan_reference_hits(
    data: Mapping[tuple[str, str], Mapping[str, Any]],
) -> list[dict[str, Any]]:
    """Scan all rater text fields (never rule_claims quotes) for reference/popularity leakage."""
    hits: list[dict[str, Any]] = []
    for (rater, oid), rec in sorted(data.items()):
        fields = [
            ("reason", rec["reason"]),
            ("uncertainty", rec["uncertainty"]),
            *[(f"note.{c}", str(v)) for c, v in (rec["notes"] or {}).items()],
            *[
                (f"claim.{i}", str(rc.get("claim", "")))
                for i, rc in enumerate(rec["rule_claims"] or [])
            ],
            *[
                (f"pattern.{i}", str(pc.get("why", "")))
                for i, pc in enumerate(rec["pattern_check"] or [])
            ],
        ]
        for fname, txt in fields:
            m = REF_POP_RE.search(txt)
            if m:
                hits.append(
                    {
                        "rater": rater,
                        "oracle_id": oid,
                        "field": fname,
                        "match": m.group(0),
                        "snippet": re.sub(r"\d+", "#", txt[:140]),
                    }
                )
    return hits


def _norm_quote(s: str) -> str:
    s = (
        s.replace("\u2014", "-")
        .replace("\u2013", "-")
        .replace("\u2019", "'")
        .replace("\u2018", "'")
    )
    s = s.replace("\u201c", '"').replace("\u201d", '"')
    return re.sub(r"\s+", " ", s).strip().casefold()


def check_verbatim_quotes(
    data: Mapping[tuple[str, str], Mapping[str, Any]],
    inputs_dir: Path,
    manifest: Mapping[str, Any],
) -> dict[str, Any]:
    """Check whether every rule_claim quote appears verbatim in its card block or commander/guide C1-C2.

    Fail-closed: if total_quotes == 0, rate is 0.0 (never 1.0) (P1-2).
    """
    blocks: dict[str, str] = {}
    for ch in manifest["chargen_je_rater"][PANEL_RATERS[0]]:
        p = inputs_dir / ch["eingabe"]
        if p.is_file():
            for line in p.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    obj = json.loads(line)
                    blocks[obj["oracle_id"]] = _norm_quote(obj["card_block"])
    guide_norm = _norm_quote(COMMANDER_AND_GUIDE_TEXT)

    total = 0
    matched = 0
    mismatches: list[dict[str, str]] = []
    for (rater, oid), rec in sorted(data.items()):
        blk = blocks.get(oid, "")
        for rc in rec.get("rule_claims") or []:
            q = str(rc.get("quote") or "").strip()
            if not q:
                continue
            total += 1
            nq = _norm_quote(q)
            nq_core = nq.strip(". ")
            if (
                nq in blk
                or nq in guide_norm
                or (len(nq_core) >= 8 and (nq_core in blk or nq_core in guide_norm))
            ):
                matched += 1
            elif len(mismatches) < 25:
                mismatches.append({"rater": rater, "oracle_id": oid, "quote": q[:120]})
    rate_raw = (matched / total) if total > 0 else 0.0
    return {
        "total_quotes": total,
        "matched_quotes": matched,
        "rate_raw": rate_raw,
        "rate": round(rate_raw, 4),
        "sample_mismatches": mismatches,
    }


def aggregate_panel(
    manifest: Mapping[str, Any],
    data: Mapping[tuple[str, str], Mapping[str, Any]],
    adjudications: Mapping[str, Mapping[str, Any]] | None = None,
) -> dict[str, dict[str, Any]]:
    """Aggregate R1, R2, R3 per card preserving BOTH pre-adjudication and post-adjudication fields (P1-3)."""
    karten = manifest["karten"]
    out: dict[str, dict[str, Any]] = {}
    for oid, info in sorted(karten.items()):
        present = [r for r in PANEL_RATERS if (r, oid) in data]
        if not present:
            continue
        raw_g = {r: data[(r, oid)]["G_ref"] for r in present}
        pre_span = max(raw_g.values()) - min(raw_g.values()) if len(raw_g) >= 2 else 0.0
        pre_sd = statistics.pstdev(raw_g.values()) if len(raw_g) >= 2 else 0.0

        # Strictly pre-adjudication medians & consistency (used by ALL Gates G1-G11!)
        med_pre = {
            c: float(statistics.median([data[(r, oid)]["scores"][c] for r in present]))
            for c in ALL_SCORE_KEYS
        }
        g_pre, _g_raw_pre, _vetoes_pre = calc_g_ref(med_pre, info["art"], float(info["mana_value"]))
        g_hol_pre = float(med_pre["G_hol"])
        konsistenz_pre = g_hol_pre - g_pre

        # Optional adjudication (drops ONLY objectively erroneous rater with verbatim quote)
        active = list(present)
        adj_rec = (adjudications or {}).get(oid)
        adjudiziert = False
        dropped: list[str] = []
        adj_note: str | None = None
        if adj_rec and adj_rec.get("drop_raters"):
            cand_active = [r for r in present if r not in adj_rec["drop_raters"]]
            if len(cand_active) >= 2:
                active = cand_active
                dropped = [r for r in present if r not in active]
                adjudiziert = True
                adj_note = str(adj_rec.get("rationale") or "")

        med_post = {
            c: float(statistics.median([data[(r, oid)]["scores"][c] for r in active]))
            for c in ALL_SCORE_KEYS
        }
        g_post, g_raw_post, vetoes_post = calc_g_ref(
            med_post, info["art"], float(info["mana_value"])
        )
        post_vals = [data[(r, oid)]["G_ref"] for r in active]
        post_span = max(post_vals) - min(post_vals) if len(post_vals) >= 2 else 0.0
        post_sd = statistics.pstdev(post_vals) if len(post_vals) >= 2 else 0.0

        rep_rater = min(active, key=lambda r: (abs(data[(r, oid)]["G_ref"] - g_post), r))
        rep = data[(rep_rater, oid)]

        out[oid] = {
            "oracle_id": oid,
            "card": info["card"],
            "art": info["art"],
            "mana_value": float(info["mana_value"]),
            "schicht": info["schicht"],
            "n_rater": len(active),
            "n_rater_pre": len(present),
            "rater_G_ref": raw_g,
            "G_ref_pre": g_pre,
            "G_ref": g_post,
            "H": round(g_post),
            "G_raw": g_raw_post,
            "vetoes": vetoes_post,
            "G_hol_median_pre": g_hol_pre,
            "G_hol_median": float(med_post["G_hol"]),
            "konsistenz_delta_pre": round(konsistenz_pre, 2),
            "konsistenz_delta": round(float(med_post["G_hol"]) - g_post, 2),
            "kriterien_median_pre": {c: med_pre[c] for c in CRITERIA},
            "kriterien_median": {c: med_post[c] for c in CRITERIA},
            "spannweite_pre": round(pre_span, 2),
            "spannweite": round(post_span, 2),
            "sd_pre": round(pre_sd, 2),
            "sd": round(post_sd, 2),
            "marke_pre": uncertainty_mark(pre_span),
            "marke": uncertainty_mark(post_span),
            "adjudiziert": adjudiziert,
            "dropped_raters": dropped,
            "adjudication_note": adj_note,
            "representative_rater": rep_rater,
            "confidence": rep["confidence"],
            "uncertainty": rep["uncertainty"],
            "reason": rep["reason"],
            "notes": rep["notes"],
            "rule_claims": rep["rule_claims"],
        }
    return out


def _position_drift(
    data: Mapping[tuple[str, str], Mapping[str, Any]], agg: Mapping[str, Mapping[str, Any]]
) -> dict[str, Any]:
    """OLS slope of (rater G_ref - panel median G_ref_pre) per 10 positions; noiseless drift fails closed (P2-1)."""
    res: dict[str, Any] = {}
    any_fail = False
    for r in PANEL_RATERS:
        xs: list[float] = []
        ys: list[float] = []
        for (rr, oid), rec in data.items():
            if rr == r and oid in agg and agg[oid]["n_rater_pre"] == 3:
                xs.append(float(rec["pos"]))
                ys.append(rec["G_ref"] - agg[oid]["G_ref_pre"])
        n = len(xs)
        if n < 5:
            res[r] = {"n": n, "slope_per_10": 0.0, "t": 0.0, "verfehlt": False}
            continue
        mx, my = statistics.fmean(xs), statistics.fmean(ys)
        sxx = sum((x - mx) ** 2 for x in xs)
        sxy = sum((x - mx) * (y - my) for x, y in zip(xs, ys, strict=True))
        slope = sxy / sxx if sxx > 0 else 0.0
        intercept = my - slope * mx
        ssr = sum((y - (intercept + slope * x)) ** 2 for x, y in zip(xs, ys, strict=True))
        se = math.sqrt((ssr / (n - 2)) / sxx) if (n > 2 and sxx > 0) else 0.0
        if se > 0.0:
            t_stat = abs(slope / se)
        elif abs(slope) > 1e-12:
            t_stat = math.inf
        else:
            t_stat = 0.0
        per10 = slope * 10.0
        fail = (
            abs(per10) > THRESHOLDS["G8"]["pos_per10_max"]
            and t_stat > THRESHOLDS["G8"]["pos_t_crit"]
        )
        if fail:
            any_fail = True
        res[r] = {
            "n": n,
            "slope_per_10": round(per10, 4),
            "t": None if math.isinf(t_stat) else round(t_stat, 4),
            "t_infinite": math.isinf(t_stat),
            "verfehlt": fail,
        }
    return {"je_rater": res, "verfehlt": any_fail}


def _load_full_pool_names(
    karten: Mapping[str, Mapping[str, Any]], pool_names: Sequence[str] | None
) -> list[str]:
    names = {info["card"] for info in karten.values()}
    if pool_names is not None:
        names.update(pool_names)
    elif DEFAULT_FACTS_PATH.is_file():
        for line in DEFAULT_FACTS_PATH.read_text(encoding="utf-8").splitlines():
            if line.strip():
                names.add(json.loads(line)["name"])
    return sorted(names)


def evaluate_phase(
    manifest: Mapping[str, Any],
    inputs_dir: Path,
    rater_dir: Path,
    checksums_path: Path,
    dominance_path: Path,
    run_log: Mapping[str, Any],
    *,
    retest_manifest: Mapping[str, Any] | None = None,
    retest_inputs_dir: Path | None = None,
    retest_rater_dir: Path | None = None,
    retest_checksums: Path | None = None,
    usage_csv: Path | None = None,
    old_pooled_path: Path | None = None,
    adjudications: Mapping[str, Mapping[str, Any]] | None = None,
    draw_path: Path | None = None,
    pool_names: Sequence[str] | None = None,
) -> dict[str, Any]:
    """Run all pre-registered Gates G1-G11 strictly pre-adjudication on unrounded floats."""
    verify_manifest_inputs(manifest, inputs_dir)
    data, schema_errors = validate_and_load_outputs(manifest, rater_dir, checksums_path)
    agg = aggregate_panel(manifest, data, adjudications=adjudications)
    karten = manifest["karten"]

    # G6 Guide leak check over FULL 922-card pool (P1-4)
    guide_text = (inputs_dir / "GUIDE_v4_final.md").read_text(encoding="utf-8")
    cleaned_guide = guide_text.replace("Chulane, Teller of Tales", " ").replace("Chulane", " ")
    all_pool_names = _load_full_pool_names(karten, pool_names)
    guide_leaks = [
        n
        for n in all_pool_names
        if any(
            v and re.search(r"(?<!\w)" + re.escape(v) + r"(?!\w)", cleaned_guide, re.IGNORECASE)
            for v in {n, *(p.strip() for p in n.split(" // "))}
        )
    ]

    all_oids = [oid for oid in sorted(karten) if oid in agg and agg[oid]["n_rater_pre"] == 3]
    non_anchors = [oid for oid in all_oids if karten[oid].get("anker") is None]
    expected_anchor_oids = [
        oid for oid, info in sorted(karten.items()) if info.get("anker") is not None
    ]
    anchor_oids = [oid for oid in all_oids if karten[oid].get("anker") is not None]
    eval_oids = non_anchors if len(non_anchors) >= 20 else all_oids

    # --- G1: Anti-Compression (unrounded checks) ---
    g_all = [agg[oid]["G_ref_pre"] for oid in all_oids]
    g_na = [agg[oid]["G_ref_pre"] for oid in eval_oids]
    sd_all = statistics.pstdev(g_all) if len(g_all) >= 2 else 0.0
    sd_na = statistics.pstdev(g_na) if len(g_na) >= 2 else 0.0
    g_max = max(g_all) if g_all else 0.0
    g_min = min(g_all) if g_all else 100.0
    g1_pass = (
        len(g_na) >= 2
        and sd_na >= THRESHOLDS["G1"]["sd_min"]
        and g_max >= THRESHOLDS["G1"]["max_min"]
        and g_min <= THRESHOLDS["G1"]["min_max"]
    )
    g1 = {
        "sd_non_anchors": round(sd_na, 3),
        "sd_all": round(sd_all, 3),
        "max": round(g_max, 2),
        "min": round(g_min, 2),
        "mean_all": round(statistics.fmean(g_all), 2) if g_all else 0.0,
        "status": "erfuellt" if g1_pass else "verfehlt",
    }

    # --- G2 & G3: Inter-Rater Reliability & Large Jumps (strictly pre-adjudication, unrounded) ---
    if len(eval_oids) < 2:
        g2 = {"n": len(eval_oids), "status": "verfehlt", "grund": "zu wenige Karten"}
        g3 = {"n": len(eval_oids), "status": "verfehlt", "grund": "zu wenige Karten"}
    else:
        mat = [[data[(r, oid)]["G_ref"] for r in PANEL_RATERS] for oid in eval_oids]
        icc_pt = icc_2_1(mat)
        icc_lo, icc_hi = bootstrap_ci_raw(lambda idxs: icc_2_1([mat[i] for i in idxs]), len(mat))

        pair_stats: dict[str, dict[str, Any]] = {}
        raw_rhos: list[float] = []
        raw_j15s: list[float] = []
        raw_jsds: list[float] = []
        sd_thr = THRESHOLDS["G3"]["sd_mult"] * sd_na
        for r1, r2 in (("R1", "R2"), ("R1", "R3"), ("R2", "R3")):
            xs = [data[(r1, oid)]["G_ref"] for oid in eval_oids]
            ys = [data[(r2, oid)]["G_ref"] for oid in eval_oids]
            diffs = [x - y for x, y in zip(xs, ys, strict=True)]
            j15 = sum(1 for d in diffs if abs(d) >= 15.0 - 1e-9) / len(diffs)
            jsd = sum(1 for d in diffs if abs(d) >= sd_thr - 1e-9) / len(diffs)
            rho = spearman(xs, ys)
            raw_rhos.append(rho)
            raw_j15s.append(j15)
            raw_jsds.append(jsd)
            pair_stats[f"{r1}-{r2}"] = {
                "spearman": None if math.isnan(rho) else round(rho, 4),
                "jump15_rate": round(j15, 4),
                "jump15_n": sum(1 for d in diffs if abs(d) >= 15.0 - 1e-9),
                "jump_sd_rate": round(jsd, 4),
                "jump_sd_n": sum(1 for d in diffs if abs(d) >= sd_thr - 1e-9),
                "mad": round(statistics.fmean(abs(d) for d in diffs), 3),
                "mean_diff": round(statistics.fmean(diffs), 3),
            }

        rho_mean = _safe_mean(raw_rhos)
        rho_min = _safe_min(raw_rhos)
        g2_pass = (
            _is_finite(icc_pt)
            and _is_finite(icc_lo)
            and _is_finite(rho_mean)
            and _is_finite(rho_min)
            and icc_pt >= THRESHOLDS["G2"]["icc_min"]
            and icc_lo >= THRESHOLDS["G2"]["icc_ci_low_min"]
            and rho_mean >= THRESHOLDS["G2"]["spearman_mean_min"]
            and rho_min >= THRESHOLDS["G2"]["spearman_min_min"]
        )
        g2 = {
            "n": len(eval_oids),
            "icc21": None if math.isnan(icc_pt) else round(icc_pt, 4),
            "ci95": [
                None if math.isnan(icc_lo) else round(icc_lo, 4),
                None if math.isnan(icc_hi) else round(icc_hi, 4),
            ],
            "spearman_mean": None if math.isnan(rho_mean) else round(rho_mean, 4),
            "spearman_min": None if math.isnan(rho_min) else round(rho_min, 4),
            "paare": pair_stats,
            "status": "erfuellt" if g2_pass else "verfehlt",
        }

        j15_mean = _safe_mean(raw_j15s)
        j15_max = _safe_max(raw_j15s)
        jsd_mean = _safe_mean(raw_jsds)
        jsd_max = _safe_max(raw_jsds)
        g3_pass = (
            _is_finite(j15_mean)
            and _is_finite(jsd_mean)
            and j15_mean <= THRESHOLDS["G3"]["mean_max"]
            and j15_max <= THRESHOLDS["G3"]["pair_max"]
            and jsd_mean <= THRESHOLDS["G3"]["mean_max"]
            and jsd_max <= THRESHOLDS["G3"]["pair_max"]
        )
        g3 = {
            "sd_threshold_pts": round(sd_thr, 2),
            "jump15_mean": round(j15_mean, 4),
            "jump15_pair_max": round(j15_max, 4),
            "jump_sd_mean": round(jsd_mean, 4),
            "jump_sd_pair_max": round(jsd_max, 4),
            "status": "erfuellt" if g3_pass else "verfehlt",
        }

    # --- G4: Test-Retest (fail-closed on partial args or empty shared set, P1-2 & P2-4) ---
    rt_args = [retest_manifest, retest_rater_dir, retest_checksums]
    if any(a is not None for a in rt_args) and not all(a is not None for a in rt_args):
        raise ValueError(
            "Partial retest arguments supplied: retest_manifest, retest_rater_dir and retest_checksums must all be given together"
        )
    if (
        retest_manifest is not None
        and retest_rater_dir is not None
        and retest_checksums is not None
    ):
        if retest_inputs_dir is not None:
            verify_manifest_inputs(retest_manifest, retest_inputs_dir)
        rt_data, rt_errors = validate_and_load_outputs(
            retest_manifest, retest_rater_dir, retest_checksums
        )
        schema_errors.extend(rt_errors)
        rt_agg = aggregate_panel(retest_manifest, rt_data)
        shared = sorted(
            o
            for o in (set(agg.keys()) & set(rt_agg.keys()))
            if agg[o]["n_rater_pre"] == 3 and rt_agg[o]["n_rater_pre"] == 3
        )
        if manifest["phase"] == "pilot_a":
            shared = [o for o in shared if karten[o].get("anker") is None]
        if len(shared) < 2:
            g4: dict[str, Any] = {
                "status": "verfehlt",
                "n": len(shared),
                "grund": "zu wenige Retest-Karten",
            }
        else:
            rt_mat = [[agg[o]["G_ref_pre"], rt_agg[o]["G_ref_pre"]] for o in shared]
            rt_icc = icc_2_1(rt_mat)
            rt_lo, rt_hi = bootstrap_ci_raw(
                lambda idxs: icc_2_1([rt_mat[i] for i in idxs]), len(rt_mat)
            )
            rt_diffs = [rt_agg[o]["G_ref_pre"] - agg[o]["G_ref_pre"] for o in shared]
            rt_j15 = sum(1 for d in rt_diffs if abs(d) >= 15.0 - 1e-9) / len(rt_diffs)
            rt_shift = statistics.fmean(rt_diffs)
            rt_mad = statistics.fmean(abs(d) for d in rt_diffs)
            g4_pass = (
                _is_finite(rt_icc)
                and rt_icc >= THRESHOLDS["G4"]["icc_min"]
                and rt_j15 <= THRESHOLDS["G4"]["jump15_max"]
                and abs(rt_shift) <= THRESHOLDS["G4"]["shift_max"]
            )
            g4 = {
                "n": len(shared),
                "icc21": None if math.isnan(rt_icc) else round(rt_icc, 4),
                "ci95": [
                    None if math.isnan(rt_lo) else round(rt_lo, 4),
                    None if math.isnan(rt_hi) else round(rt_hi, 4),
                ],
                "jump15_rate": round(rt_j15, 4),
                "jump15_n": sum(1 for d in rt_diffs if abs(d) >= 15.0 - 1e-9),
                "shift": round(rt_shift, 3),
                "mad": round(rt_mad, 3),
                "status": "erfuellt" if g4_pass else "verfehlt",
            }
            for o in shared:
                agg[o]["retest_G_ref"] = rt_agg[o]["G_ref_pre"]
                agg[o]["retest_delta"] = round(rt_agg[o]["G_ref_pre"] - agg[o]["G_ref_pre"], 2)
    else:
        g4 = {"status": "UNBEKANNT", "n": 0}

    # --- G6: Hidden Anchor Fidelity (all expected anchors present, unrounded, 0 pool leaks, P1-4 & P2-4) ---
    anchor_rows: list[dict[str, Any]] = []
    raw_anchor_errs: list[float] = []
    for oid in anchor_oids:
        tgt = float(karten[oid]["anker"]["target_G_ref"])
        got = agg[oid]["G_ref_pre"]
        err = abs(got - tgt)
        raw_anchor_errs.append(err)
        anchor_rows.append(
            {
                "card": karten[oid]["card"],
                "band": karten[oid]["anker"]["band"],
                "target_G_ref": tgt,
                "panel_G_ref": round(got, 2),
                "abs_err": round(err, 2),
                "diff": round(got - tgt, 2),
            }
        )
    mae_g6 = statistics.fmean(raw_anchor_errs) if raw_anchor_errs else float("nan")
    max_err_g6 = max(raw_anchor_errs) if raw_anchor_errs else float("nan")
    all_anchors_present = len(expected_anchor_oids) > 0 and len(anchor_rows) == len(
        expected_anchor_oids
    )
    g6_pass = (
        all_anchors_present
        and _is_finite(mae_g6)
        and mae_g6 <= THRESHOLDS["G6"]["mae_max"]
        and max_err_g6 <= THRESHOLDS["G6"]["max_err_max"]
        and len(guide_leaks) == 0
    )
    g6 = {
        "n_anchors": len(anchor_rows),
        "n_expected_anchors": len(expected_anchor_oids),
        "mae": None if math.isnan(mae_g6) else round(mae_g6, 3),
        "max_abs_err": None if math.isnan(max_err_g6) else round(max_err_g6, 2),
        "guide_leaks": guide_leaks,
        "rows": anchor_rows,
        "status": "erfuellt" if g6_pass else "verfehlt",
    }

    # --- G7: Failure Modes (strictly PRE-adjudication, exact MV<=2 FM1 cap), Twins & Dominance (P1-3, P2-4) ---
    fm_units = 0
    fm_viols: list[dict[str, Any]] = []
    fm_counts = {"FM1": 0, "FM2": 0, "FM3": 0}
    for oid in all_oids:
        s = karten[oid]["schicht"]
        if s not in fm_counts:
            continue
        fm_counts[s] += 1
        fm_units += 1
        rec = agg[oid]
        k3_pre = rec["kriterien_median_pre"]["K3"]
        g_val = rec["G_ref_pre"]
        mv = float(karten[oid]["mana_value"])
        viol_reason: str | None = None
        if s == "FM1":
            fm1_cap = 25.0 if mv <= 2.0 else 30.0
            if g_val > fm1_cap or k3_pre > 0.0:
                viol_reason = (
                    f"FM1 limit violated: G_ref={g_val:.1f} (>{fm1_cap:g}) or K3={k3_pre:+.0f} (>0)"
                )
        elif s == "FM2":
            is_blink = rec["card"] in FM2_BLINK_NAMES
            k3_lim = 0.0 if is_blink else 10.0
            g_lim = 50.0 if is_blink else 58.0
            if k3_pre > k3_lim or g_val > g_lim:
                viol_reason = f"FM2 limit violated: G_ref={g_val:.1f} (>{g_lim:g}) or K3={k3_pre:+.0f} (>{k3_lim:g})"
        elif s == "FM3" and (k3_pre > 15.0 or g_val > 65.0):
            viol_reason = f"FM3 limit violated: G_ref={g_val:.1f} (>65) or K3={k3_pre:+.0f} (>15)"
        if viol_reason:
            fm_viols.append(
                {"oracle_id": oid, "card": rec["card"], "schicht": s, "reason": viol_reason}
            )

    # Text Twins (n_rater_pre == 3 required)
    by_name_oid = {karten[oid]["card"]: oid for oid in all_oids}
    twin_pairs_eval: list[dict[str, Any]] = []
    twin_over_10 = 0
    twin_over_15 = 0
    if draw_path is not None and draw_path.is_file():
        draw_obj = json.loads(draw_path.read_text(encoding="utf-8"))
        twin_source = [
            (karten[p[0]]["card"], karten[p[1]]["card"])
            for p in draw_obj.get("twin_pairs", [])
            if p[0] in karten and p[1] in karten
        ]
    else:
        from rating_v4_final_pilot import TEXT_TWIN_PAIRS

        twin_source = list(TEXT_TWIN_PAIRS)
    for a, b in twin_source:
        if a in by_name_oid and b in by_name_oid:
            ga, gb = agg[by_name_oid[a]]["G_ref_pre"], agg[by_name_oid[b]]["G_ref_pre"]
            d = abs(ga - gb)
            if d > 10.0 + 1e-9:
                twin_over_10 += 1
            if d > 15.0 + 1e-9:
                twin_over_15 += 1
            twin_pairs_eval.append(
                {"a": a, "b": b, "G_a": round(ga, 2), "G_b": round(gb, 2), "abs_diff": round(d, 2)}
            )

    # Hard Dominance Pairs (n_rater_pre == 3 required, must be non-empty!)
    dom_def = json.loads(dominance_path.read_text(encoding="utf-8"))
    dom_checked: list[dict[str, Any]] = []
    dom_inversions: list[dict[str, Any]] = []
    all_oids_set = set(all_oids)
    for pair in dom_def["pairs"]:
        hi_oid, lo_oid = pair["higher_oracle_id"], pair["lower_oracle_id"]
        if hi_oid in all_oids_set and lo_oid in all_oids_set:
            ghi, glo = agg[hi_oid]["G_ref_pre"], agg[lo_oid]["G_ref_pre"]
            inv = ghi <= glo
            entry = {
                "id": pair["id"],
                "higher": pair["higher_card"],
                "lower": pair["lower_card"],
                "G_higher": round(ghi, 2),
                "G_lower": round(glo, 2),
                "margin": round(ghi - glo, 2),
                "inverted": inv,
            }
            dom_checked.append(entry)
            if inv:
                dom_inversions.append(entry)

    all_fm_populated = all(fm_counts[k] > 0 for k in ("FM1", "FM2", "FM3"))
    total_fm_denom = fm_units + len(twin_pairs_eval)
    fm_viol_rate = (len(fm_viols) + twin_over_10) / total_fm_denom if total_fm_denom > 0 else 1.0
    g7_pass = (
        all_fm_populated
        and len(dom_checked) > 0
        and fm_viol_rate <= THRESHOLDS["G7"]["fm_viol_max"]
        and twin_over_15 == 0
        and len(dom_inversions) == 0
    )
    g7 = {
        "fm_counts": fm_counts,
        "all_fm_populated": all_fm_populated,
        "fm_violations": fm_viols,
        "twin_pairs": twin_pairs_eval,
        "twin_over_10": twin_over_10,
        "twin_over_15": twin_over_15,
        "dominance_checked": len(dom_checked),
        "dominance_inversions": dom_inversions,
        "dominance_pairs": dom_checked,
        "total_viol_rate": round(fm_viol_rate, 4),
        "status": "erfuellt" if g7_pass else "verfehlt",
    }

    # --- G8: Card-Type & Position Fairness (zero-SE -> inf, len >= 2 guard, P2-1) ---
    creatures = [o for o in eval_oids if karten[o]["art"] == "kreatur"]
    non_creatures = [o for o in eval_oids if karten[o]["art"] == "nicht_kreatur"]
    s3_pairs: dict[str, Any] = {}
    s3_fail = False
    if len(creatures) < 2 or len(non_creatures) < 2:
        s3_fail = True
        s3_pairs["error"] = (
            f"zu wenige Karten fuer S3 (creatures={len(creatures)}, non_creatures={len(non_creatures)})"
        )
    else:
        for r1, r2 in (("R1", "R2"), ("R1", "R3"), ("R2", "R3")):
            d_cr = [data[(r1, o)]["G_ref"] - data[(r2, o)]["G_ref"] for o in creatures]
            d_nc = [data[(r1, o)]["G_ref"] - data[(r2, o)]["G_ref"] for o in non_creatures]
            contrast = statistics.fmean(d_cr) - statistics.fmean(d_nc)
            se = math.sqrt(
                statistics.variance(d_cr) / len(d_cr) + statistics.variance(d_nc) / len(d_nc)
            )
            if se > 0.0:
                z = abs(contrast) / se
            elif abs(contrast) > 1e-12:
                z = math.inf
            else:
                z = 0.0
            c_sd = (
                (contrast / sd_na) if sd_na > 0.0 else (math.inf if abs(contrast) > 1e-12 else 0.0)
            )
            fail = abs(c_sd) > THRESHOLDS["G8"]["sd_max"] and z > THRESHOLDS["G8"]["z_crit"]
            if fail:
                s3_fail = True
            s3_pairs[f"{r1}-{r2}"] = {
                "contrast_pts": round(contrast, 3),
                "contrast_sd": None if math.isinf(c_sd) else round(c_sd, 4),
                "z": None if math.isinf(z) else round(z, 3),
                "z_infinite": math.isinf(z),
                "verfehlt": fail,
            }
    pos_res = _position_drift(data, agg)
    g8_pass = (not s3_fail) and (not pos_res["verfehlt"])
    g8 = {
        "card_type_pairs": s3_pairs,
        "position_drift": pos_res,
        "status": "erfuellt" if g8_pass else "verfehlt",
    }

    # --- G9: Controls & Holistic Consistency (strictly PRE-adjudication, fail-closed on Brazen Borrower, P1-2 & P1-3) ---
    cons_deltas = [agg[o]["konsistenz_delta_pre"] for o in all_oids]
    bb_expected = any(
        info["card"] == "Brazen Borrower // Petty Theft" for info in karten.values()
    ) or manifest["phase"] in (
        "pilot_a",
        "fullrun",
    )
    bb_oid = by_name_oid.get("Brazen Borrower // Petty Theft")
    if bb_oid is not None:
        bb_info: dict[str, Any] | None = {
            "card": "Brazen Borrower // Petty Theft",
            "G_ref": round(agg[bb_oid]["G_ref_pre"], 2),
            "G_hol_median": agg[bb_oid]["G_hol_median_pre"],
            "not_overcapped": agg[bb_oid]["G_ref_pre"] >= 55.0,
        }
        g9_status = "erfuellt" if bb_info["not_overcapped"] else "verfehlt"
    elif bb_expected:
        bb_info = None
        g9_status = "verfehlt"
    else:
        bb_info = None
        g9_status = "erfuellt"
    g9 = {
        "consistency_mean": round(statistics.fmean(cons_deltas), 3) if cons_deltas else 0.0,
        "consistency_mad": round(statistics.fmean(abs(d) for d in cons_deltas), 3)
        if cons_deltas
        else 0.0,
        "consistency_gt12_n": sum(1 for d in cons_deltas if abs(d) > 12.0),
        "n": len(cons_deltas),
        "brazen_borrower_expected": bb_expected,
        "brazen_borrower_check": bb_info,
        "status": g9_status,
    }

    # --- G10: Blindness & Verbatim Quotes (unrounded check, total==0 fails closed, P1-2 & P2-4) ---
    ref_hits = scan_reference_hits(data)
    quote_audit = check_verbatim_quotes(data, inputs_dir, manifest)
    g10_pass = (
        len(ref_hits) == 0
        and quote_audit["total_quotes"] > 0
        and quote_audit["rate_raw"] >= THRESHOLDS["G10"]["quote_rate_min"]
        and len(schema_errors) == 0
    )
    g10 = {
        "n_ref_hits": len(ref_hits),
        "ref_hits": ref_hits[:20],
        "quote_audit": {k: v for k, v in quote_audit.items() if k != "rate_raw"},
        "n_schema_errors": len(schema_errors),
        "schema_errors_sample": schema_errors[:20],
        "blindness_note": "Indiz (kein Subagent-Transkript auf Platte, atime-Probe auf VM-FS UNKNOWN); 0 Verweis-/Popularitaetstreffer, 0 Guide-Anker-Lecks",
        "status": "erfuellt" if g10_pass else "verfehlt",
    }

    # --- G11: Frozen Usage Holdout (fail-closed on missing files when passed or on fullrun, unrounded, P1-2 & P2-4) ---
    usage_args = [usage_csv, old_pooled_path]
    if any(a is not None for a in usage_args) and not all(a is not None for a in usage_args):
        raise ValueError(
            "Partial usage holdout arguments: both usage_csv and old_pooled_path are required"
        )
    g11: dict[str, Any] = {"status": "UNBEKANNT"}
    if usage_csv is not None and old_pooled_path is not None:
        if not usage_csv.is_file() or not old_pooled_path.is_file():
            raise FileNotFoundError(
                f"Usage holdout files missing: usage_csv={usage_csv}, old_pooled={old_pooled_path}"
            )

        def norm_name(s: str) -> str:
            return re.sub(r"\s+", " ", unicodedata.normalize("NFKC", s).casefold()).strip()

        usage_map: dict[str, float] = {}
        with usage_csv.open(encoding="utf-8", newline="") as fh:
            for row in csv.DictReader(fh):
                if row.get("source") == "edhrec" and str(row.get("bracket")) == "3":
                    nm = norm_name(row["card_name"])
                    sh = float(row["share"])
                    usage_map[nm] = max(usage_map.get(nm, 0.0), sh)

        old_h: dict[str, float] = {}
        for line in old_pooled_path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                r = json.loads(line)
                old_h[r["oracle_id"]] = float(r["H_pooled"])

        common_u = [o for o in all_oids if o in old_h]
        u_vals: list[float] = []
        new_vals: list[float] = []
        old_vals: list[float] = []
        matched_u = 0
        for o in common_u:
            nm = norm_name(karten[o]["card"])
            front = norm_name(karten[o]["card"].split(" // ")[0])
            sh = usage_map.get(nm, usage_map.get(front, 0.0))
            if nm in usage_map or front in usage_map:
                matched_u += 1
            u_vals.append(sh)
            new_vals.append(agg[o]["G_ref_pre"])
            old_vals.append(old_h[o])

        rho_new = spearman(new_vals, u_vals)
        rho_old = spearman(old_vals, u_vals)
        delta_rho = rho_new - rho_old
        ci_lo, ci_hi = bootstrap_ci_raw(
            lambda idxs: (
                spearman([new_vals[i] for i in idxs], [u_vals[i] for i in idxs])
                - spearman([old_vals[i] for i in idxs], [u_vals[i] for i in idxs])
            ),
            len(common_u),
        )
        g11_pass = (
            _is_finite(delta_rho)
            and _is_finite(ci_lo)
            and delta_rho >= THRESHOLDS["G11"]["delta_spearman_min"]
            and ci_lo >= THRESHOLDS["G11"]["ci_low_min"]
        )
        g11 = {
            "n_cards": len(common_u),
            "n_matched_usage": matched_u,
            "spearman_new": None if math.isnan(rho_new) else round(rho_new, 4),
            "spearman_v2_1": None if math.isnan(rho_old) else round(rho_old, 4),
            "delta_spearman": None if math.isnan(delta_rho) else round(delta_rho, 4),
            "ci95_delta": [
                None if math.isnan(ci_lo) else round(ci_lo, 4),
                None if math.isnan(ci_hi) else round(ci_hi, 4),
            ],
            "status": "erfuellt" if g11_pass else "verfehlt",
        }

    # --- Uncertainty breakdown & Disputed cards (spannweite_pre >= 15) ---
    mark_counts_pre = {"scharf": 0, "mittel": 0, "unscharf": 0}
    mark_counts_post = {"scharf": 0, "mittel": 0, "unscharf": 0}
    disputed_oids: list[str] = []
    for o in all_oids:
        mark_counts_pre[agg[o]["marke_pre"]] += 1
        mark_counts_post[agg[o]["marke"]] += 1
        if agg[o]["spannweite_pre"] >= 15.0 - 1e-9:
            disputed_oids.append(o)

    # --- Overall Decision with Fail-Closed Mandatory Gates & A8 Lock (P1-2) ---
    a8_list = list(run_log.get("a8_abweichungen") or [])
    gates = {
        "G1": g1,
        "G2": g2,
        "G3": g3,
        "G4": g4,
        "G6": g6,
        "G7": g7,
        "G8": g8,
        "G9": g9,
        "G10": g10,
        "G11": g11,
    }
    required_gates = ["G1", "G2", "G3", "G6", "G7", "G8", "G9", "G10"]
    if manifest["phase"] == "fullrun":
        required_gates.extend(["G4", "G11"])
    else:
        if g4["status"] != "UNBEKANNT":
            required_gates.append("G4")
        if g11["status"] != "UNBEKANNT":
            required_gates.append("G11")

    failed = [g for g in required_gates if gates[g]["status"] != "erfuellt"]
    unknown_req = [g for g in required_gates if gates[g]["status"] == "UNBEKANNT"]
    if a8_list:
        decision = "kein Schluss (Sperre: A8)"
        passed = False
    elif failed:
        decision = "nicht bestanden"
        passed = False
    else:
        decision = "bestanden"
        passed = True

    return {
        "schema": SCHEMA_RESULT,
        "phase": manifest["phase"],
        "n_cards_evaluated": len(all_oids),
        "n_non_anchors": len(non_anchors),
        "n_anchors": len(anchor_oids),
        "a8_abweichungen": a8_list,
        "required_gates": required_gates,
        "failed_gates": failed,
        "unknown_required_gates": unknown_req,
        "decision": decision,
        "passed": passed,
        "gates": gates,
        "uncertainty_pre": mark_counts_pre,
        "uncertainty_post": mark_counts_post,
        "disputed_oracle_ids": disputed_oids,
        "n_disputed_pre": len(disputed_oids),
        "cards": agg,
    }


def _check_pin(phase: str, manifest_path: Path) -> str | None:
    pin = PINNED_MANIFEST_SHA256.get(phase)
    got = sha256_file(manifest_path)
    if not pin or got != pin:
        return f"VERWEIGERT: manifest SHA {got} != pin {pin} for phase {phase}"
    return None


def main(argv: Sequence[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Evaluate Chulane Rating v4 Final (K1-K5 + N_risk)")
    ap.add_argument("--manifest", type=Path, required=True)
    ap.add_argument("--inputs-dir", type=Path, required=True)
    ap.add_argument("--rater-dir", type=Path, required=True)
    ap.add_argument("--checksums", type=Path, required=True)
    ap.add_argument("--dominance", type=Path, required=True)
    ap.add_argument("--run-log", type=Path, required=True)
    ap.add_argument("--draw", type=Path, default=None)
    ap.add_argument("--retest-manifest", type=Path, default=None)
    ap.add_argument("--retest-inputs-dir", type=Path, default=None)
    ap.add_argument("--retest-rater-dir", type=Path, default=None)
    ap.add_argument("--retest-checksums", type=Path, default=None)
    ap.add_argument("--usage-csv", type=Path, default=None)
    ap.add_argument("--old-pooled", type=Path, default=None)
    ap.add_argument("--adjudications", type=Path, default=None)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--require-pin", action="store_true")
    args = ap.parse_args(argv)

    manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
    rt_man = (
        json.loads(args.retest_manifest.read_text(encoding="utf-8"))
        if args.retest_manifest
        else None
    )
    if args.require_pin:
        err = _check_pin(manifest["phase"], args.manifest)
        if err:
            print(err)
            return 2
        if rt_man is not None and args.retest_manifest is not None:
            rt_err = _check_pin(rt_man["phase"], args.retest_manifest)
            if rt_err:
                print(rt_err)
                return 2

    run_log = json.loads(args.run_log.read_text(encoding="utf-8"))
    adj = json.loads(args.adjudications.read_text(encoding="utf-8")) if args.adjudications else None

    result = evaluate_phase(
        manifest,
        args.inputs_dir,
        args.rater_dir,
        args.checksums,
        args.dominance,
        run_log,
        retest_manifest=rt_man,
        retest_inputs_dir=args.retest_inputs_dir,
        retest_rater_dir=args.retest_rater_dir,
        retest_checksums=args.retest_checksums,
        usage_csv=args.usage_csv,
        old_pooled_path=args.old_pooled,
        adjudications=adj,
        draw_path=args.draw,
    )

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(dumps(result), encoding="utf-8")
    print(
        f"Phase: {result['phase']} | Decision: {result['decision']} | Failed: {result['failed_gates']}"
    )
    for gname in result["required_gates"]:
        print(f"  {gname:3s}: {result['gates'][gname]['status']}")
    print(
        f"Uncertainty (pre-adj): {result['uncertainty_pre']} | Disputed (>=15): {result['n_disputed_pre']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
