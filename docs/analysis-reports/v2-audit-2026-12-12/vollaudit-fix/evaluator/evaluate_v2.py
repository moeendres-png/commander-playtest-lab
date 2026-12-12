#!/usr/bin/env python3
"""Stage-aware V2 evaluator (Lane B, 2026-12-12) — F17/F18/F19/F20.

Kompatibel mit dem EINGEFRORENEN Vertrag
contract/05-evaluation-contract.frozen.json (preflight/pilot/staffing/
classification_cap/...), nicht mit dem Legacy-Testvertrag. Regeln:
- Schwellen kommen AUSSCHLIESSLICH aus der Vertragsdatei, die im
  einheitlichen Freeze-Manifest hash-gebunden ist. Run-Overrides /
  Inline-Schwellen werden abgelehnt (F19). Schwellenänderung =>
  anderer Vertrags-Hash => Manifest-Mismatch => kein PASS.
- expected_freeze_sha256 (extern vorab fixiert) ist PFLICHT; fehlt er
  oder weicht er ab, ist gate_pass=False (F18).
- Kein PASS ohne separates G_hol (preflight 6, pilot 24 je Deck/Rater,
  eigene Session nach Hauptlauf) und ohne Anker (pilot 12/Deck,
  6 weak + 6 strong, disjunkt zum 48er-Nenner) (F20).
- Im Nachfolger zählen nur unabhängig belegte Modellfamilien aus dem
  extern gebundenen Sitzungs-Ledger. Die Slots sind reine Rollen.
- Klassifikation gedeckelt auf classification_cap des Vertrags,
  G12 NOT_ESTABLISHED, release immer BLOCKED_MANUAL_RELEASE_REVIEW.
Run-Format: siehe README.md. Nur Stdlib + gebündelter Validator.
"""
from __future__ import annotations
import argparse, itertools, json, math, pathlib, re, statistics as st, sys
from datetime import datetime, timedelta, timezone
from decimal import Decimal

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "validator"))
from freeze_unified import verify_manifest as verify_unified, sha256_bytes  # noqa
from freeze_successor import SCHEMA as SUCCESSOR_SCHEMA, verify_successor  # noqa
from pilot_schedule import plan_sessions, verify_schedule  # noqa
from v2core import parse_json_strict, parse_jsonl_strict, vectors_equal  # noqa
from validate_v2 import band, round5, validate_answers, ROLES  # noqa

CONTRACT_KEYS = {"schema", "status", "decks", "model_ids", "context_ids",
                 "raters_per_deck", "min_families", "expected_families",
                 "staffing", "human_holdout", "allow_undetermined_controls",
                 "classification_cap", "note", "preflight", "pilot",
                 "sessions_total"}
FAMILY_LABEL = {"Anthropic": ("claude", "anthropic"),
                "OpenAI": ("gpt", "chatgpt", "openai"),
                "Google": ("gemini", "google")}

def parse_utc(v):
    if not isinstance(v, str): return None
    try: dt = datetime.fromisoformat(v.replace("Z", "+00:00"))
    except ValueError: return None
    return dt.astimezone(timezone.utc) if dt.tzinfo else None

def icc_2_1(rows):
    n, k = len(rows), len(rows[0]) if rows else 0
    if n < 2 or k < 2 or any(len(r) != k for r in rows): return None
    rm = [st.mean(r) for r in rows]; cm = [st.mean(r[j] for r in rows) for j in range(k)]
    g = st.mean(rm)
    msr = k * sum((x-g)**2 for x in rm) / (n-1)
    msc = n * sum((x-g)**2 for x in cm) / (k-1)
    mse = sum((rows[i][j]-rm[i]-cm[j]+g)**2 for i in range(n) for j in range(k)) / ((n-1)*(k-1))
    den = msr + (k-1)*mse + k*(msc-mse)/n
    return None if msr <= 1e-12 or den <= 1e-12 else (msr-mse)/den

def agreement(rows):
    diffs = [abs(a-b) for r in rows for a, b in itertools.combinations(r, 2)]
    return {"n_triads": len(rows), "icc_2_1": icc_2_1(rows),
            "median_abs_diff": st.median(diffs) if diffs else None,
            "ge15_fraction": (sum(d >= 15 for d in diffs)/len(diffs) if diffs else None)}

def sensitivity(deck, profiles):
    base_w = [Decimal(x) for x in (("0.50","0.25","0.25","0.25") if deck == "tam"
              else ("0.45","0.25","0.30","0.375"))]
    keys = ("K1", "K2", "K4", "K3")
    def scores(w):
        return [round5(st.median([min(Decimal(100), max(Decimal(0),
                sum(wi*Decimal(c[k]) for wi, k in zip(w, keys))))
                for c in ks])) for ks in profiles]
    base, out = scores(base_w), []
    for i, key in enumerate(keys):
        for f in ("0.8", "1.2"):
            w = list(base_w); w[i] *= Decimal(f)
            t = sum(w[:3]); w = [x/t for x in w[:3]] + [w[3]]
            vals = scores(w)
            out.append({"variant": f"{key}x{f}", "n": len(base),
                        "band_changes": sum(band(a) != band(b) for a, b in zip(base, vals)),
                        "jumps_ge10": sum(abs(a-b) >= 10 for a, b in zip(base, vals))})
    return out

