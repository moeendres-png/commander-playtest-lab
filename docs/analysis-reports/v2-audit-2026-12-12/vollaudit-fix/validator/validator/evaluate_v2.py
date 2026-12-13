#!/usr/bin/env python3
"""V2 evaluator: metrics, provenance checks and fail-closed gates.

Never trusts a manual PASS label: typed mechanic/edge answers and pair
directions are recomputed against the frozen key, and an audit PASS on a
wrong typed value is itself a semantic issue. Any schema/reference/semantic/
provenance issue, missing denominator, unknown family, duplicated session or
non-separated retest makes the overall gate fail closed. A gate pass is
still not a production release (manual release review remains required).
"""
from __future__ import annotations

import argparse
import itertools
import json
import math
import pathlib
import re
import statistics as st
import sys
from datetime import datetime, timedelta, timezone
from decimal import Decimal

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from freeze_v2 import create_receipt, verify_manifest, verify_receipt
from v2core import (TOOLCHAIN_VERSION, Issue, Issues, check_exact_keys, digest_obj,
                    is_int, is_str, is_text, parse_json_strict,
                    parse_jsonl_strict, sha256_bytes, vectors_equal)
from validate_v2 import band, raw_score, round5, validate_answers

RUN_SCHEMA = "RATING_RUN_V2"
KEY_SCHEMA = "REFERENCE_KEY_V2"
CONTRACT_SCHEMA = "EVALUATION_CONTRACT_V2"

# Strict V1 minima, unchanged. A run contract may only *tighten* these via
# explicit frozen values; smaller preflight sizes must be declared in the
# contract before answers exist and are then visibly not the full pilot.
DEFAULT_CONTRACT = {
    "schema": CONTRACT_SCHEMA,
    "decks": ["tam", "chulane"],
    "raters_per_deck": 3,
    "pilot_n": 48,
    "retest_n": 12,
    "min_complete_triads": 44,
    "icc_min": 0.80,
    "median_abs_max": 10,
    "ge15_fraction_max": 0.20,
    "retest_median_max": 5,
    "retest_within10_min": 10,
    "pair_directed_accuracy_min": 0.80,
    "pair_tie_accuracy_min": 0.80,
    "min_directed_pairs": 8,
    "min_tie_pairs": 4,
    "min_families": 2,
    "retest_min_gap_hours": 24,
    "sensitivity_band_change_max": 0.20,
    "sensitivity_jump_max": 0.10,
    "allow_undetermined_controls": False,
    "model_ids": None,  # must be frozen per run; no guessed default
}

FAMILY_ALIASES = {
    "anthropic": ("claude", "anthropic"),
    "openai": ("gpt", "chatgpt", "openai"),
    "google": ("gemini", "google", "bard"),
    "meta": ("llama", "meta"),
    "xai": ("grok", "xai"),
    "mistral": ("mistral", "mixtral"),
    "deepseek": ("deepseek",),
    "moonshot": ("kimi", "moonshot"),
    "alibaba": ("qwen", "alibaba"),
}
UNKNOWN_FAMILY = {"", "unknown", "unbekannt", "not_verified", "not verified",
                  "not_established", "not established", "none", "null"}


def _family_of_token(token):
    for canonical, aliases in FAMILY_ALIASES.items():
        if token in aliases:
            return canonical
    return None


def normalize_family(family, model_name=""):
    """Map a claimed family to a canonical registry family, or None.

    Vollaudit F13/F14: only families in the explicit registry
    (FAMILY_ALIASES) count. An invented family string is unknown (None),
    never a new family. The claimed family must match a registry alias
    exactly (``Claude`` = Anthropic, ``ChatGPT`` = OpenAI -- one family,
    never two). If the model name carries a registry token of a
    *different* family (e.g. family=OpenAI, model="Claude X"), that is a
    provider-identity conflict: None (counts 0, caller must STOP), never
    silently the model's family. A model name without any registry token
    does not override the claimed family; independence is never inferred
    from text labels alone (family_evidence is checked by the caller).
    """
    fam = family.strip().casefold() if is_str(family) else ""
    if fam in UNKNOWN_FAMILY:
        return None
    canonical = _family_of_token(fam)
    if canonical is None:
        return None
    if is_str(model_name) and model_name.strip():
        model_families = {f for f in (_family_of_token(t) for t in
                          re.findall(r"[a-z0-9]+", model_name.casefold()))
                          if f}
        if model_families and model_families != {canonical}:
            return None
    return canonical


def icc_2_1(rows):
    """ICC(2,1): two-way random effects, absolute agreement, single rater."""
    n = len(rows)
    k = len(rows[0]) if n else 0
    if n < 2 or k < 2 or any(len(r) != k for r in rows):
        return None
    if any(type(v) not in (int, float) or not math.isfinite(v)
           for r in rows for v in r):
        return None
    rm = [st.mean(r) for r in rows]
    cm = [st.mean(r[j] for r in rows) for j in range(k)]
    g = st.mean(rm)
    msr = k * sum((x - g) ** 2 for x in rm) / (n - 1)
    msc = n * sum((x - g) ** 2 for x in cm) / (k - 1)
    mse = sum((rows[i][j] - rm[i] - cm[j] + g) ** 2
              for i in range(n) for j in range(k)) / ((n - 1) * (k - 1))
    den = msr + (k - 1) * mse + k * (msc - mse) / n
    if msr <= 1e-12 or den <= 1e-12:
        return None
    return (msr - mse) / den


