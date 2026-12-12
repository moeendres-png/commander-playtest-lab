"""Synthetischer Demo-Lauf des B4-Harness — KEIN Pilot, KEINE echten Daten.

Erzeugt deterministisch synthetische Eingaben in Pilot-Größenordnungen
(24x3 holistisch, 12 Retest, 48 Holdout je Kontext; synthetische
Klein-n, Floors/Nenner explizit nicht-primaer deklariert) und gibt alle
Harness-Ausgaben als JSON aus. Zweck: Laufzahlen/Reproduzierbarkeit
prüfen, bevor irgendeine Bewertung existiert. Produktion BLOCKED.
"""

import json

import harness as h
from test_harness import BASELINE, sensitivity_rows, synthetic_delta

HASH = "synthetic-contract-hash"


def synthetic_context(context_id: str, offset: int) -> dict:
    # 24 Karten x 3 Rater, holistisch (deterministische Formel, synthetisch)
    matrix = [
        [float(20 + 2 * i + offset), float(21 + 2 * i + offset), float(19 + 2 * i + offset)]
        for i in range(24)
    ]
    icc = h.icc_gate(matrix, contract_hash=HASH, context_id=context_id, planned_rows=24)
    agree = h.agreement_gates_from_matrix(matrix, planned_rows=24)
    ba = h.bland_altman([r[0] for r in matrix], [r[1] for r in matrix])
    tau = h.kendall_tau_b([r[0] for r in matrix], [r[1] for r in matrix])
    retest = h.retest_gates([(50.0, 52.0, 48.0)] * 12)
    # 16 Triaden je Rater+Kontext, synthetisch alle korrekt (48/48)
    refs = [[f"syn-t{i}a", f"syn-t{i}b", f"syn-t{i}c"] for i in range(16)]
    triaden = h.triaden_gate(refs, [list(r) for r in refs],
                             rater_id="syn-rater-1", context_id=context_id)
    # 48 Holdout-Karten: H=50, R=60, Δ alternierend 2/0/unbekannt (synthetisch)
    rows = []
    for i in range(48):
        delta = [2.0, 0.0, None][i % 3]
        rows.append(h.HoldoutRow(f"syn-{i}", 50.0, delta, 60.0))
    mae = h.mae_mehrwert(rows, contract_hash=HASH, context_id=context_id,
                         min_n_c=0, min_nonzero=0, min_mean_abs_delta_eff=0.0)
    return {
        "context": context_id,
        "icc": {"status": icc.status.value, "icc": icc.icc, "ci95": icc.ci95,
                "n": icc.n_complete, "B": icc.B, "degenerate": icc.degenerate_replicates},
        "agreement": {"status": agree.status.value, "median_diff": agree.median_diff,
                      "ge15": f"{agree.ge15_count}/{agree.denominator}"},
        "bland_altman_rater0_vs_1": {"bias": ba.bias, "sd": ba.sd_diff,
                                     "loa": [ba.loa_lower, ba.loa_upper]},
        "spearman_rater0_vs_1": h.spearman([r[0] for r in matrix], [r[1] for r in matrix]),
        "kendall_tau_b_rater0_vs_1": tau.tau_b,
        "retest": {"status": retest.status.value, "median": retest.median_abs_diff,
                   "within": f"{retest.within_count}/{retest.planned}",
                   "required_within": retest.required_within},
        "triaden_superseded_design_b": {"status": triaden.status.value,
                    "correct": f"{triaden.correct}/{triaden.planned}",
                    "required": triaden.required,
                    "exact_triads": f"{triaden.exact_triads}/{triaden.planned_triads}"},
        "mae_e6": {"status": mae.status.value, "mehrwert": mae.mehrwert,
                   "ci95": mae.ci95, "n_effective": mae.n_effective,
                   "delta_bestimmbar": f"{mae.delta_bestimmbar}/{mae.n_total}",
                   "delta_nonzero": f"{mae.delta_nonzero}/{mae.n_total}",
                   "B": mae.B, "share_reps_le_0": mae.share_reps_le_0},
    }


def main() -> None:
    bh = h.benjamini_hochberg([0.001, 0.02, 0.04, 0.20, 0.60], q=0.05)
    variants = (
        [BASELINE] + h.kappe_variants() + h.prior_variants()
        + h.loso_variants(["src-a", "src-b"], ["lin-1", "lin-2"])
    )
    sens = h.run_sensitivity(
        sensitivity_rows(), variants, synthetic_delta,
        stored_delta=lambda r: synthetic_delta(r, dict(BASELINE.config)),
    )
    out = {
        "label": "SYNTHETIC — kein Pilot, Produktion BLOCKED",
        "contexts": [synthetic_context("TAM-6P", 0), synthetic_context("Chulane-6P", 1)],
        "bh_q005": {"m": bh.m, "n_reject": bh.n_reject,
                    "adjusted": [e.p_adjusted for e in bh.entries]},
        "sensitivity": {
            "status": sens.status,
            "baseline_equivalence": sens.baseline_equivalence,
            "rows": [
                {"name": r.name, "axis": r.axis, "status": r.status,
                 "n": r.n_effective, "mehrwert": r.mehrwert}
                for r in sens.rows
            ],
        },
    }
    print(json.dumps(out, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