def _load_bound(base, entry, issues, ident, want_json=True):
    if not isinstance(entry, dict) or not isinstance(entry.get("file"), str) \
            or not isinstance(entry.get("sha256"), str):
        issues.append(f"BAD_FILE_REF:{ident}"); return None, None
    target = (base / entry["file"]).resolve()
    if not target.is_relative_to(base.resolve()):
        issues.append(f"PATH_ESCAPE:{ident}"); return None, None
    if not target.is_file():
        issues.append(f"MISSING_FILE:{ident}:{entry['file']}"); return None, None
    data = target.read_bytes()
    if sha256_bytes(data) != entry["sha256"]:
        issues.append(f"HASH_MISMATCH:{ident}:{entry['file']}"); return data, None
    if not want_json: return data, None
    try: return data, parse_json_strict(data.decode(), entry["file"])
    except (ValueError, UnicodeDecodeError) as e:
        issues.append(f"INVALID_JSON:{ident}:{e}"); return data, None

def check_frozen_contract(contract, issues, *, successor=False):
    if not isinstance(contract, dict) or set(contract) != CONTRACT_KEYS:
        issues.append("CONTRACT_KEYS_MISMATCH"); return False
    if contract["schema"] != "EVALUATION_CONTRACT_V2": issues.append("CONTRACT_SCHEMA")
    if contract["decks"] != ["tam", "chulane"]: issues.append("CONTRACT_DECKS")
    staffing = ({"A": "ISOLATED_LOCAL", "B": "EXTERNAL_SLOT_B", "C": "EXTERNAL_SLOT_C"}
                if successor else {"A": "Anthropic", "B": "OpenAI", "C": "Google"})
    if contract["staffing"] != staffing:
        issues.append("CONTRACT_STAFFING")
    if contract["human_holdout"] != "NOT_ESTABLISHED": issues.append("CONTRACT_G12")
    if contract["allow_undetermined_controls"] is not False:
        issues.append("CONTRACT_UNDETERMINED_ALLOWED")
    if contract["sessions_total"] != 57: issues.append("CONTRACT_SESSIONS")
    return not issues

def validate_ghol_rows(rows, expected_ids, deck):
    errs, seen = [], []
    want = {"oracle_id", "holistic", "primary_role", "reason", "confidence", "uncertainty"}
    for i, r in enumerate(rows):
        if not isinstance(r, dict) or set(r) != want:
            errs.append(f"GHOL_FIELDS:row{i}"); continue
        seen.append(r["oracle_id"]); h = r["holistic"]
        if h is not None and not (type(h) is int and 0 <= h <= 100 and h % 5 == 0):
            errs.append(f"GHOL_GRID:{r['oracle_id']}")
        if r["primary_role"] not in ROLES[deck]: errs.append(f"GHOL_ROLE:{r['oracle_id']}")
        if r["confidence"] not in ("high", "medium", "low"):
            errs.append(f"GHOL_CONFIDENCE:{r['oracle_id']}")
        if not isinstance(r["reason"], str) or not r["reason"].strip():
            errs.append(f"GHOL_REASON:{r['oracle_id']}")
        if (h is None or r["confidence"] in ("medium", "low")) and \
                not (isinstance(r["uncertainty"], str) and r["uncertainty"].strip()):
            errs.append(f"GHOL_UNCERTAINTY:{r['oracle_id']}")
    if sorted(seen) != sorted(expected_ids) or len(seen) != len(set(seen)):
        errs.append("GHOL_ID_SET_MISMATCH")
    return errs


def successor_semantic_label(finding):
    if not isinstance(finding, dict) or set(finding) != {
        "rule_mechanics", "reason_verdict", "score_plausibility",
    }:
        raise ValueError("semantic axes required")
    rule, reason, score = (finding[key] for key in (
        "rule_mechanics", "reason_verdict", "score_plausibility",
    ))
    if rule not in ("CORRECT", "FALSE", "INCOMPLETE", "UNKNOWN") \
            or reason not in ("PASS", "B_MINOR", "A_MATERIAL", "HOLD_DECISION_VALID") \
            or score not in ("NOT_ASSESSED", "QUESTION_UNPROVEN", "SUPPORTED", "UNSUPPORTED"):
        raise ValueError("unknown semantic classification")
    if rule == "FALSE" or reason == "A_MATERIAL":
        return "FAIL"
    if rule == "CORRECT" and reason == "PASS":
        return "PASS"
    return "HOLD"