def agreement_metrics(rows):
    diffs = [abs(a - b) for r in rows for a, b in itertools.combinations(r, 2)]
    return {
        "n_triads": len(rows), "pair_n": len(diffs),
        "icc_2_1": icc_2_1(rows),
        "median_abs_diff": st.median(diffs) if diffs else None,
        "mae": st.mean(diffs) if diffs else None,
        "ge15_n": sum(d >= 15 for d in diffs),
        "ge15_fraction": (sum(d >= 15 for d in diffs) / len(diffs)
                          if diffs else None),
        "band_agreement_fraction": (
            sum(len({band(v) for v in r}) == 1 for r in rows) / len(rows)
            if rows else None),
    }


def sensitivity(deck, profiles):
    """OAT +-20% weight sensitivity on complete triads (V1 operationalisation)."""
    base_w = [Decimal("0.50"), Decimal("0.25"), Decimal("0.25"), Decimal("0.25")] \
        if deck == "tam" else \
        [Decimal("0.45"), Decimal("0.25"), Decimal("0.30"), Decimal("0.375")]
    keys = ("K1", "K2", "K4", "K3")

    def scores(weights):
        out = []
        for ks in profiles:
            vals = []
            for comp in ks:
                v = sum(w * Decimal(comp[k]) for w, k in zip(weights, keys))
                vals.append(min(Decimal(100), max(Decimal(0), v)))
            out.append(round5(st.median(vals)))
        return out

    base = scores(base_w)
    variants = []
    for i, key in enumerate(keys):
        for factor in ("0.8", "1.2"):
            w = list(base_w)
            w[i] = w[i] * Decimal(factor)
            total = sum(w[:3])
            w = [x / total for x in w[:3]] + [w[3]]
            vals = scores(w)
            n = len(base)
            variants.append({
                "variant": f"{key}x{factor}", "n": n,
                "band_changes": sum(band(a) != band(b) for a, b in zip(base, vals)),
                "jumps_ge10": sum(abs(a - b) >= 10 for a, b in zip(base, vals)),
            })
    return variants


def canonical_pair_choice(choice, a_side):
    if choice == "A":
        return a_side
    if choice == "B":
        return "R" if a_side == "L" else "L"
    return choice  # TIE / CONTEXT / UNKNOWN stay distinct


def parse_utc(value):
    if not is_str(value):
        return None
    text = value.strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(text)
    except ValueError:
        return None
    if dt.tzinfo is None or dt.utcoffset() != timedelta(0):
        return None
    return dt.astimezone(timezone.utc)


def _load_bound(base, entry, issues, ident, want_json=True):
    """Load a hash-bound file inside the run dir. Returns (bytes, obj|None)."""
    if not isinstance(entry, dict) or not is_str(entry.get("file")) \
            or not is_str(entry.get("sha256")):
        issues.add("BAD_FILE_REF", "PROVENANCE", ident, "file",
                   "file reference needs {file, sha256}")
        return None, None
    target = (base / entry["file"]).resolve()
    if not target.is_relative_to(base.resolve()):
        issues.add("PATH_ESCAPE", "PROVENANCE", ident, "file",
                   "referenced file escapes the run directory")
        return None, None
    if not target.is_file():
        issues.add("MISSING_FILE", "PROVENANCE", ident, "file",
                   f"referenced file missing: {entry['file']}")
        return None, None
    data = target.read_bytes()
    if sha256_bytes(data) != entry["sha256"]:
        issues.add("HASH_MISMATCH", "PROVENANCE", ident, "sha256",
                   f"hash mismatch for {entry['file']}")
        return data, None
    if not want_json:
        return data, None
    try:
        return data, parse_json_strict(data.decode("utf-8"), entry["file"])
    except (ValueError, UnicodeDecodeError) as exc:
        issues.add("INVALID_JSON", "SCHEMA", ident, "file", str(exc))
        return data, None


def _check_contract(run, issues):
    contract = dict(DEFAULT_CONTRACT)
    given = run.get("contract") if isinstance(run, dict) else None
    if not isinstance(given, dict):
        issues.add("BAD_CONTRACT", "SCHEMA", "<run>", "contract",
                   "run contract missing")
        return contract
    for k in sorted(set(given) - set(DEFAULT_CONTRACT)):
        issues.add("BAD_CONTRACT", "SCHEMA", "<run>", f"contract.{k}",
                   "unknown contract field")
    contract.update({k: v for k, v in given.items() if k in DEFAULT_CONTRACT})
    if contract["schema"] != CONTRACT_SCHEMA:
        issues.add("BAD_CONTRACT", "SCHEMA", "<run>", "contract.schema",
                   f"expected {CONTRACT_SCHEMA}")
    if not isinstance(contract["decks"], list) or not contract["decks"] or \
            any(d not in ("tam", "chulane") for d in contract["decks"]):
        issues.add("BAD_CONTRACT", "SCHEMA", "<run>", "contract.decks",
                   "decks must be a non-empty subset of [tam, chulane]")
        contract["decks"] = []
    model_ids = contract["model_ids"]
    if not isinstance(model_ids, dict) or any(
            not is_text(model_ids.get(d), 200) for d in contract["decks"]):
        issues.add("BAD_CONTRACT", "SCHEMA", "<run>", "contract.model_ids",
                   "contract must freeze a model_id per deck")
    for k in ("raters_per_deck", "pilot_n", "retest_n", "min_complete_triads",
               "retest_within10_min", "min_directed_pairs", "min_tie_pairs",
               "min_families"):
        if not is_int(contract[k]) or contract[k] < 0:
            issues.add("BAD_CONTRACT", "SCHEMA", "<run>", f"contract.{k}",
                       "must be a non-negative int (no coercion)")
    for k in ("icc_min", "median_abs_max", "ge15_fraction_max",
              "retest_median_max", "pair_directed_accuracy_min",
              "pair_tie_accuracy_min", "retest_min_gap_hours",
              "sensitivity_band_change_max", "sensitivity_jump_max"):
        if type(contract[k]) not in (int, float):
            issues.add("BAD_CONTRACT", "SCHEMA", "<run>", f"contract.{k}",
                       "must be a number (no coercion)")
    if type(contract["allow_undetermined_controls"]) is not bool:
        issues.add("BAD_CONTRACT", "SCHEMA", "<run>",
                   "contract.allow_undetermined_controls", "must be bool")
    return contract


