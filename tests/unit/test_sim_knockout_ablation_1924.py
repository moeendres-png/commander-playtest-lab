"""Tests for SIMULATE knockout attribution ablation plans and ranking (#1924)."""

from __future__ import annotations

import pytest

from commander_lab.studio import experiments


def test_build_knockout_plan_creates_control_and_ablation_arms() -> None:
    base_cards = ["Chulane", "Sol Ring", "Rhystic Study"] + ["Forest"] * 97
    plan = experiments.build_knockout_plan(
        deck_id="chulane",
        base_cards=base_cards,
        target_cards=["Sol Ring", "Rhystic Study"],
        replacement_card="Forest",
        budget_pairs=20,
        first_seed=500,
    )
    assert plan["data_class"] == "SIMULATED_RESULT"
    assert plan["seed_block"] == {"first_seed": 500, "last_seed": 519, "count": 20}
    arms = plan["arms"]
    assert len(arms) == 3
    assert arms[0]["role"] == "negative_control"
    assert arms[0]["cards"] == base_cards
    assert arms[1]["removed_card"] == "Sol Ring"
    assert arms[1]["cards"].count("Sol Ring") == 0
    assert arms[1]["cards"].count("Forest") == 98
    assert arms[1]["seed_block"] == arms[0]["seed_block"]


def test_rank_knockout_results_marks_indistinguishable_and_invalid_control() -> None:
    res = experiments.rank_knockout_results(
        [
            {"arm_id": "neg", "role": "negative_control", "delta_pp": 0.2, "ci95_pp": [-3.0, 3.4]},
            {
                "arm_id": "k1",
                "role": "ablation",
                "removed_card": "Sol Ring",
                "replacement_card": "Forest",
                "delta_pp": -8.5,
                "ci95_pp": [-14.0, -3.0],
                "detection_limit_pp": 5.0,
            },
            {
                "arm_id": "k2",
                "role": "ablation",
                "removed_card": "Cultivate",
                "replacement_card": "Forest",
                "delta_pp": -1.5,
                "ci95_pp": [-6.5, 3.5],
                "detection_limit_pp": 5.0,
            },
        ]
    )
    assert res["valid"] is True
    ranked = res["ranked"]
    assert len(ranked) == 2
    assert ranked[0]["removed_card"] == "Sol Ring"
    assert ranked[0]["status"] == "unterscheidbar"
    assert ranked[1]["removed_card"] == "Cultivate"
    assert ranked[1]["status"] == "nicht unterscheidbar"

    bad = experiments.rank_knockout_results(
        [
            {"arm_id": "neg", "role": "negative_control", "delta_pp": 9.5, "ci95_pp": [4.0, 15.0]},
            {"arm_id": "k1", "role": "ablation", "removed_card": "Sol Ring", "delta_pp": -8.5},
        ]
    )
    assert bad["valid"] is False
    assert bad["status"] == "INVALID_CONTROL"


def test_build_knockout_plan_rejects_missing_card() -> None:
    with pytest.raises(ValueError, match="nicht im Basis-Deck"):
        experiments.build_knockout_plan(
            deck_id="chulane",
            base_cards=["Forest"] * 100,
            target_cards=["Black Lotus"],
            replacement_card="Forest",
            budget_pairs=20,
            first_seed=1,
        )