def evaluate_run(run_dir, freeze_root, expected_freeze_sha256=None,
                 freeze_manifest=None, *, session_ledger=None,
                 expected_session_ledger_sha256=None):
    run_dir, freeze_root = pathlib.Path(run_dir).resolve(), pathlib.Path(freeze_root).resolve()
    issues, result = [], {"schema": "EVALUATION_RESULT_V2_STAGE",
        "release": "BLOCKED_MANUAL_RELEASE_REVIEW",
        "calibration": "NOT_ESTABLISHED", "human_holdout": "NOT_ESTABLISHED",
        "decks": {}, "gate_pass": False}
    # --- F18: externer Freeze-Hash Pflicht -------------------------------
    mpath = pathlib.Path(freeze_manifest) if freeze_manifest else \
        freeze_root / "freeze-manifest.unified.json"
    freeze_sha, manifest = None, None
    try:
        raw = mpath.read_bytes(); freeze_sha = sha256_bytes(raw)
        manifest = parse_json_strict(raw.decode(), str(mpath))
    except (OSError, ValueError) as e:
        issues.append(f"FREEZE_UNREADABLE:{e}")
    result["freeze_manifest_sha256"] = freeze_sha
    if not expected_freeze_sha256 or not re.fullmatch(r"[a-f0-9]{64}",
                                                       str(expected_freeze_sha256)):
        issues.append("EXTERNAL_FREEZE_HASH_MISSING")
    elif freeze_sha != expected_freeze_sha256:
        issues.append("EXTERNAL_FREEZE_HASH_MISMATCH")
    successor = isinstance(manifest, dict) and manifest.get("schema") == SUCCESSOR_SCHEMA
    if manifest is not None:
        verifier = verify_successor if successor else verify_unified
        issues += [f"FREEZE:{e}" for e in verifier(freeze_root, manifest)]
    if issues:
        result.update(issues=issues, classification="FAIL_CLOSED")
        return result
    # --- Vertrag nur aus hash-gebundener Komponente (F17/F19) ------------
    contract, contract_raw = None, None
    if manifest and isinstance(manifest.get("components"), dict):
        centry = manifest["components"].get("contract") or {}
        cpath = freeze_root / str(centry.get("path", ""))
        try:
            contract_raw = cpath.read_bytes()
            if sha256_bytes(contract_raw) != centry.get("sha256"):
                raise ValueError("hash mismatch")
            contract = parse_json_strict(contract_raw.decode("utf-8"), "contract")
        except (OSError, ValueError):
            issues.append("CONTRACT_NOT_HASH_BOUND")
    if contract is not None:
        if not check_frozen_contract(contract, issues, successor=successor):
            result.update(issues=issues, classification="FAIL_CLOSED")
            return result
        result["contract_sha256"] = sha256_bytes(contract_raw)
        result["classification_cap"] = contract.get("classification_cap")
    # --- Run --------------------------------------------------------------
    try: run = parse_json_strict((run_dir / "run.json").read_text(), "run.json")
    except (OSError, ValueError) as e:
        issues.append(f"RUN_UNREADABLE:{e}"); run = {}
    if not isinstance(run, dict): run = {}
    if set(run) != {"schema", "run_id", "stage", "contract_ref", "key", "decks"}:
        issues.append("RUN_KEYS_MISMATCH:no_inline_thresholds_allowed")
    if run.get("schema") != "RATING_RUN_V2_STAGE": issues.append("RUN_SCHEMA")
    stage = run.get("stage")
    if stage not in ("preflight", "pilot"): issues.append("RUN_STAGE")
    result.update(run_id=run.get("run_id"), stage=stage)
    # contract_ref muss exakt die gebundene Vertrags-SHA nennen
    cref = run.get("contract_ref") or {}
    if contract is not None and cref.get("sha256") != result.get("contract_sha256"):
        issues.append("RUN_CONTRACT_REF_MISMATCH")
    _, key = _load_bound(run_dir, run.get("key"), issues, "<key>")
    key_decks = (key or {}).get("decks") or {}
    if not isinstance(key, dict) or key.get("schema") != "REFERENCE_KEY_V2":
        issues.append("BAD_KEY"); key_decks = {}
    if contract is None or stage not in ("preflight", "pilot"):
        result["issues"] = issues; result["classification"] = "FAIL_CLOSED"
        return result
    attested = {}
    if successor:
        try:
            plan_entry = manifest["components"]["session_plan"]
            plan_file = (freeze_root / plan_entry["path"]).read_bytes()
            if sha256_bytes(plan_file) != plan_entry["sha256"]:
                raise ValueError("session plan changed")
            plan = parse_json_strict(plan_file.decode("utf-8"), "session-plan")
            for session in plan_sessions(plan).values():
                deck = session["deck"]
                if (session["model_id"] != contract["model_ids"][deck]
                        or session["context_id"] != contract["context_ids"][deck]):
                    raise ValueError("plan context mismatch")
            receipt_bytes = pathlib.Path(session_ledger).read_bytes() if session_ledger else b""
            if not receipt_bytes or sha256_bytes(receipt_bytes) != expected_session_ledger_sha256:
                raise ValueError("externally verified session ledger required")
            ledger = parse_json_strict(receipt_bytes.decode("utf-8"), "session-ledger")
            if not isinstance(ledger, dict) or set(ledger) != {
                "schema", "freeze_manifest_sha256", "reference_key_sha256", "sessions",
            } \
                    or ledger["schema"] != "V2_AUTHENTICATED_SESSION_LEDGER_V1" \
                    or ledger["freeze_manifest_sha256"] != freeze_sha:
                raise ValueError("session ledger not bound to freeze")
            if ledger["reference_key_sha256"] != (run.get("key") or {}).get("sha256"):
                raise ValueError("reference key not attested in session ledger")
            schedule = verify_schedule(plan, ledger["sessions"], stage)
            result["session_schedule"] = schedule
            issues.extend(schedule["issues"])
            attested = {rec["session_key"]: rec for rec in ledger["sessions"]}
        except (OSError, ValueError, UnicodeDecodeError):
            issues.append("SUCCESSOR_SESSION_AUTHORITY_UNVERIFIED")
        if issues:
            result.update(issues=issues, classification="FAIL_CLOSED")
            return result
    spec = contract[stage]; sessions = {}
    for deck in contract["decks"]:
        gates, metrics = {}, {}
        drec = (run.get("decks") or {}).get(deck) or {}
        raters = drec.get("raters") if isinstance(drec, dict) else None
        if not isinstance(raters, list) or len(raters) != contract["raters_per_deck"]:
            issues.append(f"RATER_COUNT:{deck}"); raters = raters or []
        # Anker (nur pilot): 12, 6/6, disjunkt zum Nenner
        anchor_ids, anchor_labels = [], {}
        if stage == "pilot":
            _, adoc = _load_bound(run_dir, drec.get("anchors"), issues, f"{deck}:anchors")
            anchors = (adoc or {}).get("anchors") if isinstance(adoc, dict) else None
            if not isinstance(anchors, list):
                issues.append(f"ANCHORS_MISSING:{deck}"); anchors = []
            for a in anchors:
                if not isinstance(a, dict) or set(a) != {"oracle_id", "label",
                        "criteria_codes", "selector", "checker", "timestamp_utc"} \
                        or a.get("label") not in ("weak", "strong") \
                        or not a.get("criteria_codes") \
                        or a.get("selector") in (None, a.get("checker")):
                    issues.append(f"ANCHOR_BAD:{deck}:{a.get('oracle_id') if isinstance(a,dict) else '?'}")
                    continue
                anchor_ids.append(a["oracle_id"]); anchor_labels[a["oracle_id"]] = a["label"]
            gates["anchors"] = (len(anchor_ids) == spec["anchors_per_deck"]
                and len(set(anchor_ids)) == len(anchor_ids)
                and list(anchor_labels.values()).count("weak") == 6
                and list(anchor_labels.values()).count("strong") == 6)
            metrics["anchors"] = {"n": len(anchor_ids),
                "weak": list(anchor_labels.values()).count("weak"),
                "strong": list(anchor_labels.values()).count("strong")}
        want_tags = {"cards", "mechanics", "pairs", "ghol"} | \
            ({"edges", "retest"} if stage == "pilot" and deck == "chulane"
             else {"retest"} if stage == "pilot" else set())
        families, per_rater = {}, []
        for rater in raters:
            if not isinstance(rater, dict): issues.append(f"BAD_RATER:{deck}"); continue
            rid, slot = rater.get("rater_id"), rater.get("slot")
            # Familie nur exakt Staffing + Label (F13/F14)
            want_fam = contract["staffing"].get(slot)
            tokens = set(re.findall(r"[a-z0-9]+",
                         str(rater.get("model_name", "")).casefold()))
            known_tokens = {name for name, markers in FAMILY_LABEL.items() if tokens & set(markers)}
            if successor:
                attestation = attested.get(f"{deck}-{stage}-cards-{slot}")
                if attestation is None or not want_fam:
                    issues.append(f"FAMILY_UNVERIFIED:{deck}:{rid}:counts_0")
                else:
                    families.setdefault(attestation["verified_model_family"], []).append(rid)
            elif rater.get("family") != want_fam or known_tokens != {want_fam} \
                    or not isinstance(rater.get("family_evidence"), str) \
                    or not rater["family_evidence"].strip():
                issues.append(f"FAMILY_UNVERIFIED:{deck}:{rid}:counts_0")
            else: families.setdefault(want_fam, []).append(rid)
            outputs = rater.get("outputs") or {}
            if set(outputs) != want_tags:
                issues.append(f"OUTPUT_SET:{deck}:{rid}:"
                              f"missing={sorted(want_tags-set(outputs))}:"
                              f"extra={sorted(set(outputs)-want_tags)}")
            rec = {"rater_id": rid, "tags": {}, "intervals": {}}
            for tag in sorted(want_tags & set(outputs)):
                entry, ident = outputs[tag], f"{deck}:{rid}:{tag}"
                if not isinstance(entry, dict) or set(entry) != {
                        "file", "sha256", "packet_file", "packet_sha256",
                        "session_id", "started_utc", "ended_utc"}:
                    issues.append(f"BAD_OUTPUT:{ident}"); continue
                sid = entry["session_id"]
                if sid in sessions: issues.append(f"DUPLICATE_SESSION:{ident}")
                sessions[sid] = ident
                s_, e_ = parse_utc(entry["started_utc"]), parse_utc(entry["ended_utc"])
                if successor:
                    auth = attested.get(f"{deck}-{stage}-{tag}-{slot}")
                    if not auth or (sid, entry["packet_sha256"], entry["sha256"], s_, e_) != (
                        auth["session_id"], auth["packet_sha256"], auth["response_sha256"],
                        parse_utc(auth["started_utc"]), parse_utc(auth["ended_utc"]),
                    ):
                        issues.append(f"SESSION_AUTHORITY_MISMATCH:{ident}")
                if s_ is None or e_ is None or s_ > e_:
                    issues.append(f"BAD_TIME:{ident}")
                else: rec["intervals"][tag] = (s_, e_)
                raw, _ = _load_bound(run_dir, entry, issues, ident, want_json=False)
                _, packet = _load_bound(run_dir, {"file": entry["packet_file"],
                    "sha256": entry["packet_sha256"]}, issues, ident + ":packet")
                rows = []
                if raw is not None:
                    try: rows, ri = parse_jsonl_strict(raw.decode(), entry["file"])
                    except UnicodeDecodeError: ri = []
                    issues += [f"{i['code']}:{ident}:{i['id']}" for i in ri.items] \
                        if hasattr(ri, "items") else []
                normalized = {}
                if tag == "ghol":
                    exp_ids = (packet or {}).get("oracle_ids") or []
                    issues += [f"{e}:{ident}" for e in
                               validate_ghol_rows(rows, exp_ids, deck)]
                    normalized = {r["oracle_id"]: r for r in rows if isinstance(r, dict)}
                    rec["ghol_expected"] = exp_ids
                elif isinstance(packet, dict):
                    kind = {"cards": "pilot", "retest": "retest"}.get(tag, tag)
                    rep = validate_answers(packet, rows,
                            contract["model_ids"][deck], deck, kind)
                    issues += [f"{i['code']}:{ident}:{i['id']}" for i in rep["issues"]]
                    normalized = rep["normalized"]
                rec["tags"][tag] = {"normalized": normalized,
                                    "packet": packet if isinstance(packet, dict) else {},
                                    "entry": entry}
            # G_hol eigene Session NACH Hauptlauf
            iv = rec["intervals"]
            if "ghol" in iv and "cards" in iv and iv["ghol"][0] < iv["cards"][1]:
                issues.append(f"GHOL_NOT_AFTER_MAIN:{deck}:{rid}")
            if stage == "pilot" and "retest" in iv:
                others = [v for t, v in iv.items() if t != "retest"]
                if others and iv["retest"][0] < max(e for _, e in others) + \
                        timedelta(hours=spec["retest_min_gap_hours"]):
                    issues.append(f"RETEST_NOT_SEPARATED:{deck}:{rid}")
            _, audit = _load_bound(run_dir, rater.get("semantic_audit"),
                                   issues, f"{deck}:{rid}:audit")
            rec["audit"] = audit if isinstance(audit, dict) else {}
            if isinstance(audit, dict):
                if audit.get("reviewer") in (None, rid):
                    issues.append(f"AUDIT_NOT_INDEPENDENT:{deck}:{rid}")
                want_bound = {t: outputs[t].get("sha256") for t in want_tags
                              if isinstance(outputs.get(t), dict)}
                if audit.get("bound_output_sha256") != want_bound:
                    issues.append(f"AUDIT_BINDING:{deck}:{rid}")
            per_rater.append(rec)
        gates["family_diversity"] = len(families) >= contract["min_families"]
        metrics["families"] = {k: sorted(v) for k, v in sorted(families.items())}
        # Semantic labels coverage + no FAIL
        sem_fail, score_questions = [], set()
        for rec in per_rater:
            for tag, data in rec["tags"].items():
                audit_labels = rec["audit"].get("labels") or {}
                lab = audit_labels.get(tag) or {}
                if successor and isinstance(lab, dict):
                    classified = {}
                    for ident, finding in lab.items():
                        try:
                            classified[ident] = successor_semantic_label(finding)
                        except ValueError:
                            issues.append(f"BAD_SEMANTIC_AXES:{deck}:{rec['rater_id']}:{tag}")
                            continue
                        if tag == "cards" and finding["score_plausibility"] == "UNSUPPORTED":
                            score_questions.add(ident)
                    lab = audit_labels[tag] = classified
                want_ids = set(data["normalized"])
                if set(lab) != want_ids:
                    issues.append(f"AUDIT_COVERAGE:{deck}:{rec['rater_id']}:{tag}")
                sem_fail += [[rec["rater_id"], tag, i] for i, v in lab.items() if v == "FAIL"]
                if any(v not in ("PASS", "HOLD", "FAIL") for v in lab.values()):
                    issues.append(f"BAD_AUDIT_LABEL:{deck}:{rec['rater_id']}:{tag}")
        gates["semantic_no_fail"] = not sem_fail
        metrics["semantic_failures"] = sem_fail
        if successor:
            metrics["unsupported_scores_for_adjudication"] = sorted(score_questions)
        def labels(rec, tag): return ((rec["audit"].get("labels") or {}).get(tag)) or {}
        # Karten: Nenner ohne Anker
        pilot_sets, packet_sets = [], []
        for rec in per_rater:
            cards = (rec["tags"].get("cards") or {}).get("packet", {}).get("cards") or []
            packet_sets.append({c["oracle_id"] for c in cards if isinstance(c, dict)})
            pilot_sets.append(set((rec["tags"].get("cards") or {})
                                  .get("normalized", {})) - set(anchor_ids))
        want_packet = spec["cards_per_deck"] + (spec.get("anchors_per_deck", 0)
                                                if stage == "pilot" else 0)
        if any(len(s) != want_packet for s in packet_sets):
            issues.append(f"CARD_PACKET_N:{deck}:want={want_packet}")
        if stage == "pilot" and any(not set(anchor_ids) <= s for s in packet_sets):
            issues.append(f"ANCHORS_NOT_IN_PACKET:{deck}")
        if pilot_sets and any(s != pilot_sets[0] for s in pilot_sets):
            issues.append(f"PILOT_SET_MISMATCH:{deck}")
        all_ids = pilot_sets[0] if pilot_sets else set()
        if len(all_ids) != spec["cards_per_deck"]:
            issues.append(f"PILOT_DENOMINATOR:{deck}:{len(all_ids)}!={spec['cards_per_deck']}")
        complete = [oid for oid in sorted(all_ids) if per_rater and all(
            (r["tags"]["cards"]["normalized"].get(oid) or {}).get("status") == "RATED"
            and labels(r, "cards").get(oid) == "PASS" for r in per_rater)]
        all_rated = [oid for oid in sorted(all_ids) if per_rater and all(
            (r["tags"]["cards"]["normalized"].get(oid) or {}).get("status") == "RATED"
            for r in per_rater)]
        def srows(ids): return [[r["tags"]["cards"]["normalized"][o]["score"]
                                 for r in per_rater] for o in ids]
        ag_c, ag_a = agreement(srows(complete)), agreement(srows(all_rated))
        metrics.update(complete_triads=len(complete), agreement_complete=ag_c,
                       agreement_all_rated=ag_a, pilot_denominator=len(all_ids))
        if stage == "preflight":
            gates["structure"] = len(complete) >= spec["min_complete_triads"]
        else:
            def ag_ok(ag): return ag["icc_2_1"] is not None and ag["icc_2_1"] >= spec["icc_min"] \
                and ag["median_abs_diff"] is not None and ag["median_abs_diff"] <= spec["median_abs_max"] \
                and ag["ge15_fraction"] is not None and ag["ge15_fraction"] <= spec["ge15_fraction_max"]
            gates["agreement"] = len(complete) >= spec["min_complete_triads"] \
                and ag_ok(ag_c) and ag_ok(ag_a)
            profiles = [[r["tags"]["cards"]["normalized"][o]["components"]
                         for r in per_rater] for o in complete]
            variants = sensitivity(deck, profiles) if profiles else []
            metrics["sensitivity_oat"] = variants
            gates["sensitivity"] = bool(variants) and all(
                v["n"] >= spec["min_complete_triads"] and v["band_changes"]/v["n"] <= 0.20
                and v["jumps_ge10"]/v["n"] <= 0.10 for v in variants)
        # G_hol-Gate: exakt spec je Rater, IDs Teilmenge Nenner (pilot) bzw.
        # Kartenmenge (preflight), vollstaendig numerisch oder HOLD-Grund
        ghol_ok, ghol_rows_n = bool(per_rater), 0
        for rec in per_rater:
            exp = rec.get("ghol_expected") or []
            rows = (rec["tags"].get("ghol") or {}).get("normalized", {})
            ghol_rows_n += len(rows)
            if len(exp) != spec["ghol_per_deck"] or len(rows) != spec["ghol_per_deck"] \
                    or not set(exp) <= all_ids:
                ghol_ok = False
                issues.append(f"GHOL_INCOMPLETE:{deck}:{rec['rater_id']}:"
                              f"{len(rows)}/{spec['ghol_per_deck']}")
        gates["ghol"] = ghol_ok
        metrics["ghol_rows"] = ghol_rows_n
        if stage == "pilot" and ghol_rows_n != spec["ghol_rows_per_deck"]:
            gates["ghol"] = False
        # Mechanik/Edges exakt gegen Key
        for tag in ("mechanics", "edges"):
            if tag == "edges" and not (stage == "pilot" and deck == "chulane"): continue
            kt = (key_decks.get(deck) or {}).get(tag) or {}
            per, undet = [], 0
            for rec in per_rater:
                data = rec["tags"].get(tag) or {"normalized": {}, "packet": {}}
                tids = [t["task_id"] for t in data["packet"].get("tasks", [])
                        if isinstance(t, dict)]
                if set(kt) != set(tids): issues.append(f"KEY_COVERAGE:{deck}:{tag}")
                correct = 0
                for tid in tids:
                    exp = (kt.get(tid) or {}).get("expected")
                    row = data["normalized"].get(tid)
                    if exp is None: undet += 1; continue
                    ok = False
                    if row and row.get("status") == "ANSWER":
                        if tag == "mechanics": ok = vectors_equal(row.get("answer"), exp)
                        else:
                            ans = row.get("answers") or {}
                            ok = set(ans) == set(exp) and all(
                                vectors_equal(ans[c], exp[c]) for c in exp)
                    correct += bool(ok)
                    if labels(rec, tag).get(tid) == "PASS" and not ok:
                        issues.append(f"PASS_LABEL_WRONG_VALUE:{deck}:{rec['rater_id']}:{tag}:{tid}")
                per.append({"rater_id": rec["rater_id"], "correct": correct,
                            "denominator": len(tids)})
            want_n = spec["mechanics_per_deck"] if tag == "mechanics" else spec["edges_chulane"]
            gates[tag] = bool(per) and undet == 0 and all(
                p["correct"] == p["denominator"] == want_n for p in per)
            metrics[tag] = per
        # Paare
        pk = (key_decks.get(deck) or {}).get("pairs") or {}
        directed = {t: v for t, v in pk.items() if v.get("expected") in ("L", "R")}
        ties = {t: v for t, v in pk.items() if v.get("expected") == "TIE"}
        pair_per, inversions = [], []
        for rec in per_rater:
            data = rec["tags"].get("pairs") or {"normalized": {}, "packet": {}}
            tids = [t["task_id"] for t in data["packet"].get("tasks", [])
                    if isinstance(t, dict)]
            if set(pk) != set(tids): issues.append(f"KEY_COVERAGE:{deck}:pairs")
            canon = {}
            for tid in tids:
                a_side = ((pk.get(tid) or {}).get("a_side") or {}).get(rec["rater_id"])
                if a_side not in ("L", "R"):
                    issues.append(f"KEY_A_SIDE:{deck}:{rec['rater_id']}:{tid}"); continue
                ch = (data["normalized"].get(tid) or {}).get("choice")
                canon[tid] = a_side if ch == "A" else \
                    ("R" if a_side == "L" else "L") if ch == "B" else ch
                if tid in directed and pk[tid].get("strict_dominance") \
                        and canon[tid] in ("L", "R") and canon[tid] != directed[tid]["expected"]:
                    inversions.append([rec["rater_id"], tid])
            pair_per.append({"rater_id": rec["rater_id"],
                "directed_correct": sum(canon.get(t) == v["expected"] for t, v in directed.items()),
                "directed_n": len(directed),
                "tie_correct": sum(canon.get(t) == "TIE" for t in ties),
                "tie_n": len(ties)})
        metrics["pairs"] = {"per_rater": pair_per, "inversions": inversions}
        if stage == "preflight":
            gates["pairs"] = bool(pair_per) and all(
                p["directed_n"] + p["tie_n"] + 2 == spec["pairs_per_deck"]
                and p["directed_correct"] == p["directed_n"]
                and p["tie_correct"] == p["tie_n"] for p in pair_per) and not inversions
        else:
            dmin = int(spec["pair_directed_min_correct"].split("/")[0])
            tmin = int(spec["pair_tie_min"].split("/")[0])
            gates["pairs"] = bool(pair_per) and all(
                sum(p["directed_correct"] for p in pair_per) >= dmin
                and sum(p["tie_correct"] for p in pair_per) >= tmin
                for _ in [0]) and len(inversions) <= spec["pair_directed_max_inversions"]
            metrics["pairs"].update(directed_total=sum(p["directed_correct"] for p in pair_per),
                                    tie_total=sum(p["tie_correct"] for p in pair_per))
        # Retest + Adjudikation (pilot)
        if stage == "pilot":
            retest_per = []
            for rec in per_rater:
                pilot_rows = rec["tags"]["cards"]["normalized"]
                retest = (rec["tags"].get("retest") or {}).get("normalized", {})
                if len(retest) != spec["retest_n"] or not set(retest) <= all_ids:
                    issues.append(f"RETEST_SET:{deck}:{rec['rater_id']}")
                pairs_ = [abs(pilot_rows[o]["score"] - r["score"])
                          for o, r in retest.items()
                          if (pilot_rows.get(o) or {}).get("status") == "RATED"
                          and r.get("status") == "RATED"
                          and labels(rec, "cards").get(o) == "PASS"
                          and labels(rec, "retest").get(o) == "PASS"]
                retest_per.append({"rater_id": rec["rater_id"], "usable": len(pairs_),
                    "median_abs": st.median(pairs_) if pairs_ else None,
                    "within_10": sum(d <= 10 for d in pairs_)})
            metrics["retest"] = retest_per
            gates["retest"] = bool(retest_per) and all(
                p["usable"] >= spec["retest_min_usable"]
                and p["within_10"] >= spec["retest_min_within_10"]
                and p["median_abs"] is not None
                and p["median_abs"] <= spec["retest_median_abs_max"] for p in retest_per)
            holistic_questions = set()
            if successor:
                for rec in per_rater:
                    cards = rec["tags"]["cards"]["normalized"]
                    holistic = (rec["tags"].get("ghol") or {}).get("normalized", {})
                    for oid, row in holistic.items():
                        score = (cards.get(oid) or {}).get("score")
                        h = row.get("holistic")
                        if oid in complete and score is not None and h is not None and abs(score - h) >= 15:
                            holistic_questions.add(oid)
                metrics["holistic_disagreement_for_adjudication"] = sorted(holistic_questions)
            flagged = sorted(score_questions | holistic_questions | {o for o in complete if max(
                r["tags"]["cards"]["normalized"][o]["score"] for r in per_rater) - min(
                r["tags"]["cards"]["normalized"][o]["score"] for r in per_rater) >= 15
                or any(r["tags"]["cards"]["normalized"][o].get("flags") for r in per_rater)})
            metrics["adjudication_required"] = flagged
            resolved = set()
            if flagged:
                _, adj = _load_bound(run_dir, drec.get("adjudication"),
                                     issues, f"{deck}:adjudication")
                cases = (adj or {}).get("cases") or {}
                if set(cases) != set(flagged): issues.append(f"ADJUDICATION_SET:{deck}")
                resolved = {i for i, v in cases.items() if isinstance(v, dict)
                            and v.get("status") == "PASS" and v.get("reason")}
            gates["adjudication"] = set(flagged) == resolved
            # Anker-Metrik (kein erfundener Schwellen-Gate; Vollstaendigkeit oben)
            med = {}
            for lab in ("weak", "strong"):
                vals = [r["tags"]["cards"]["normalized"][o]["score"]
                        for o, l in anchor_labels.items() if l == lab
                        for r in per_rater
                        if (r["tags"]["cards"]["normalized"].get(o) or {}).get("status") == "RATED"]
                med[lab] = st.median(vals) if vals else None
            metrics["anchor_median_score"] = med
        result["decks"][deck] = {"gates": gates, "metrics": metrics}
    gates_pass = bool(result["decks"]) and all(
        all(g.values()) for g in (d["gates"] for d in result["decks"].values()))
    result["gates_pass"] = gates_pass
    result["gate_pass"] = gates_pass and not issues
    result["issues"] = issues
    result["classification"] = (contract["classification_cap"]
        if result["gate_pass"] else
        "FAIL_CLOSED" if issues else "HOLD_GATES_NOT_MET")
    return result