def evaluate_run(run_dir, freeze_root=None, freeze_manifest=None,
                 expected_freeze_sha256=None):
    run_dir = pathlib.Path(run_dir).resolve()
    issues = Issues()
    result = {"schema": "EVALUATION_RESULT_V2",
              "toolchain_version": TOOLCHAIN_VERSION,
              "release": "BLOCKED_MANUAL_RELEASE_REVIEW",
              "calibration": "NOT_ESTABLISHED",
              "table_measurement": "UNMEASURED",
              "decks": {}, "bindings": {}}
    # ---- freeze binding -------------------------------------------------
    freeze_sha = None
    if freeze_root is not None:
        manifest_path = pathlib.Path(freeze_manifest) if freeze_manifest \
            else pathlib.Path(freeze_root) / "freeze-manifest.json"
        try:
            raw = manifest_path.read_bytes()
            freeze_sha = sha256_bytes(raw)
            manifest = parse_json_strict(raw.decode("utf-8"), str(manifest_path))
            issues.items.extend(verify_manifest(freeze_root, manifest).items)
        except (OSError, ValueError) as exc:
            issues.add("FREEZE_UNREADABLE", "MANIFEST", str(manifest_path),
                       "freeze", str(exc))
        if expected_freeze_sha256 and freeze_sha != expected_freeze_sha256:
            issues.add("FREEZE_HASH", "MANIFEST", str(manifest_path), "sha256",
                       "freeze manifest hash != expected hash")
    else:
        issues.add("FREEZE_MISSING", "MANIFEST", "<run>", "freeze",
                   "evaluation without freeze binding fails closed")
    result["freeze_manifest_sha256"] = freeze_sha

    # ---- run + contract + key ------------------------------------------
    try:
        run = parse_json_strict((run_dir / "run.json").read_text(encoding="utf-8"),
                                "run.json")
    except (OSError, ValueError) as exc:
        issues.add("RUN_UNREADABLE", "SCHEMA", "<run>", "run.json", str(exc))
        run = {}
    if not isinstance(run, dict):
        issues.add("BAD_RUN", "SCHEMA", "<run>", "<root>", "run must be object")
        run = {}
    check_exact_keys(run, {"schema", "run_id", "contract", "key", "raters",
                           "adjudication"}, issues, "<run>")
    if run.get("schema") != RUN_SCHEMA:
        issues.add("BAD_RUN_SCHEMA", "SCHEMA", "<run>", "schema",
                   f"expected {RUN_SCHEMA}")
    run_id = run.get("run_id")
    if not is_text(run_id, 200):
        issues.add("BAD_RUN_ID", "SCHEMA", "<run>", "run_id", "run_id missing")
        run_id = "<unknown>"
    result["run_id"] = run_id
    contract = _check_contract(run, issues)
    result["contract"] = contract
    result["contract_sha256"] = digest_obj(contract)
    _, key = _load_bound(run_dir, run.get("key"), issues, "<key>")
    key_sha = run.get("key", {}).get("sha256") if isinstance(run.get("key"), dict) else None
    result["key_sha256"] = key_sha
    if not isinstance(key, dict) or key.get("schema") != KEY_SCHEMA:
        issues.add("BAD_KEY", "SCHEMA", "<key>", "schema",
                   f"reference key must be {KEY_SCHEMA}")
        key = {"decks": {}}
    key_decks = key.get("decks") if isinstance(key.get("decks"), dict) else {}

    sessions = {}  # session_id -> ident
    all_gates = {}
    classification_hints = set()

    for deck in contract["decks"]:
        d_issues_start = len(issues)
        gates = {}
        metrics = {}
        raters = (run.get("raters") or {}).get(deck) \
            if isinstance(run.get("raters"), dict) else None
        if not isinstance(raters, list):
            issues.add("MISSING_RATERS", "PROVENANCE", deck, "raters",
                       "no rater records for deck")
            raters = []
        if len(raters) != contract["raters_per_deck"]:
            issues.add("RATER_COUNT", "PROVENANCE", deck, "raters",
                       f"expected {contract['raters_per_deck']} raters, "
                       f"got {len(raters)}")
        model_id = (contract["model_ids"] or {}).get(deck)
        deck_key = key_decks.get(deck) if isinstance(key_decks.get(deck), dict) else {}
        families, claimed_families = {}, {}
        per_rater = []
        bindings = {}
        rater_ids = []
        for rater in raters:
            if not isinstance(rater, dict):
                issues.add("BAD_RATER", "SCHEMA", deck, "raters",
                           "rater record must be object")
                continue
            rid = rater.get("rater_id") if is_text(rater.get("rater_id"), 200) \
                else "<rater>"
            rater_ids.append(rid)
            check_exact_keys(rater, {"rater_id", "model_name", "model_version",
                                     "family", "family_evidence", "effort",
                                     "isolation_attested",
                                     "independence_attested", "outputs",
                                     "semantic_audit"}, issues, rid)
            for f in ("model_name", "model_version", "effort"):
                if not is_text(rater.get(f), 200):
                    issues.add("MISSING_PROVENANCE", "PROVENANCE", rid, f,
                               f"{f} must be the actually known value")
            if rater.get("isolation_attested") is not True or \
                    rater.get("independence_attested") is not True:
                issues.add("MISSING_ATTESTATION", "PROVENANCE", rid,
                           "isolation_attested",
                           "isolation/independence not attested")
            canonical = normalize_family(rater.get("family"),
                                         rater.get("model_name"))
            if canonical is None or not is_text(rater.get("family_evidence"), 1000):
                issues.add("FAMILY_UNVERIFIED", "PROVENANCE", rid, "family",
                           "model family unknown or without evidence; "
                           "does not count toward family diversity")
                classification_hints.add("SINGLE_FAMILY_DIAGNOSTIC")
            else:
                families.setdefault(canonical, []).append(rid)
                claimed = rater["family"].strip().casefold()
                if canonical in claimed_families and \
                        claimed_families[canonical] != claimed:
                    issues.add("FAMILY_ALIAS", "PROVENANCE", rid, "family",
                               f"claimed family {rater['family']!r} is an "
                               f"alias of {claimed_families[canonical]!r} "
                               f"(canonical: {canonical}); not a second family")
                claimed_families.setdefault(canonical, claimed)
            outputs = rater.get("outputs") if isinstance(rater.get("outputs"), dict) else {}
            want_tags = {"pilot", "retest", "pairs", "mechanics"} | \
                ({"edges"} if deck == "chulane" else set())
            for tag in sorted(want_tags - set(outputs)):
                issues.add("MISSING_OUTPUT", "PROVENANCE", rid, f"outputs.{tag}",
                           "required output missing")
            for tag in sorted(set(outputs) - want_tags):
                issues.add("SCOPE_LEAKAGE", "PROVENANCE", rid, f"outputs.{tag}",
                           "unexpected output for this deck")
            record = {"rater_id": rid, "tags": {}}
            intervals = {}
            for tag in sorted(want_tags & set(outputs)):
                entry = outputs[tag]
                ident = f"{deck}:{rid}:{tag}"
                if not isinstance(entry, dict):
                    issues.add("BAD_OUTPUT", "SCHEMA", ident, "outputs",
                               "output entry must be object")
                    continue
                check_exact_keys(entry, {"file", "sha256", "packet_file",
                                         "packet_sha256", "session_id",
                                         "started_utc", "ended_utc"},
                                 issues, ident, "outputs")
                sid = entry.get("session_id")
                if not is_text(sid, 200):
                    issues.add("MISSING_SESSION", "PROVENANCE", ident,
                               "session_id", "session_id missing")
                elif sid in sessions:
                    issues.add("DUPLICATE_SESSION", "PROVENANCE", ident,
                               "session_id",
                               f"session_id already used by {sessions[sid]}")
                else:
                    sessions[sid] = ident
                start, end = parse_utc(entry.get("started_utc")), \
                    parse_utc(entry.get("ended_utc"))
                if start is None or end is None:
                    issues.add("MISSING_TIME_EVIDENCE", "PROVENANCE", ident,
                               "started_utc",
                               "real UTC start/end evidence required "
                               "(file mtime is not execution time)")
                elif start > end:
                    issues.add("BAD_TIME_INTERVAL", "PROVENANCE", ident,
                               "started_utc", "start after end")
                else:
                    intervals[tag] = (start, end)
                raw_bytes, _ = _load_bound(run_dir, entry, issues, ident,
                                           want_json=False)
                _, packet = _load_bound(
                    run_dir, {"file": entry.get("packet_file"),
                              "sha256": entry.get("packet_sha256")},
                    issues, ident + ":packet")
                rows, row_issues = ([], Issues())
                if raw_bytes is not None:
                    try:
                        rows, row_issues = parse_jsonl_strict(
                            raw_bytes.decode("utf-8"), entry.get("file", ident))
                    except UnicodeDecodeError as exc:
                        issues.add("INVALID_UTF8", "SCHEMA", ident, "file",
                                   str(exc))
                issues.items.extend(row_issues.items)
                normalized = {}
                if isinstance(packet, dict):
                    report = validate_answers(packet, rows, model_id, deck, tag)
                    for iss in report["issues"]:
                        iss = dict(iss)
                        iss["id"] = f"{ident}:{iss['id']}"
                        issues.items.append(Issue(iss["code"], iss["layer"], iss["id"], iss["field"], iss["message"]))
                    normalized = report["normalized"]
                record["tags"][tag] = {"normalized": normalized,
                                       "packet": packet if isinstance(packet, dict) else {},
                                       "entry": entry}
            # retest must be a later, separated session
            if "retest" in intervals:
                others = [iv for t, iv in intervals.items() if t != "retest"]
                if others:
                    last_end = max(e for _, e in others)
                    gap = timedelta(hours=float(contract["retest_min_gap_hours"]))
                    if intervals["retest"][0] < last_end + gap:
                        issues.add("RETEST_NOT_SEPARATED", "PROVENANCE",
                                   f"{deck}:{rid}:retest", "started_utc",
                                   "retest must start after all main outputs "
                                   f"end plus {contract['retest_min_gap_hours']}h; "
                                   "parallel/early retest is not stability evidence")
            # semantic audit binding
            audit_entry = rater.get("semantic_audit")
            _, audit = _load_bound(run_dir, audit_entry, issues,
                                   f"{deck}:{rid}:audit")
            record["audit"] = audit if isinstance(audit, dict) else {}
            if isinstance(audit, dict):
                if audit.get("reviewer") in (None, rid) or \
                        not is_text(audit.get("reviewer"), 200):
                    issues.add("AUDIT_NOT_INDEPENDENT", "SEMANTIC", rid,
                               "semantic_audit.reviewer",
                               "semantic reviewer missing or is the rater")
                bound = audit.get("bound_output_sha256")
                want_bound = {t: outputs[t].get("sha256")
                              for t in want_tags if isinstance(outputs.get(t), dict)}
                if bound != want_bound:
                    issues.add("AUDIT_BINDING", "SEMANTIC", rid,
                               "semantic_audit.bound_output_sha256",
                               "audit not bound to exact raw output hashes")
            bindings[rid] = {
                tag: {"raw_sha256": outputs[tag].get("sha256"),
                      "packet_sha256": outputs[tag].get("packet_sha256"),
                      "session_id": outputs[tag].get("session_id")}
                for tag in sorted(want_tags & set(outputs))
                if isinstance(outputs.get(tag), dict)}
            bindings[rid]["audit_sha256"] = audit_entry.get("sha256") \
                if isinstance(audit_entry, dict) else None
            per_rater.append(record)
        if len(set(rater_ids)) != len(rater_ids):
            issues.add("DUPLICATE_RATER", "PROVENANCE", deck, "raters",
                       "duplicate rater_id")
        result["bindings"][deck] = bindings
        metrics["families"] = {k: sorted(v) for k, v in sorted(families.items())}
        gates["family_diversity"] = len(families) >= contract["min_families"]
        if not gates["family_diversity"]:
            classification_hints.add("SINGLE_FAMILY_DIAGNOSTIC")

        # ---- audit labels + typed-key recomputation ---------------------
        def labels(record, tag):
            lab = (record["audit"].get("labels") or {}).get(tag)
            return lab if isinstance(lab, dict) else {}

        semantic_failures = []
        for record in per_rater:
            rid = record["rater_id"]
            for tag, data in record["tags"].items():
                lab = labels(record, tag)
                want_ids = set(data["normalized"]) | {
                    (c.get("oracle_id") if tag in ("pilot", "retest")
                     else c.get("task_id"))
                    for c in (data["packet"].get("cards") or
                              data["packet"].get("tasks") or [])
                    if isinstance(c, dict)}
                if set(lab) != want_ids:
                    issues.add("AUDIT_COVERAGE", "SEMANTIC", f"{deck}:{rid}:{tag}",
                               "semantic_audit.labels",
                               "audit labels must cover exactly the packet IDs")
                details = (record["audit"].get("details") or {}).get(tag)
                details = details if isinstance(details, dict) else {}
                if set(details) != want_ids:
                    issues.add("AUDIT_DETAILS", "SEMANTIC", f"{deck}:{rid}:{tag}",
                               "semantic_audit.details",
                               "audit details must cover exactly the packet IDs")
                for ident2, value in lab.items():
                    if value not in ("PASS", "HOLD", "FAIL"):
                        issues.add("BAD_AUDIT_LABEL", "SEMANTIC",
                                   f"{deck}:{rid}:{tag}:{ident2}", "labels",
                                   f"unknown audit label {value!r}")
                    if value == "FAIL":
                        semantic_failures.append([rid, tag, ident2])
                    det = details.get(ident2) if isinstance(details.get(ident2), dict) else {}
                    if value == "PASS":
                        row = data["normalized"].get(ident2) or {}
                        n_claims = len(row.get("claims") or [])
                        if not is_text(det.get("reason"), 4000) or \
                                not isinstance(det.get("sources"), list) or \
                                not det.get("sources") or \
                                not is_int(det.get("material_claims_checked")) or \
                                det["material_claims_checked"] < n_claims:
                            issues.add("AUDIT_INCOMPLETE", "SEMANTIC",
                                       f"{deck}:{rid}:{tag}:{ident2}",
                                       "semantic_audit.details",
                                       "PASS needs reason, sources and "
                                       "material_claims_checked >= claims")
        metrics["semantic_failures"] = semantic_failures
        gates["semantic_no_fail"] = not semantic_failures

        # typed controls vs key (PASS label on wrong value = issue)
        control_stats = {}
        for tag in ("mechanics", "edges"):
            if tag not in ("mechanics",) and deck != "chulane":
                continue
            key_tasks = deck_key.get(tag) if isinstance(deck_key.get(tag), dict) else {}
            per, determined, undetermined = [], 0, 0
            for record in per_rater:
                rid = record["rater_id"]
                data = record["tags"].get(tag) or {"normalized": {}, "packet": {}}
                task_ids = [t["task_id"] for t in data["packet"].get("tasks", [])
                            if isinstance(t, dict)]
                if set(key_tasks) != set(task_ids):
                    issues.add("KEY_COVERAGE", "REFERENCE", f"{deck}:{tag}",
                               "key", "key task IDs != packet task IDs")
                correct = 0
                for tid in task_ids:
                    expected = (key_tasks.get(tid) or {}).get("expected") \
                        if isinstance(key_tasks.get(tid), dict) else None
                    row = data["normalized"].get(tid)
                    lab = labels(record, tag).get(tid)
                    if expected is None:
                        undetermined += 1
                        continue
                    if record is per_rater[0]:
                        determined += 1
                    ok = False
                    if row is not None and row.get("status") == "ANSWER":
                        if tag == "mechanics":
                            ok = vectors_equal(row.get("answer"), expected)
                        else:
                            ans = row.get("answers") or {}
                            ok = set(ans) == set(expected) and all(
                                vectors_equal(ans[c], expected[c]) for c in expected)
                    if ok:
                        correct += 1
                    if lab == "PASS" and not ok:
                        issues.add("PASS_LABEL_WRONG_VALUE", "SEMANTIC",
                                   f"{deck}:{rid}:{tag}:{tid}", "labels",
                                   "audit PASS but typed answer != frozen key "
                                   "(wrong target/timing/value or HOLD)")
                per.append({"rater_id": rid, "correct": correct,
                            "denominator": len(task_ids)})
            control_stats[tag] = {"per_rater": per, "determined_tasks": determined,
                                  "undetermined_answers": undetermined}
            gates[tag] = bool(per) and all(
                p["correct"] == p["denominator"] and p["denominator"] > 0
                for p in per) and (
                contract["allow_undetermined_controls"] or undetermined == 0)
        metrics["controls"] = control_stats

        # pairs: directed and TIE strictly separate
        pair_key = deck_key.get("pairs") if isinstance(deck_key.get("pairs"), dict) else {}
        directed = {t: v for t, v in pair_key.items()
                    if isinstance(v, dict) and v.get("expected") in ("L", "R")}
        ties = {t: v for t, v in pair_key.items()
                if isinstance(v, dict) and v.get("expected") == "TIE"}
        open_pairs = {t: v for t, v in pair_key.items()
                      if isinstance(v, dict) and v.get("expected") == "OPEN"}
        pair_per, inversions = [], []
        for record in per_rater:
            rid = record["rater_id"]
            data = record["tags"].get("pairs") or {"normalized": {}, "packet": {}}
            task_ids = [t["task_id"] for t in data["packet"].get("tasks", [])
                        if isinstance(t, dict)]
            if set(pair_key) != set(task_ids):
                issues.add("KEY_COVERAGE", "REFERENCE", f"{deck}:pairs", "key",
                           "key pair IDs != packet task IDs")
            canon = {}
            for tid in task_ids:
                row = data["normalized"].get(tid)
                a_side = ((pair_key.get(tid) or {}).get("a_side") or {}).get(rid)
                if a_side not in ("L", "R"):
                    issues.add("KEY_A_SIDE", "REFERENCE", f"{deck}:{rid}:pairs:{tid}",
                               "key.a_side", "key lacks A-side for this rater")
                    continue
                choice = row.get("choice") if row else None
                canon[tid] = canonical_pair_choice(choice, a_side) \
                    if choice else "UNKNOWN"
                if labels(record, "pairs").get(tid) == "PASS" and \
                        tid in directed and canon[tid] not in (directed[tid]["expected"],):
                    # a directed miss can still be an honest semantic PASS on
                    # reasoning; only strict-dominance inversion is an issue
                    if directed[tid].get("strict_dominance") and \
                            canon[tid] in ("L", "R"):
                        inversions.append([rid, tid])
            d_correct = sum(canon.get(t) == v["expected"] for t, v in directed.items())
            t_correct = sum(canon.get(t) == "TIE" for t in ties)
            pair_per.append({
                "rater_id": rid,
                "directed_correct": d_correct, "directed_n": len(directed),
                "directed_accuracy": d_correct / len(directed) if directed else None,
                "tie_correct": t_correct, "tie_n": len(ties),
                "tie_accuracy": t_correct / len(ties) if ties else None,
                "open_n": len(open_pairs),
                "tie_answers": sum(v == "TIE" for v in canon.values()),
            })
        metrics["pairs"] = {"per_rater": pair_per, "inversions": inversions,
                            "directed_n": len(directed), "tie_n": len(ties),
                            "open_n": len(open_pairs)}
        gates["pairs"] = (
            len(directed) >= contract["min_directed_pairs"]
            and len(ties) >= contract["min_tie_pairs"]
            and bool(pair_per)
            and all(p["directed_accuracy"] is not None
                    and p["directed_accuracy"] >= contract["pair_directed_accuracy_min"]
                    and p["tie_accuracy"] is not None
                    and p["tie_accuracy"] >= contract["pair_tie_accuracy_min"]
                    for p in pair_per)
            and not inversions)

        # ratings: coverage, triads, agreement, retest, sensitivity
        pilot_sets = []
        for record in per_rater:
            pilot = record["tags"].get("pilot") or {"normalized": {}, "packet": {}}
            cards = pilot["packet"].get("cards") or []
            if len(cards) != contract["pilot_n"]:
                issues.add("PILOT_N", "REFERENCE", f"{deck}:{record['rater_id']}",
                           "pilot", f"pilot packet has {len(cards)} cards, "
                           f"contract pilot_n={contract['pilot_n']}")
            pilot_sets.append(set(pilot["normalized"]))
        all_ids = set.intersection(*pilot_sets) if pilot_sets else set()
        if pilot_sets and any(s != pilot_sets[0] for s in pilot_sets):
            issues.add("PILOT_SET_MISMATCH", "REFERENCE", deck, "pilot",
                       "raters did not rate the same pilot set")
        complete, all_rated = [], []
        for oid in sorted(all_ids):
            rows = [r["tags"]["pilot"]["normalized"][oid] for r in per_rater]
            if all(r["status"] == "RATED" for r in rows):
                all_rated.append(oid)
                if all(labels(r, "pilot").get(oid) == "PASS" for r in per_rater):
                    complete.append(oid)
        def score_rows(ids):
            return [[r["tags"]["pilot"]["normalized"][oid]["score"]
                     for r in per_rater] for oid in ids]
        ag_complete = agreement_metrics(score_rows(complete))
        ag_all = agreement_metrics(score_rows(all_rated))
        metrics["complete_triads"] = len(complete)
        metrics["all_rated_triads"] = len(all_rated)
        metrics["pilot_n"] = contract["pilot_n"]
        metrics["agreement_complete"] = ag_complete
        metrics["agreement_all_rated"] = ag_all
        hol = [r["tags"]["pilot"]["normalized"][oid]
               for oid in all_rated for r in per_rater]
        metrics["holistic_direction"] = {
            "above": sum(h["holistic"] > h["score"] for h in hol),
            "equal": sum(h["holistic"] == h["score"] for h in hol),
            "below": sum(h["holistic"] < h["score"] for h in hol),
            "n": len(hol),
            "note": "same-session holistic is a dependent diagnostic, "
                    "not an independent counter-judgment"}
        def ag_ok(ag):
            return (ag["icc_2_1"] is not None
                    and ag["icc_2_1"] >= contract["icc_min"]
                    and ag["median_abs_diff"] is not None
                    and ag["median_abs_diff"] <= contract["median_abs_max"]
                    and ag["ge15_fraction"] is not None
                    and ag["ge15_fraction"] <= contract["ge15_fraction_max"])
        gates["agreement"] = (len(complete) >= contract["min_complete_triads"]
                              and ag_ok(ag_complete) and ag_ok(ag_all))
        # retest metrics (raw + semantically usable, reported separately)
        retest_per = []
        for record in per_rater:
            rid = record["rater_id"]
            pilot = (record["tags"].get("pilot") or {}).get("normalized", {})
            retest_data = record["tags"].get("retest") or {"normalized": {}, "packet": {}}
            retest = retest_data["normalized"]
            cards = retest_data["packet"].get("cards") or []
            if len(cards) != contract["retest_n"]:
                issues.add("RETEST_N", "REFERENCE", f"{deck}:{rid}", "retest",
                           f"retest packet has {len(cards)} cards, "
                           f"contract retest_n={contract['retest_n']}")
            if not set(retest) <= set(pilot):
                issues.add("RETEST_SUBSET", "REFERENCE", f"{deck}:{rid}",
                           "retest", "retest IDs not a subset of pilot IDs")
            raw_pairs, sem_pairs = [], []
            for oid, rrow in retest.items():
                prow = pilot.get(oid) or {}
                if prow.get("status") == "RATED" and rrow.get("status") == "RATED":
                    raw_pairs.append(abs(prow["score"] - rrow["score"]))
                    if labels(record, "pilot").get(oid) == "PASS" and \
                            labels(record, "retest").get(oid) == "PASS":
                        sem_pairs.append(abs(prow["score"] - rrow["score"]))
            retest_per.append({
                "rater_id": rid, "planned_n": contract["retest_n"],
                "raw_paired_n": len(raw_pairs),
                "raw_median_abs": st.median(raw_pairs) if raw_pairs else None,
                "raw_within10_n": sum(d <= 10 for d in raw_pairs),
                "semantic_paired_n": len(sem_pairs),
                "semantic_median_abs": st.median(sem_pairs) if sem_pairs else None,
                "semantic_within10_n": sum(d <= 10 for d in sem_pairs),
            })
        metrics["retest"] = retest_per
        gates["retest"] = bool(retest_per) and all(
            p["semantic_median_abs"] is not None
            and p["semantic_median_abs"] <= contract["retest_median_max"]
            and p["semantic_within10_n"] >= contract["retest_within10_min"]
            for p in retest_per)
        # sensitivity + adjudication flags
        profiles = [[r["tags"]["pilot"]["normalized"][oid]["components"]
                     for r in per_rater] for oid in complete]
        variants = sensitivity(deck, profiles) if profiles else []
        metrics["sensitivity_oat"] = variants
        gates["sensitivity"] = bool(variants) and all(
            v["n"] >= contract["min_complete_triads"]
            and v["band_changes"] / v["n"] <= contract["sensitivity_band_change_max"]
            and v["jumps_ge10"] / v["n"] <= contract["sensitivity_jump_max"]
            for v in variants)
        flagged = sorted(
            oid for oid in complete
            if max(r["tags"]["pilot"]["normalized"][oid]["score"] for r in per_rater)
            - min(r["tags"]["pilot"]["normalized"][oid]["score"] for r in per_rater) >= 15
            or any(r["tags"]["pilot"]["normalized"][oid]["flags"] for r in per_rater))
        metrics["adjudication_required"] = flagged
        resolved = set()
        adj_map = run.get("adjudication") if isinstance(run.get("adjudication"), dict) else {}
        if flagged:
            _, adj = _load_bound(run_dir, adj_map.get(deck), issues,
                                 f"{deck}:adjudication")
            if isinstance(adj, dict):
                cases = adj.get("cases") if isinstance(adj.get("cases"), dict) else {}
                if set(cases) != set(flagged):
                    issues.add("ADJUDICATION_SET", "SEMANTIC", deck,
                               "adjudication.cases",
                               "adjudication must cover exactly the flagged IDs")
                if not is_text(adj.get("reviewer"), 200):
                    issues.add("ADJUDICATION_REVIEWER", "SEMANTIC", deck,
                               "adjudication.reviewer", "reviewer missing")
                resolved = {i for i, v in cases.items()
                            if isinstance(v, dict) and v.get("status") == "PASS"
                            and is_text(v.get("reason"), 4000)}
        gates["adjudication"] = set(flagged) == resolved
        metrics["issues_in_deck"] = len(issues) - d_issues_start
        result["decks"][deck] = {"gates": gates, "metrics": metrics}
        all_gates[deck] = gates

    result["issues"] = issues.as_list()
    result["issue_counts"] = {layer: len(issues.by_layer(layer)) for layer in
                              ("SCHEMA", "REFERENCE", "SEMANTIC", "PROVENANCE",
                               "MANIFEST", "RECEIPT", "GATE")}
    gates_pass = bool(all_gates) and all(
        all(g.values()) for g in all_gates.values())
    result["gates_pass"] = gates_pass
    result["gate_pass"] = gates_pass and not issues.items
    if result["gate_pass"]:
        result["classification"] = "GATE_PASS_MANUAL_RELEASE_REQUIRED"
    elif issues.items:
        result["classification"] = "FAIL_CLOSED"
    elif "SINGLE_FAMILY_DIAGNOSTIC" in classification_hints:
        result["classification"] = "SINGLE_FAMILY_DIAGNOSTIC"
    else:
        result["classification"] = "HOLD_GATES_NOT_MET"
    result["receipt_summary"] = {
        "gate_pass": result["gate_pass"],
        "classification": result["classification"],
        "decks": {d: {"gates": v["gates"],
                      "complete_triads": v["metrics"].get("complete_triads"),
                      "icc_2_1": (v["metrics"].get("agreement_complete") or {})
                      .get("icc_2_1")}
                  for d, v in result["decks"].items()},
        "issue_counts": result["issue_counts"],
    }
    return result


