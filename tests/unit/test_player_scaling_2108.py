"""Unit tests for bracket-free 4-8P integrated player scaling (#2108)."""

from __future__ import annotations

import pytest

from commander_lab.studio import player_scaling as ps


def test_validate_all_five_scaling_directions_and_anchor_invariant() -> None:
    pos = ps.validate_player_scaling(
        {
            "anchor_players": 6,
            "direction": "positive",
            "mechanism": "direct",
            "deltas": {"4": -5, "5": 0, "6": 0, "7": 5, "8": 10},
            "note": "Each opponent triggers once per turn cycle.",
        }
    )
    assert pos["deltas"] == {"4": -5, "5": 0, "6": 0, "7": 5, "8": 10}
    assert ps.is_scaling_affected(pos) is True
    assert [ps.effective_h(80, pos, p) for p in ps.SUPPORTED_PLAYERS] == [75, 80, 80, 85, 90]

    neg = ps.validate_player_scaling(
        {
            "direction": "negative",
            "mechanism": "direct",
            "deltas": {4: 5, 5: 0, 6: 0, 7: -5, 8: -10},
            "note": "Single-target pressure dilutes across larger tables.",
        }
    )
    assert [ps.effective_h(65, neg, p) for p in ps.SUPPORTED_PLAYERS] == [70, 65, 65, 60, 55]

    neu = ps.validate_player_scaling(
        {
            "direction": "neutral",
            "mechanism": "none",
            "deltas": {"4": 0, "5": 0, "6": 0, "7": 0, "8": 0},
            "note": "Only counts self-controlled lands.",
        }
    )
    assert ps.is_scaling_affected(neu) is False
    assert [ps.effective_h(75, neu, p) for p in ps.SUPPORTED_PLAYERS] == [75, 75, 75, 75, 75]

    cond = ps.validate_player_scaling(
        {
            "direction": "conditional",
            "mechanism": "both",
            "deltas": {"4": 0, "5": 0, "6": 0, "7": 5, "8": 5},
            "note": "Scales when opponents choose not to tap attacking blockers.",
        }
    )
    assert ps.is_scaling_affected(cond) is True

    nl = ps.validate_player_scaling(
        {
            "direction": "nonlinear",
            "mechanism": "direct",
            "deltas": {"4": 5, "5": 5, "6": 0, "7": -5, "8": -10},
            "note": "Survives 6P threshold at 1 loyalty, breaks at 7P and 8P.",
        }
    )
    assert ps.is_scaling_affected(nl) is True


def test_player_scaling_rejects_double_weighting_and_invalid_invariants() -> None:
    # deltas["6"] != 0 violates zero double-weighting at the 6P anchor
    with pytest.raises(ValueError, match="double-weighting"):
        ps.validate_player_scaling(
            {
                "direction": "positive",
                "mechanism": "direct",
                "deltas": {"4": -5, "5": 0, "6": 5, "7": 10, "8": 15},
                "note": "Bad anchor delta.",
            }
        )

    # Positive direction cannot go downward
    with pytest.raises(ValueError, match="monotonic non-decreasing"):
        ps.validate_player_scaling(
            {
                "direction": "positive",
                "mechanism": "direct",
                "deltas": {"4": 5, "5": 0, "6": 0, "7": 5, "8": 5},
                "note": "Wrong monotonicity.",
            }
        )

    # Neutral direction cannot have non-zero deltas
    with pytest.raises(ValueError, match="neutral"):
        ps.validate_player_scaling(
            {
                "direction": "neutral",
                "mechanism": "none",
                "deltas": {"4": 0, "5": 0, "6": 0, "7": 5, "8": 5},
            }
        )

    # Conditional/nonlinear require non-empty note
    with pytest.raises(ValueError, match="note"):
        ps.validate_player_scaling(
            {
                "direction": "conditional",
                "mechanism": "direct",
                "deltas": {"4": 0, "5": 0, "6": 0, "7": 5, "8": 5},
                "note": "   ",
            }
        )


def test_unassessed_scaling_never_fabricates_off_anchor_deltas_and_preserves_hold() -> None:
    assert ps.scaling_delta(None, 6) == 0
    assert ps.scaling_delta(None, 4) is None
    assert ps.scaling_delta(None, 8) is None
    assert ps.effective_h(None, ps.companion_scaling_for_name("Smothering Tithe"), 8) is None
    assert ps.effective_h(70, None, 8) == 70


def test_verified_companion_registry_covers_positive_negative_nonlinear_and_neutral() -> None:
    drumbellower = ps.companion_scaling_for_name("Drumbellower")
    arbiter = ps.companion_scaling_for_name("Silent Arbiter")
    avatar = ps.companion_scaling_for_name("Avatar of Growth")
    glimpse = ps.companion_scaling_for_name("Glimpse of Nature")
    assert drumbellower is not None and drumbellower["direction"] == "positive"
    assert ps.effective_h(80, drumbellower, 4) == 75
    assert ps.effective_h(80, drumbellower, 6) == 80
    assert ps.effective_h(80, drumbellower, 8) == 90

    assert arbiter is not None and arbiter["direction"] == "nonlinear"
    assert ps.effective_h(65, arbiter, 4) == 70
    assert ps.effective_h(65, arbiter, 6) == 65
    assert ps.effective_h(65, arbiter, 8) == 55

    assert avatar is not None and avatar["direction"] == "nonlinear"
    assert glimpse is not None and glimpse["direction"] == "neutral"
    assert ps.is_scaling_affected(glimpse) is False
