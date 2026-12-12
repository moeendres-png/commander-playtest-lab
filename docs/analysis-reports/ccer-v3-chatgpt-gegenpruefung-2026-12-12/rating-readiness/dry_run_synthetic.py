#!/usr/bin/env python3
"""SYNTHETIC end-to-end dry run: Validator -> Sampler -> Harness.

CPL-CCER-V3-HYBRID, rating-readiness 2026-12-12. This is NOT a pilot,
NOT a rating and NOT production. Every card, signal, judgment and
reference value below is invented (SYN-* ids, deterministic formulas);
no real card data is read. Production stays BLOCKED, calibration
NOT_ESTABLISHED, all real gates NOT_RUN.

What the chain proves (and only this):
  1. b2-validator evaluate() classifies synthetic records into
     DELTA_POS / DELTA_NEG / DELTA_ZERO / DELTA_UNKNOWN (delta=None,
     BLIND_ONLY) -- the delta_class the sampler stratifies on comes
     from the validator, not from a hand-written label.
  2. b3-tooling Sampler draws the frozen stage sizes (24/48/120/120,
     60 pairs, 12 retest) per context, globally disjoint, from that
     validator-classified frame; a blind package passes the
     allowlist/deny-scan.
  3. b4-harness evaluates synthetic judgments on exactly the drawn
     calibration/method/retest/holdout ids with the UNCHANGED gate
     thresholds and MAE floors (no floor is lowered to make the
     synthetic run pass; the MAE outcome is whatever it is).

What it deliberately shows as NOT ready:
  * The sampler hard-rejects BR4, BR5, 5P (and BR2): those contexts
    are HOLD/UNKNOWN in today's tooling. The new pilot scope
    BR3/BR4/BR5 x 5P/6P (12 contexts) is therefore NOT drawable yet.
    Only BR3 x 6P runs here. No pooling workaround is applied.
  * Pair gates and G6 (rule false-statements) are not built in the
    harness; they are reported NOT_BUILT/UNKNOWN, never PASS.
  * The synthetic delta magnitude (Q-only, |delta| = 0.25) is below
    the MAE decidability floor mean|delta_eff| >= 1.0, so the MAE
    gate must come out UNKNOWN -- that is the honest result, not a
    defect to tune away.

Deterministic: fixed synthetic seed (not a secret), no clock, no
randomness outside the modules' seeded derivations. Two runs produce
byte-identical JSON.

Run:  python3 dry_run_synthetic.py [--bootstrap-b 10000] [--out file]
Stdlib only, Python >= 3.12.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import uuid
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
for _sub in ("b2-validator", "b3-tooling", "b4-harness"):
    sys.path.insert(0, str(ROOT / _sub))

import ccer_validator as validator
import harness
import sampler

LABEL = "SYNTHETIC — kein Pilot, keine Bewertung, Produktion BLOCKED"
SEED = b"synthetic-readiness-seed-not-a-secret"
FRAME_N_PER_CONTEXT = 800
# Target class pattern per 20 synthetic cards (validator-verified):
# UNKNOWN 5, ZERO 7, POS 4, NEG 4 -> per 800: 200/280/160/160, ample
# for the holdout quotas 30/42/24/24 without quota lowering.
PATTERN = (
    ["DELTA_UNKNOWN"] * 5 + ["DELTA_ZERO"] * 7 + ["DELTA_POS"] * 4 + ["DELTA_NEG"] * 4
)
CONFIG = validator.Config(quality_table=(("matched-good", 0.5), ("matched-weak", 0.25)))
DIG2 = "sha256:" + "b" * 64


def _uuid(syn_id: str) -> str:
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"synthetic:{syn_id}"))


def _digest(syn_id: str) -> str:
    return hashlib.sha256(f"digest|{syn_id}".encode()).hexdigest()


def _q_signal(
    card_uuid: str,
    digest: str,
    commander_uuid: str,
    source: str,
    lineage: str,
    group: str,
    assessment: str,
    bracket: int = 3,
    pod_size: int = 6,
) -> dict:
    # num = 2*q_i with q_i = +/-1 (validator consistency rule, Q den=2)
    qi = {"RECOMMENDED": 2, "RECOMMENDED_CUT": -2}[assessment]
    return {
        "channel": "Q",
        "oracle_id": card_uuid,
        "digest": "sha256:" + digest,
        "source": source,
        "family": "guide",
        "lineage": lineage,
        "snapshot": {"id": f"snap-{source}", "seq": 7, "digest": DIG2},
        "commander": [commander_uuid],
        "bracket": bracket,
        "strategy": {"id": "synthetic", "version": "0"},
        "pod_size": pod_size,
        "retrieved_at": "2026-12-12T00:00:00Z",
        "eligibility": {"declared": True, "reason_code": None},
        "num": qi,
        "den": 2,
        "effective_n": 1,
        "assessment": assessment,
        "independence_group": group,
    }


def _manifest(signals: list[dict]) -> dict:
    sources, seen = [], set()
    for s in signals:
        if s["source"] in seen:
            continue
        seen.add(s["source"])
        sources.append(
            {
                "source": s["source"],
                "family": s["family"],
                "channel": s["channel"],
                "method": "AGGREGATE",
                "cohort_kind": "COMPLETE_LIST_COHORT",
                "snapshot": dict(s["snapshot"]),
            }
        )
    return {
        "freeze_id": CONFIG.freeze_id,
        "sources": sources,
        "registries": {
            "lineages": sorted({s["lineage"] for s in signals}),
            "independence_groups": sorted({s["independence_group"] for s in signals}),
        },
    }


def validator_delta(
    syn_id: str,
    commander_uuid: str,
    target_class: str,
    bracket: int = 3,
    pod_size: int = 6,
) -> dict:
    """One synthetic record through the real validator.

    POS/NEG/ZERO are Q-only constructions (|delta| = 0.25 or measured
    0); UNKNOWN has no signal at all (delta=None, BLIND_ONLY). The
    returned class is derived from the validator result, and a
    mismatch against the target pattern is a hard error.
    """
    card_uuid, digest = _uuid(syn_id), _digest(syn_id)
    assessments = {
        "DELTA_POS": ["RECOMMENDED", "RECOMMENDED"],
        "DELTA_NEG": ["RECOMMENDED_CUT", "RECOMMENDED_CUT"],
        "DELTA_ZERO": ["RECOMMENDED", "RECOMMENDED_CUT"],
        "DELTA_UNKNOWN": [],
    }[target_class]
    signals = [
        _q_signal(
            card_uuid,
            digest,
            commander_uuid,
            f"syn-guide-{i}",
            f"syn-lin-{i}",
            f"syn-grp-{i}",
            a,
            bracket=bracket,
            pod_size=pod_size,
        )
        for i, a in enumerate(assessments)
    ]
    record = {
        "schema_id": "ccer-v3-hybrid",
        "schema_version": "2.0.0",
        "freeze_id": CONFIG.freeze_id,
        "card_oracle_id": card_uuid,
        "card_digest": "sha256:" + digest,
        "commander_oracle_ids": [commander_uuid],
        "commander_digest": DIG2,
        "bracket": bracket,
        "strategy": {"id": "synthetic", "version": "0"},
        "pod_size": pod_size,
        "h": 50,
        "signals": signals,
    }
    result = validator.evaluate(record, CONFIG, _manifest(signals))
    delta = result["delta"]
    derived = (
        "DELTA_UNKNOWN"
        if delta is None
        else "DELTA_ZERO"
        if delta == 0
        else "DELTA_POS"
        if delta > 0
        else "DELTA_NEG"
    )
    if derived != target_class:
        raise AssertionError(
            f"validator class {derived} != target {target_class} for {syn_id}"
        )
    return {"delta": delta, "g_status": result["g_status"], "delta_class": derived}


def build_frame() -> tuple[dict, dict[str, dict]]:
    """Synthetic BR3/6P frame (the only drawable cell today) whose
    delta_class labels all come from validator_delta()."""
    contexts, delta_by_id = [], {}
    for commander, prefix in (("TAM", "SYN-TAM"), ("Chulane", "SYN-CHU")):
        commander_uuid = _uuid(f"commander-{commander}")
        cards = []
        for i in range(FRAME_N_PER_CONTEXT):
            syn_id = f"{prefix}-{i:05d}"
            target = PATTERN[i % len(PATTERN)]
            checked = validator_delta(syn_id, commander_uuid, target)
            delta_by_id[syn_id] = checked
            h = int(hashlib.sha256(syn_id.encode()).hexdigest()[:8], 16)
            cards.append(
                {
                    "oracle_id": syn_id,
                    "card_digest": _digest(syn_id),
                    "primary_role": sampler.ROLES[i % len(sampler.ROLES)],
                    "flags": {
                        "weak": h % 5 == 0,
                        "new": h % 7 == 0,
                        "rare_mechanic": h % 9 == 0,
                    },
                    "delta_class": checked["delta_class"],
                }
            )
        contexts.append(
            {
                "context": {
                    "commander": commander,
                    "bracket": "B3",
                    "pod_size": 6,
                    "strategy_id": "synthetic",
                    "strategy_version": "0",
                    "snapshot_id": "synthetic",
                },
                "cards": cards,
            }
        )
    return {"contexts": contexts}, delta_by_id


def scope_probe() -> dict:
    """BR4/BR5/5P/BR2 must HOLD in today's sampler; the validator is
    context-generic (BR5/5P record evaluates) but that alone makes
    no cell drawable or claimable."""
    probe = {}
    for bracket, pod in (("B4", 6), ("B5", 6), ("B5", 5), ("B3", 5), ("B2", 6)):
        raw = {
            "commander": "TAM",
            "bracket": bracket,
            "pod_size": pod,
            "strategy_id": "synthetic",
            "strategy_version": "0",
            "snapshot_id": "synthetic",
        }
        try:
            sampler.parse_context(raw)
            probe[f"{bracket}x{pod}P"] = "DRAWABLE (unerwartet)"
        except sampler.HoldError as exc:
            probe[f"{bracket}x{pod}P"] = f"HOLD: {exc}"
    br5 = validator_delta(
        "SYN-PROBE-BR5", _uuid("commander-TAM"), "DELTA_POS", bracket=5, pod_size=5
    )
    probe["validator_BR5x5P_record"] = (
        f"evaluates (delta={br5['delta']}, {br5['g_status']}); "
        "no sampler draw, no claim"
    )
    return probe


def harness_stage(
    context_key: str, ctx_result: dict, delta_by_id: dict[str, dict], bootstrap_b: int
) -> dict:
    stages = ctx_result["stages"]
    drawn = {
        stage: [
            oid for cell in stages[stage]["cells"].values() for oid in cell["drawn"]
        ]
        for stage in sampler.STAGE_SIZES
    }
    # Synthetic blind judgments on the drawn calibration ids only.
    matrix = []
    for i, _oid in enumerate(drawn["calibration"]):
        base = 25.0 + float((i * 37) % 55)
        matrix.append([base, base + 1.0, base - 1.0])
    icc = harness.icc_gate(
        matrix,
        contract_hash="synthetic-contract",
        context_id=context_key,
        B=bootstrap_b,
        row_ids=drawn["calibration"],
    )
    agree = harness.agreement_gates_from_matrix(matrix, row_ids=drawn["calibration"])
    g7 = harness.g7_completeness_gate([True] * len(drawn["method"]))
    retest = harness.retest_gates([(50.0, 52.0, 48.0)] * len(ctx_result["retest"]))
    # Synthetic holdout: H formula, validator delta, R = H+delta for
    # determinable rows (perfect synthetic reference), R = H else.
    rows = []
    for i, oid in enumerate(drawn["holdout"]):
        h_val = 30.0 + float((i * 29) % 45)
        delta = delta_by_id[oid]["delta"]
        rows.append(
            harness.HoldoutRow(
                oid, h_val, delta, h_val + delta if delta is not None else h_val
            )
        )
    mae = harness.mae_mehrwert(
        rows, contract_hash="synthetic-contract", context_id=context_key, B=bootstrap_b
    )
    return {
        "drawn_n": {s: len(drawn[s]) for s in sorted(drawn)},
        "pairs_n": len(ctx_result["pairs"]),
        "pairs_gate": "NOT_BUILT/UNKNOWN (harness has no pair gate)",
        "retest_n": len(ctx_result["retest"]),
        "g6_rule_gate": "NOT_BUILT/UNKNOWN (no harness implementation)",
        "icc_g1": {
            "status": icc.status.value,
            "icc": icc.icc,
            "ci95": icc.ci95,
            "n_complete": icc.n_complete,
            "planned_rows": icc.planned_rows,
            "B": icc.B,
            "primary_B": icc.primary_B,
        },
        "agreement_g2_g3": {
            "status": agree.status.value,
            "median_diff": agree.median_diff,
            "ge15": f"{agree.ge15_count}/{agree.denominator}",
            "planned_denominator": agree.planned_denominator,
        },
        "g7_method_completeness": {
            "status": g7.status.value,
            "complete": f"{g7.complete_items}/{g7.planned}",
            "required": g7.required,
        },
        "retest_g4_g5": {
            "status": retest.status.value,
            "median_abs_diff": retest.median_abs_diff,
            "within": f"{retest.within_count}/{retest.planned}",
            "required_within": retest.required_within,
        },
        "mae_holdout": {
            "status": mae.status.value,
            "reason": mae.reason,
            "mehrwert": mae.mehrwert,
            "ci95": mae.ci95,
            "n_total": mae.n_total,
            "n_effective": mae.n_effective,
            "delta_bestimmbar": mae.delta_bestimmbar,
            "delta_nonzero": mae.delta_nonzero,
            "mean_abs_delta_eff": mae.mean_abs_delta_eff,
            "floors_unchanged": {
                "min_n_c": harness.MAE_MIN_N_C,
                "min_nonzero": harness.MAE_MIN_NONZERO,
                "min_mean_abs_delta_eff": harness.MAE_GATE,
            },
            "B": mae.B,
            "primary_B": mae.primary_B,
        },
    }


def run(bootstrap_b: int = harness.BOOTSTRAP_B_PRIMARY) -> dict:
    frame_raw, delta_by_id = build_frame()
    frame = sampler.parse_frame(frame_raw)
    keys = [c.key for c in frame.contexts]
    draw = sampler.Sampler(
        frame, sampler.parse_config(sampler.default_config(keys)), SEED
    ).run()

    # One blind package through the allowlist/deny-scan, using a
    # pseudonymous item_id for a drawn calibration item.
    first_key = keys[0]
    calib = [
        oid
        for cell in draw["contexts"][first_key]["stages"]["calibration"][
            "cells"
        ].values()
        for oid in cell["drawn"]
    ]
    probe_sampler = sampler.Sampler(
        frame, sampler.parse_config(sampler.default_config(keys)), SEED
    )
    package = {
        "item_id": probe_sampler.item_id(frame.contexts[0], "calibration", calib[0]),
        "commander": "TAM",
        "bracket": "B3",
        "pod_size": 6,
        "strategy": "synthetic@0",
        "card_name": "SYNTHETIC CARD",
        "mana_cost": "",
        "type_line": "Synthetic",
        "oracle_text": "Synthetic text.",
        "power_toughness": "",
        "rubric": "synthetic rubric",
        "form": {f: None for f in sampler.FORM_FIELDS},
    }
    sampler.validate_package(package)

    class_counts: dict[str, int] = {}
    for checked in delta_by_id.values():
        class_counts[checked["delta_class"]] = (
            class_counts.get(checked["delta_class"], 0) + 1
        )
    return {
        "label": LABEL,
        "scope_drawable_today": "BR3x6P only (2 synthetic contexts)",
        "scope_probe": scope_probe(),
        "validator": {
            "records_evaluated": len(delta_by_id),
            "delta_class_counts": dict(sorted(class_counts.items())),
            "blind_only_share": class_counts.get("DELTA_UNKNOWN", 0) / len(delta_by_id),
        },
        "sampler": {
            "frame_hash": draw["frame_hash"],
            "config_hash": draw["config_hash"],
            "result_hash": draw["result_hash"],
            "overlap": draw["overlap"],
            "drawn_total": draw["drawn_total"],
            "drawn_distinct_oracle_ids": draw["drawn_distinct_oracle_ids"],
            "blind_package_allowlist": "PASS (synthetic package)",
        },
        "harness": {
            key: harness_stage(key, draw["contexts"][key], delta_by_id, bootstrap_b)
            for key in keys
        },
        "production": "BLOCKED",
        "pilot": "NOT_RUN",
        "calibration": "NOT_ESTABLISHED",
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=LABEL)
    parser.add_argument(
        "--bootstrap-b",
        type=int,
        default=harness.BOOTSTRAP_B_PRIMARY,
        help="bootstrap replicates (primary = 10000)",
    )
    parser.add_argument("--out", type=Path)
    args = parser.parse_args(argv)
    text = (
        json.dumps(run(args.bootstrap_b), indent=2, sort_keys=True, ensure_ascii=False)
        + "\n"
    )
    if args.out:
        args.out.write_text(text)
    print(text, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