def make_receipt(result, issued_utc):
    return create_receipt(
        run_id=result["run_id"], issued_utc=issued_utc,
        freeze_manifest_sha256=result["freeze_manifest_sha256"],
        contract_sha256=result["contract_sha256"],
        key_sha256=result["key_sha256"],
        bindings=result["bindings"], result=result["receipt_summary"])


def check_receipt(receipt, result):
    return verify_receipt(
        receipt, run_id=result["run_id"],
        freeze_manifest_sha256=result["freeze_manifest_sha256"],
        contract_sha256=result["contract_sha256"],
        key_sha256=result["key_sha256"],
        bindings=result["bindings"], result=result["receipt_summary"])


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("run_dir", type=pathlib.Path)
    ap.add_argument("--freeze-root", type=pathlib.Path, required=True)
    ap.add_argument("--freeze-manifest", type=pathlib.Path)
    ap.add_argument("--expected-freeze-sha256")
    ap.add_argument("--out", type=pathlib.Path, required=True)
    ap.add_argument("--receipt", type=pathlib.Path)
    ap.add_argument("--issued-utc",
                    default=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"))
    args = ap.parse_args(argv)
    for out in (args.out, args.receipt):
        if out is not None and out.exists():
            print(json.dumps({"state": "FAIL_CLOSED",
                              "reason": f"refusing to overwrite {out}"}))
            return 1
    result = evaluate_run(args.run_dir, args.freeze_root, args.freeze_manifest,
                          args.expected_freeze_sha256)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("x", encoding="utf-8") as fh:
        json.dump(result, fh, indent=2, ensure_ascii=False, allow_nan=False)
        fh.write("\n")
    if args.receipt:
        receipt = make_receipt(result, args.issued_utc)
        args.receipt.parent.mkdir(parents=True, exist_ok=True)
        with args.receipt.open("x", encoding="utf-8") as fh:
            json.dump(receipt, fh, indent=2, ensure_ascii=False, allow_nan=False)
            fh.write("\n")
    print(json.dumps({"classification": result["classification"],
                      "gate_pass": result["gate_pass"],
                      "issues": len(result["issues"])}))
    return 0 if result["gate_pass"] else 1


if __name__ == "__main__":
    sys.exit(main())