def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("run_dir", type=pathlib.Path)
    ap.add_argument("--freeze-root", type=pathlib.Path, default=HERE)
    ap.add_argument("--freeze-manifest", type=pathlib.Path)
    ap.add_argument("--expected-freeze-sha256", required=True,
                    help="extern vorab fixierter Freeze-Hash (Pflicht, F18)")
    ap.add_argument("--session-ledger", type=pathlib.Path)
    ap.add_argument("--expected-session-ledger-sha256")
    ap.add_argument("--out", type=pathlib.Path, required=True)
    a = ap.parse_args(argv)
    if a.out.exists():
        print(json.dumps({"state": "FAIL_CLOSED", "reason": "refusing overwrite"}))
        return 1
    r = evaluate_run(a.run_dir, a.freeze_root, a.expected_freeze_sha256,
                     a.freeze_manifest, session_ledger=a.session_ledger,
                     expected_session_ledger_sha256=a.expected_session_ledger_sha256)
    a.out.parent.mkdir(parents=True, exist_ok=True)
    with a.out.open("x") as fh: json.dump(r, fh, indent=2); fh.write("\n")
    print(json.dumps({"classification": r["classification"],
                      "gate_pass": r["gate_pass"], "issues": len(r["issues"])}))
    return 0 if r["gate_pass"] else 1

if __name__ == "__main__":
    sys.exit(main())
