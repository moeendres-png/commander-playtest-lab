"""Tests for SIMULATE 2-stage screening / successive halving (#1931)."""

from __future__ import annotations

from commander_lab.studio import experiments


def test_screening_promotes_strong_arm_with_disjoint_seeds_and_keeps_others_visible() -> None:
    plan = experiments.build_screening_plan(
        deck_id="chulane",
        base_revision_id="chulane@base",
        variant_revision_ids=["chulane@v1", "chulane@v2", "chulane@v3", "chulane@v4"],
        stage1_budget_pairs=12,
        stage2_budget_pairs=40,
        promote_k=1,
        first_seed=100,
        min_delta_pp=2.0,
    )
    assert plan["stage1_mode"] == "explore"
    assert plan["stage1_badge"] == "ERKUNDUNG"
    assert experiments.verify_screening_plan_intact(plan) is True

    results = [
        {
            "arm_id": "screening-neg-control",
            "role": "negative_control",
            "n_pairs": 12,
            "delta_pp": 0.1,
        },
        {
            "arm_id": "screen-1",
            "role": "candidate",
            "revision_id": "chulane@v1",
            "n_pairs": 12,
            "delta_pp": 0.5,
        },
        {
            "arm_id": "screen-2",
            "role": "candidate",
            "revision_id": "chulane@v2",
            "n_pairs": 12,
            "delta_pp": 9.2,
        },
        {
            "arm_id": "screen-3",
            "role": "candidate",
            "revision_id": "chulane@v3",
            "n_pairs": 12,
            "delta_pp": -1.0,
        },
        {
            "arm_id": "screen-4",
            "role": "candidate",
            "revision_id": "chulane@v4",
            "n_pairs": 12,
            "delta_pp": 1.1,
        },
    ]
    ev = experiments.evaluate_screening_stage(plan, results)
    assert ev["valid"] is True
    assert ev["status"] == "PROMOTED"
    assert len(ev["promoted"]) == 1
    assert ev["promoted"][0]["revision_id"] == "chulane@v2"
    assert (
        ev["promoted"][0]["stage2_seed_block"]["first_seed"]
        > plan["stage1_seed_block"]["last_seed"]
    )
    # All 4 candidates remain visible in stage1_summary
    assert len(ev["stage1_summary"]) == 4
    assert all(row["badge"] == "ERKUNDUNG" for row in ev["stage1_summary"])


def test_screening_rejects_tampered_rule_and_failed_negative_control() -> None:
    plan = experiments.build_screening_plan(
        deck_id="chulane",
        base_revision_id="chulane@base",
        variant_revision_ids=["chulane@v1", "chulane@v2"],
        stage1_budget_pairs=12,
        stage2_budget_pairs=40,
        promote_k=1,
        first_seed=200,
    )
    tampered = dict(plan)
    tampered["promote_k"] = 2
    assert experiments.verify_screening_plan_intact(tampered) is False
    ev_tampered = experiments.evaluate_screening_stage(tampered, [])
    assert ev_tampered["valid"] is False
    assert ev_tampered["status"] == "PLAN_TAMPERED"

    ev_bad_ctrl = experiments.evaluate_screening_stage(
        plan,
        [
            {"arm_id": "screening-neg-control", "role": "negative_control", "delta_pp": 12.0},
            {
                "arm_id": "screen-1",
                "role": "candidate",
                "revision_id": "chulane@v1",
                "delta_pp": 15.0,
            },
        ],
    )
    assert ev_bad_ctrl["valid"] is False
    assert ev_bad_ctrl["status"] == "INVALID_CONTROL"
    assert ev_bad_ctrl["promoted"] == []
